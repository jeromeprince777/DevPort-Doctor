# Architecture

**DevPort Doctor** separates user interfaces (CLI and MCP) from pure diagnostic inspection and rule evaluation.

## Layer Overview

```text
CLI (cli.py) / MCP (mcp_server.py)
        │
        ▼
Diagnostic Engine (core/engine.py) ──► Rules (core/rules.py)
        │
        ├──► Config & Defaults (config.py)
        ├──► Platform Adapters (platforms/windows.py, platforms/linux.py)
        ├──► Port Inspector (inspectors/ports.py)
        ├──► Connectivity Tester (inspectors/connectivity.py)
        ├──► Docker Inspector (inspectors/docker.py)
        └──► WSL Inspector (inspectors/wsl.py)
        │
        ▼
Pydantic Models (models.py) ──► Reporters (terminal.py, json_report.py, markdown.py)
```

## Design Principles

1. **Shared Engine:** `cli.py` and `mcp_server.py` call the exact same `core/` and `inspectors/` functions so terminal users and AI agents receive consistent, evidence-based results.
2. **Dependency Injection:** `diagnose_port()` accepts optional `port_lister`, `tcp_checker`, `resolver`, `docker_inspector`, and `wsl_inspector` callables, enabling deterministic unit tests without mocking global state.
3. **Evidence-Based Statuses:** Every check returns `PASS`, `FAIL`, `WARN`, `SKIP`, or `UNKNOWN` so permission-denied or unavailable tooling is never misreported as a failure.
4. **Read-Only by Design:** Inspectors only observe sockets, processes, and local tooling (`shell=False`, explicit timeouts, local host allowlist).
