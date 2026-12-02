# ADR 0001: Read-Only, Evidence-Based Diagnostics with Shared Engine

- **Status:** Accepted
- **Date:** 2026-12-02

## Context
Existing port utilities either kill processes (`killport`, `kill-port`) or print raw OS socket tables (`netstat`, `lsof`, `ss`). When a developer or AI coding agent hits `EADDRINUSE` or a `localhost` connection failure, guessing a cause without evidence (or confusing permission-denied with an unused port) leads to wasted debugging time.

## Decision
1. **Read-Only by Default:** All inspectors (`ports`, `connectivity`, `docker`, `wsl`) only observe local state. External CLIs run with `shell=False` and explicit timeouts.
2. **Explicit Five-State Check Model:** Every diagnostic check emits `PASS`, `FAIL`, `WARN`, `SKIP`, or `UNKNOWN` using Pydantic v2 models (`CheckResult`, `DiagnosticReport`).
3. **Shared Engine with Dependency Injection:** `cli.py` and `mcp_server.py` call `core/engine.py:diagnose_port()`, which accepts injectable inspector callables for deterministic unit testing.

## Consequences
- Terminal users, JSON consumers, Markdown exports, and MCP AI agents always receive identical, verifiable diagnoses.
- Permission-restricted sockets and missing Docker/WSL runtimes degrade gracefully to `UNKNOWN` or `SKIP` instead of crashing or asserting false negatives.
