# sqlalchemy-kit

[![CI][ci-badge]][ci] [![PyPI publishing][pypi-badge]][pypi-url]

## Overview

SQLAlchemy Kit provides context-local session binding for SQLAlchemy 2.x on Python 3.12
through 3.15.

## Session binding

Give each independent model hierarchy its own provider. All subclasses inherit the
provider; separate bases are isolated unless they explicitly share one.

```python
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy_kit import SessionMixin, SessionProvider


class Base(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


with Session(engine) as session, session.begin(), Base.set_session(session):
    assert Base.session() is session
```

Alternatively, create and bind a transactional session from a factory. The context
commits on success, rolls back on error, and closes the session on exit.

```python
factory = sessionmaker(engine)
with Base.new_session(factory) as session:
    assert Base.session() is session
```

A standalone `SessionProvider` exposes the same session methods. An unbound lookup
raises SQLAlchemy's `UnboundExecutionError`. Nested bindings restore the previous
session even when an exception occurs. `set_session()` leaves the supplied session and
transaction under the caller's control. `new_session()` owns the session and transaction
it creates.

Context variables propagate into newly created asynchronous tasks, but that doesn't make
a synchronous session safe to share between concurrent tasks or threads. Bind a separate
session for each concurrent unit of work. Async sessions aren't supported. An
independently committed session can survive another session's rollback; a released
savepoint remains part of its outer transaction and can't. SQLite allows only one writer
at a time, so overlapping independent writes can fail with a lock error. SQLite
transaction configuration also affects savepoint behavior; start a real outer write or
configure explicit transaction control before relying on an enclosing rollback.

## Development setup

Install Git, Python 3.12 or later, [uv](https://docs.astral.sh/uv/), Node.js 24 or later
with npm, and Vale. From the repository root, run:

```sh
tools/env.sh
```

The script synchronizes the locked Python dependencies, installs `prek` Git hooks,
installs Vale if it's missing (using a supported system package manager), downloads Vale
styles, installs npm dependencies with `npm ci`, and creates `.env` and `.env.leave` if
absent. They're for [`autoenv`](https://github.com/hyperupcall/autoenv): `.env`
activates the project virtual environment when you enter the repository, and
`.env.leave` deactivates it when you leave. Existing files stay in place.
`tools/env.sh --upgrade` first upgrades the Python lockfile, then syncs and performs the
same setup.

Common commands:

```sh
uv run pytest
uv run pytest --cov
uv run pytest --iso
tools/linters.sh
tools/formatters.sh
uv run prek run --all-files
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for dependency updates, checks, and release
steps.

## Releases

`hatch-vcs` uses setuptools-scm to derive versions from Git tags and history, including
development versions when a commit isn't exactly tagged. The configured `0.1.0` fallback
applies only if version detection fails. Publish a GitHub Release whose tag is a valid
version tag, optionally prefixed with `v` (for example, `v1.2.3`). Publishing the
release starts the publish workflow, which runs the CI workflow, builds the package, and
checks that the tag version matches the built package version. After validation, GitHub
Actions publishes to PyPI using trusted publishing. The workflow expects a PyPI project
matching the configured name and a GitHub environment named `pypi`.

[ci]:
  https://github.com/xozoid/sqlalchemy-kit/actions/workflows/ci.yml?query=branch%3Amain
[ci-badge]:
  https://github.com/xozoid/sqlalchemy-kit/actions/workflows/ci.yml/badge.svg?branch=main
[pypi-badge]: https://img.shields.io/pypi/v/sqlalchemy-kit.svg
[pypi-url]: https://pypi.org/project/sqlalchemy-kit/
