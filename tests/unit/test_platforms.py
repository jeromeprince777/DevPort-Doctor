"""Unit tests for OS platform adapters."""

from devport.platforms import get_platform_adapter


def test_windows_platform_adapter() -> None:
    """win32 selects Windows adapter with WSL support."""
    adapter = get_platform_adapter("win32")
    assert adapter.name == "windows"
    assert adapter.supports_wsl is True
    assert "PowerShell" in adapter.elevation_hint


def test_linux_platform_adapter() -> None:
    """linux selects Linux adapter without WSL support."""
    adapter = get_platform_adapter("linux")
    assert adapter.name == "linux"
    assert adapter.supports_wsl is False
    assert "sudo" in adapter.elevation_hint
