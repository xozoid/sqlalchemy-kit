# Agent instructions

## Project structure

SQLAlchemy Kit is a library of synchronous SQLAlchemy 2.x helpers. The import package
lives in `sqlalchemy_kit/`, tests live in `tests/`, project and tool configuration lives
in `pyproject.toml`, and GitHub Actions workflows live in `.github/workflows/`.

- `session.py` owns context-local session binding; `crud.py`, `lookup.py`, and
  `results.py` provide query, mutation, and result helpers.
- `engine.py` configures database connection hooks. `constraints.py` and
  `representation.py` provide independent model utilities.
- `types/` contains custom column types, SQL operator handling, and normalization of
  mapped values on read.

Keep the established architecture unless a change is explicitly requested. Prefer
focused changes and avoid unnecessary dependencies or abstractions. See `README.md` for
public API contracts and usage, and `tests/AGENTS.md` for test-specific guidance.

## Library contracts

- Preserve isolation between independent session providers and model hierarchies. Nested
  session bindings must restore the previous binding, including on exceptions.
- `set_session()` leaves session and transaction ownership with the caller.
  `new_session()` owns the session and transaction it creates. Context propagation does
  not make a synchronous session safe to share between concurrent tasks or threads.
- Query and mutation helpers leave transaction ownership with the caller; they do not
  commit or roll back. Preserve the explicit distinction between filtered bulk mutations
  and the methods that affect all rows.
- Custom type storage encodings, precision, normalization, and supported SQL operators
  are compatibility concerns. Review effects on existing stored values and both SQLite
  and PostgreSQL when changing them. Document migration requirements for storage
  changes.

## Tooling

- Use `uv` for Python dependencies and environments. `pyproject.toml` declares Hatchling
  and `hatch-vcs`; package versions come from Git tags.
- Ruff handles Python linting, formatting, and import sorting. Its configuration is in
  `pyproject.toml`.
- `basedpyright` runs in strict mode, configured in `pyproject.toml`.
- Tests use pytest. Coverage runs with branch measurement and enforces the configured
  minimum in `pyproject.toml`.
- `tools/linters.sh`, `tools/formatters.sh`, and `tools/env.sh` provide the documented
  local workflows. `.pre-commit-config.yaml` defines hooks, including Ruff,
  basedpyright, `sync-with-uv`, Vale, and Prettier.
- Vale is intentionally disabled for agent-facing instruction files through `.vale.ini`;
  keep other writing checks active.

## Changes and checks

When modifying code, add or update focused tests for the changed behavior. Run relevant
checks after modifications, using the commands in `CONTRIBUTING.md` and the applicable
CI jobs in `.github/workflows/ci.yml`. Update documentation when workflows or
contributor instructions change. Never silently weaken linting, type checking, or
coverage requirements.

In your report, state which checks you actually ran, their results, any failures, and
any checks you could not run.

## Repository skills

Keep reusable repository workflows under `.agents/skills/`:

- `dependency-maintenance` coordinates dependency declarations, lockfiles, and hooks.
- `release` covers this package's versioning, distribution validation, and publishing.
- `update-from-template` migrates upstream template changes; its `HISTORY.md` is the
  sole template revision and intentional-skip record.

Use the matching skill for those tasks. `CONTRIBUTING.md` is the canonical reference for
setup, check commands, and contributor workflows; link to it rather than duplicating
those procedures in agent instructions. Keep personal workflow preferences and
host-specific setup in global guidance.
