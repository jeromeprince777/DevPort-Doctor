"""Tests for the DevPort Doctor CLI."""

from typer.testing import CliRunner

from devport_doctor import __version__
from devport_doctor.cli import app

runner = CliRunner()


def test_version_command() -> None:
    """Verify the version command outputs the package version."""
    result = runner.invoke(app, ["version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout
