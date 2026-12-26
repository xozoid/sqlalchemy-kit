from __future__ import annotations

import operator as op
from decimal import ROUND_DOWN, Decimal
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import literal, select
from sqlalchemy.exc import DBAPIError

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import (
    _Column,
    _Element,
    _fixed_operands,
    _Scalar,
)
from tests.types.fixed.helpers import (
    prepare_right,
    python_operation,
    truncate,
)
from tests.types.models import Amount3

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection, Engine


POWER = cast("Callable[..., Any]", op.pow)

OPERATORS_DIVIDE = [
    cast("Callable[..., Any]", op.truediv),
    cast("Callable[..., Any]", op.floordiv),
    op.mod,
]

OPERATORS: list[object] = [
    op.add,
    op.sub,
    op.mul,
    *OPERATORS_DIVIDE,
]
OPERANDS = [
    literal(Decimal("2.400"), Fixed(3)),
    Amount3.value,
]

UNSUPPORTED = [
    cast("Callable[..., Any]", op.pow),
]


@pytest.mark.parametrize("operation", OPERATORS)
@pytest.mark.parametrize("reverse", [False, True])
# NOTE: Happy path test is: does math in Python matches math in SQL?
def test_fixed_scalar_arithmetic_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    left: Decimal,
    right: _Scalar,
    right_precision: int | None,
    reverse: bool,
) -> None:
    value = literal(left, Fixed(3))
    sql_right, python_right = prepare_right(right, right_precision)
    py_op = python_operation(operation)
    python_left = truncate(left, 3)
    if reverse:
        if isinstance(sql_right, str) and operation is op.mod:
            pytest.skip("Python strings intercept the modulo operator")
        if python_left == 0 and operation in OPERATORS_DIVIDE:
            pytest.skip("division by zero is covered separately")
        expected = py_op(python_right, python_left)
        stmt = operation(sql_right, value)
        result_precision = right_precision or 3
    else:
        if python_right == 0 and operation in OPERATORS_DIVIDE:
            pytest.skip("division by zero is covered separately")
        expected = py_op(python_left, python_right)
        stmt = operation(value, sql_right)
        result_precision = 3
    assert isinstance(expected, Decimal)

    result = connection.scalar(select(stmt))

    assert result == truncate(expected, result_precision)


@pytest.mark.parametrize("operation", OPERATORS)
@pytest.mark.parametrize("left", OPERANDS)
@pytest.mark.parametrize(
    ("right", "error", "message"),
    [
        pytest.param(
            literal(1),
            TypeError,
            "both operands must have Fixed types",
            id="non-fixed-column",
        ),
        pytest.param(1.25, TypeError, "scalar must be", id="float"),
        pytest.param(True, TypeError, "scalar must be", id="true"),
        pytest.param(False, TypeError, "scalar must be", id="false"),
        pytest.param(object(), TypeError, "scalar must be", id="object"),
        pytest.param("NaN", ValueError, "scalar must be finite", id="nonfinite"),
        pytest.param(
            "9223372036854775808",
            OverflowError,
            "signed 64-bit",
            id="large-scalar",
        ),
        pytest.param(
            "0.0000000000000000001",
            OverflowError,
            "signed 64-bit",
            id="small-scalar",
        ),
        pytest.param(
            literal(Decimal(1), Fixed(19)),
            OverflowError,
            "signed 64-bit",
            id="large-scale",
        ),
    ],
)
def test_fixed_arithmetic_rejects_invalid_right_operand(
    operation: object,
    left: object,
    right: object,
    error: type[Exception],
    message: str,
) -> None:
    assert callable(operation)
    with pytest.raises(error, match=message):
        operation(left, right)


def test_fixed_arithmetic_rejects_non_fixed_left_operand() -> None:
    left = cast("_Column", literal(1))

    with pytest.raises(TypeError, match="both operands must have Fixed types"):
        _fixed_operands(left, 1)


@pytest.mark.usefixtures("session")
def test_fixed_multiply_mapped_column() -> None:
    Amount3.create(value=Decimal("2.400"))

    result = Amount3.session().scalar(
        select(Amount3.value * literal(Decimal("1.25"), Fixed(2))),
    )

    assert result == Decimal("3.000")


@pytest.mark.parametrize("operation", OPERATORS)
@pytest.mark.parametrize(
    ("left", "right"),
    [
        (None, 2),
        (None, Decimal(2)),
        (Decimal(2), None),
        (None, None),
    ],
)
def test_fixed_arithmetic_null_operand(
    connection: Connection,
    operation: Callable[..., _Element],
    left: Decimal | None,
    right: int | Decimal | None,
) -> None:
    left_expression = literal(left, Fixed(3))
    right_expression = right if isinstance(right, int) else literal(right, Fixed(2))

    result = connection.scalar(select(operation(left_expression, right_expression)))

    assert result is None


@pytest.mark.parametrize("operation", OPERATORS_DIVIDE)
def test_fixed_divide_by_zero_sqlite(
    engine_sqlite: Engine,
    operation: Callable[..., Any],
) -> None:
    value = literal(Decimal(1), Fixed(3))

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(operation(value, 0)))

    assert result is None


@pytest.mark.parametrize("operation", OPERATORS_DIVIDE)
def test_fixed_divide_by_zero_postgres(
    engine_postgres: Engine,
    operation: Callable[..., Any],
) -> None:
    value = literal(Decimal(1), Fixed(3))

    with engine_postgres.connect() as connection, pytest.raises(DBAPIError):
        connection.scalar(select(operation(value, 0)))


@pytest.mark.parametrize("inner", OPERATORS)
@pytest.mark.parametrize("outer", OPERATORS)
def test_fixed_arithmetic_chains_expressions(
    connection: Connection,
    inner: Callable[..., Any],
    outer: Callable[..., Any],
) -> None:
    left = Decimal("2.400")
    value = literal(left, Fixed(3))
    intermediate = python_operation(inner)(left, Decimal("1.25"))
    intermediate = intermediate.quantize(Decimal("0.001"), rounding=ROUND_DOWN)
    expected = python_operation(outer)(intermediate, Decimal(2))
    expected = expected.quantize(Decimal("0.001"), rounding=ROUND_DOWN)

    result = connection.scalar(select(outer(inner(value, "1.25"), 2)))

    assert result == expected


@pytest.mark.parametrize("operation", OPERATORS)
def test_fixed_arithmetic_in_comparison(
    connection: Connection,
    operation: Callable[..., Any],
) -> None:
    left = Decimal("2.400")
    value = literal(left, Fixed(3))
    expected = python_operation(operation)(left, Decimal(2))
    expected = expected.quantize(Decimal("0.001"), rounding=ROUND_DOWN)

    result = connection.scalar(select(operation(value, 2) == expected))

    assert result is True


@pytest.mark.parametrize("operation", OPERATORS)
def test_fixed_arithmetic_reduces_scalar_fraction(
    connection: Connection,
    operation: Callable[..., Any],
) -> None:
    left = Decimal("2.400")
    right = "0.50000000000000000000"
    value = literal(left, Fixed(3))
    expected = python_operation(operation)(left, Decimal(right))
    expected = expected.quantize(Decimal("0.001"), rounding=ROUND_DOWN)

    result = connection.scalar(select(operation(value, right)))

    assert result == expected


@pytest.mark.parametrize("operation", OPERATORS)
def test_fixed_arithmetic_rejects_overflowed_result(
    connection: Connection,
    operation: Callable[..., _Element],
) -> None:
    value = literal(Decimal(10_000_000), Fixed(6))
    right = literal(Decimal(10_000_000), Fixed(6))

    with pytest.raises((TypeError, DBAPIError)):
        connection.scalar(select(operation(value, right)))


@pytest.mark.parametrize("operation", OPERATORS)
@pytest.mark.parametrize("right", [3, Decimal("1.25"), "1.25"])
@pytest.mark.usefixtures("session")
def test_fixed_arithmetic_with_mapped_column(
    operation: Callable[..., Any],
    right: int | Decimal | str,
) -> None:
    left = Decimal("2.345")
    Amount3.create(value=left)
    expected = python_operation(operation)(left, Decimal(right))
    expected = expected.quantize(Decimal("0.001"), rounding=ROUND_DOWN)

    result = Amount3.session().scalar(Amount3.with_(operation(Amount3.value, right)))

    assert result == expected


@pytest.mark.parametrize("left", OPERANDS)
@pytest.mark.parametrize("operation", UNSUPPORTED)
def test_fixed_unsupported_binary_arithmetic_raises(
    left: object,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises(NotImplementedError):
        operation(left, 2)


@pytest.mark.parametrize("right", OPERANDS)
@pytest.mark.parametrize("operation", UNSUPPORTED)
def test_fixed_unsupported_reverse_arithmetic_raises(
    right: object,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises(NotImplementedError):
        operation(2, right)
