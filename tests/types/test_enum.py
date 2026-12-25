from __future__ import annotations

from enum import Enum, IntEnum, StrEnum
from typing import TYPE_CHECKING, assert_type, cast

import pytest
from sqlalchemy import Integer, String, inspect, literal, select, type_coerce
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import SQLEnum
from tests.models import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


class Status(IntEnum):
    READY = 1
    DONE = 2


class Item(Base):
    __tablename__ = "sqlalchemy_kit_test_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[Status | None] = mapped_column(SQLEnum(Status))


@pytest.mark.parametrize(("value", "expected"), [(Status.DONE, 2), (None, None)])
@pytest.mark.usefixtures("session")
def test_enum_stores_integer(
    value: Status | None,
    expected: int | None,
) -> None:
    Item.create(status=value)

    result = list(
        col0(
            Item.session(),
            Item.with_(type_coerce(Item.status, Integer)),
        ),
    )

    assert result == [expected]


@pytest.mark.parametrize(("stored", "expected"), [(1, Status.READY), (None, None)])
@pytest.mark.usefixtures("session")
def test_enum_reads_integer(
    stored: int | None,
    expected: Status | None,
) -> None:
    Item.create(status=literal(stored, type_=Integer))
    Item.session().expunge_all()

    result = Item.one().status

    assert result == expected


@pytest.mark.usefixtures("session")
def test_enum_rejects_unknown_integer() -> None:
    Item.create(status=literal(99, type_=Integer))
    Item.session().expunge_all()

    with pytest.raises(ValueError, match="99 is not a valid Status"):
        Item.one()


def test_enum_configures_enum_type() -> None:
    column_type = SQLEnum(Status)

    assert column_type.enum_type is Status


class OtherStatus(IntEnum):
    OPEN = 3


class MappedBase(DeclarativeBase):
    type_annotation_map = SQLEnum.map(Status, OtherStatus)


class MappedItem(MappedBase):
    __tablename__ = "annotation_mapped_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[Status]
    other_status: Mapped[OtherStatus]


def test_enum_python_type() -> None:
    column_type = SQLEnum(Status)

    result = column_type.python_type

    assert result is Status


@pytest.mark.parametrize(
    ("attribute", "enum_class"),
    [("status", Status), ("other_status", OtherStatus)],
)
def test_enum_annotation_map(attribute: str, enum_class: type[IntEnum]) -> None:
    column_type = inspect(MappedItem).columns[attribute].type

    assert isinstance(column_type, SQLEnum)
    assert column_type.python_type is enum_class


def test_enum_map_registers_each_class() -> None:
    result = SQLEnum.map(Status, OtherStatus)

    assert result[Status].python_type is Status
    assert result[OtherStatus].python_type is OtherStatus


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class OtherColor(StrEnum):
    RED = "red"


class StringItem(Base):
    __tablename__ = "sqlalchemy_kit_test_string_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    color: Mapped[Color | None] = mapped_column(SQLEnum(Color))


class MixedBase(DeclarativeBase):
    type_annotation_map = SQLEnum.map(Status, Color)


class MixedItem(MixedBase):
    __tablename__ = "mixed_enum_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[Status]
    color: Mapped[Color | None]


def test_enum_typing() -> None:
    assert_type(SQLEnum(Status), SQLEnum[Status])
    assert_type(SQLEnum(Color), SQLEnum[Color])
    assert_type(SQLEnum(Color).python_type, type[Color])


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize("value", [Color.RED, None])
def test_string_enum_round_trip(value: Color | None) -> None:
    item = StringItem.create(color=value)
    assert StringItem.session().scalar(
        StringItem.with_(type_coerce(StringItem.color, String)),
    ) == (value.value if value is not None else None)
    StringItem.session().expunge_all()
    assert StringItem.one().color is value
    assert item.id is not None


@pytest.mark.usefixtures("session")
def test_string_enum_rejects_unknown_value() -> None:
    StringItem.create(color=literal("missing", type_=String))
    StringItem.session().expunge_all()
    with pytest.raises(ValueError, match="not a valid Color"):
        StringItem.one()


def test_mixed_enum_annotation_map() -> None:
    assert inspect(MixedItem).columns.status.type.python_type is Status
    assert inspect(MixedItem).columns.color.type.python_type is Color


class Unsupported(Enum):
    VALUE = 1


def test_enum_rejects_unsupported_class() -> None:
    with pytest.raises(TypeError, match="IntEnum or StrEnum"):
        SQLEnum(cast("type[Status]", Unsupported))


@pytest.mark.parametrize("value", ["red", 1, OtherColor.RED])
def test_enum_rejects_invalid_bind(value: object, engine: Engine) -> None:
    with pytest.raises(TypeError, match="Color member"):
        SQLEnum(Color).process_bind_param(cast("Color", value), engine.dialect)


def test_enum_statement_cache_keeps_types_distinct(engine: Engine) -> None:
    cache: dict[object, object] = {}
    with engine.connect().execution_options(compiled_cache=cache) as connection:
        for enum_type, value in [
            (Status, Status.READY),
            (Color, Color.RED),
            (OtherColor, OtherColor.RED),
        ]:
            result = connection.scalar(select(literal(value, type_=SQLEnum(enum_type))))
            assert result is value
        assert len(cache) == 3
