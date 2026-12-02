# DevPort Doctor

Local-first CLI and MCP toolkit for diagnosing port conflicts, localhost connectivity failures, Docker port mappings, and WSL networking issues.

## Why DevPort Doctor?

Most port utilities only kill processes (`killport`, `kill-port`) or print raw socket tables (`netstat`, `lsof`). **DevPort Doctor** performs read-only, evidence-based diagnostics across your local stack:

- **Process & Port Inspection** — Identify listening TCP ports, owning processes, and PIDs.
- **Connectivity Diagnostics** — Detect occupied ports, connection refusals, timeouts, and IPv4 (`127.0.0.1`) vs. IPv6 (`::1`) binding mismatches.
- **Docker & WSL Awareness** — Inspect published container port mappings and Windows-to-WSL connectivity.
- **Structured Output** — Rich terminal summaries, JSON reports, and sanitized Markdown exports.
- **MCP Integration** — Expose read-only diagnostic tools to AI coding agents without requiring external APIs.

## Quick Start

```bash
# Install dependencies
uv sync

# Run the CLI
uv run devport --help
uv run devport --version
```

## Development

```bash
# Lint & format check
uv run ruff check .
uv run ruff format --check .

# Type check
uv run pyright

# Run tests
uv run pytest

# Build wheel and source distribution
uv build
```

## License

[MIT](LICENSE)
