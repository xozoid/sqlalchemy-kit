from __future__ import annotations

import operator
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal, select

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import (
    _OP_ABS,
    _OP_AVG,
    _OP_MAX,
    _OP_MIN,
    _OP_SUM,
    _OP_SUPPORTED,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection


ops: Any = operator

# Each statement assigns its result so augmented assignment can be tested too.
CASES: list[tuple[Any, str, Decimal | bool]] = [
    (operator.add, "result = value + 2", Decimal(3)),
    (operator.sub, "result = value - 2", Decimal(-1)),
    (operator.mul, "result = value * 2", Decimal(2)),
    (ops.truediv, "result = value / 2", Decimal("0.5")),
    (ops.floordiv, "result = value // 2", Decimal(0)),
    (operator.mod, "result = value % 2", Decimal(1)),
    (ops.iadd, "value += 2; result = value", Decimal(3)),
    (ops.isub, "value -= 2; result = value", Decimal(-1)),
    (ops.imul, "value *= 2; result = value", Decimal(2)),
    (ops.itruediv, "value /= 2; result = value", Decimal("0.5")),
    (ops.ifloordiv, "value //= 2; result = value", Decimal(0)),
    (ops.imod, "value %= 2; result = value", Decimal(1)),
    (operator.neg, "result = -value", Decimal(-1)),
    *(
        (vars(operator)[name], statement, expected)
        for name, statement, expected in (
            ("is_none", "result = value is None", False),
            ("is_not_none", "result = value is not None", True),
        )
        if name in vars(operator)
    ),
    (operator.is_, "result = value is same_value", True),
    (operator.is_not, "result = value is not different_value", True),
    (operator.eq, "result = value == 2", False),
    (operator.ne, "result = value != 2", True),
    (operator.lt, "result = value < 2", True),
    (operator.le, "result = value <= 2", True),
    (operator.gt, "result = value > 2", False),
    (operator.ge, "result = value >= 2", False),
    (_OP_ABS, "result = func.abs(value, type_=value.type)", Decimal(1)),
    (_OP_SUM, "result = func.sum(value)", Decimal(1)),
    (_OP_MIN, "result = func.min(value)", Decimal(1)),
    (_OP_MAX, "result = func.max(value)", Decimal(1)),
    (_OP_AVG, "result = func.avg(value)", Decimal(1)),
]


def test_supported_cases_cover_all_operators() -> None:
    assert {operation for operation, _, _ in CASES} == set(_OP_SUPPORTED)


@pytest.mark.parametrize(("operation", "statement", "expected"), CASES)
def test_supported_statement(
    connection: Connection,
    operation: Callable[..., Any],
    statement: str,
    expected: Decimal | bool,
) -> None:
    value = literal(1, Fixed(3))
    namespace: dict[str, Any] = {
        "value": value,
        "same_value": value,
        "different_value": literal(1, Fixed(3)),
        "func": func,
    }

    exec(statement, namespace)  # ruff: ignore[exec]
    result = namespace["result"]
    if not isinstance(result, bool):
        result = connection.scalar(select(result))

    assert result == expected
