from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum, IntEnum
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import Text, column, literal, select, text, type_coerce
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm.attributes import flag_modified

from sqlalchemy_kit.types import List
from tests.models import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session


class Color(Enum):
    """Colors with non-string values."""

    RED = 10
    BLUE = 20


class Priority(IntEnum):
    """Integer priorities."""

    LOW = 1
    HIGH = 2


@dataclass
class Item:
    """A value with an explicit text representation."""

    value: int

    def __repr__(self) -> str:
        return str(self.value)


@dataclass(frozen=True)
class EmptyRepr:
    """A value whose representation is empty."""

    def __repr__(self) -> str:
        return ""


def upgrade_item(value: str) -> Item:
    """Decode a stored item.

    Returns:
        The decoded item.
    """
    return Item(int(value))


def upgrade_empty(value: str) -> EmptyRepr:
    """Decode an empty representation.

    Returns:
        The decoded value.

    Raises:
        ValueError: The representation is not empty.
    """
    if value:
        msg = "Expected an empty representation"
        raise ValueError(msg)
    return EmptyRepr()


class Sample(Base):
    """A row containing lists."""

    __tablename__ = "list_sample"

    id: Mapped[int] = mapped_column(primary_key=True)
    strings: Mapped[list[str] | None] = mapped_column(List(str))
    booleans: Mapped[list[bool] | None] = mapped_column(List(bool))
    integers: Mapped[list[int] | None] = mapped_column(List(int))
    floats: Mapped[list[float] | None] = mapped_column(List(float))
    colors: Mapped[list[Color] | None] = mapped_column(List(Color))
    priorities: Mapped[list[Priority] | None] = mapped_column(List(Priority))
    items: Mapped[list[Item] | None] = mapped_column(List(Item, upgrader=upgrade_item))
    empty_reprs: Mapped[list[EmptyRepr] | None] = mapped_column(
        List(EmptyRepr, upgrader=upgrade_empty),
    )


@pytest.mark.parametrize(
    ("values", "stored"),
    [
        (["a,b", "c"], "a%2Cb,c"),
        (["100%", "a_b"], "100%25,a_b"),
        (["a\x00b", "a\nb"], "a%00b,a%0Ab"),
        (["'quote'", '"quote"', "!", "?", "é"], "'quote',\"quote\",!,?,%C3%A9"),
        ([], ""),
        (None, None),
    ],
)
def test_string_list_binds_encoded_values(
    engine: Engine,
    values: list[str] | None,
    stored: str | None,
) -> None:
    result = List(str).process_bind_param(values, engine.dialect)

    assert result == stored


@pytest.mark.parametrize(
    ("stored", "values"),
    [
        ("a%2Cb,c", ["a,b", "c"]),
        ("100%25,a_b", ["100%", "a_b"]),
        ("a%00b,a%0Ab", ["a\x00b", "a\nb"]),
        ("'quote',\"quote\",!,?,%C3%A9", ["'quote'", '"quote"', "!", "?", "é"]),
        ("", []),
        (None, None),
    ],
)
def test_string_list_reads_encoded_values(
    engine: Engine,
    stored: str | None,
    values: list[str] | None,
) -> None:
    result = List(str).process_result_value(stored, engine.dialect)

    assert result == values


@pytest.mark.parametrize(
    ("field", "values"),
    [
        ("strings", ["hello", "world", "hello"]),
        ("booleans", [True, False, True]),
        ("integers", [12, -4, 0]),
        ("floats", [1.25, 2.0, -3.125, 0.0]),
        ("colors", [Color.RED, Color.BLUE, Color.RED]),
        ("priorities", [Priority.HIGH, Priority.LOW]),
    ],
)
def test_primitive_list_round_trip(
    session: Session,
    field: str,
    values: object,
) -> None:
    row = Sample()
    setattr(row, field, values)
    session.add(row)
    session.flush()
    session.expire(row)

    assert getattr(row, field) == values


@pytest.mark.parametrize(
    ("field", "values", "stored"),
    [
        ("strings", ["hello", "world"], "hello,world"),
        ("booleans", [True, False], "1,0"),
        ("integers", [12, -4, 0], "12,-4,0"),
        ("floats", [1.25, 2.0, -3.125, 0.0], "1.25,2.0,-3.125,0.0"),
        ("colors", [Color.RED, Color.BLUE], "RED,BLUE"),
        ("priorities", [Priority.HIGH, Priority.LOW], "2,1"),
    ],
)
def test_compact_storage(
    session: Session,
    field: str,
    values: object,
    stored: str,
) -> None:
    row = Sample()
    setattr(row, field, values)
    session.add(row)
    session.flush()

    result = session.scalar(select(type_coerce(getattr(Sample, field), Text)))

    assert result == stored


@pytest.mark.parametrize("values", [None, [], [0, 0, -4]])
def test_integer_list_round_trip(
    session: Session,
    values: list[int] | None,
) -> None:
    row = Sample(integers=values)
    session.add(row)
    session.flush()
    session.expire(row)

    assert row.integers == values


def test_float_list_preserves_precision_and_negative_zero(
    session: Session,
) -> None:
    value = math.nextafter(1.0, 2.0)
    row = Sample(floats=[value, -0.0])
    session.add(row)
    session.flush()
    session.expire(row)

    assert row.floats is not None
    assert row.floats[0] == value
    assert math.copysign(1, row.floats[1]) == -1


@pytest.mark.parametrize("stored", ["2", "-1", "true", "1,invalid", "0,"])
def test_invalid_boolean_token_raises(session: Session, stored: str) -> None:
    session.execute(
        text("INSERT INTO list_sample (id, booleans) VALUES (1, :stored)"),
        {"stored": stored},
    )

    with pytest.raises(ValueError, match="boolean values must be 0 or 1"):
        session.scalars(select(Sample.booleans)).one()


def test_invalid_integer_token_raises(session: Session) -> None:
    session.execute(
        text("INSERT INTO list_sample (id, integers) VALUES (1, :stored)"),
        {"stored": "12,invalid"},
    )

    with pytest.raises(ValueError, match="invalid literal"):
        session.scalars(select(Sample.integers)).one()


def test_custom_upgrader_reads_existing_data(engine: Engine) -> None:
    typ = List(int, upgrader=lambda value: int(value) + 1)

    result = typ.process_result_value("12,-4,0", engine.dialect)

    assert result == [13, -3, 1]


@pytest.mark.parametrize("values", [None, [], [Item(12), Item(1), Item(1)]])
def test_custom_upgrader_round_trip(
    session: Session,
    values: list[Item] | None,
) -> None:
    row = Sample(items=values)
    session.add(row)
    session.flush()
    session.expire(row)

    assert row.items == values


@pytest.mark.parametrize("values", [[], [EmptyRepr()], [EmptyRepr(), EmptyRepr()]])
def test_empty_representation_round_trip(
    session: Session,
    values: list[EmptyRepr],
) -> None:
    row = Sample(empty_reprs=values)
    session.add(row)
    session.flush()
    session.expire(row)

    assert row.empty_reprs == values


def test_string_list_round_trip_preserves_special_characters(
    session: Session,
) -> None:
    values = ["a,b", "'quoted'", '"quoted"', "100%", "!", "?", "a_b", "é", "", "\x00"]
    row = Sample(strings=values)
    session.add(row)
    session.flush()
    session.expire(row)

    assert row.strings == values


def test_list_replacement_persists(session: Session) -> None:
    row = Sample(integers=[1])
    session.add(row)
    session.flush()
    row.integers = [1, 2]
    session.flush()
    session.expire(row)

    assert row.integers == [1, 2]


def test_in_place_edit_persists(session: Session) -> None:
    row = Sample(integers=[1])
    session.add(row)
    session.flush()
    session.expire(row)
    assert row.integers is not None
    row.integers.append(2)
    session.flush()
    session.expire(row)

    assert row.integers == [1, 2]


def test_mutable_element_edit_persists_when_flagged(session: Session) -> None:
    row = Sample(items=[Item(1)])
    session.add(row)
    session.flush()
    session.expire(row)
    assert row.items is not None
    row.items[0].value = 2
    flag_modified(row, "items")
    session.flush()
    session.expire(row)

    assert row.items == [Item(2)]


@pytest.mark.parametrize(
    ("values", "stored"),
    [([], ""), ([None], "%N"), ([None, 1, None], ",1,")],
)
def test_nullable_elements_bind(
    engine: Engine,
    values: list[int | None],
    stored: str,
) -> None:
    result = List[int | None](int | None).process_bind_param(values, engine.dialect)

    assert result == stored


@pytest.mark.parametrize(
    ("stored", "values"),
    [("", []), ("%N", [None]), (",1,", [None, 1, None])],
)
def test_nullable_elements_read(
    engine: Engine,
    stored: str,
    values: list[int | None],
) -> None:
    result = List[int | None](int | None).process_result_value(stored, engine.dialect)

    assert result == values


@pytest.mark.parametrize(
    ("values", "stored"),
    [([], ""), ([0], "%N"), ([0, 1, 0], ",1,")],
)
def test_compact_elements_bind(engine: Engine, values: list[int], stored: str) -> None:
    result = List(int, compact=True).process_bind_param(values, engine.dialect)

    assert result == stored


@pytest.mark.parametrize(
    ("stored", "values"),
    [("", []), ("%N", [0]), (",1,", [0, 1, 0])],
)
def test_compact_elements_read(engine: Engine, stored: str, values: list[int]) -> None:
    result = List(int, compact=True).process_result_value(stored, engine.dialect)

    assert result == values


def test_nullable_compact_rejected() -> None:
    with pytest.raises(ValueError, match="cannot combine"):
        List[int | None](int | None, compact=True)


@pytest.mark.parametrize(
    ("stored", "expected"),
    [("", False), ("%N", True), ("1,", True), ("1", False)],
)
def test_nullable_membership(engine: Engine, stored: str, expected: bool) -> None:
    typ = List[int | None](int | None)
    expression = column("values", typ).contains(None)
    statement = select(expression).select_from(
        select(literal(stored).label("values")).subquery(),
    )

    with engine.connect() as connection:
        result = connection.scalar(statement)

    assert result is expected
