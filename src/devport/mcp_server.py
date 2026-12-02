"""Read-only MCP server exposing DevPort Doctor diagnostics to AI agents."""

from typing import Any

import psutil
from mcp.server.mcpserver import MCPServer

from devport.core.engine import diagnose_port as run_port_diagnosis
from devport.inspectors.connectivity import check_localhost_port
from devport.inspectors.docker import inspect_docker
from devport.inspectors.ports import list_listening_ports
from devport.inspectors.wsl import inspect_wsl

mcp = MCPServer("devport-doctor")


def _validate_port(port: int) -> None:
    """Validate TCP port range."""
    if not (1 <= port <= 65535):
        raise ValueError(f"Port must be between 1 and 65535, got {port}")


def _validate_timeout(timeout: float, minimum: float = 0.1, maximum: float = 30.0) -> None:
    """Validate command or socket timeout bounds."""
    if not (minimum <= timeout <= maximum):
        raise ValueError(f"Timeout must be between {minimum} and {maximum} seconds, got {timeout}")


@mcp.tool()
def list_ports(port: int | None = None) -> dict[str, Any]:
    """List listening TCP ports and their owning processes (read-only)."""
    if port is not None:
        _validate_port(port)

    try:
        bindings = list_listening_ports(port=port)
    except psutil.AccessDenied:
        return {
            "status": "access_denied",
            "error": "Permission denied while enumerating system sockets.",
            "bindings": [],
        }

    return {
        "status": "ok",
        "count": len(bindings),
        "bindings": [b.model_dump(mode="json") for b in bindings],
    }


@mcp.tool()
def inspect_port(port: int, timeout: float = 2.5) -> dict[str, Any]:
    """Inspect listening processes and IPv4/IPv6 localhost connectivity for a TCP port."""
    _validate_port(port)
    _validate_timeout(timeout)

    try:
        bindings = [b.model_dump(mode="json") for b in list_listening_ports(port=port)]
        access_denied = False
    except psutil.AccessDenied:
        bindings = []
        access_denied = True

    attempts = [a.model_dump(mode="json") for a in check_localhost_port(port=port, timeout=timeout)]
    return {
        "port": port,
        "socket_access_denied": access_denied,
        "bindings": bindings,
        "connectivity": attempts,
    }


@mcp.tool()
def diagnose_port(port: int, host: str = "localhost", timeout: float = 2.5) -> dict[str, Any]:
    """Run evidence-based diagnostics for a local development host and TCP port."""
    _validate_port(port)
    _validate_timeout(timeout)
    report = run_port_diagnosis(port=port, host=host, timeout=timeout)
    return report.model_dump(mode="json")


@mcp.tool()
def inspect_docker_ports(timeout: float = 5.0) -> dict[str, Any]:
    """Inspect local Docker daemon availability and running container port mappings."""
    _validate_timeout(timeout, minimum=0.5, maximum=30.0)
    return inspect_docker(timeout=timeout).model_dump(mode="json")


@mcp.tool()
def inspect_wsl_ports(timeout: float = 5.0) -> dict[str, Any]:
    """Inspect Windows Subsystem for Linux (WSL) distros and listening TCP ports."""
    _validate_timeout(timeout, minimum=0.5, maximum=30.0)
    return inspect_wsl(timeout=timeout).model_dump(mode="json")


def run_mcp_server() -> None:
    """Start the DevPort Doctor MCP server over stdio."""
    mcp.run()
