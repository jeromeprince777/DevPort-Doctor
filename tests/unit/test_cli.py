"""Unit tests for the DevPort CLI."""

import re

from typer.testing import CliRunner

from devport import __version__
from devport.cli import app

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
