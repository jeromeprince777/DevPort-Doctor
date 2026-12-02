"""Linux-specific diagnostic metadata and hints."""


class LinuxPlatformAdapter:
    """Platform adapter for Linux hosts."""

    name: str = "linux"
    supports_wsl: bool = False
    elevation_hint: str = (
        "Re-run with sudo or CAP_NET_ADMIN to inspect sockets owned by other users."
    )
