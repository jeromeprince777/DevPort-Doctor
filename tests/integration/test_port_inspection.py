"""Integration tests using real temporary local TCP listeners."""

import socket

from typer.testing import CliRunner

from devport.cli import app
from devport.inspectors.connectivity import check_tcp_connection
from devport.inspectors.ports import list_listening_ports
from devport.models import ConnectivityStatus

runner = CliRunner()


def test_real_local_tcp_listener_and_unused_port() -> None:
    """Inspect a real ephemeral TCP listener and an unused port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        bound_port = server.getsockname()[1]

        # Port should appear in psutil listening ports
        bindings = list_listening_ports(port=bound_port)
        assert any(b.port == bound_port for b in bindings)

        # IPv4 connection to the active listener should succeed
        open_result = check_tcp_connection("127.0.0.1", bound_port, timeout=1.0)
        assert open_result.status == ConnectivityStatus.OPEN

        # CLI inspect should succeed cleanly
        cli_result = runner.invoke(app, ["inspect", str(bound_port)])
        assert cli_result.exit_code == 0
        assert str(bound_port) in cli_result.stdout

    # After closing the socket, the port should refuse connections (Windows loopback takes ~2s)
    closed_result = check_tcp_connection("127.0.0.1", bound_port, timeout=3.0)
    assert closed_result.status == ConnectivityStatus.REFUSED
