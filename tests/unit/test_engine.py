"""Unit tests for the diagnostic engine and rules."""

import socket

import psutil
import pytest

from devport.core.engine import diagnose_port, validate_local_target
from devport.models import (
    CheckStatus,
    ConnectionAttempt,
    ConnectivityStatus,
    DockerContainerInfo,
    DockerDaemonStatus,
    DockerInspectionResult,
    DockerPortMapping,
    IPVersion,
    PortBinding,
    WslDistroInfo,
    WslInspectionResult,
    WslStatus,
)


def _no_docker() -> DockerInspectionResult:
    return DockerInspectionResult(status=DockerDaemonStatus.NOT_INSTALLED)


def _no_wsl() -> WslInspectionResult:
    return WslInspectionResult(status=WslStatus.UNSUPPORTED_PLATFORM)


def _fake_resolver(*_args: object, **_kwargs: object) -> list[tuple[object, ...]]:
    return [
        (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", 0)),
        (socket.AF_INET6, socket.SOCK_STREAM, 0, "", ("::1", 0, 0, 0)),
    ]


def test_validate_local_target_rejects_remote_hosts() -> None:
    """Non-local hosts are rejected for security."""
    with pytest.raises(ValueError, match="not supported"):
        validate_local_target("example.com", 3000)

    assert validate_local_target(" LocalHost ", 3000) == "localhost"


def test_diagnose_port_healthy_listener() -> None:
    """Active listener accepting both IPv4 and IPv6 produces PASS checks."""
    bindings = [
        PortBinding(
            port=3000, host="0.0.0.0", ip_version=IPVersion.IPV4, pid=42, process_name="node"
        )
    ]

    def fake_tcp(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host, port=port, ip_version=ip_ver, status=ConnectivityStatus.OPEN, latency_ms=0.5
        )

    report = diagnose_port(
        port=3000,
        port_lister=lambda _p: bindings,
        tcp_checker=fake_tcp,
        resolver=_fake_resolver,
        docker_inspector=_no_docker,
        wsl_inspector=_no_wsl,
    )

    statuses = {c.check_id: c.status for c in report.checks}
    assert statuses["host_resolution"] == CheckStatus.PASS
    assert statuses["tcp_connectivity"] == CheckStatus.PASS
    assert statuses["listening_process"] == CheckStatus.PASS
    assert statuses["docker_diagnostics"] == CheckStatus.SKIP
    assert "node (PID 42)" in report.likely_cause


def test_diagnose_port_ipv4_ipv6_mismatch() -> None:
    """Open IPv4 + refused IPv6 yields WARN and identifies IPv4/IPv6 mismatch."""
    bindings = [
        PortBinding(
            port=3000, host="127.0.0.1", ip_version=IPVersion.IPV4, pid=99, process_name="vite"
        )
    ]

    def fake_tcp(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        if family == socket.AF_INET:
            return ConnectionAttempt(
                host=host,
                port=port,
                ip_version=IPVersion.IPV4,
                status=ConnectivityStatus.OPEN,
                latency_ms=0.4,
            )
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=IPVersion.IPV6,
            status=ConnectivityStatus.REFUSED,
            error="refused",
        )

    report = diagnose_port(
        port=3000,
        port_lister=lambda _p: bindings,
        tcp_checker=fake_tcp,
        resolver=_fake_resolver,
        docker_inspector=_no_docker,
        wsl_inspector=_no_wsl,
    )

    conn_check = next(c for c in report.checks if c.check_id == "tcp_connectivity")
    assert conn_check.status == CheckStatus.WARN
    assert "IPv4/IPv6 binding mismatch" in report.likely_cause


def test_diagnose_port_unused_port() -> None:
    """No listener and refused connections yield FAIL with clear cause."""

    def fake_tcp(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_ver,
            status=ConnectivityStatus.REFUSED,
            error="refused",
        )

    report = diagnose_port(
        port=3000,
        port_lister=lambda _p: [],
        tcp_checker=fake_tcp,
        resolver=_fake_resolver,
    )

    statuses = {c.check_id: c.status for c in report.checks}
    assert statuses["tcp_connectivity"] == CheckStatus.FAIL
    assert statuses["listening_process"] == CheckStatus.FAIL
    assert "No accessible process is listening on TCP port 3000" in report.likely_cause


def test_diagnose_port_permission_denied_marks_unknown() -> None:
    """psutil.AccessDenied marks listening_process as UNKNOWN rather than FAIL."""

    def raise_denied(_p: int | None) -> list[PortBinding]:
        raise psutil.AccessDenied(0)

    def fake_tcp(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_ver,
            status=ConnectivityStatus.REFUSED,
            error="refused",
        )

    report = diagnose_port(
        port=445,
        port_lister=raise_denied,
        tcp_checker=fake_tcp,
        resolver=_fake_resolver,
    )

    proc_check = next(c for c in report.checks if c.check_id == "listening_process")
    assert proc_check.status == CheckStatus.UNKNOWN
    assert "Permission denied" in report.likely_cause


def test_diagnose_port_detects_unpublished_docker_port() -> None:
    """Unpublished container port yields WARN and Docker-specific diagnosis."""

    def fake_tcp(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_ver,
            status=ConnectivityStatus.REFUSED,
            error="refused",
        )

    docker_res = DockerInspectionResult(
        status=DockerDaemonStatus.AVAILABLE,
        containers=[
            DockerContainerInfo(
                container_id="c1",
                name="api-server",
                image="node:20",
                ports=[DockerPortMapping(container_port=3000, published=False)],
            )
        ],
    )

    report = diagnose_port(
        port=3000,
        port_lister=lambda _p: [],
        tcp_checker=fake_tcp,
        resolver=_fake_resolver,
        docker_inspector=lambda: docker_res,
    )

    docker_check = next(c for c in report.checks if c.check_id == "docker_diagnostics")
    assert docker_check.status == CheckStatus.WARN
    assert "api-server" in report.likely_cause
    assert "-p 3000:3000" in report.recommendation


def test_diagnose_port_detects_wsl_listener() -> None:
    """Port listening inside WSL while Windows localhost fails yields WARN and WSL guidance."""

    def fake_tcp(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_ver,
            status=ConnectivityStatus.REFUSED,
            error="refused",
        )

    wsl_res = WslInspectionResult(
        status=WslStatus.AVAILABLE,
        distros=[WslDistroInfo(name="Ubuntu", state="Running", version=2, listening_ports=[5173])],
    )

    report = diagnose_port(
        port=5173,
        port_lister=lambda _p: [],
        tcp_checker=fake_tcp,
        resolver=_fake_resolver,
        docker_inspector=_no_docker,
        wsl_inspector=lambda: wsl_res,
    )

    wsl_check = next(c for c in report.checks if c.check_id == "wsl_diagnostics")
    assert wsl_check.status == CheckStatus.WARN
    assert "Ubuntu" in report.likely_cause
    assert "0.0.0.0" in report.recommendation


def test_diagnose_port_listener_with_timeout_and_refused() -> None:
    """Listener present with all connections timing out or refused gives specific rules."""
    bindings = [
        PortBinding(
            port=8080, host="10.0.0.5", ip_version=IPVersion.IPV4, pid=77, access_denied=True
        )
    ]

    def fake_timeout(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_ver,
            status=ConnectivityStatus.TIMEOUT,
            error="timeout",
        )

    report_timeout = diagnose_port(
        port=8080,
        port_lister=lambda _p: bindings,
        tcp_checker=fake_timeout,
        resolver=_fake_resolver,
        docker_inspector=_no_docker,
        wsl_inspector=_no_wsl,
    )
    assert "protected process (PID 77)" in report_timeout.likely_cause
    assert "timed out" in report_timeout.likely_cause

    def fake_refused(
        host: str, port: int, timeout: float, family: socket.AddressFamily
    ) -> ConnectionAttempt:
        ip_ver = IPVersion.IPV6 if family == socket.AF_INET6 else IPVersion.IPV4
        return ConnectionAttempt(
            host=host,
            port=port,
            ip_version=ip_ver,
            status=ConnectivityStatus.REFUSED,
            error="refused",
        )

    report_refused = diagnose_port(
        port=8080,
        port_lister=lambda _p: bindings,
        tcp_checker=fake_refused,
        resolver=_fake_resolver,
        docker_inspector=_no_docker,
        wsl_inspector=_no_wsl,
    )
    assert "refused" in report_refused.likely_cause
