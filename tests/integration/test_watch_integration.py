"""Integration tests for devport watch against a real local TCP listener."""

import socket

from typer.testing import CliRunner

from devport.cli import app

runner = CliRunner()


def test_cli_watch_on_real_listener() -> None:
    """devport watch --count 2 monitors a live 127.0.0.1 listener cleanly."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        bound_port = server.getsockname()[1]

        res = runner.invoke(
            app,
            ["watch", str(bound_port), "--host", "127.0.0.1", "--interval", "0.2", "--count", "2"],
        )

    assert res.exit_code == 0
    assert "[UP]" in res.stdout
    assert str(bound_port) in res.stdout
