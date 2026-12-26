from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import Numeric, false, func, literal, select, union_all

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import _AverageResult
from tests.types.fixed.helpers import (
    python_operation,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection, Engine

OPERATORS = [
    func.sum,
    func.min,
    func.max,
    func.avg,
]


@pytest.mark.parametrize("operation", OPERATORS)
@pytest.mark.parametrize(
    "amounts",
    [
        (Decimal("2.400"), Decimal("2.401")),
        (Decimal("-2.400"), Decimal("1.200")),
        (Decimal("0.000"), Decimal("0.000")),
    ],
)
def test_fixed_aggregate_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    amounts: tuple[Decimal, Decimal],
) -> None:
    values = union_all(
        *(select(literal(amount, Fixed(3)).label("value")) for amount in amounts),
    ).subquery()
    aggregate = operation(values.c.value)
    expected = python_operation(operation)(amounts)

    result = connection.scalar(select(aggregate))

    assert result == expected


def test_fixed_average_empty_returns_none(connection: Connection) -> None:
    value = literal(Decimal("2.4"), Fixed(3))

    result = connection.scalar(select(func.avg(value)).where(false()))

    assert result is None


def test_fixed_average_explicit_type_uses_unscaled_result(
    connection: Connection,
) -> None:
    value = literal(Decimal("2.4"), Fixed(3))

    result = connection.scalar(select(func.avg(value, type_=Numeric())))

    assert result == Decimal(2400)


@pytest.mark.parametrize("value", ["invalid", object(), []])
def test_fixed_average_rejects_non_numeric_result(
    engine: Engine,
    value: object,
) -> None:
    with pytest.raises(TypeError, match="Fixed average must be numeric"):
        _AverageResult(3).process_result_value(value, engine.dialect)


@pytest.mark.parametrize("value", [Decimal("Infinity"), Decimal("-Infinity")])
def test_fixed_average_preserves_infinity(engine: Engine, value: Decimal) -> None:
    result = _AverageResult(3).process_result_value(value, engine.dialect)

    assert result == value


def test_fixed_average_preserves_nan(engine: Engine) -> None:
    result = _AverageResult(3).process_result_value(Decimal("NaN"), engine.dialect)

    assert result is not None
    assert result.is_nan()
