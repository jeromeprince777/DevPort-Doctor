"""Windows-specific diagnostic metadata and hints."""


class WindowsPlatformAdapter:
    """Platform adapter for Windows hosts."""

    name: str = "windows"
    supports_wsl: bool = True
    elevation_hint: str = (
        "Re-run from an elevated PowerShell/Terminal to inspect system-owned sockets."
    )
