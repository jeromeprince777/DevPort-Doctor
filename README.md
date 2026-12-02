# DevPort Doctor

Diagnose local development ports, processes, and connectivity issues with a fast CLI and MCP integration for AI coding agents.

## Features (Planned)
- Inspect active ports and processes (`psutil`)
- Test TCP/IP & local connectivity (`socket`)
- Diagnose Docker, WSL, and OS networking (`subprocess`)
- Structured diagnostic reports (`Pydantic`)
- MCP server integration for AI coding agents (`mcp`)

## Quick Start

```bash
# Install dependencies
uv sync

# Run the CLI
uv run devport-doctor --help
uv run devport-doctor version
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
```

## License

[MIT](LICENSE)
