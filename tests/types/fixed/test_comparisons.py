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


@pytest.mark.parametrize(("operation", "expected"), [("in_", True), ("not_in", False)])
def test_membership_accepts_subquery(
    connection: Connection,
    operation: str,
    expected: bool,
) -> None:
    value = Decimal("1.25")
    left = literal(value, Fixed(2))
    values = select(literal(value, Fixed(2)))
    expression = getattr(left, operation)(values)

    result = connection.scalar(select(expression))

    assert result is expected


@pytest.mark.parametrize("operation", ["in_", "not_in"])
@pytest.mark.parametrize("left_value", [Decimal("1.25"), None])
def test_membership_with_null_preserves_unknown(
    connection: Connection,
    operation: str,
    left_value: Decimal | None,
) -> None:
    left = literal(left_value, Fixed(2))
    different = literal(Decimal("2.000"), Fixed(3))

    assert (
        connection.scalar(select(getattr(left, operation)([different, None]))) is None
    )


@pytest.mark.parametrize("precisions", [(2, 3), (3, 2)])
@pytest.mark.parametrize(
    ("left_value", "right_value", "operation", "expected"),
    [
        (Decimal(1), Decimal(1), "is_distinct_from", False),
        (Decimal(1), Decimal(1), "is_not_distinct_from", True),
        (Decimal(1), Decimal(2), "is_distinct_from", True),
        (Decimal(1), Decimal(2), "is_not_distinct_from", False),
        (None, Decimal(1), "is_distinct_from", True),
        (None, Decimal(1), "is_not_distinct_from", False),
        (None, None, "is_distinct_from", False),
        (None, None, "is_not_distinct_from", True),
    ],
)
def test_identity_aligns_precisions(
    connection: Connection,
    precisions: tuple[int, int],
    left_value: Decimal | None,
    right_value: Decimal | None,
    operation: str,
    expected: bool,
) -> None:
    left = literal(left_value, Fixed(precisions[0]))
    right = literal(right_value, Fixed(precisions[1]))

    result = connection.scalar(select(getattr(left, operation)(right)))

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
