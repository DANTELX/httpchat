# Contributing to `httpchat`

Thank you for your interest in contributing to `httpchat`!

## Development Setup

```bash
git clone https://github.com/DANTELX/httpchat.git
cd httpchat
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quality Checks

Run linting, formatting, and the test suite before opening a pull request:

```bash
ruff check .
ruff format --check .
pytest -v
```

## Branch & Commit Conventions

- Create a focused feature branch from `main` (e.g., `feat/my-feature`, `fix/bug-name`).
- Follow [Conventional Commits](https://www.conventionalcommits.org/):
  - `feat(scope): ...`
  - `fix(scope): ...`
  - `test(scope): ...`
  - `docs: ...`
  - `chore: ...`
- Keep commits atomic and ensure CI passes before merging via PR.
