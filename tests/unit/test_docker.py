"""Unit tests for Docker daemon and container port mapping inspection."""

import json
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

from devport.inspectors.docker import inspect_docker, parse_docker_ports
from devport.models import DockerDaemonStatus


def test_parse_docker_ports_handles_published_and_unpublished() -> None:
    """parse_docker_ports parses IPv4, IPv6, and unpublished exposed ports."""
    raw = "0.0.0.0:8080->80/tcp, [::]:8080->80/tcp, 3000/tcp"
    mappings = parse_docker_ports(raw)

    assert len(mappings) == 3
    assert mappings[0].published is True
    assert mappings[0].host_ip == "0.0.0.0"
    assert mappings[0].host_port == 8080
    assert mappings[0].container_port == 80

    assert mappings[1].published is True
    assert mappings[1].host_ip == "::"

    assert mappings[2].published is False
    assert mappings[2].host_port is None
    assert mappings[2].container_port == 3000


def test_inspect_docker_not_installed() -> None:
    """Missing docker binary returns NOT_INSTALLED."""
    with patch("devport.inspectors.docker.shutil.which", return_value=None):
        result = inspect_docker()

    assert result.status == DockerDaemonStatus.NOT_INSTALLED
    assert result.containers == []


def test_inspect_docker_daemon_unavailable() -> None:
    """Docker daemon connection error maps to DAEMON_UNAVAILABLE."""
    fake_proc = SimpleNamespace(
        returncode=1,
        stdout="",
        stderr="Cannot connect to the Docker daemon at unix:///var/run/docker.sock.",
    )
    with (
        patch("devport.inspectors.docker.shutil.which", return_value="docker"),
        patch("devport.inspectors.docker.subprocess.run", return_value=fake_proc),
    ):
        result = inspect_docker()

    assert result.status == DockerDaemonStatus.DAEMON_UNAVAILABLE


def test_inspect_docker_timeout() -> None:
    """Subprocess timeout maps to TIMEOUT."""
    with (
        patch("devport.inspectors.docker.shutil.which", return_value="docker"),
        patch(
            "devport.inspectors.docker.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="docker", timeout=5.0),
        ),
    ):
        result = inspect_docker(timeout=5.0)

    assert result.status == DockerDaemonStatus.TIMEOUT


def test_inspect_docker_invalid_json() -> None:
    """Malformed docker ps output maps to ERROR."""
    fake_proc = SimpleNamespace(returncode=0, stdout="not-json\n", stderr="")
    with (
        patch("devport.inspectors.docker.shutil.which", return_value="docker"),
        patch("devport.inspectors.docker.subprocess.run", return_value=fake_proc),
    ):
        result = inspect_docker()

    assert result.status == DockerDaemonStatus.ERROR
    assert "Invalid JSON" in (result.error or "")


def test_inspect_docker_parses_running_containers() -> None:
    """Valid docker ps JSON lines return AVAILABLE with parsed containers."""
    line = json.dumps(
        {
            "ID": "abc123",
            "Names": "web-api",
            "Image": "nginx:alpine",
            "State": "running",
            "Ports": "127.0.0.1:8080->80/tcp",
        }
    )
    fake_proc = SimpleNamespace(returncode=0, stdout=f"{line}\n", stderr="")
    with (
        patch("devport.inspectors.docker.shutil.which", return_value="docker"),
        patch("devport.inspectors.docker.subprocess.run", return_value=fake_proc),
    ):
        result = inspect_docker()

    assert result.status == DockerDaemonStatus.AVAILABLE
    assert len(result.containers) == 1
    assert result.containers[0].name == "web-api"
    assert result.containers[0].ports[0].host_port == 8080
