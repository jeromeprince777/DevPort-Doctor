"""Unit tests for the DevPort CLI."""

from typer.testing import CliRunner

from devport import __version__
from devport.cli import app

runner = CliRunner()


def test_help_flag() -> None:
    """Verify --help renders the CLI description and options."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Diagnose local development ports" in result.stdout
    assert "--version" in result.stdout


def test_version_flag() -> None:
    """Verify --version outputs the package version."""
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout
