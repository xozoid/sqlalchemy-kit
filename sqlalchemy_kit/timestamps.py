"""Optional database-maintained UTC timestamps for SQLite and PostgreSQL."""

from __future__ import annotations

import datetime as dt
from hashlib import sha256
from typing import TYPE_CHECKING, cast

from sqlalchemy import BigInteger, FetchedValue, Table, event
from sqlalchemy.exc import CompileError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Mapped, Mapper, mapped_column
from sqlalchemy.sql.functions import FunctionElement

from sqlalchemy_kit.types import NormalizeOnRead, UTCDateTime

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.compiler import SQLCompiler


class _UTCNow(FunctionElement[int]):
    """Return database statement time as integer Unix microseconds."""

    type = BigInteger()
    inherit_cache = True


@compiles(_UTCNow)
def _unsupported_now(_element: _UTCNow, _compiler: SQLCompiler, **_kw: object) -> str:
    msg = "TimestampMixin supports only SQLite and PostgreSQL"
    raise CompileError(msg)


@compiles(_UTCNow, "sqlite")
def _sqlite_now(_element: _UTCNow, _compiler: SQLCompiler, **_kw: object) -> str:
    return (
        "(CAST(strftime('%s', 'now') AS BIGINT) * 1000000 "
        "+ CAST(substr(strftime('%f', 'now'), 4, 3) AS BIGINT) * 1000)"
    )


@compiles(_UTCNow, "postgresql")
def _postgres_now(_element: _UTCNow, _compiler: SQLCompiler, **_kw: object) -> str:
    return "CAST(floor(extract(epoch FROM statement_timestamp()) * 1000000) AS BIGINT)"


def _qualified_name(name: str, table: Table, connection: Connection) -> str:
    preparer = connection.dialect.identifier_preparer
    name = preparer.quote(name)
    schema = connection.schema_for_object(table)
    if schema is not None:
        name = f"{preparer.quote_schema(schema)}.{name}"
    return name


def _function_name(table: Table, connection: Connection) -> str:
    digest = sha256(table.name.encode()).hexdigest()[:16]
    return _qualified_name(f"_sak_timestamps_{digest}", table, connection)


def create_timestamp_triggers(
    table: Table,
    connection: Connection,
    **_kw: object,
) -> None:
    """Install timestamp update triggers after migrating an existing table.

    The table must have a primary key and created_at and updated_at columns
    matching TimestampMixin, including their database insert defaults. Call once
    per table: existing triggers are not replaced. The caller owns the connection
    and transaction. New mapped tables install these triggers automatically.
    """
    preparer = connection.dialect.identifier_preparer
    name = _qualified_name(table.name, table, connection)
    now = str(_UTCNow().compile(dialect=connection.dialect))
    if connection.dialect.name == "sqlite":
        trigger = _qualified_name(f"_sak_timestamps_{table.name}", table, connection)
        predicate = " AND ".join(
            f"{preparer.quote(column.name)} = NEW.{preparer.quote(column.name)}"
            for column in table.primary_key
        )
        # Identifiers are quoted through the dialect; the clock expression is fixed.
        connection.exec_driver_sql(
            f"CREATE TRIGGER {trigger} AFTER UPDATE ON {name} "  # ruff: ignore[suspicious-sql-string-construction]
            f"FOR EACH ROW WHEN NEW.updated_at IS NOT {now} BEGIN "
            f"UPDATE {preparer.quote(table.name)} SET updated_at = {now} "
            f"WHERE {predicate}; END",
        )
        return
    function = _function_name(table, connection)
    connection.exec_driver_sql(
        f"CREATE FUNCTION {function}() RETURNS trigger LANGUAGE plpgsql AS $$ "
        f"BEGIN NEW.updated_at := {now}; RETURN NEW; END; $$",
    )
    connection.exec_driver_sql(
        f"CREATE TRIGGER _sak_timestamps BEFORE UPDATE ON {name} "
        f"FOR EACH ROW EXECUTE FUNCTION {function}()",
    )


def _drop_function(table: Table, connection: Connection, **_kw: object) -> None:
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql(
            f"DROP FUNCTION {_function_name(table, connection)}()",
        )


class TimestampMixin(NormalizeOnRead):
    """Add UTC creation and modification timestamps maintained by the database.

    Both columns default to database statement time on insert. A database trigger
    resets updated_at for every UPDATE, including bulk and external SQL writes.
    Explicit insert values are allowed; created_at is not changed automatically
    on updates. Stored values use integer Unix microseconds (SQLite's clock has
    millisecond precision). Rapid writes can have equal timestamps.

    Table creation installs the trigger; existing tables require a migration.
    Refresh instances after bulk writes or when using SQLite RETURNING to read
    the final trigger-generated value. No session or transaction is managed here.
    """

    created_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime(microseconds=True),
        server_default=_UTCNow(),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        UTCDateTime(microseconds=True),
        server_default=_UTCNow(),
        server_onupdate=FetchedValue(),
    )


@event.listens_for(TimestampMixin, "after_mapper_constructed", propagate=True)
def _install_triggers(mapper: Mapper[object], _model: type[TimestampMixin]) -> None:
    table = mapper.local_table
    if isinstance(table, Table) and "updated_at" in cast("Table", table).c:
        event.listen(table, "after_create", create_timestamp_triggers, propagate=True)
        event.listen(table, "after_drop", _drop_function, propagate=True)
