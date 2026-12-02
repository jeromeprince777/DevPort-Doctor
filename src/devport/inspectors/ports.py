"""Port and process discovery using psutil."""

import socket

import psutil

from devport.models import IPVersion, PortBinding


def _resolve_process_name(pid: int | None) -> tuple[str | None, bool]:
    """Return (process_name, access_denied) for a PID without raising on permission errors."""
    if pid is None or pid <= 0:
        return None, False
    try:
        return psutil.Process(pid).name(), False
    except psutil.AccessDenied:
        return None, True
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        return None, False


def list_listening_ports(port: int | None = None) -> list[PortBinding]:
    """Return all listening TCP ports, optionally filtered to a single port."""
    if port is not None and not (1 <= port <= 65535):
        raise ValueError(f"Port must be between 1 and 65535, got {port}")

    connections = psutil.net_connections(kind="tcp")
    bindings: list[PortBinding] = []

    for conn in connections:
        if conn.status != psutil.CONN_LISTEN or not conn.laddr:
            continue

        local_host = str(conn.laddr.ip)
        local_port = int(conn.laddr.port)

        if port is not None and local_port != port:
            continue

        ip_version = IPVersion.IPV6 if conn.family == socket.AF_INET6 else IPVersion.IPV4
        process_name, access_denied = _resolve_process_name(conn.pid)

        bindings.append(
            PortBinding(
                port=local_port,
                host=local_host,
                ip_version=ip_version,
                pid=conn.pid,
                process_name=process_name,
                status=conn.status,
                access_denied=access_denied,
            )
        )

    bindings.sort(key=lambda b: (b.port, b.ip_version.value, b.host, b.pid or 0))
    return bindings
