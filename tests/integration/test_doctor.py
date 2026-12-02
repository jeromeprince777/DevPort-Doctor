"""Integration tests for devport doctor against real local TCP listeners."""

import json
import socket

from typer.testing import CliRunner

from devport.cli import app

runner = CliRunner()


def test_doctor_command_json_on_real_listener() -> None:
    """devport doctor --format json detects an active 127.0.0.1 listener."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        bound_port = server.getsockname()[1]

        result = runner.invoke(
            app, ["doctor", str(bound_port), "--host", "127.0.0.1", "--format", "json"]
        )
        assert result.exit_code == 0

        payload = json.loads(result.stdout)
        assert payload["target"] == f"127.0.0.1:{bound_port}"
        statuses = {c["check_id"]: c["status"] for c in payload["checks"]}
        assert statuses["host_resolution"] == "PASS"
        assert statuses["tcp_connectivity"] == "PASS"
        assert statuses["listening_process"] == "PASS"


def test_doctor_rejects_remote_host() -> None:
    """devport doctor rejects non-local hosts with exit code 2."""
    result = runner.invoke(app, ["doctor", "3000", "--host", "8.8.8.8"])
    assert result.exit_code == 2
