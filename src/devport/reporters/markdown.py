"""Sanitized Markdown formatter for shareable diagnostic reports."""

import re

from devport import __version__
from devport.models import DiagnosticReport

_WINDOWS_USER_RE = re.compile(r"([A-Za-z]:\\Users\\)([^\\\s]+)")
_POSIX_HOME_RE = re.compile(r"(/(?:home|Users)/)([^/\s]+)")
_SECRET_KV_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|secret|password|passwd|authorization)\s*([:=])\s*([^\s,;]+)"
)
_BEARER_RE = re.compile(r"(?i)\b(Bearer)\s+[A-Za-z0-9\-._~+/]+=*")


def sanitize_text(text: str) -> str:
    """Redact user home paths and potential credentials from report text."""
    cleaned = _WINDOWS_USER_RE.sub(r"\1<redacted>", text)
    cleaned = _POSIX_HOME_RE.sub(r"\1<redacted>", cleaned)
    cleaned = _BEARER_RE.sub(r"\1 <redacted>", cleaned)
    cleaned = _SECRET_KV_RE.sub(r"\1\2<redacted>", cleaned)
    return cleaned


def render_markdown_report(report: DiagnosticReport) -> str:
    """Render a DiagnosticReport as sanitized GitHub-flavored Markdown."""
    lines: list[str] = [
        f"# DevPort Doctor Report (v{__version__})",
        "",
        f"- **Target:** `{sanitize_text(report.target)}`",
        "",
        "## Diagnostic Checks",
        "",
        "| Check | Status | Details |",
        "|---|---|---|",
    ]

    for check in report.checks:
        msg = sanitize_text(check.message).replace("|", "\\|")
        lines.append(f"| {check.title} | **{check.status.value}** | {msg} |")

    evidence_items = [
        f"- **{check.title}:** `{sanitize_text(item)}`"
        for check in report.checks
        for item in check.evidence
    ]
    if evidence_items:
        lines.extend(["", "## Collected Evidence", ""])
        lines.extend(evidence_items)

    lines.extend(
        [
            "",
            "## Likely Cause",
            "",
            sanitize_text(report.likely_cause),
            "",
            "## Recommendation",
            "",
            sanitize_text(report.recommendation),
            "",
        ]
    )

    return "\n".join(lines)
