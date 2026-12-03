"""Docker Compose port-conflict analysis."""

import re
from collections import defaultdict
from pathlib import Path

import psutil
import yaml

from devport.core.engine import PortLister
from devport.inspectors.ports import list_listening_ports
from devport.models import (
    ComposeAnalysisResult,
    ComposeConflict,
    ComposePortSpec,
    PortBinding,
)

DEFAULT_COMPOSE_FILENAMES = (
    "compose.yaml",
    "compose.yml",
    "docker-compose.yaml",
    "docker-compose.yml",
)

_ENV_DEFAULT_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*:-([^}]+)\}")
_ENV_PLAIN_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}")


def find_compose_file(path: Path | None = None) -> Path:
    """Locate a Compose YAML file either from an explicit path or CWD defaults."""
    if path is not None:
        if not path.is_file():
            raise FileNotFoundError(f"Compose file not found: {path}")
        return path

    for candidate in DEFAULT_COMPOSE_FILENAMES:
        candidate_path = Path(candidate)
        if candidate_path.is_file():
            return candidate_path

    searched = ", ".join(DEFAULT_COMPOSE_FILENAMES)
    raise FileNotFoundError(f"No Compose file found in current directory ({searched}).")


def _resolve_env_defaults(text: str) -> str:
    """Substitute ${VAR:-default} expressions with their defaults."""
    return _ENV_DEFAULT_RE.sub(r"\1", text)


def _parse_port_range(token: str) -> list[int]:
    """Parse either a single port ('8080') or inclusive range ('8000-8002')."""
    if _ENV_PLAIN_RE.search(token):
        return []
    if "-" in token:
        start_s, end_s = token.split("-", 1)
        start, end = int(start_s), int(end_s)
        if not (1 <= start <= end <= 65535) or (end - start) > 1000:
            raise ValueError(f"Invalid port range '{token}'")
        return list(range(start, end + 1))
    port = int(token)
    if not (1 <= port <= 65535):
        raise ValueError(f"Port must be between 1 and 65535, got {port}")
    return [port]


def parse_compose_port_entry(service: str, entry: object) -> list[ComposePortSpec]:
    """Parse one Docker Compose `ports:` item (short string, int, or long dict)."""
    if isinstance(entry, int):
        if 1 <= entry <= 65535:
            return [ComposePortSpec(service=service, raw=str(entry), container_port=entry)]
        return []

    if isinstance(entry, dict):
        target_raw = entry.get("target")
        if target_raw is None:
            return []
        published_raw = entry.get("published")
        host_ip_raw = entry.get("host_ip")
        proto = str(entry.get("protocol", "tcp")).lower()
        return [
            ComposePortSpec(
                service=service,
                raw=str(entry),
                host_ip=str(host_ip_raw) if host_ip_raw is not None else None,
                host_port=int(published_raw) if published_raw is not None else None,
                container_port=int(target_raw),
                protocol=proto,
            )
        ]

    if not isinstance(entry, str):
        return []

    raw = entry.strip()
    resolved = _resolve_env_defaults(raw)
    protocol = "tcp"
    if "/" in resolved:
        resolved, protocol = resolved.rsplit("/", 1)
        protocol = protocol.lower()

    parts = resolved.split(":")
    host_ip: str | None = None
    host_ports: list[int | None]
    container_ports: list[int]

    try:
        if len(parts) == 1:
            container_ports = _parse_port_range(parts[0])
            host_ports = [None] * len(container_ports)
        elif len(parts) == 2:
            parsed_host = _parse_port_range(parts[0])
            container_ports = _parse_port_range(parts[1])
            if not parsed_host or len(parsed_host) != len(container_ports):
                return []
            host_ports = list(parsed_host)
        elif len(parts) == 3:
            host_ip = parts[0].strip("[]") or None
            parsed_host = _parse_port_range(parts[1])
            container_ports = _parse_port_range(parts[2])
            if not parsed_host or len(parsed_host) != len(container_ports):
                return []
            host_ports = list(parsed_host)
        else:
            return []
    except ValueError:
        return []

    return [
        ComposePortSpec(
            service=service,
            raw=raw,
            host_ip=host_ip,
            host_port=hp,
            container_port=cp,
            protocol=protocol,
        )
        for hp, cp in zip(host_ports, container_ports, strict=True)
    ]


def _format_owner(binding: PortBinding) -> str:
    """Format a host PortBinding owner for conflict reporting."""
    if binding.access_denied:
        return f"protected process (PID {binding.pid})"
    if binding.process_name and binding.pid is not None:
        return f"{binding.process_name} (PID {binding.pid})"
    if binding.pid is not None:
        return f"PID {binding.pid}"
    return "unknown process"


def analyze_compose_file(
    file_path: Path | None = None,
    port_lister: PortLister | None = None,
) -> ComposeAnalysisResult:
    """Analyze a Docker Compose file for duplicate and host-occupied ports."""
    lister = port_lister or list_listening_ports
    resolved_path = find_compose_file(file_path)
    content = resolved_path.read_text(encoding="utf-8")
    data = yaml.safe_load(content)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid Compose file structure in {resolved_path}")

    services = data.get("services") or {}
    if not isinstance(services, dict):
        raise ValueError(f"Invalid 'services' mapping in {resolved_path}")

    specs: list[ComposePortSpec] = []
    for service_name, service_cfg in services.items():
        if not isinstance(service_cfg, dict):
            continue
        raw_ports = service_cfg.get("ports") or []
        if not isinstance(raw_ports, list):
            continue
        for item in raw_ports:
            specs.extend(parse_compose_port_entry(str(service_name), item))

    conflicts: list[ComposeConflict] = []

    # 1. Intra-compose duplicate published host ports
    by_host_port: dict[tuple[int, str], list[str]] = defaultdict(list)
    for spec in specs:
        if spec.host_port is not None:
            by_host_port[(spec.host_port, spec.protocol)].append(spec.service)

    for (port, proto), svc_names in sorted(by_host_port.items()):
        if len(svc_names) > 1:
            conflicts.append(
                ComposeConflict(
                    port=port,
                    kind="DUPLICATE_COMPOSE_PORT",
                    services=svc_names,
                    message=(
                        f"Host port {port}/{proto} is claimed by multiple services: "
                        f"{', '.join(svc_names)}."
                    ),
                )
            )

    # 2. Live host port conflicts
    try:
        host_bindings = lister(None)
    except psutil.AccessDenied:
        host_bindings = []

    bindings_by_port: dict[int, list[PortBinding]] = defaultdict(list)
    for binding in host_bindings:
        bindings_by_port[binding.port].append(binding)

    for (port, proto), svc_names in sorted(by_host_port.items()):
        if proto != "tcp":
            continue
        if port in bindings_by_port:
            owner = ", ".join(dict.fromkeys(_format_owner(b) for b in bindings_by_port[port]))
            conflicts.append(
                ComposeConflict(
                    port=port,
                    kind="HOST_PORT_IN_USE",
                    services=svc_names,
                    owner=owner,
                    message=(
                        f"Host port {port}/tcp needed by {', '.join(svc_names)} "
                        f"is already in use by {owner}."
                    ),
                )
            )

    return ComposeAnalysisResult(
        file_path=str(resolved_path),
        services_scanned=len(services),
        ports=specs,
        conflicts=conflicts,
    )
