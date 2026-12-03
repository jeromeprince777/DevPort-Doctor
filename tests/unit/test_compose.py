"""Unit tests for Docker Compose port-conflict analysis."""

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from devport.cli import app
from devport.inspectors.compose import analyze_compose_file, parse_compose_port_entry
from devport.models import IPVersion, PortBinding

runner = CliRunner()


def test_parse_compose_port_entry_variants() -> None:
    """Short strings, ranges, env defaults, ints, and long dicts parse cleanly."""
    assert parse_compose_port_entry("web", "8080:80")[0].host_port == 8080
    assert parse_compose_port_entry("db", "${DB_PORT:-5432}:5432")[0].host_port == 5432
    assert parse_compose_port_entry("internal", 3000)[0].host_port is None

    udp = parse_compose_port_entry("dns", "127.0.0.1:5353:53/udp")[0]
    assert udp.host_ip == "127.0.0.1"
    assert udp.host_port == 5353
    assert udp.container_port == 53
    assert udp.protocol == "udp"

    ranged = parse_compose_port_entry("range", "8000-8001:8000-8001")
    assert [r.host_port for r in ranged] == [8000, 8001]

    long_spec = parse_compose_port_entry(
        "proxy", {"target": 443, "published": 8443, "host_ip": "127.0.0.1"}
    )[0]
    assert long_spec.host_port == 8443
    assert long_spec.container_port == 443


def test_analyze_compose_file_detects_duplicate_and_host_conflicts(tmp_path: Path) -> None:
    """analyze_compose_file flags duplicate service ports and host-occupied ports."""
    compose_file = tmp_path / "docker-compose.yml"
    compose_file.write_text(
        """
services:
  api:
    image: node:20
    ports:
      - "3000:3000"
  web:
    image: nginx:alpine
    ports:
      - "3000:80"
      - "8080:80"
""".strip(),
        encoding="utf-8",
    )

    host_bindings = [
        PortBinding(
            port=8080, host="127.0.0.1", ip_version=IPVersion.IPV4, pid=99, process_name="python"
        )
    ]
    result = analyze_compose_file(compose_file, port_lister=lambda _p: host_bindings)

    assert result.services_scanned == 2
    kinds = {c.kind for c in result.conflicts}
    assert kinds == {"DUPLICATE_COMPOSE_PORT", "HOST_PORT_IN_USE"}
    host_conflict = next(c for c in result.conflicts if c.kind == "HOST_PORT_IN_USE")
    assert "python (PID 99)" in (host_conflict.owner or "")


def test_analyze_compose_file_missing_and_cli(tmp_path: Path) -> None:
    """Missing Compose file raises FileNotFoundError and CLI returns exit codes 0/1/2."""
    with pytest.raises(FileNotFoundError):
        analyze_compose_file(tmp_path / "missing.yml")

    clean_file = tmp_path / "compose.yaml"
    clean_file.write_text("services:\n  app:\n    ports:\n      - '4000:4000'\n", encoding="utf-8")

    with patch("devport.inspectors.compose.list_listening_ports", return_value=[]):
        ok_res = runner.invoke(app, ["compose", str(clean_file)])
    assert ok_res.exit_code == 0
    assert "No Docker Compose port conflicts detected" in ok_res.stdout

    occupied = [
        PortBinding(
            port=4000, host="0.0.0.0", ip_version=IPVersion.IPV4, pid=10, process_name="node"
        )
    ]
    with patch("devport.inspectors.compose.list_listening_ports", return_value=occupied):
        bad_res = runner.invoke(app, ["compose", str(clean_file)])
    assert bad_res.exit_code == 1
    assert "HOST_PORT_IN_USE" in bad_res.stdout

    missing_res = runner.invoke(app, ["compose", str(tmp_path / "nope.yml")])
    assert missing_res.exit_code == 2
