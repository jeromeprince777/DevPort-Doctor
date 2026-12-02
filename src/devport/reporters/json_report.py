"""JSON formatter for diagnostic reports."""

from devport.models import DiagnosticReport


def render_json_report(report: DiagnosticReport) -> str:
    """Serialize a DiagnosticReport as formatted JSON."""
    return report.model_dump_json(indent=2)
