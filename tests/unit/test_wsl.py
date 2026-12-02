"""Unit tests for WSL inspection."""

import subprocess
from types import SimpleNamespace
from unittest.mock import patch

from devport.inspectors.wsl import (
    decode_wsl_output,
    inspect_wsl,
    parse_ss_listening_ports,
    parse_wsl_list,
)
from devport.models import WslStatus


def test_decode_wsl_output_handles_utf16le_and_utf8() -> None:
    """decode_wsl_output decodes both UTF-16LE (Windows wsl.exe) and UTF-8."""
    utf16_bytes = (
        "\ufeff  NAME      STATE           VERSION\r\n* Ubuntu    Running         2\r\n".encode(
            "utf-16-le"
        )
    )
    assert "Ubuntu" in decode_wsl_output(utf16_bytes)
    assert decode_wsl_output(b"Ubuntu\n") == "Ubuntu\n"


def test_parse_wsl_list_and_ss_ports() -> None:
    """parse_wsl_list and parse_ss_listening_ports parse standard outputs."""
    wsl_out = (
        "  NAME            STATE           VERSION\n"
        "* Ubuntu-22.04    Running         2\n"
        "  docker-desktop  Stopped         2\n"
    )
    distros = parse_wsl_list(wsl_out)
    assert len(distros) == 2
    assert distros[0].name == "Ubuntu-22.04"
    assert distros[0].is_default is True
    assert distros[0].state == "Running"
    assert distros[1].state == "Stopped"

    ss_out = (
        "State   Recv-Q Send-Q Local Address:Port Peer Address:Port\n"
        "LISTEN  0      128    127.0.0.1:5173     0.0.0.0:*\n"
        "LISTEN  0      128    [::]:3000          [::]:*\n"
    )
    assert parse_ss_listening_ports(ss_out) == [3000, 5173]


def test_inspect_wsl_non_windows_returns_unsupported() -> None:
    """Non-Windows platforms return UNSUPPORTED_PLATFORM."""
    result = inspect_wsl(platform_name="linux")
    assert result.status == WslStatus.UNSUPPORTED_PLATFORM


def test_inspect_wsl_not_installed() -> None:
    """Missing wsl.exe returns NOT_INSTALLED."""
    with patch("devport.inspectors.wsl.shutil.which", return_value=None):
        result = inspect_wsl(platform_name="win32")

    assert result.status == WslStatus.NOT_INSTALLED


def test_inspect_wsl_timeout() -> None:
    """Timeout calling wsl.exe returns TIMEOUT."""
    with (
        patch("devport.inspectors.wsl.shutil.which", return_value="C:\\Windows\\System32\\wsl.exe"),
        patch(
            "devport.inspectors.wsl.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="wsl.exe", timeout=5.0),
        ),
    ):
        result = inspect_wsl(timeout=5.0, platform_name="win32")

    assert result.status == WslStatus.TIMEOUT


def test_inspect_wsl_collects_running_distro_ports() -> None:
    """Running WSL distros have their listening ports inspected via ss -tln."""
    list_out = ("  NAME      STATE           VERSION\n* Ubuntu    Running         2\n").encode(
        "utf-16-le"
    )
    ss_out = b"LISTEN 0 128 0.0.0.0:3000 0.0.0.0:*\n"

    with (
        patch("devport.inspectors.wsl.shutil.which", return_value="wsl.exe"),
        patch(
            "devport.inspectors.wsl.subprocess.run",
            side_effect=[
                SimpleNamespace(returncode=0, stdout=list_out, stderr=b""),
                SimpleNamespace(returncode=0, stdout=ss_out, stderr=b""),
            ],
        ),
    ):
        result = inspect_wsl(platform_name="win32")

    assert result.status == WslStatus.AVAILABLE
    assert len(result.distros) == 1
    assert result.distros[0].listening_ports == [3000]
