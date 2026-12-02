# Security Policy

## Security Guarantees

DevPort Doctor is designed as a **read-only local diagnostic tool**:

- **No destructive actions:** Never terminates processes or modifies firewall/network configuration.
- **Local-only targets:** Connectivity diagnostics are restricted to local development addresses (`localhost`, `127.0.0.1`, `::1`, `0.0.0.0`).
- **Safe subprocess execution:** External commands (`docker`, `wsl.exe`) are invoked with argument lists (`shell=False`) and explicit timeouts.
- **Privacy-first reporting:** Markdown exports redact local user home paths and credential-like patterns.

## Reporting a Vulnerability

If you discover a security vulnerability, please do not open a public issue with exploit details. Contact the maintainer directly at `jeromeprince777@gmail.com` with steps to reproduce.
