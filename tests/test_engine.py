from __future__ import annotations

from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import pytest
from sqlalchemy import ForeignKey, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from sqlalchemy_kit import (
    configure_sqlite_foreign_keys,
    configure_utc_timezone,
)
from sqlalchemy_kit import engine as engine_module
from sqlalchemy_kit.engine import configure_all
from tests.models import Base

if TYPE_CHECKING:
    from collections.abc import Callable
    from sqlite3 import Connection as SQLiteConnection

    from psycopg import Connection as PsycopgConnection
    from sqlalchemy.engine import Engine


def test_configure_all_calls_each_configuration(
    engine_sqlite: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_foreign_keys = Mock()
    configure_timezone = Mock()
    monkeypatch.setattr(
        engine_module,
        "configure_sqlite_foreign_keys",
        configure_foreign_keys,
    )
    monkeypatch.setattr(engine_module, "configure_utc_timezone", configure_timezone)

    configure_all(engine_sqlite)

    configure_foreign_keys.assert_called_once_with(engine_sqlite)
    configure_timezone.assert_called_once_with(engine_sqlite)


def test_configure_utc_timezone_sets_postgresql_timezone(
    engine_postgres: Engine,
) -> None:
    engine = create_engine(
        engine_postgres.url,
        connect_args={"options": "-c timezone=America/New_York"},
    )
    configure_utc_timezone(engine)

    with engine.connect() as connection:
        result = connection.scalar(text("SHOW TIME ZONE"))

    assert result == "UTC"
    engine.dispose()


def test_configure_utc_timezone_preserves_later_session_changes(
    engine_postgres: Engine,
) -> None:
    with engine_postgres.begin() as connection:
        connection.execute(text("SET SESSION TIME ZONE 'America/New_York'"))

    with engine_postgres.connect() as connection:
        result = connection.scalar(text("SHOW TIME ZONE"))

    assert result == "America/New_York"


@pytest.mark.parametrize(
    "configure",
    [configure_utc_timezone, configure_sqlite_foreign_keys],
)
def test_configuration_is_idempotent(
    engine: Engine,
    configure: Callable[[Engine], None],
) -> None:
    listener_count = len(engine.pool.dispatch.connect)

    configure(engine)

    assert len(engine.pool.dispatch.connect) == listener_count


def test_timezone_hook_does_not_begin_transaction(engine_postgres: Engine) -> None:
    with engine_postgres.connect() as connection:
        result = connection.in_transaction()

    assert result is False


def test_timezone_hook_restores_driver_autocommit(engine_postgres: Engine) -> None:
    with engine_postgres.connect() as connection:
        driver_connection = cast(
            "PsycopgConnection[tuple[object, ...]]",
            connection.connection.driver_connection,
        )
        result = driver_connection.autocommit

    assert result is False


class Parent(Base):
    __tablename__ = "engine_test_parent"
    id: Mapped[int] = mapped_column(primary_key=True)


class Child(Base):
    __tablename__ = "engine_test_child"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("engine_test_parent.id"))


def test_foreign_keys_reject_missing_parent(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    with (
        Session(engine) as session,
        Base.set_session(session),
        pytest.raises(IntegrityError),
    ):
        Child.create(parent_id=999)


def test_sqlite_foreign_key_hook_restores_autocommit() -> None:
    engine = create_engine("sqlite://", connect_args={"autocommit": False})
    configure_sqlite_foreign_keys(engine)

    with engine.connect() as connection:
        driver_connection = cast(
            "SQLiteConnection",
            connection.connection.driver_connection,
        )
        result = driver_connection.autocommit

    assert result is False
    engine.dispose()
