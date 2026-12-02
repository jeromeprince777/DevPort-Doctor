"""Unit tests for the DevPort Doctor MCP server."""

import asyncio
from unittest.mock import patch

import psutil
import pytest

from devport.mcp_server import (
    diagnose_port,
    inspect_docker_ports,
    inspect_port,
    inspect_wsl_ports,
    list_ports,
    mcp,
)
from devport.models import (
    CheckResult,
    CheckStatus,
    ConnectionAttempt,
    ConnectivityStatus,
    DiagnosticReport,
    DockerDaemonStatus,
    DockerInspectionResult,
    IPVersion,
    PortBinding,
    WslInspectionResult,
    WslStatus,
)


def test_mcp_server_registers_expected_tools() -> None:
    """All five read-only diagnostic tools are registered on the MCP server."""
    tools = asyncio.run(mcp.list_tools())
    tool_names = {tool.name for tool in tools}
    assert tool_names == {
        "list_ports",
        "inspect_port",
        "diagnose_port",
        "inspect_docker_ports",
        "inspect_wsl_ports",
    }


def test_mcp_list_ports_returns_structured_dict() -> None:
    """list_ports returns serialized bindings and handles AccessDenied."""
    sample = [
        PortBinding(
            port=3000, host="127.0.0.1", ip_version=IPVersion.IPV4, pid=123, process_name="node"
        )
    ]
    with patch("devport.mcp_server.list_listening_ports", return_value=sample):
        result = list_ports(port=3000)

    assert result["status"] == "ok"
    assert result["count"] == 1
    assert result["bindings"][0]["port"] == 3000

    with patch("devport.mcp_server.list_listening_ports", side_effect=psutil.AccessDenied(0)):
        denied = list_ports()

    assert denied["status"] == "access_denied"
    assert denied["bindings"] == []


def test_mcp_inspect_port_and_diagnose_port() -> None:
    """inspect_port and diagnose_port validate inputs and return structured JSON dicts."""
    sample_attempt = [
        ConnectionAttempt(
            host="127.0.0.1",
            port=3000,
            ip_version=IPVersion.IPV4,
            status=ConnectivityStatus.OPEN,
            latency_ms=0.5,
        )
    ]
    with (
        patch("devport.mcp_server.list_listening_ports", return_value=[]),
        patch("devport.mcp_server.check_localhost_port", return_value=sample_attempt),
    ):
        inspected = inspect_port(port=3000, timeout=1.0)

    assert inspected["port"] == 3000
    assert inspected["connectivity"][0]["status"] == "OPEN"

    sample_report = DiagnosticReport(
        target="localhost:3000",
        host="localhost",
        port=3000,
        checks=[
            CheckResult(
                check_id="host_resolution",
                title="Host resolution",
                status=CheckStatus.PASS,
                message="ok",
            )
        ],
        likely_cause="ok",
        recommendation="none",
    )
    with patch("devport.mcp_server.run_port_diagnosis", return_value=sample_report):
        diagnosed = diagnose_port(port=3000, host="localhost")

    assert diagnosed["target"] == "localhost:3000"
    assert diagnosed["checks"][0]["status"] == "PASS"


def test_mcp_docker_and_wsl_tools() -> None:
    """inspect_docker_ports and inspect_wsl_ports return serialized results."""
    with patch(
        "devport.mcp_server.inspect_docker",
        return_value=DockerInspectionResult(status=DockerDaemonStatus.NOT_INSTALLED),
    ):
        docker_res = inspect_docker_ports()
    assert docker_res["status"] == "NOT_INSTALLED"

    with patch(
        "devport.mcp_server.inspect_wsl",
        return_value=WslInspectionResult(status=WslStatus.UNSUPPORTED_PLATFORM),
    ):
        wsl_res = inspect_wsl_ports()
    assert wsl_res["status"] == "UNSUPPORTED_PLATFORM"


def test_mcp_input_validation_rejects_bad_ports_timeouts_and_remote_hosts() -> None:
    """Invalid ports, out-of-range timeouts, and remote hosts raise ValueError."""
    with pytest.raises(ValueError, match="between 1 and 65535"):
        list_ports(port=70000)

    with pytest.raises(ValueError, match="Timeout must be between"):
        inspect_port(port=3000, timeout=99.0)

    with pytest.raises(ValueError, match="not supported"):
        diagnose_port(port=3000, host="example.com")
