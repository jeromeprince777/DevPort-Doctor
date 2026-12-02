"""TCP socket connectivity testing for localhost targets."""

import socket
import time

from devport.models import ConnectionAttempt, ConnectivityStatus, IPVersion


def check_tcp_connection(
    host: str,
    port: int,
    timeout: float = 1.0,
    family: socket.AddressFamily = socket.AF_INET,
) -> ConnectionAttempt:
    """Attempt a TCP connection to host:port and classify the outcome."""
    if not (1 <= port <= 65535):
        raise ValueError(f"Port must be between 1 and 65535, got {port}")

    ip_version = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
    start = time.perf_counter()

    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect((host, port))
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_version,
            status=ConnectivityStatus.OPEN,
            latency_ms=elapsed_ms,
        )
    except ConnectionRefusedError as exc:
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_version,
            status=ConnectivityStatus.REFUSED,
            error=str(exc),
        )
    except TimeoutError:
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_version,
            status=ConnectivityStatus.TIMEOUT,
            error=f"Connection timed out after {timeout:.1f}s",
        )
    except OSError as exc:
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_version,
            status=ConnectivityStatus.ERROR,
            error=str(exc),
        )


def check_localhost_port(port: int, timeout: float = 1.0) -> list[ConnectionAttempt]:
    """Test TCP connectivity on both IPv4 (127.0.0.1) and IPv6 (::1)."""
    return [
        check_tcp_connection("127.0.0.1", port, timeout=timeout, family=socket.AF_INET),
        check_tcp_connection("::1", port, timeout=timeout, family=socket.AF_INET6),
    ]
