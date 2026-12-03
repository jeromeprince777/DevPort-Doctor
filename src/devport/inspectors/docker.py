"""Docker daemon and container port mapping inspector."""

import json
import re
import shutil
import subprocess

from devport.models import (
    DockerContainerInfo,
    DockerDaemonStatus,
    DockerInspectionResult,
    DockerPortMapping,
)

_PUBLISHED_RE = re.compile(r"^(?P<host_ip>.+):(?P<host_port>\d+)->(?P<cport>\d+)/(?P<proto>\w+)$")
_EXPOSED_RE = re.compile(r"^(?P<cport>\d+)/(?P<proto>\w+)$")

_DAEMON_ERROR_MARKERS = (
    "cannot connect to the docker daemon",
    "is the docker daemon running",
    "error during connect",
    "dockerdesktoplinuxengine",
    "pipe/docker_engine",
)


def parse_docker_ports(ports_str: str) -> list[DockerPortMapping]:
    """Parse the `Ports` string from `docker ps --format '{{json .}}'`."""
    if not ports_str.strip():
        return []

    mappings: list[DockerPortMapping] = []
    for raw_entry in ports_str.split(","):
        entry = raw_entry.strip()
        if not entry:
            continue

        pub_match = _PUBLISHED_RE.match(entry)
        if pub_match:
            mappings.append(
                DockerPortMapping(
                    host_ip=pub_match.group("host_ip").strip("[]"),
                    host_port=int(pub_match.group("host_port")),
                    container_port=int(pub_match.group("cport")),
                    protocol=pub_match.group("proto"),
                    published=True,
                )
            )
            continue

        exp_match = _EXPOSED_RE.match(entry)
        if exp_match:
            mappings.append(
                DockerPortMapping(
                    container_port=int(exp_match.group("cport")),
                    protocol=exp_match.group("proto"),
                    published=False,
                )
            )

    return mappings


def inspect_docker(timeout: float = 5.0) -> DockerInspectionResult:
    """Inspect running Docker containers and their port mappings (read-only)."""
    docker_bin = shutil.which("docker")
    if docker_bin is None:
        return DockerInspectionResult(
            status=DockerDaemonStatus.NOT_INSTALLED,
            error="Docker CLI was not found on PATH.",
        )

    try:
        proc = subprocess.run(
            [docker_bin, "ps", "--format", "{{json .}}"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return DockerInspectionResult(
            status=DockerDaemonStatus.TIMEOUT,
            error=f"Docker command timed out after {timeout:.1f}s.",
        )
    except OSError as exc:
        return DockerInspectionResult(
            status=DockerDaemonStatus.ERROR,
            error=str(exc),
        )

    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        lowered = stderr.lower()
        status = (
            DockerDaemonStatus.DAEMON_UNAVAILABLE
            if any(marker in lowered for marker in _DAEMON_ERROR_MARKERS)
            else DockerDaemonStatus.ERROR
        )
        return DockerInspectionResult(
            status=status,
            error=stderr or f"docker ps exited with code {proc.returncode}.",
        )

    containers: list[DockerContainerInfo] = []
    for line in proc.stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError as exc:
            return DockerInspectionResult(
                status=DockerDaemonStatus.ERROR,
                error=f"Invalid JSON from docker ps: {exc}",
            )
        if not isinstance(payload, dict):
            return DockerInspectionResult(
                status=DockerDaemonStatus.ERROR,
                error="Unexpected non-object JSON line from docker ps.",
            )

        containers.append(
            DockerContainerInfo(
                container_id=str(payload.get("ID", "")),
                name=str(payload.get("Names", "")),
                image=str(payload.get("Image", "")),
                state=str(payload.get("State", "running")),
                ports=parse_docker_ports(str(payload.get("Ports", ""))),
            )
        )

    return DockerInspectionResult(
        status=DockerDaemonStatus.AVAILABLE,
        containers=containers,
    )
