from __future__ import annotations

import operator as op
from decimal import ROUND_DOWN, Decimal
from inspect import isroutine
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, literal

from sqlalchemy_kit.types import Fixed

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from sqlalchemy_kit.types.fixed import _Operand

ALL_OPERATORS = [
    value
    for name, value in vars(op).items()
    if not name.startswith("_") and name != "length_hint" and isroutine(value)
]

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
) -> tuple[_Operand, Decimal]:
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
    equivalents: dict[str, Callable[..., Any]] = {
        "abs": op.abs,
        "sum": sum,
        "min": min,
        "max": max,
        "avg": _average,
    }
    if isinstance(operation, type(func.sum)):
        return equivalents.get(operation().name, operation)
    return operation
