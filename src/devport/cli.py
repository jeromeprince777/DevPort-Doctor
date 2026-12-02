"""CLI entrypoint for DevPort Doctor."""

from typing import Annotated

import psutil
import typer
from rich.console import Console
from rich.table import Table

from devport import __version__
from devport.inspectors.connectivity import check_localhost_port
from devport.inspectors.ports import list_listening_ports
from devport.models import ConnectivityStatus, PortBinding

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


def _render_bindings_table(bindings: list[PortBinding], title: str) -> Table:
    """Build a Rich table for listening TCP port bindings."""
    table = Table(title=title)
    table.add_column("Port", style="cyan", no_wrap=True)
    table.add_column("Family", style="magenta", no_wrap=True)
    table.add_column("Bind Address", style="white")
    table.add_column("PID", style="green", no_wrap=True)
    table.add_column("Process", style="white")

    for binding in bindings:
        pid_text = str(binding.pid) if binding.pid is not None else "-"
        if binding.access_denied:
            process_text = "[yellow]Access denied[/yellow]"
        elif binding.process_name:
            process_text = binding.process_name
        else:
            process_text = "[dim]unknown[/dim]"

        table.add_row(
            str(binding.port),
            binding.ip_version.value,
            binding.host,
            pid_text,
            process_text,
        )
    return table


@app.command(name="list")
def list_ports(
    port: Annotated[
        int | None,
        typer.Option("--port", "-p", min=1, max=65535, help="Filter by a specific TCP port."),
    ] = None,
) -> None:
    """List listening TCP ports and their owning processes."""
    try:
        bindings = list_listening_ports(port=port)
    except psutil.AccessDenied:
        console.print("[red]Permission denied while enumerating system sockets.[/red]")
        raise typer.Exit(code=1) from None

    if not bindings:
        target = f" on port {port}" if port is not None else ""
        console.print(f"[yellow]No listening TCP ports found{target}.[/yellow]")
        return

    title = f"Listening TCP Ports (port {port})" if port is not None else "Listening TCP Ports"
    console.print(_render_bindings_table(bindings, title=title))


@app.command()
def inspect(
    port: Annotated[
        int,
        typer.Argument(min=1, max=65535, help="TCP port number to inspect (1-65535)."),
    ],
    timeout: Annotated[
        float,
        typer.Option("--timeout", "-t", min=0.1, max=30.0, help="Socket timeout in seconds."),
    ] = 1.0,
) -> None:
    """Inspect a TCP port's listening processes and localhost connectivity."""
    try:
        bindings = list_listening_ports(port=port)
    except psutil.AccessDenied:
        console.print("[red]Permission denied while enumerating system sockets.[/red]")
        raise typer.Exit(code=1) from None

    if bindings:
        console.print(_render_bindings_table(bindings, title=f"Port {port} Listeners"))
    else:
        console.print(f"[yellow]No listening TCP process found on port {port}.[/yellow]")

    attempts = check_localhost_port(port=port, timeout=timeout)
    conn_table = Table(title=f"Localhost Connectivity (port {port})")
    conn_table.add_column("Target", style="cyan")
    conn_table.add_column("Family", style="magenta")
    conn_table.add_column("Status")
    conn_table.add_column("Details", style="dim")

    for attempt in attempts:
        if attempt.status == ConnectivityStatus.OPEN:
            status_text = "[green]OPEN[/green]"
            detail = f"{attempt.latency_ms} ms" if attempt.latency_ms is not None else "connected"
        elif attempt.status == ConnectivityStatus.REFUSED:
            status_text = "[red]REFUSED[/red]"
            detail = attempt.error or "connection refused"
        elif attempt.status == ConnectivityStatus.TIMEOUT:
            status_text = "[yellow]TIMEOUT[/yellow]"
            detail = attempt.error or "timed out"
        else:
            status_text = "[red]ERROR[/red]"
            detail = attempt.error or "unknown error"

        conn_table.add_row(
            f"{attempt.host}:{attempt.port}",
            attempt.ip_version.value,
            status_text,
            detail,
        )

    console.print(conn_table)


if __name__ == "__main__":
    app()
