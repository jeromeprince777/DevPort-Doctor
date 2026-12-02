"""CLI entrypoint for DevPort Doctor."""

import typer
from rich.console import Console

from devport_doctor import __version__

app = typer.Typer(
    name="devport-doctor",
    help="Diagnose local development ports, processes, and connectivity issues.",
    no_args_is_help=True,
)
console = Console()


@app.callback()
def main() -> None:
    """DevPort Doctor CLI."""


@app.command()
def version() -> None:
    """Show the current DevPort Doctor version."""
    console.print(f"[bold cyan]DevPort Doctor[/bold cyan] v{__version__}")


if __name__ == "__main__":
    app()
