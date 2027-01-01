from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest
from sqlalchemy import ForeignKey, event, select
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
)

from sqlalchemy_kit import RepresentationMixin

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.engine import Engine


class Base(DeclarativeBase):
    pass


class User(RepresentationMixin, Base):
    __tablename__ = "repr_user"
    __repr_fields__ = ("id", "name", "details", "addresses", "missing")

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    details: Mapped[str] = mapped_column(deferred=True)
    private_note: Mapped[str]
    addresses: Mapped[list[Address]] = relationship()


class Address(Base):
    __tablename__ = "repr_address"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("repr_user.id"))


class Empty(RepresentationMixin, Base):
    __tablename__ = "repr_empty"

    id: Mapped[int] = mapped_column(primary_key=True)


@pytest.fixture
def session(engine_sqlite: Engine) -> Iterator[Session]:
    Base.metadata.create_all(engine_sqlite)
    with Session(engine_sqlite) as session:
        session.add(User(id=1, name="Ada", details="detail", private_note="secret"))
        session.commit()
        yield session


@pytest.fixture
def user(session: Session) -> User:
    return session.scalars(select(User)).one()


def test_repr_shows_selected_transient_fields() -> None:
    user = User(id=1234, name="Arst", private_note="secret")

    assert repr(user) == "<User(id=1234, name='Arst')>"


@pytest.mark.parametrize(
    ("instance", "expected"),
    [(Empty(id=1), "<Empty()>"), (User(), "<User()>")],
)
def test_repr_without_available_fields(
    instance: RepresentationMixin,
    expected: str,
) -> None:
    assert repr(instance) == expected


def test_equality_remains_identity_based() -> None:
    user = User(id=1234, name="Arst")
    other = User(id=1234, name="Arst")

    assert user != other


def test_instances_remain_hashable() -> None:
    user = User(id=1234, name="Arst")

    assert isinstance(hash(user), int)


def test_repr_omits_unloaded_fields(user: User) -> None:
    assert repr(user) == "<User(id=1, name='Ada')>"


def test_repr_omits_expired_fields(user: User, session: Session) -> None:
    session.expire(user, ["name"])

    assert repr(user) == "<User(id=1)>"


def test_repr_omits_expired_fields_when_detached(user: User, session: Session) -> None:
    session.expire(user, ["name"])
    session.expunge(user)

    assert repr(user) == "<User(id=1)>"


def test_repr_does_not_query_for_unloaded_fields(
    user: User,
    engine_sqlite: Engine,
) -> None:
    listener = Mock()
    event.listen(engine_sqlite, "before_cursor_execute", listener)
    try:
        repr(user)

        listener.assert_not_called()
    finally:
        event.remove(engine_sqlite, "before_cursor_execute", listener)


def test_repr_shows_loaded_deferred_value(user: User) -> None:
    _ = user.details

    assert repr(user) == "<User(id=1, name='Ada', details='detail')>"
