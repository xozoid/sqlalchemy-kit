from __future__ import annotations

import operator
from enum import Enum, IntEnum, StrEnum
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import column
from sqlalchemy.sql import operators

from sqlalchemy_kit.types import SQLEnum

if TYPE_CHECKING:
    from collections.abc import Callable


class Status(IntEnum):
    READY = 1


class OtherStatus(IntEnum):
    READY = 1


class Color(StrEnum):
    RED = "red"


class PlainEnum(Enum):
    VALUE = 1


@pytest.mark.parametrize("enum_type", [int, PlainEnum, object()])
def test_rejects_unsupported_enum_type(enum_type: object) -> None:
    with pytest.raises(TypeError, match="requires an IntEnum or StrEnum class"):
        SQLEnum(cast("type[Status]", enum_type))


def test_map_creates_types_for_enum_classes() -> None:
    result = SQLEnum.map(Status, OtherStatus)

    assert result[Status].enum_type is Status
    assert result[OtherStatus].enum_type is OtherStatus


def test_python_type_is_configured_enum() -> None:
    result = SQLEnum(Status).python_type

    assert result is Status


@pytest.mark.parametrize(
    ("operation", "right"),
    [
        (operator.eq, OtherStatus.READY),
        (operator.ne, OtherStatus.READY),
        (operator.lt, OtherStatus.READY),
        (operator.le, OtherStatus.READY),
        (operator.gt, OtherStatus.READY),
        (operator.ge, OtherStatus.READY),
        (operators.in_op, [OtherStatus.READY]),
        (operators.is_distinct_from, OtherStatus.READY),
    ],
)
def test_comparison_rejects_member_of_other_enum(
    operation: Callable[..., Any],
    right: object,
) -> None:
    left = column("status", SQLEnum(Status))

    with pytest.raises(TypeError, match="cannot compare Status with OtherStatus"):
        operation(left, right)


def test_range_rejects_bound_of_other_enum() -> None:
    left = column("status", SQLEnum(Status))

    with pytest.raises(TypeError, match="cannot compare Status with OtherStatus"):
        left.between(Status.READY, OtherStatus.READY)


def test_comparison_rejects_column_of_other_enum() -> None:
    left = column("status", SQLEnum(Status))
    right = column("color", SQLEnum(Color))

    with pytest.raises(TypeError, match="cannot compare Status with Color"):
        operator.eq(left, right)


def test_comparison_accepts_column_of_same_enum() -> None:
    left = column("first", SQLEnum(Status))
    right = column("second", SQLEnum(Status))

    result = operator.eq(left, right)

    assert result.right is right


def test_reverse_comparison_accepts_same_enum() -> None:
    left = column("status", SQLEnum(Status))

    result = left.comparator.reverse_operate(operator.eq, Status.READY)

    assert result is not None
