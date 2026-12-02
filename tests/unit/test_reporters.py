"""Unit tests for terminal and JSON diagnostic reporters."""

import json
from io import StringIO

from rich.console import Console

from devport.models import CheckResult, CheckStatus, DiagnosticReport
from devport.reporters.json_report import render_json_report
from devport.reporters.markdown import render_markdown_report, sanitize_text
from devport.reporters.terminal import render_terminal_report


def _sample_report() -> DiagnosticReport:
    return DiagnosticReport(
        target="localhost:3000",
        host="localhost",
        port=3000,
        checks=[
            CheckResult(
                check_id="host_resolution",
                title="Host resolution",
                status=CheckStatus.PASS,
                message="ok",
            ),
            CheckResult(
                check_id="tcp_connectivity",
                title="TCP connection",
                status=CheckStatus.FAIL,
                message="failed",
            ),
            CheckResult(
                check_id="docker_diagnostics",
                title="Docker diagnostics",
                status=CheckStatus.SKIP,
                message="skipped",
            ),
        ],
        likely_cause="No accessible process is listening on TCP port 3000.",
        recommendation="Start the application and verify its configured port.",
    )


def test_render_terminal_report_outputs_sections() -> None:
    """Terminal reporter renders target, check badges, cause, and recommendation."""
    buf = StringIO()
    console = Console(file=buf, force_terminal=False, no_color=True)
    render_terminal_report(_sample_report(), console=console)
    output = buf.getvalue()

    assert "localhost:3000" in output
    assert "[PASS] Host resolution" in output
    assert "[FAIL] TCP connection" in output
    assert "[SKIP] Docker diagnostics" in output
    assert "Likely cause:" in output
    assert "Recommendation:" in output


def test_render_json_report_validates_roundtrip() -> None:
    """JSON reporter produces valid JSON matching DiagnosticReport."""
    raw = render_json_report(_sample_report())
    parsed = json.loads(raw)
    assert parsed["target"] == "localhost:3000"
    assert parsed["port"] == 3000
    assert len(parsed["checks"]) == 3


def test_sanitize_text_redacts_paths_and_secrets() -> None:
    """sanitize_text redacts user home directories and credentials."""
    raw = r"Running C:\Users\jerome\app.py and /home/jerome/svc with Bearer secret123 token=abc"
    cleaned = sanitize_text(raw)
    assert "jerome" not in cleaned
    assert "secret123" not in cleaned
    assert "abc" not in cleaned
    assert r"C:\Users\<redacted>" in cleaned
    assert "/home/<redacted>" in cleaned


def test_render_markdown_report_outputs_sanitized_markdown() -> None:
    """Markdown reporter renders table and redacts sensitive path info."""
    report = _sample_report()
    report.checks[0].evidence = [r"C:\Users\jerome\project"]
    md = render_markdown_report(report)

    assert "# DevPort Doctor Report" in md
    assert "| Host resolution | **PASS** |" in md
    assert "jerome" not in md
    assert r"C:\Users\<redacted>\project" in md
