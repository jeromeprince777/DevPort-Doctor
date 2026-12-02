"""CLI entrypoint for DevPort Doctor."""

from typing import Annotated

import typer
from rich.console import Console

from devport import __version__

app = typer.Typer(
    name="devport",
    help="Diagnose local development ports, processes, and connectivity issues.",
    no_args_is_help=True,
)
console = Console()


def _version_callback(value: bool) -> None:
    """Print the installed version and exit."""
    if value:
        console.print(f"[bold cyan]DevPort Doctor[/bold cyan] v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show the DevPort Doctor version and exit.",
        ),
    ] = False,
) -> None:
    """DevPort Doctor CLI."""


if __name__ == "__main__":
    app()
