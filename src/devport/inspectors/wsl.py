"""WSL distribution and listening port inspector (Windows)."""

import re
import shutil
import subprocess

from devport.config import DEFAULT_SUBPROCESS_TIMEOUT
from devport.models import WslDistroInfo, WslInspectionResult, WslStatus
from devport.platforms import get_platform_adapter

_DISTRO_LINE_RE = re.compile(
    r"^(?P<default>\*)?\s*(?P<name>.+?)\s{2,}(?P<state>\S+)\s+(?P<version>\d+)\s*$"
)
_SS_PORT_RE = re.compile(r":(\d+)\s")


def decode_wsl_output(raw: bytes) -> str:
    """Decode wsl.exe stdout which may be UTF-16LE on Windows or UTF-8."""
    if not raw:
        return ""
    if raw.startswith(b"\xff\xfe") or b"\x00" in raw:
        return raw.decode("utf-16-le", errors="replace").lstrip("\ufeff")
    return raw.decode("utf-8", errors="replace").lstrip("\ufeff")


def parse_wsl_list(output: str) -> list[WslDistroInfo]:
    """Parse `wsl.exe -l -v` output into structured distro entries."""
    distros: list[WslDistroInfo] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.upper().startswith("NAME"):
            continue
        match = _DISTRO_LINE_RE.match(line)
        if not match:
            continue
        distros.append(
            WslDistroInfo(
                name=match.group("name").strip(),
                state=match.group("state").strip(),
                version=int(match.group("version")),
                is_default=bool(match.group("default")),
            )
        )
    return distros


def parse_ss_listening_ports(output: str) -> list[int]:
    """Extract unique sorted TCP listening ports from `ss -tln` output."""
    ports: set[int] = set()
    for line in output.splitlines():
        if "LISTEN" not in line:
            continue
        # Match local address column (4th whitespace-separated token in `ss -tln`)
        tokens = line.split()
        if len(tokens) < 4:
            continue
        local_addr = tokens[3]
        match = _SS_PORT_RE.search(f"{local_addr} ")
        if match:
            port = int(match.group(1))
            if 1 <= port <= 65535:
                ports.add(port)
    return sorted(ports)


def _inspect_distro_ports(wsl_bin: str, distro_name: str, timeout: float) -> list[int]:
    """Query listening TCP ports inside a running WSL distro (best-effort)."""
    try:
        proc = subprocess.run(
            [wsl_bin, "-d", distro_name, "--", "ss", "-tln"],
            capture_output=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return []

    if proc.returncode != 0:
        return []

    return parse_ss_listening_ports(decode_wsl_output(proc.stdout))


def inspect_wsl(
    timeout: float = DEFAULT_SUBPROCESS_TIMEOUT,
    platform_name: str | None = None,
) -> WslInspectionResult:
    """Inspect WSL availability, installed distros, and running distro ports."""
    adapter = get_platform_adapter(platform_name)
    if not adapter.supports_wsl:
        return WslInspectionResult(
            status=WslStatus.UNSUPPORTED_PLATFORM,
            error="WSL inspection is only supported on Windows.",
        )

    wsl_bin = shutil.which("wsl.exe") or shutil.which("wsl")
    if wsl_bin is None:
        return WslInspectionResult(
            status=WslStatus.NOT_INSTALLED,
            error="WSL executable (wsl.exe) was not found on PATH.",
        )

    try:
        proc = subprocess.run(
            [wsl_bin, "-l", "-v"],
            capture_output=True,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return WslInspectionResult(
            status=WslStatus.TIMEOUT,
            error=f"WSL command timed out after {timeout:.1f}s.",
        )
    except OSError as exc:
        return WslInspectionResult(
            status=WslStatus.ERROR,
            error=str(exc),
        )

    stdout_text = decode_wsl_output(proc.stdout)
    stderr_text = decode_wsl_output(proc.stderr).strip()

    if proc.returncode != 0:
        combined = f"{stdout_text}\n{stderr_text}".lower()
        if "no installed distributions" in combined:
            return WslInspectionResult(
                status=WslStatus.NO_DISTROS,
                error="WSL is installed, but no Linux distributions are configured.",
            )
        return WslInspectionResult(
            status=WslStatus.ERROR,
            error=stderr_text or stdout_text.strip() or f"wsl.exe exited with {proc.returncode}.",
        )

    distros = parse_wsl_list(stdout_text)
    if not distros:
        return WslInspectionResult(
            status=WslStatus.NO_DISTROS,
            error="No WSL distributions found.",
        )

    for distro in distros:
        if distro.state.lower() == "running":
            distro.listening_ports = _inspect_distro_ports(wsl_bin, distro.name, timeout=timeout)

    return WslInspectionResult(
        status=WslStatus.AVAILABLE,
        distros=distros,
    )
