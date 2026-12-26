from __future__ import annotations

import operator as op
from decimal import ROUND_DOWN, Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import fixed_divide, fixed_multiply

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from sqlalchemy_kit.types.fixed import FixedOperand

LEFT_VALUES = [
    Decimal("2.345_678"),
    Decimal(2),
    Decimal(),
    Decimal("-2.345_678"),
]
RIGHT_VALUES = [
    *LEFT_VALUES,
    2,
    -2,
    "-1.345_678",
    "1.345_678",
]
RIGHT_PRECISIONS = [None, 2, 3, 4]

ABS = func.abs
SUM = func.sum
MIN = func.min
MAX = func.max
AVG = func.avg
AGGREGATORS = [
    SUM,
    MIN,
    MAX,
    pytest.param(AVG, marks=pytest.mark.xfail),
]


def truncate(value: Decimal, precision: int) -> Decimal:
    """Truncate a decimal toward zero at the requested precision.

    Returns:
        The decimal at the requested precision.
    """
    return value.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_DOWN)


def prepare_right(
    value: int | Decimal | str,
    precision: int | None,
    *,
    scalar_precision: int | None = None,
) -> tuple[FixedOperand, Decimal]:
    """Prepare matching SQL and Python right operands.

    Returns:
        The SQL operand and the decimal value after applicable truncation.
    """
    python_value = Decimal(value)
    if precision is None:
        if scalar_precision is not None:
            python_value = truncate(python_value, scalar_precision)
        return value, python_value
    expression = literal(python_value, Fixed(precision))
    python_value = truncate(python_value, precision)
    return expression, python_value


def _average(values: Sequence[Decimal]) -> Decimal:
    """Calculate the mean of a nonempty sequence of decimal values.

    Returns:
        The arithmetic mean.
    """
    return sum(values, Decimal()) / len(values)


def python_operation(operation: Callable[..., Any]) -> Callable[..., Any]:
    """Find the Python equivalent of a SQL arithmetic or aggregate operation.

    Returns:
        The matching Python callable, or the original callable if already suitable.
    """
    equivalents: tuple[tuple[object, Callable[..., Any]], ...] = (
        (ABS, op.abs),
        (fixed_multiply, op.mul),
        (fixed_divide, Decimal.__truediv__),
        (SUM, sum),
        (MIN, min),
        (MAX, max),
        (AVG, _average),
    )
    for sql_operation, python_equivalent in equivalents:
        if operation is sql_operation:
            return python_equivalent
    return operation
