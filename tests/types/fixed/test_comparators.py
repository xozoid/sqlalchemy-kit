from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import insert, literal, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit.types import Fixed, NormalizeOnRead
from sqlalchemy_kit.types.fixed import _OP_COMPARATORS
from tests.types.fixed.helpers import (
    prepare_right,
    truncate,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection


def test_fixed_expression_is_itself() -> None:
    value = literal(1, Fixed(3))
    same_value = value

    assert value is same_value


def test_fixed_expression_is_not_a_different_expression() -> None:
    value = literal(1, Fixed(3))
    different_value = literal(1, Fixed(3))

    assert value is not different_value


@pytest.mark.parametrize("operation", _OP_COMPARATORS)
def test_fixed_comparison_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    left: Decimal,
    right: int | Decimal | str,
    right_precision: int | None,
) -> None:
    value = literal(left, Fixed(3))
    sql_right, python_right = prepare_right(right, right_precision, scalar_precision=3)
    expected = operation(truncate(left, 3), python_right)

    result = connection.scalar(select(operation(value, sql_right)))

    assert result == expected


@pytest.mark.parametrize("right", ["-1.25", -1, Decimal("-1.25")])
def test_fixed_comparison_binds_scalar(
    connection: Connection,
    right: int | Decimal | str,
) -> None:
    value = literal(Decimal(2), Fixed(3))

    result = connection.scalar(select(value > right))

    assert result is True


class _Base(DeclarativeBase):
    pass


class _ComparisonValues(NormalizeOnRead, _Base):
    __tablename__ = "fixed_comparison_values"
    id: Mapped[int] = mapped_column(primary_key=True)
    low: Mapped[Decimal] = mapped_column(Fixed(3))
    high: Mapped[Decimal] = mapped_column(Fixed(6))


@pytest.fixture
def low_high(
    connection: Connection,
    left: Decimal,
    right: int | Decimal | str,
) -> tuple[Decimal, Decimal]:
    """Store the values and return them at their column precisions.

    Returns:
        The stored low- and high-precision values.
    """
    _Base.metadata.create_all(connection)
    connection.execute(insert(_ComparisonValues), {"id": 1, "low": left, "high": right})
    return truncate(left, 3), truncate(Decimal(right), 6)


@pytest.mark.parametrize("operation", _OP_COMPARATORS)
@pytest.mark.parametrize("low_first", [False, True])
def test_fixed_mapped_columns_compare_across_precisions(
    connection: Connection,
    operation: Callable[..., Any],
    low_high: tuple[Decimal, Decimal],
    low_first: bool,
) -> None:
    python_low, python_high = low_high
    if low_first:
        expected = operation(python_low, python_high)
        stmt = operation(_ComparisonValues.low, _ComparisonValues.high)
    else:
        expected = operation(python_high, python_low)
        stmt = operation(_ComparisonValues.high, _ComparisonValues.low)

    result = connection.scalar(select(stmt))

    assert result == expected
