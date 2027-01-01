from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, cast

import pytest
from sqlalchemy import (
    ForeignKey,
    MetaData,
    Table,
    select,
    text,
    update,
)
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import CompileError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.schema import CreateSchema

from sqlalchemy_kit import (
    CRUDMixin,
    SessionProvider,
    TimestampMixin,
    create_timestamp_triggers,
)
from sqlalchemy_kit.timestamps import _UTCNow

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.engine import Connection, Engine
    from sqlalchemy.sql import Executable


PAST = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)


class Base(CRUDMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


class Item(TimestampMixin, Base):
    __tablename__ = "timestamp_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]


class Other(TimestampMixin, Base):
    __tablename__ = "timestamp_other"

    id: Mapped[int] = mapped_column(primary_key=True)


class Composite(TimestampMixin, Base):
    __tablename__ = 'Order "entry'

    group: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]


class Inherited(Item):
    __tablename__ = "timestamp_child"

    id: Mapped[int] = mapped_column(ForeignKey(Item.id), primary_key=True)


@pytest.fixture
def tables(connection: Connection) -> MetaData:
    Base.metadata.create_all(connection)
    connection.commit()
    return Base.metadata


@pytest.fixture
def session(connection: Connection, tables: MetaData) -> Iterator[Session]:
    with Session(connection) as session, Base.set_session(session):
        yield session


@pytest.fixture
def item(session: Session) -> Item:
    return Item.create(id=1, name="before", created_at=PAST, updated_at=PAST)


@pytest.fixture
def copied_table(
    request: pytest.FixtureRequest,
    connection: Connection,
) -> Iterator[Table]:
    schema: str | None = request.param
    if schema == "extra":
        connection.exec_driver_sql("ATTACH DATABASE ':memory:' AS extra")
    elif schema is not None:
        connection.execute(CreateSchema(schema))
    metadata = MetaData(schema=schema)
    table = cast("Table", Item.__table__).to_metadata(metadata, name="timestamp_copy")
    metadata.create_all(connection)
    yield table
    metadata.drop_all(connection)


@pytest.fixture
def translated_table(
    request: pytest.FixtureRequest,
    connection: Connection,
) -> Iterator[Table]:
    source, target = cast("tuple[str | None, str | None]", request.param)
    if target is not None:
        if connection.dialect.name == "sqlite":
            connection.exec_driver_sql(
                'ATTACH DATABASE ":memory:" AS "timestamp tenant"',
            )
        else:
            connection.execute(CreateSchema(target))
    connection.execution_options(schema_translate_map={source: target})
    metadata = MetaData(schema=source)
    table = cast("Table", Item.__table__).to_metadata(metadata)
    metadata.create_all(connection)
    yield table
    metadata.drop_all(connection)


@pytest.fixture
def reflected_table(connection: Connection, tables: MetaData) -> Table:
    # Reflection intentionally has no mixin DDL listeners.
    table = Table("timestamp_other", MetaData(), autoload_with=connection)
    cast("Table", Other.__table__).drop(connection)
    table.create(connection)
    return table


@pytest.fixture
def external_connection(
    item: Item,
    session: Session,
    connection: Connection,
    engine: Engine,
) -> Iterator[Connection]:
    session.commit()
    connection.close()
    engine.dispose()
    with engine.connect() as external:
        yield external


@pytest.fixture
def base_item(session: Session, connection: Connection) -> Iterator[TimestampMixin]:
    class TimestampBase(TimestampMixin, CRUDMixin, DeclarativeBase):
        __session_provider__ = SessionProvider()

    class Parent(TimestampBase):
        __tablename__ = "timestamp_parent"

        id: Mapped[int] = mapped_column(primary_key=True)
        name: Mapped[str]

    class Child(Parent):
        __tablename__ = "timestamp_nested"

        id: Mapped[int] = mapped_column(ForeignKey(Parent.id), primary_key=True)

    TimestampBase.metadata.create_all(connection)
    with TimestampBase.set_session(session):
        item = Child.create(name="before", updated_at=PAST)
        item.name = "after"
        yield item


def test_insert_defaults_are_utc_database_time(
    session: Session,
    utc: dt.datetime,
) -> None:
    before = utc - dt.timedelta(seconds=1)

    item = Item.create(name="new")

    after = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=1)
    assert before <= item.created_at <= after
    assert item.created_at == item.updated_at
    assert item.created_at.tzinfo is dt.UTC


def test_raw_insert_uses_database_defaults(
    session: Session,
    utc: dt.datetime,
) -> None:
    before = utc - dt.timedelta(seconds=1)

    session.execute(text("INSERT INTO timestamp_item (id, name) VALUES (1, 'raw')"))

    item = Item.one()
    assert item.created_at >= before
    assert item.created_at == item.updated_at
    assert item.updated_at.tzinfo is dt.UTC


def test_insert_allows_explicit_timestamps(item: Item) -> None:
    assert item.created_at == PAST
    assert item.updated_at == PAST


def test_instance_update_fetches_trigger_value(item: Item, session: Session) -> None:
    item.name = "after"

    session.flush()

    assert item.updated_at > PAST
    assert item.created_at == PAST


@pytest.mark.parametrize(
    "values",
    [{"name": "after"}, {"name": "before"}, {"updated_at": PAST}],
    ids=["changed", "no-op", "explicit-updated-at"],
)
def test_crud_update_uses_database_trigger(
    item: Item,
    values: dict[str, object],
) -> None:
    Item.update(values, Item.id == item.id)

    item.refresh()
    assert item.updated_at > PAST
    assert item.created_at == PAST


@pytest.mark.parametrize(
    "statement",
    [
        update(Item).values(name="after"),
        update(cast("Table", Item.__table__)).values(name="after"),
        text("UPDATE timestamp_item SET name = 'after'"),
        text("UPDATE timestamp_item SET name = name"),
        text("UPDATE timestamp_item SET updated_at = 0"),
    ],
    ids=["orm-bulk", "core", "raw-sql", "no-op", "explicit-updated-at"],
)
def test_update_paths_use_database_trigger(
    item: Item,
    session: Session,
    statement: Executable,
) -> None:
    session.execute(statement)

    item.refresh()
    assert item.updated_at > PAST
    assert item.created_at == PAST


def test_bulk_update_timestamps_every_row(session: Session) -> None:
    Item.create(name="first", created_at=PAST, updated_at=PAST)
    Item.create(name="second", created_at=PAST, updated_at=PAST)

    Item.update_all({"name": "changed"})

    session.expire_all()
    items = Item.all()
    assert len(items) == 2
    assert all(item.updated_at > PAST for item in items)
    assert all(item.created_at == PAST for item in items)


def test_update_uses_new_composite_primary_key(session: Session) -> None:
    Composite.create(group=1, key="old", name="before", updated_at=PAST)

    Composite.update_all({"group": 2, "key": "new", "name": "after"})

    session.expire_all()
    result = Composite.one()
    assert result.group == 2
    assert result.key == "new"
    assert result.updated_at > PAST


@pytest.mark.parametrize("engine", ["engine_sqlite"], indirect=True)
def test_sqlite_recursive_triggers_terminate(
    item: Item,
    connection: Connection,
) -> None:
    connection.exec_driver_sql("PRAGMA recursive_triggers = ON")

    Item.update_all({"name": "after"})

    item.refresh()
    assert item.updated_at > PAST


def test_update_rolls_back_with_callers_transaction(
    item: Item,
    session: Session,
) -> None:
    session.commit()
    item.name = "after"
    session.flush()

    session.rollback()

    assert item.name == "before"
    assert item.updated_at == PAST


def test_trigger_survives_new_connection(external_connection: Connection) -> None:
    external_connection.exec_driver_sql("UPDATE timestamp_item SET name = 'external'")

    value = external_connection.scalar(select(Item.updated_at))
    assert isinstance(value, dt.datetime)
    assert value > PAST


def test_create_all_is_repeatable(
    session: Session,
    connection: Connection,
    tables: MetaData,
) -> None:
    tables.create_all(connection)

    assert Other.create(id=1).updated_at.tzinfo is dt.UTC


def test_drop_and_recreate_cleans_up_functions(
    session: Session,
    connection: Connection,
    tables: MetaData,
) -> None:
    tables.drop_all(connection)

    tables.create_all(connection)

    assert Item.create(name="new").updated_at.tzinfo is dt.UTC


@pytest.mark.parametrize(
    ("engine", "copied_table"),
    [
        ("engine_sqlite", None),
        ("engine_postgres", None),
        ("engine_postgres", "timestamp schema"),
        ("engine_sqlite", "extra"),
    ],
    indirect=True,
    ids=["sqlite-copy", "postgresql-copy", "postgresql-schema", "sqlite-attached"],
)
def test_copied_table_installs_triggers(
    connection: Connection,
    copied_table: Table,
) -> None:
    connection.execute(copied_table.insert().values(name="before", updated_at=PAST))

    connection.execute(copied_table.update().values(name="after"))

    value = connection.scalar(select(copied_table.c.updated_at))
    assert isinstance(value, dt.datetime)
    assert value > PAST


@pytest.mark.parametrize(
    "translated_table",
    [(None, "timestamp tenant"), ("logical", "timestamp tenant"), ("logical", None)],
    indirect=True,
    ids=["default-to-named", "named-to-named", "named-to-default"],
)
def test_translated_table_recreates_triggers(
    connection: Connection,
    translated_table: Table,
) -> None:
    translated_table.drop(connection)

    translated_table.create(connection)

    connection.execute(translated_table.insert().values(name="before", updated_at=PAST))
    connection.execute(translated_table.update().values(name="after"))
    value = connection.scalar(select(translated_table.c.updated_at))
    assert isinstance(value, dt.datetime)
    assert value > PAST


def test_unsupported_dialect_fails_explicitly() -> None:
    with pytest.raises(CompileError, match="supports only SQLite and PostgreSQL"):
        _UTCNow().compile(dialect=mysql.dialect())


def test_joined_inheritance_keeps_timestamps_on_parent(session: Session) -> None:
    item = Inherited.create(name="before", updated_at=PAST)
    item.name = "after"

    session.flush()

    assert item.updated_at > PAST
    assert "updated_at" not in Inherited.__table__.c


def test_mixin_on_base_registers_each_local_table(
    session: Session,
    base_item: TimestampMixin,
) -> None:
    session.flush()

    assert base_item.updated_at > PAST


def test_existing_table_can_install_trigger(
    session: Session,
    connection: Connection,
    reflected_table: Table,
) -> None:
    create_timestamp_triggers(reflected_table, connection)

    Other.create(id=1, updated_at=PAST)
    Other.update_all({"id": 2})
    session.expire_all()
    result = Other.one()
    assert result.id == 2
    assert result.updated_at > PAST
