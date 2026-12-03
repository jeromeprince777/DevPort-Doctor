"""CLI entrypoint for DevPort Doctor."""

from pathlib import Path
from typing import Annotated

import psutil
import typer
import yaml
from rich.console import Console
from rich.table import Table

from devport import __version__
from devport.core.engine import diagnose_port
from devport.core.watch import watch_port
from devport.inspectors.compose import analyze_compose_file
from devport.inspectors.connectivity import check_localhost_port
from devport.inspectors.docker import inspect_docker
from devport.inspectors.ports import list_listening_ports
from devport.inspectors.wsl import inspect_wsl
from devport.mcp_server import run_mcp_server
from devport.models import (
    ConnectivityStatus,
    DockerDaemonStatus,
    PortBinding,
    ReportFormat,
    WatchSample,
    WatchState,
    WslStatus,
)
from devport.reporters.json_report import render_json_report
from devport.reporters.markdown import render_markdown_report
from devport.reporters.terminal import render_terminal_report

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


@app.command()
def doctor(
    port: Annotated[
        int,
        typer.Argument(min=1, max=65535, help="TCP port number to diagnose (1-65535)."),
    ],
    host: Annotated[
        str,
        typer.Option("--host", "-H", help="Local target host (localhost, 127.0.0.1, ::1)."),
    ] = "localhost",
    output_format: Annotated[
        ReportFormat,
        typer.Option("--format", "-f", help="Output format: terminal, json, or markdown."),
    ] = ReportFormat.TERMINAL,
    timeout: Annotated[
        float,
        typer.Option("--timeout", "-t", min=0.1, max=30.0, help="Socket timeout in seconds."),
    ] = 2.5,
) -> None:
    """Run evidence-based diagnostics for a local port."""
    try:
        report = diagnose_port(port=port, host=host, timeout=timeout)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from None

    if output_format == ReportFormat.JSON:
        typer.echo(render_json_report(report))
    elif output_format == ReportFormat.MARKDOWN:
        typer.echo(render_markdown_report(report))
    else:
        render_terminal_report(report, console=console)


@app.command()
def docker(
    timeout: Annotated[
        float,
        typer.Option("--timeout", "-t", min=0.5, max=30.0, help="Docker CLI timeout in seconds."),
    ] = 5.0,
) -> None:
    """Inspect Docker daemon availability and running container port mappings."""
    result = inspect_docker(timeout=timeout)
    if result.status != DockerDaemonStatus.AVAILABLE:
        console.print(f"[yellow]Docker status: {result.status.value}[/yellow]")
        if result.error:
            console.print(f"[dim]{result.error}[/dim]")
        return

    if not result.containers:
        console.print("[green]Docker daemon is running.[/green] No running containers found.")
        return

    table = Table(title="Running Docker Containers")
    table.add_column("Container", style="cyan")
    table.add_column("Image", style="magenta")
    table.add_column("State", style="green")
    table.add_column("Ports", style="white")

    for container in result.containers:
        port_parts = []
        for mapping in container.ports:
            if mapping.published:
                host_ip = mapping.host_ip or "0.0.0.0"
                port_parts.append(
                    f"{host_ip}:{mapping.host_port}->{mapping.container_port}/{mapping.protocol}"
                )
            else:
                port_parts.append(f"{mapping.container_port}/{mapping.protocol} (unpublished)")

        table.add_row(
            container.name,
            container.image,
            container.state,
            ", ".join(port_parts) if port_parts else "-",
        )

    console.print(table)


@app.command()
def wsl(
    timeout: Annotated[
        float,
        typer.Option("--timeout", "-t", min=0.5, max=30.0, help="WSL CLI timeout in seconds."),
    ] = 5.0,
) -> None:
    """Inspect WSL distributions and their listening TCP ports."""
    result = inspect_wsl(timeout=timeout)
    if result.status != WslStatus.AVAILABLE:
        console.print(f"[yellow]WSL status: {result.status.value}[/yellow]")
        if result.error:
            console.print(f"[dim]{result.error}[/dim]")
        return

    table = Table(title="WSL Distributions")
    table.add_column("Distro", style="cyan")
    table.add_column("Default", style="magenta")
    table.add_column("State", style="green")
    table.add_column("Version", style="white")
    table.add_column("Listening TCP Ports", style="white")

    for distro in result.distros:
        ports_text = (
            ", ".join(str(p) for p in distro.listening_ports) if distro.listening_ports else "-"
        )
        table.add_row(
            distro.name,
            "yes" if distro.is_default else "no",
            distro.state,
            f"WSL{distro.version}",
            ports_text,
        )

    console.print(table)


@app.command()
def mcp() -> None:
    """Start the read-only DevPort Doctor MCP server (stdio)."""
    run_mcp_server()


def _print_watch_sample(sample: WatchSample) -> None:
    """Render one watch sample line with state badge and transitions."""
    style_map = {
        WatchState.UP: "bold green",
        WatchState.MISMATCH: "bold yellow",
        WatchState.DOWN: "bold red",
    }
    style = style_map.get(sample.state, "white")
    proc_info = ", ".join(sample.processes) if sample.processes else "none"
    pid_info = ", ".join(str(p) for p in sample.pids) if sample.pids else "-"
    latency_info = f" ({sample.latency_ms} ms)" if sample.latency_ms is not None else ""
    transition_info = f" [bold cyan][{sample.transition}][/bold cyan]" if sample.transition else ""
    console.print(
        f"[dim]{sample.timestamp}[/dim] [{style}][{sample.state.value}][/{style}] "
        f"{sample.host}:{sample.port}{latency_info} | "
        f"PID={pid_info} process={proc_info}{transition_info}"
    )


@app.command()
def watch(
    port: Annotated[
        int,
        typer.Argument(min=1, max=65535, help="TCP port number to monitor (1-65535)."),
    ],
    host: Annotated[
        str,
        typer.Option("--host", "-H", help="Local target host (localhost, 127.0.0.1, ::1)."),
    ] = "localhost",
    interval: Annotated[
        float,
        typer.Option("--interval", "-i", min=0.2, max=60.0, help="Polling interval in seconds."),
    ] = 2.0,
    count: Annotated[
        int | None,
        typer.Option(
            "--count", "-n", min=1, help="Stop after N samples (default: run until Ctrl+C)."
        ),
    ] = None,
    timeout: Annotated[
        float,
        typer.Option("--timeout", "-t", min=0.1, max=30.0, help="Socket timeout in seconds."),
    ] = 1.5,
) -> None:
    """Continuously monitor a local TCP port for state and process changes."""
    console.print(
        f"[bold cyan]Watching[/bold cyan] {host}:{port} every {interval:.1f}s "
        "(press Ctrl+C to stop)..."
    )
    try:
        watch_port(
            port=port,
            host=host,
            interval=interval,
            count=count,
            timeout=timeout,
            on_sample=_print_watch_sample,
        )
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from None
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped watching.[/dim]")


@app.command()
def compose(
    file: Annotated[
        Path | None,
        typer.Argument(
            help="Path to docker-compose.yml / compose.yaml (auto-detected if omitted)."
        ),
    ] = None,
) -> None:
    """Analyze a Docker Compose file for duplicate or host-occupied port mappings."""
    try:
        result = analyze_compose_file(file_path=file)
    except (FileNotFoundError, ValueError, yaml.YAMLError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from None

    console.print(
        f"[bold cyan]Compose file:[/bold cyan] {result.file_path} "
        f"({result.services_scanned} service(s) scanned)"
    )

    if not result.ports:
        console.print("[yellow]No port mappings defined in Compose services.[/yellow]")
        return

    table = Table(title="Docker Compose Port Mappings")
    table.add_column("Service", style="cyan")
    table.add_column("Host IP", style="white")
    table.add_column("Host Port", style="green")
    table.add_column("Container Port", style="magenta")
    table.add_column("Protocol", style="white")

    for spec in result.ports:
        table.add_row(
            spec.service,
            spec.host_ip or ("0.0.0.0" if spec.host_port else "-"),
            str(spec.host_port) if spec.host_port is not None else "(unpublished)",
            str(spec.container_port),
            spec.protocol,
        )

    console.print(table)

    if result.conflicts:
        console.print(f"\n[bold red]Detected {len(result.conflicts)} port conflict(s):[/bold red]")
        for conflict in result.conflicts:
            console.print(f"  [red]- [{conflict.kind}][/red] {conflict.message}")
        raise typer.Exit(code=1)

    console.print("[green]No Docker Compose port conflicts detected.[/green]")


if __name__ == "__main__":
    app()
