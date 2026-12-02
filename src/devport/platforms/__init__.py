"""Operating-system platform adapters."""

import sys
from typing import Protocol

from devport.platforms.linux import LinuxPlatformAdapter
from devport.platforms.windows import WindowsPlatformAdapter


class PlatformAdapter(Protocol):
    """Contract for OS-specific diagnostic guidance and capabilities."""

    name: str
    supports_wsl: bool
    elevation_hint: str


def get_platform_adapter(platform_name: str | None = None) -> PlatformAdapter:
    """Return the appropriate platform adapter for the active OS."""
    target = platform_name if platform_name is not None else sys.platform
    if target == "win32":
        return WindowsPlatformAdapter()
    return LinuxPlatformAdapter()
