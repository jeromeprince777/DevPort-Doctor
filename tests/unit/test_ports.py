"""Unit tests for port and process discovery."""

import socket
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import psutil
import pytest

from devport.inspectors.ports import list_listening_ports
from devport.models import IPVersion


def _fake_conn(
    ip: str,
    port: int,
    pid: int | None,
    status: str = psutil.CONN_LISTEN,
    family: socket.AddressFamily = socket.AF_INET,
) -> SimpleNamespace:
    return SimpleNamespace(
        laddr=SimpleNamespace(ip=ip, port=port),
        status=status,
        pid=pid,
        family=family,
    )


def test_list_listening_ports_filters_and_sorts() -> None:
    """Only LISTEN connections are returned, sorted by port, with IPv4/IPv6 detection."""
    fake_conns = [
        _fake_conn("127.0.0.1", 8080, pid=200, family=socket.AF_INET),
        _fake_conn("::1", 3000, pid=100, family=socket.AF_INET6),
        _fake_conn("127.0.0.1", 5000, pid=300, status=psutil.CONN_ESTABLISHED),
    ]

    with (
        patch("devport.inspectors.ports.psutil.net_connections", return_value=fake_conns),
        patch("devport.inspectors.ports.psutil.Process") as mock_proc,
    ):
        mock_proc.side_effect = lambda pid: MagicMock(
            name=f"proc-{pid}", **{"name.return_value": f"app-{pid}"}
        )
        bindings = list_listening_ports()

    assert len(bindings) == 2
    assert bindings[0].port == 3000
    assert bindings[0].ip_version == IPVersion.IPV6
    assert bindings[0].process_name == "app-100"
    assert bindings[1].port == 8080
    assert bindings[1].ip_version == IPVersion.IPV4


def test_list_listening_ports_handles_access_denied() -> None:
    """AccessDenied on a process PID sets access_denied=True without crashing."""
    fake_conns = [_fake_conn("0.0.0.0", 445, pid=4)]

    with (
        patch("devport.inspectors.ports.psutil.net_connections", return_value=fake_conns),
        patch("devport.inspectors.ports.psutil.Process", side_effect=psutil.AccessDenied(4)),
    ):
        bindings = list_listening_ports(port=445)

    assert len(bindings) == 1
    assert bindings[0].access_denied is True
    assert bindings[0].process_name is None


def test_list_listening_ports_rejects_invalid_port() -> None:
    """Invalid port numbers raise ValueError."""
    with pytest.raises(ValueError, match="between 1 and 65535"):
        list_listening_ports(port=0)
    with pytest.raises(ValueError, match="between 1 and 65535"):
        list_listening_ports(port=70000)
