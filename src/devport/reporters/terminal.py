"""Rich terminal formatter for diagnostic reports."""

from rich.console import Console

from devport import __version__
from devport.models import CheckStatus, DiagnosticReport

_STATUS_STYLES: dict[CheckStatus, str] = {
    CheckStatus.PASS: "bold green",
    CheckStatus.FAIL: "bold red",
    CheckStatus.WARN: "bold yellow",
    CheckStatus.SKIP: "dim",
    CheckStatus.UNKNOWN: "bold magenta",
}


def render_terminal_report(report: DiagnosticReport, console: Console) -> None:
    """Render a DiagnosticReport to the terminal using Rich."""
    console.print(f"\n[bold cyan]DevPort Doctor[/bold cyan] v{__version__}")
    console.print(f"\n[bold]Target:[/bold] {report.target}\n")

    for check in report.checks:
        style = _STATUS_STYLES.get(check.status, "white")
        badge = f"[{style}][{check.status.value}][/{style}]"
        console.print(f"{badge} {check.title}")
        for item in check.evidence:
            console.print(f"       [dim]{item}[/dim]")

    console.print("\n[bold]Likely cause:[/bold]")
    console.print(report.likely_cause)

    console.print("\n[bold]Recommendation:[/bold]")
    console.print(f"{report.recommendation}\n")
