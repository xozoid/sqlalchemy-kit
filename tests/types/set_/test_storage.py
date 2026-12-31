from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from sqlalchemy import Text, select, type_coerce
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit.types import Set
from tests.models import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session


class Sample(Base):
    """A row containing sets."""

    __tablename__ = "set_sample"

    id: Mapped[int] = mapped_column(primary_key=True)
    integers: Mapped[set[int] | None] = mapped_column(Set(int))
    strings: Mapped[set[str] | None] = mapped_column(Set(str))


@pytest.mark.parametrize(
    ("values", "stored"),
    [
        ({3, 1, 2}, "1,2,3"),
        (set[int](), ""),
        (None, None),
    ],
)
def test_integer_set_binds_canonical_values(
    engine: Engine,
    values: set[int] | None,
    stored: str | None,
) -> None:
    result = Set(int).process_bind_param(values, engine.dialect)

    assert result == stored


@pytest.mark.parametrize(
    ("stored", "values"),
    [("3,1,2,1", {1, 2, 3}), ("", set[int]()), (None, None)],
)
def test_integer_set_reads_values(
    engine: Engine,
    stored: str | None,
    values: set[int] | None,
) -> None:
    result = Set(int).process_result_value(stored, engine.dialect)

    assert result == values


def test_set_bind_requires_a_set(engine: Engine) -> None:
    with pytest.raises(TypeError, match="requires a set"):
        Set(int).process_bind_param(cast("set[int]", [1, 2]), engine.dialect)


def test_string_set_round_trip_preserves_special_characters(
    session: Session,
) -> None:
    values = {"a,b", "100%", "a_b", "é", "", "\x00", "\n", "'quote'"}
    row = Sample(strings=values)
    session.add(row)
    session.flush()
    session.expire(row)

    assert row.strings == values


def test_set_equality_uses_canonical_storage(session: Session) -> None:
    session.add(Sample(integers={3, 1, 2}))
    session.flush()

    result = session.scalars(
        select(Sample.id).where(Sample.integers == {2, 3, 1}),
    ).all()

    assert len(result) == 1


def test_set_storage_is_canonical(session: Session) -> None:
    session.add(Sample(integers={3, 1, 2}))
    session.flush()

    result = session.scalar(select(type_coerce(Sample.integers, Text)))

    assert result == "1,2,3"


def test_set_add_persists(session: Session) -> None:
    row = Sample(integers={1})
    session.add(row)
    session.flush()
    session.expire(row)
    assert row.integers is not None
    row.integers.add(2)
    session.flush()
    session.expire(row)

    assert row.integers == {1, 2}


def test_set_remove_persists(session: Session) -> None:
    row = Sample(integers={1, 2})
    session.add(row)
    session.flush()
    session.expire(row)
    assert row.integers is not None
    row.integers.remove(2)
    session.flush()
    session.expire(row)

    assert row.integers == {1}


def test_set_replacement_persists(session: Session) -> None:
    row = Sample(integers={1})
    session.add(row)
    session.flush()
    row.integers = {2}
    session.flush()
    session.expire(row)

    assert row.integers == {2}


@pytest.mark.parametrize(
    ("values", "stored"),
    [(set[int | None](), ""), ({None}, "%N"), ({None, 1}, ",1"), (None, None)],
)
def test_nullable_set_binds(
    engine: Engine,
    values: set[int | None] | None,
    stored: str | None,
) -> None:
    result = Set[int | None](int | None).process_bind_param(values, engine.dialect)

    assert result == stored


@pytest.mark.parametrize(
    ("stored", "values"),
    [("", set[int | None]()), ("%N", {None}), (",1", {None, 1}), (None, None)],
)
def test_nullable_set_reads(
    engine: Engine,
    stored: str | None,
    values: set[int | None] | None,
) -> None:
    result = Set[int | None](int | None).process_result_value(stored, engine.dialect)

    assert result == values


@pytest.mark.parametrize(
    ("values", "stored"),
    [(set[int](), ""), ({0}, "%N"), ({0, 1}, ",1"), (None, None)],
)
def test_compact_set_binds(
    engine: Engine,
    values: set[int] | None,
    stored: str | None,
) -> None:
    result = Set(int, compact=True).process_bind_param(values, engine.dialect)

    assert result == stored


@pytest.mark.parametrize(
    ("stored", "values"),
    [("", set[int]()), ("%N", {0}), (",1", {0, 1}), (None, None)],
)
def test_compact_set_reads(
    engine: Engine,
    stored: str | None,
    values: set[int] | None,
) -> None:
    result = Set(int, compact=True).process_result_value(stored, engine.dialect)

    assert result == values


def test_nullable_compact_set_rejected() -> None:
    with pytest.raises(ValueError, match="cannot combine"):
        Set[int | None](int | None, compact=True)


def test_nullable_float_set_normalizes_negative_zero(engine: Engine) -> None:
    result = Set[float | None](float | None).process_bind_param({-0.0}, engine.dialect)

    assert result == "0.0"
