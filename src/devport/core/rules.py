"""Deterministic, evidence-based diagnostic rules."""

from devport.models import (
    ConnectionAttempt,
    ConnectivityStatus,
    DockerDaemonStatus,
    DockerInspectionResult,
    PortBinding,
    WslInspectionResult,
    WslStatus,
)


def _format_bindings_summary(bindings: list[PortBinding]) -> str:
    """Summarize listening bindings for human-readable diagnosis."""
    parts: list[str] = []
    for binding in bindings:
        if binding.process_name and binding.pid is not None:
            parts.append(f"{binding.process_name} (PID {binding.pid})")
        elif binding.access_denied and binding.pid is not None:
            parts.append(f"protected process (PID {binding.pid})")
        elif binding.pid is not None:
            parts.append(f"PID {binding.pid}")
    return ", ".join(dict.fromkeys(parts)) if parts else "an accessible process"


def evaluate_diagnosis(
    port: int,
    bindings: list[PortBinding],
    attempts: list[ConnectionAttempt],
    socket_permission_denied: bool = False,
    docker_result: DockerInspectionResult | None = None,
    wsl_result: WslInspectionResult | None = None,
) -> tuple[str, str]:
    """Derive (likely_cause, recommendation) strictly from collected evidence."""
    open_attempts = [a for a in attempts if a.status == ConnectivityStatus.OPEN]
    failed_attempts = [a for a in attempts if a.status != ConnectivityStatus.OPEN]
    has_timeout = any(a.status == ConnectivityStatus.TIMEOUT for a in failed_attempts)

    if open_attempts and failed_attempts:
        open_targets = ", ".join(f"{a.host} ({a.ip_version.value})" for a in open_attempts)
        failed_targets = ", ".join(f"{a.host} ({a.ip_version.value})" for a in failed_attempts)
        return (
            f"Service is reachable on {open_targets} only; {failed_targets} failed "
            "(IPv4/IPv6 binding mismatch).",
            f"Configure the server to bind to all interfaces (0.0.0.0 or ::), "
            f"or connect explicitly via {open_attempts[0].host}:{port}.",
        )

    if open_attempts and not failed_attempts:
        owner = _format_bindings_summary(bindings) if bindings else "an active listener"
        return (
            f"TCP port {port} is actively listening ({owner}) and accepting connections.",
            "No connectivity issue detected on localhost. If another app fails with "
            "EADDRINUSE, stop the existing listener or choose a different port.",
        )

    if bindings:
        owner = _format_bindings_summary(bindings)
        if has_timeout:
            return (
                f"A listener ({owner}) is bound on port {port}, but TCP connections timed out.",
                "Check local firewall rules, verify the process is responsive, "
                "and confirm its bind address.",
            )
        return (
            f"A listener ({owner}) is bound on port {port}, "
            "but localhost TCP connections were refused.",
            "Verify the server bind address (e.g., 127.0.0.1 vs. a specific interface) "
            "and restart it.",
        )

    if socket_permission_denied:
        return (
            f"Permission denied while enumerating system sockets, and localhost connections "
            f"to port {port} failed.",
            "Re-run with elevated privileges to inspect system-owned sockets, "
            "or verify the service is running.",
        )

    if docker_result and docker_result.status == DockerDaemonStatus.AVAILABLE:
        unpublished = [
            c.name
            for c in docker_result.containers
            if any(p.container_port == port and not p.published for p in c.ports)
        ]
        if unpublished:
            names = ", ".join(unpublished)
            return (
                f"Docker container(s) ({names}) expose port {port} internally, "
                "but it is not published to the host.",
                f"Publish the port using `-p {port}:{port}` or add a `ports:` mapping "
                "in docker-compose.yml.",
            )

    if wsl_result and wsl_result.status == WslStatus.AVAILABLE:
        wsl_distros = [d.name for d in wsl_result.distros if port in d.listening_ports]
        if wsl_distros:
            names = ", ".join(wsl_distros)
            return (
                f"Service is listening on port {port} inside WSL ({names}), "
                "but Windows localhost connections failed.",
                "Bind the server inside WSL to 0.0.0.0 (not 127.0.0.1) and verify "
                "localhostForwarding=true in %UserProfile%\\.wslconfig.",
            )

    if has_timeout:
        return (
            f"No accessible process is listening on TCP port {port}, "
            "and connection attempts timed out.",
            "Start the application, verify its configured port, and check local firewall rules.",
        )

    return (
        f"No accessible process is listening on TCP port {port}.",
        "Start the application and verify its configured port.",
    )
