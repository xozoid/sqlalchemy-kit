from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import Integer, inspect, literal, type_coerce
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import SQLEnum
from tests.types.conftest import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection


class Status(IntEnum):
    READY = 1
    DONE = 2


class Item(Base):
    __tablename__ = "sqlalchemy_kit_test_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[Status | None] = mapped_column(SQLEnum(Status))


@pytest.mark.parametrize(("value", "expected"), [(Status.DONE, 2), (None, None)])
def test_enum_stores_integer(
    connection: Connection,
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
def test_enum_reads_integer(
    connection: Connection,
    stored: int | None,
    expected: Status | None,
) -> None:
    Item.create(status=literal(stored, type_=Integer))
    Item.session().expunge_all()

    result = Item.one().status

    assert result == expected


def test_enum_rejects_unknown_integer(
    connection: Connection,
) -> None:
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
