# Contributing to DevPort Doctor

Contributions are welcome! Please follow the engineering workflow below.

## Development Setup

```bash
git clone https://github.com/jeromeprince777/DevPort-Doctor.git
cd DevPort-Doctor
uv sync
```

## Workflow

1. Pick an open issue (or open one describing the bug/feature).
2. Create a branch from `main` using a descriptive prefix (`feat/`, `fix/`, `docs/`, `test/`, `chore/`).
3. Keep changes modular, strictly typed (`pyright`), and read-only by default.
4. Add unit or integration tests for new behavior.
5. Run all quality checks before opening a Pull Request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

6. Use [Conventional Commits](https://www.conventionalcommits.org/) (e.g., `feat: ...`, `fix: ...`, `docs: ...`) and reference the issue (`Closes #<id>`) in your PR description.
