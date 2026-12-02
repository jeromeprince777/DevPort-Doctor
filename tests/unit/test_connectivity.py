"""Unit tests for TCP socket connectivity testing."""

import socket
from unittest.mock import MagicMock, patch

import pytest

from devport.inspectors.connectivity import check_localhost_port, check_tcp_connection
from devport.models import ConnectivityStatus, IPVersion


def test_tcp_connection_open() -> None:
    """Successful socket.connect returns OPEN with latency."""
    mock_sock = MagicMock()
    mock_sock.__enter__.return_value = mock_sock

    with patch("devport.inspectors.connectivity.socket.socket", return_value=mock_sock):
        result = check_tcp_connection("127.0.0.1", 3000, timeout=0.5)

    assert result.status == ConnectivityStatus.OPEN
    assert result.ip_version == IPVersion.IPV4
    assert result.latency_ms is not None
    mock_sock.settimeout.assert_called_once_with(0.5)
    mock_sock.connect.assert_called_once_with(("127.0.0.1", 3000))


def test_tcp_connection_refused() -> None:
    """ConnectionRefusedError maps to REFUSED."""
    mock_sock = MagicMock()
    mock_sock.__enter__.return_value = mock_sock
    mock_sock.connect.side_effect = ConnectionRefusedError("refused")

    with patch("devport.inspectors.connectivity.socket.socket", return_value=mock_sock):
        result = check_tcp_connection("::1", 3000, family=socket.AF_INET6)

    assert result.status == ConnectivityStatus.REFUSED
    assert result.ip_version == IPVersion.IPV6


def test_tcp_connection_timeout() -> None:
    """TimeoutError maps to TIMEOUT."""
    mock_sock = MagicMock()
    mock_sock.__enter__.return_value = mock_sock
    mock_sock.connect.side_effect = TimeoutError("timed out")

    with patch("devport.inspectors.connectivity.socket.socket", return_value=mock_sock):
        result = check_tcp_connection("127.0.0.1", 8080, timeout=0.2)

    assert result.status == ConnectivityStatus.TIMEOUT
    assert "0.2s" in (result.error or "")


def test_localhost_port_checks_ipv4_and_ipv6() -> None:
    """check_localhost_port tests both 127.0.0.1 and ::1."""
    mock_sock = MagicMock()
    mock_sock.__enter__.return_value = mock_sock

    with patch("devport.inspectors.connectivity.socket.socket", return_value=mock_sock):
        attempts = check_localhost_port(3000)

    assert len(attempts) == 2
    assert attempts[0].host == "127.0.0.1"
    assert attempts[1].host == "::1"


def test_tcp_connection_rejects_invalid_port() -> None:
    """Invalid port numbers raise ValueError."""
    with pytest.raises(ValueError, match="between 1 and 65535"):
        check_tcp_connection("127.0.0.1", 99999)
