"""Optional engine configuration helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from sqlalchemy import event

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


class _Cursor(Protocol):
    def execute(self, query: str) -> object: ...

    def close(self) -> None: ...


class _Connection(Protocol):
    autocommit: bool | int

    def cursor(self) -> _Cursor: ...


def _execute_autocommit(connection: _Connection, statement: str) -> None:
    autocommit = connection.autocommit
    connection.autocommit = True
    try:
        cursor = connection.cursor()
        try:
            cursor.execute(statement)
        finally:
            cursor.close()
    finally:
        connection.autocommit = autocommit


def _set_utc_timezone(connection: _Connection, _connection_record: object) -> None:
    _execute_autocommit(connection, "SET SESSION TIME ZONE 'UTC'")


def _enable_sqlite_foreign_keys(
    connection: _Connection,
    _connection_record: object,
) -> None:
    _execute_autocommit(connection, "PRAGMA foreign_keys=ON")


def configure_utc_timezone(engine: Engine) -> None:
    """Set each new PostgreSQL connection to UTC.

    Configure each engine before use. The helper is idempotent and does nothing
    for other dialects. Later session timezone changes persist across pool
    checkouts until changed again or the connection is closed.
    """
    if engine.dialect.name == "postgresql" and not event.contains(
        engine,
        "connect",
        _set_utc_timezone,
    ):
        event.listen(engine, "connect", _set_utc_timezone)


def configure_sqlite_foreign_keys(engine: Engine) -> None:
    """Enable SQLite foreign keys on each new connection.

    Configure each engine before use. The helper is idempotent and does nothing
    for other dialects.
    """
    if engine.dialect.name == "sqlite" and not event.contains(
        engine,
        "connect",
        _enable_sqlite_foreign_keys,
    ):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)


def configure_all(engine: Engine) -> None:
    """Apply the supported dialect-specific connection settings.

    Configure each engine before use. The helpers are idempotent and affect
    only new connections for their respective dialects.
    """
    configure_sqlite_foreign_keys(engine)
    configure_utc_timezone(engine)
