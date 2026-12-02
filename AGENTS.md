# AGENTS.md

Guidelines for coding agents contributing to **DevPort Doctor**.

## Architecture & Code Standards

- **Package layout:** Source lives in `src/devport/`, tests in `tests/unit/` and `tests/integration/`.
- **Separation of concerns:** Keep CLI (`cli.py`) and MCP (`mcp_server.py`) thin wrappers over the shared diagnostic engine and inspectors.
- **Type safety:** All public functions and models must be strictly typed (`pyright` standard mode). Use Pydantic v2 models for structured diagnostic results.
- **Evidence-based diagnostics:** Distinguish `PASS`, `FAIL`, `WARN`, `SKIP`, and `UNKNOWN`. Never assert a definitive root cause without collected evidence.
- **Cross-platform support:** Primary target is Windows, with Linux compatibility. Isolate OS-specific logic in platform adapters.

## Security & Privacy Rules

- All diagnostics must remain **read-only** by default (never auto-kill processes or mutate firewall/network settings).
- Never use `shell=True` with `subprocess`; always pass argument lists and explicit timeouts.
- Validate all CLI and MCP inputs; restrict initial connectivity checks to local development targets.
- Never expose environment secrets, API keys, or sensitive process arguments in reports.

## Required Verification

Before finishing any change, verify all checks pass:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```
