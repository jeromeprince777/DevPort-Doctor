# Requirements

## Functional Requirements

### P0 — Core Local Diagnostics (Implemented in v0.1.0)
- Enumerate listening TCP ports (`devport list`) and identify owning PIDs and process names.
- Test localhost TCP reachability across IPv4 (`127.0.0.1`) and IPv6 (`::1`) (`devport inspect <port>`).
- Run evidence-based port diagnostics (`devport doctor <port>`) distinguishing `PASS`, `FAIL`, `WARN`, `SKIP`, and `UNKNOWN`.
- Detect occupied ports, unused ports, timeouts, and IPv4/IPv6 binding mismatches.
- Output Rich terminal summaries and structured Pydantic JSON reports (`--format json`).
- Support Windows (primary) and Linux (CI-verified).

### P1 — Ecosystem & Agent Integration (Implemented in v0.1.0)
- Inspect Docker CLI/daemon availability and published vs. unpublished container ports (`devport docker`).
- Inspect WSL distributions and running distro listening TCP ports (`devport wsl`).
- Export sanitized Markdown diagnostic reports (`--format markdown`) with home-path and credential redaction.
- Expose read-only diagnostic tools over stdio MCP (`devport mcp`).

## Non-Functional Requirements
- **Read-only by default:** Never terminate processes or mutate firewall/network configuration.
- **No external APIs:** Zero cloud dependencies or paid LLM keys required.
- **Safe subprocess execution:** Use argument lists (`shell=False`) and explicit timeouts.
- **Type safety & verification:** Strict Pyright standard mode, Ruff lint/format, and Pytest unit + integration suites.
