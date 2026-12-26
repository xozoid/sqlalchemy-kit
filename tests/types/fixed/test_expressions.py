from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import (
    BigInteger,
    Numeric,
    cast,
    func,
    literal,
    select,
    type_coerce,
    union_all,
)
from sqlalchemy.exc import StatementError

from sqlalchemy_kit.types import Fixed

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection


def test_fixed_sql_multiplication_returns_scaled_integer(
    connection: Connection,
) -> None:
    left = literal(Decimal(2), type_=Fixed(precision=3))
    right = literal(Decimal(3), type_=Fixed(precision=3))

    result = connection.scalar(select(cast(left * right, BigInteger)))

    assert result == 6_000


def test_fixed_sql_comparison_requires_matching_precision(
    connection: Connection,
) -> None:
    left = literal(Decimal("1.2"), type_=Fixed(precision=3))
    right = literal(Decimal("1.2"), type_=Fixed(precision=2))

    result = connection.scalar(select(left == right))

    assert result is False


def test_fixed_sql_addition_returns_scaled_integer(connection: Connection) -> None:
    value = literal(Decimal("2.4"), type_=Fixed(precision=3))

    result = connection.scalar(select(value + Decimal("1.2")))

    assert result == 3600


def test_fixed_sql_addition_can_restore_decimal_type(connection: Connection) -> None:
    value = literal(Decimal("2.4"), type_=Fixed(precision=3))

    result = connection.scalar(select(type_coerce(value + Decimal("1.2"), Fixed(3))))

    assert result == Decimal("3.600")


def test_fixed_sql_integer_operand_fails_binding(connection: Connection) -> None:
    value = literal(Decimal("2.4"), type_=Fixed(precision=3))

    with pytest.raises(StatementError, match="is_finite"):
        connection.scalar(select(value + 1))


def test_fixed_sql_multiplication_by_raw_integer(connection: Connection) -> None:
    value = literal(Decimal("2.4"), type_=Fixed(precision=3))
    multiplier = literal(2, type_=BigInteger())

    result = connection.scalar(
        select(type_coerce(cast(value, BigInteger) * multiplier, Fixed(3))),
    )

    assert result == Decimal("4.800")


def test_fixed_sql_division_by_decimal_returns_unscaled_ratio(
    connection: Connection,
) -> None:
    value = literal(Decimal("2.4"), type_=Fixed(precision=3))

    result = connection.scalar(select(value / Decimal("1.2")))

    assert result == Decimal(2)


def test_fixed_sql_sum_preserves_fixed_type(connection: Connection) -> None:
    value = literal(Decimal("2.4"), type_=Fixed(precision=3))

    result = connection.scalar(select(func.sum(value)))

    assert result == Decimal("2.400")


def test_fixed_sql_average_numeric_returns_scaled_value(connection: Connection) -> None:
    values = union_all(
        select(literal(Decimal("2.400"), type_=Fixed(3)).label("value")),
        select(literal(Decimal("2.401"), type_=Fixed(3)).label("value")),
    ).subquery()

    result = connection.scalar(select(func.avg(values.c.value, type_=Numeric())))

    assert result == Decimal("2400.5")
