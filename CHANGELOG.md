# Changelog

All notable changes to **DevPort Doctor** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1] - 2026-12-04

### Changed
- Separated PyPI publishing into a dedicated `pypi` GitHub Deployment environment in `release.yml`.

## [0.2.0] - 2026-12-03

### Added
- Continuous port monitoring (`devport watch <port>`) with state (`UP`/`MISMATCH`/`DOWN`) and PID transition tracking.
- Docker Compose port-conflict analyzer (`devport compose [FILE]`) detecting duplicate Compose service ports and live host-occupied ports (`pyyaml`).

## [0.1.1] - 2026-12-03

### Added
- Security and coverage dev tooling (`bandit`, `pip-audit`, `pytest-cov`) and expanded CLI/rule tests (91% coverage).
- PyPI package metadata (`keywords`, `classifiers`, `[project.urls]`) and automated `uv publish` step in `release.yml`.

### Fixed
- Resolved full executable paths via `shutil.which` in Docker and WSL inspectors before invoking `subprocess.run`.
- Removed tracked `.coverage` artifact and ignored coverage files in `.gitignore`.

## [0.1.0] - 2026-12-02

### Added
- CLI entrypoint (`devport`) with `--help` and `--version` (`-V`).
- TCP listening port & process discovery (`devport list`, `devport inspect <port>`) via `psutil` and `socket`.
- Evidence-based diagnostic engine (`devport doctor <port>`) detecting unused ports, IPv4/IPv6 binding mismatches, timeouts, and permission-restricted sockets.
- Docker daemon and published/unpublished container port inspection (`devport docker`).
- Windows Subsystem for Linux (WSL) distribution and listening port inspection (`devport wsl`).
- Structured output formats: Rich terminal, JSON (`--format json`), and sanitized Markdown (`--format markdown`).
- Read-only MCP server (`devport mcp`) exposing `list_ports`, `inspect_port`, `diagnose_port`, `inspect_docker_ports`, and `inspect_wsl_ports`.
- Cross-platform GitHub Actions CI (`ubuntu-latest` and `windows-latest`) running Ruff, Pyright, Pytest, and `uv build`.
