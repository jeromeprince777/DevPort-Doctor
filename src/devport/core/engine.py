"""Shared diagnostic engine used by both CLI and MCP interfaces."""

import socket
import time
from collections.abc import Callable, Sequence

import psutil

from devport.config import DEFAULT_CONNECT_TIMEOUT, LOCAL_HOSTS
from devport.core.rules import evaluate_diagnosis
from devport.inspectors.connectivity import check_tcp_connection
from devport.inspectors.docker import inspect_docker
from devport.inspectors.ports import list_listening_ports
from devport.inspectors.wsl import inspect_wsl
from devport.models import (
    CheckResult,
    CheckStatus,
    ConnectionAttempt,
    ConnectivityStatus,
    DiagnosticReport,
    DockerDaemonStatus,
    DockerInspectionResult,
    PortBinding,
    WslInspectionResult,
    WslStatus,
)
from devport.platforms import get_platform_adapter

PortLister = Callable[[int | None], list[PortBinding]]
TcpChecker = Callable[[str, int, float, socket.AddressFamily], ConnectionAttempt]
DockerInspector = Callable[[], DockerInspectionResult]
WslInspector = Callable[[], WslInspectionResult]


def validate_local_target(host: str, port: int) -> str:
    """Validate and normalize a local development host and TCP port."""
    normalized = host.strip().lower()
    if normalized not in LOCAL_HOSTS:
        allowed = ", ".join(sorted(LOCAL_HOSTS))
        raise ValueError(f"Host '{host}' is not supported. Allowed local targets: {allowed}")
    if not (1 <= port <= 65535):
        raise ValueError(f"Port must be between 1 and 65535, got {port}")
    return normalized


def _check_host_resolution(
    host: str,
    port: int,
    resolver: Callable[..., Sequence[tuple[object, ...]]],
) -> CheckResult:
    """Verify local hostname resolution via getaddrinfo."""
    start = time.perf_counter()
    lookup_host = "127.0.0.1" if host == "0.0.0.0" else host
    try:
        entries = resolver(lookup_host, port, type=socket.SOCK_STREAM)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        addresses = list(dict.fromkeys(str(entry[4][0]) for entry in entries if len(entry) > 4))  # type: ignore[index]
        return CheckResult(
            check_id="host_resolution",
            title="Host resolution",
            status=CheckStatus.PASS,
            message=f"Resolved '{host}' to {', '.join(addresses) or lookup_host}.",
            evidence=addresses,
            duration_ms=duration_ms,
        )
    except OSError as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        return CheckResult(
            check_id="host_resolution",
            title="Host resolution",
            status=CheckStatus.FAIL,
            message=f"Failed to resolve '{host}': {exc}",
            recommendation="Verify your hosts file and local loopback configuration.",
            duration_ms=duration_ms,
        )


def _targets_for_host(host: str) -> list[tuple[str, socket.AddressFamily]]:
    """Select IPv4/IPv6 socket targets for a validated local host."""
    if host == "localhost":
        return [("127.0.0.1", socket.AF_INET), ("::1", socket.AF_INET6)]
    if host == "::1":
        return [("::1", socket.AF_INET6)]
    return [("127.0.0.1", socket.AF_INET)]


def _check_connectivity(
    host: str,
    port: int,
    timeout: float,
    tcp_checker: TcpChecker,
) -> tuple[CheckResult, list[ConnectionAttempt]]:
    """Run TCP connection probes against the local target."""
    start = time.perf_counter()
    attempts = [
        tcp_checker(target_host, port, timeout, family)
        for target_host, family in _targets_for_host(host)
    ]
    duration_ms = round((time.perf_counter() - start) * 1000, 2)

    open_count = sum(1 for a in attempts if a.status == ConnectivityStatus.OPEN)
    evidence = [f"{a.host}:{a.port} ({a.ip_version.value}) -> {a.status.value}" for a in attempts]

    if open_count == len(attempts):
        status = CheckStatus.PASS
        message = f"TCP connection succeeded on all tested targets for port {port}."
    elif open_count > 0:
        status = CheckStatus.WARN
        message = (
            f"TCP connection succeeded on {open_count}/{len(attempts)} "
            "targets (IPv4/IPv6 mismatch)."
        )
    else:
        status = CheckStatus.FAIL
        message = f"TCP connection failed on all tested targets for port {port}."

    return (
        CheckResult(
            check_id="tcp_connectivity",
            title="TCP connection",
            status=status,
            message=message,
            evidence=evidence,
            duration_ms=duration_ms,
        ),
        attempts,
    )


def _check_listening_process(
    port: int,
    port_lister: PortLister,
) -> tuple[CheckResult, list[PortBinding], bool]:
    """Inspect whether any local process is listening on the target port."""
    start = time.perf_counter()
    try:
        bindings = port_lister(port)
    except psutil.AccessDenied:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        return (
            CheckResult(
                check_id="listening_process",
                title="Listening process",
                status=CheckStatus.UNKNOWN,
                message="Permission denied while inspecting system sockets.",
                recommendation=get_platform_adapter().elevation_hint,
                duration_ms=duration_ms,
            ),
            [],
            True,
        )

    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    if not bindings:
        return (
            CheckResult(
                check_id="listening_process",
                title="Listening process",
                status=CheckStatus.FAIL,
                message=f"No accessible process is listening on TCP port {port}.",
                duration_ms=duration_ms,
            ),
            [],
            False,
        )

    evidence = [
        f"{b.host}:{b.port} ({b.ip_version.value}) PID={b.pid} "
        f"process={'<access denied>' if b.access_denied else (b.process_name or 'unknown')}"
        for b in bindings
    ]
    has_denied = any(b.access_denied for b in bindings)
    return (
        CheckResult(
            check_id="listening_process",
            title="Listening process",
            status=CheckStatus.WARN if has_denied else CheckStatus.PASS,
            message=f"Found {len(bindings)} listening socket(s) on port {port}.",
            evidence=evidence,
            duration_ms=duration_ms,
        ),
        bindings,
        False,
    )


def _check_docker(
    port: int,
    docker_inspector: DockerInspector,
) -> tuple[CheckResult, DockerInspectionResult]:
    """Inspect Docker containers for port mappings matching the target port."""
    start = time.perf_counter()
    result = docker_inspector()
    duration_ms = round((time.perf_counter() - start) * 1000, 2)

    if result.status != DockerDaemonStatus.AVAILABLE:
        reason = result.status.value.lower().replace("_", " ")
        return (
            CheckResult(
                check_id="docker_diagnostics",
                title="Docker diagnostics",
                status=CheckStatus.SKIP,
                message=f"Docker diagnostics skipped ({reason}).",
                evidence=[result.error] if result.error else [],
                duration_ms=duration_ms,
            ),
            result,
        )

    published_evidence: list[str] = []
    unpublished_evidence: list[str] = []

    for container in result.containers:
        for mapping in container.ports:
            if mapping.published and mapping.host_port == port:
                host_ip = mapping.host_ip or "0.0.0.0"
                published_evidence.append(
                    f"{container.name} ({container.image}): "
                    f"{host_ip}:{mapping.host_port}->{mapping.container_port}/{mapping.protocol}"
                )
            elif not mapping.published and mapping.container_port == port:
                unpublished_evidence.append(
                    f"{container.name} ({container.image}): "
                    f"{mapping.container_port}/{mapping.protocol} (not published to host)"
                )

    if published_evidence:
        return (
            CheckResult(
                check_id="docker_diagnostics",
                title="Docker diagnostics",
                status=CheckStatus.PASS,
                message=(
                    f"Found {len(published_evidence)} published Docker mapping(s) for port {port}."
                ),
                evidence=published_evidence,
                duration_ms=duration_ms,
            ),
            result,
        )

    if unpublished_evidence:
        return (
            CheckResult(
                check_id="docker_diagnostics",
                title="Docker diagnostics",
                status=CheckStatus.WARN,
                message=f"Container exposes port {port} internally without host publishing.",
                evidence=unpublished_evidence,
                recommendation=f"Publish the port using `-p {port}:{port}`.",
                duration_ms=duration_ms,
            ),
            result,
        )

    return (
        CheckResult(
            check_id="docker_diagnostics",
            title="Docker diagnostics",
            status=CheckStatus.PASS,
            message=f"Docker daemon is running; no container is mapped to port {port}.",
            duration_ms=duration_ms,
        ),
        result,
    )


def _check_wsl(
    port: int,
    has_open_connection: bool,
    wsl_inspector: WslInspector,
) -> tuple[CheckResult, WslInspectionResult]:
    """Inspect WSL distributions for listeners matching the target port."""
    start = time.perf_counter()
    result = wsl_inspector()
    duration_ms = round((time.perf_counter() - start) * 1000, 2)

    if result.status != WslStatus.AVAILABLE:
        reason = result.status.value.lower().replace("_", " ")
        return (
            CheckResult(
                check_id="wsl_diagnostics",
                title="WSL diagnostics",
                status=CheckStatus.SKIP,
                message=f"WSL diagnostics skipped ({reason}).",
                evidence=[result.error] if result.error else [],
                duration_ms=duration_ms,
            ),
            result,
        )

    matching = [d for d in result.distros if port in d.listening_ports]
    if matching:
        evidence = [f"{d.name} (WSL{d.version}, {d.state}): listening on {port}" for d in matching]
        if not has_open_connection:
            return (
                CheckResult(
                    check_id="wsl_diagnostics",
                    title="WSL diagnostics",
                    status=CheckStatus.WARN,
                    message=f"Port {port} is listening in WSL, but Windows localhost failed.",
                    evidence=evidence,
                    recommendation="Bind the WSL service to 0.0.0.0 and check .wslconfig.",
                    duration_ms=duration_ms,
                ),
                result,
            )
        return (
            CheckResult(
                check_id="wsl_diagnostics",
                title="WSL diagnostics",
                status=CheckStatus.PASS,
                message=f"Port {port} is listening in WSL and reachable from localhost.",
                evidence=evidence,
                duration_ms=duration_ms,
            ),
            result,
        )

    return (
        CheckResult(
            check_id="wsl_diagnostics",
            title="WSL diagnostics",
            status=CheckStatus.PASS,
            message=f"WSL is available; no running distro is listening on port {port}.",
            duration_ms=duration_ms,
        ),
        result,
    )


def diagnose_port(
    port: int,
    host: str = "localhost",
    timeout: float = DEFAULT_CONNECT_TIMEOUT,
    port_lister: PortLister = list_listening_ports,
    tcp_checker: TcpChecker = check_tcp_connection,
    resolver: Callable[..., Sequence[tuple[object, ...]]] = socket.getaddrinfo,
    docker_inspector: DockerInspector = inspect_docker,
    wsl_inspector: WslInspector = inspect_wsl,
) -> DiagnosticReport:
    """Run all diagnostic checks for a local host and port."""
    normalized_host = validate_local_target(host, port)

    host_check = _check_host_resolution(normalized_host, port, resolver)
    conn_check, attempts = _check_connectivity(normalized_host, port, timeout, tcp_checker)
    proc_check, bindings, perm_denied = _check_listening_process(port, port_lister)
    docker_check, docker_result = _check_docker(port, docker_inspector)
    has_open = any(a.status == ConnectivityStatus.OPEN for a in attempts)
    wsl_check, wsl_result = _check_wsl(port, has_open, wsl_inspector)

    likely_cause, recommendation = evaluate_diagnosis(
        port=port,
        bindings=bindings,
        attempts=attempts,
        socket_permission_denied=perm_denied,
        docker_result=docker_result,
        wsl_result=wsl_result,
    )

    return DiagnosticReport(
        target=f"{normalized_host}:{port}",
        host=normalized_host,
        port=port,
        checks=[host_check, conn_check, proc_check, docker_check, wsl_check],
        likely_cause=likely_cause,
        recommendation=recommendation,
        bindings=bindings,
        connectivity=attempts,
    )
