from __future__ import annotations

import operator
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import literal, select

from sqlalchemy_kit.types import Fixed

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection


@pytest.mark.parametrize("precisions", [(2, 3), (3, 2)])
@pytest.mark.parametrize("operation", [operator.eq, operator.le, operator.ge])
def test_comparison_aligns_precisions(
    connection: Connection,
    precisions: tuple[int, int],
    operation: Callable[..., Any],
) -> None:
    left = literal(Decimal("1.25"), Fixed(precisions[0]))
    right = literal(Decimal("1.25"), Fixed(precisions[1]))

    result = connection.scalar(select(operation(left, right)))

    assert result is True


@pytest.mark.parametrize(("operation", "expected"), [("in_", True), ("not_in", False)])
def test_membership_aligns_precisions(
    connection: Connection,
    operation: str,
    expected: bool,
) -> None:
    left = literal(Decimal("1.25"), Fixed(2))
    values = [literal(Decimal("1.250"), Fixed(3)), Decimal(2)]
    expression = getattr(left, operation)(values)

    result = connection.scalar(select(expression))

    assert result is expected


def test_range_aligns_precisions(connection: Connection) -> None:
    value = literal(Decimal("1.25"), Fixed(2))
    lower = literal(Decimal("1.200"), Fixed(3))
    upper = literal(Decimal("1.300"), Fixed(3))

    result = connection.scalar(select(value.between(lower, upper)))

    assert result is True


def test_not_in_range_aligns_precisions(connection: Connection) -> None:
    value = literal(Decimal("1.25"), Fixed(2))
    lower = literal(Decimal("1.200"), Fixed(3))
    upper = literal(Decimal("1.300"), Fixed(3))

    result = connection.scalar(select(~value.between(lower, upper)))

    assert result is False


def test_symmetric_range_aligns_precisions(connection: Connection) -> None:
    value = literal(Decimal("1.25"), Fixed(2))
    lower = literal(Decimal("1.300"), Fixed(3))
    upper = literal(Decimal("1.200"), Fixed(3))

    result = connection.scalar(select(value.between(lower, upper, symmetric=True)))

    assert result is True
