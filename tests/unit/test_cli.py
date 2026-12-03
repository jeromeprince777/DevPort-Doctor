"""Unit tests for the DevPort CLI."""

import re
from unittest.mock import patch

import psutil
from typer.testing import CliRunner

from devport import __version__
from devport.cli import app
from devport.models import (
    CheckResult,
    CheckStatus,
    DiagnosticReport,
    DockerContainerInfo,
    DockerDaemonStatus,
    DockerInspectionResult,
    DockerPortMapping,
    IPVersion,
    PortBinding,
    WslDistroInfo,
    WslInspectionResult,
    WslStatus,
)

runner = CliRunner()
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _plain(text: str) -> str:
    """Strip ANSI escape sequences from terminal output."""
    return _ANSI_RE.sub("", text)


def test_help_flag() -> None:
    """Verify --help renders the CLI description and options."""
    result = runner.invoke(app, ["--help"])
    output = _plain(result.stdout)
    assert result.exit_code == 0
    assert "Diagnose local development ports" in output
    assert "--version" in output


def test_version_flag() -> None:
    """Verify --version outputs the package version."""
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in _plain(result.stdout)


def test_list_command_renders_bindings_empty_and_access_denied() -> None:
    """devport list renders bindings, empty message, and exits 1 on AccessDenied."""
    sample = [
        PortBinding(
            port=3000, host="127.0.0.1", ip_version=IPVersion.IPV4, pid=42, process_name="node"
        ),
        PortBinding(port=445, host="0.0.0.0", ip_version=IPVersion.IPV4, pid=4, access_denied=True),
    ]
    with patch("devport.cli.list_listening_ports", return_value=sample):
        res = runner.invoke(app, ["list"])
    assert res.exit_code == 0
    out = _plain(res.stdout)
    assert "3000" in out
    assert "Access denied" in out

    with patch("devport.cli.list_listening_ports", return_value=[]):
        empty_res = runner.invoke(app, ["list", "--port", "9999"])
    assert empty_res.exit_code == 0
    assert "No listening TCP ports found" in _plain(empty_res.stdout)

    with patch("devport.cli.list_listening_ports", side_effect=psutil.AccessDenied(0)):
        denied_res = runner.invoke(app, ["list"])
    assert denied_res.exit_code == 1


def test_docker_and_wsl_commands() -> None:
    """devport docker and devport wsl render tables and unavailable states."""
    docker_ok = DockerInspectionResult(
        status=DockerDaemonStatus.AVAILABLE,
        containers=[
            DockerContainerInfo(
                container_id="c1",
                name="api",
                image="node:20",
                ports=[
                    DockerPortMapping(
                        host_ip="127.0.0.1", host_port=8080, container_port=80, published=True
                    ),
                    DockerPortMapping(container_port=3000, published=False),
                ],
            )
        ],
    )
    with patch("devport.cli.inspect_docker", return_value=docker_ok):
        res = runner.invoke(app, ["docker"])
    assert res.exit_code == 0
    assert "api" in _plain(res.stdout)
    assert "8080->80/tcp" in _plain(res.stdout)

    with patch(
        "devport.cli.inspect_docker",
        return_value=DockerInspectionResult(
            status=DockerDaemonStatus.NOT_INSTALLED, error="missing"
        ),
    ):
        missing = runner.invoke(app, ["docker"])
    assert missing.exit_code == 0
    assert "NOT_INSTALLED" in _plain(missing.stdout)

    wsl_ok = WslInspectionResult(
        status=WslStatus.AVAILABLE,
        distros=[
            WslDistroInfo(
                name="Debian", state="Running", version=2, is_default=True, listening_ports=[53]
            )
        ],
    )
    with patch("devport.cli.inspect_wsl", return_value=wsl_ok):
        wsl_res = runner.invoke(app, ["wsl"])
    assert wsl_res.exit_code == 0
    assert "Debian" in _plain(wsl_res.stdout)


def test_doctor_markdown_and_mcp_command() -> None:
    """devport doctor --format markdown outputs Markdown and devport mcp invokes server."""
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
    with patch("devport.cli.diagnose_port", return_value=sample_report):
        md_res = runner.invoke(app, ["doctor", "3000", "--format", "markdown"])
    assert md_res.exit_code == 0
    assert "# DevPort Doctor Report" in md_res.stdout

    with patch("devport.cli.run_mcp_server") as mock_mcp:
        mcp_res = runner.invoke(app, ["mcp"])
    assert mcp_res.exit_code == 0
    mock_mcp.assert_called_once()
