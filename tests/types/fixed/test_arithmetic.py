from __future__ import annotations

import operator as op
from decimal import ROUND_DOWN, Decimal
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import literal, select
from sqlalchemy.exc import DBAPIError

from sqlalchemy_kit.types import Fixed, fixed_divide, fixed_multiply
from tests.types.fixed.helpers import (
    prepare_right,
    python_operation,
    truncate,
)
from tests.types.models import Amount3

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection, Engine
    from sqlalchemy.sql.elements import ColumnElement


TRUE_DIVIDE = cast("Callable[..., Any]", op.truediv)
FLOOR_DIVIDE = cast("Callable[..., Any]", op.floordiv)
POWER = cast("Callable[..., Any]", op.pow)

OPERATORS: list[object] = [
    pytest.param(op.add, marks=pytest.mark.xfail),
    pytest.param(op.sub, marks=pytest.mark.xfail),
    op.mul,
    TRUE_DIVIDE,
    fixed_divide,
    fixed_multiply,
]

OPERANDS = [
    literal(Decimal("2.400"), Fixed(3)),
    Amount3.value,
]

UNSUPPORTED_BINARY = [
    pytest.param(FLOOR_DIVIDE, marks=pytest.mark.xfail),
    pytest.param(op.mod, marks=pytest.mark.xfail),
    pytest.param(POWER, marks=pytest.mark.xfail),
]
UNSUPPORTED_UNARY = [
    pytest.param(op.neg, marks=pytest.mark.xfail),
    pytest.param(op.pos, marks=pytest.mark.xfail),
    pytest.param(op.abs, marks=pytest.mark.xfail),
]


@pytest.mark.parametrize("operation", OPERATORS)
# NOTE: Happy path test is: does math in Python matches math in SQL?
def test_fixed_scalar_arithmetic_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    left: Decimal,
    right: int | Decimal | str,
    right_precision: int | None,
) -> None:
    value = literal(left, Fixed(3))
    sql_right, python_right = prepare_right(right, right_precision)
    if python_right == 0 and operation in {TRUE_DIVIDE, fixed_divide}:
        pytest.skip("division by zero is covered separately")
    expected = python_operation(operation)(truncate(left, 3), python_right)
    assert isinstance(expected, Decimal)

    result = connection.scalar(select(operation(value, sql_right)))

    assert result == expected.quantize(Decimal("0.001"), rounding=ROUND_DOWN)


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


@pytest.mark.usefixtures("session")
def test_fixed_multiply_mapped_column() -> None:
    Amount3.create(value=Decimal("2.400"))

    result = Amount3.session().scalar(
        select(fixed_multiply(Amount3.value, literal(Decimal("1.25"), Fixed(2)))),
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
    operation: Callable[..., ColumnElement[Decimal | None]],
    left: Decimal | None,
    right: int | Decimal | None,
) -> None:
    left_expression = literal(left, Fixed(3))
    right_expression = right if isinstance(right, int) else literal(right, Fixed(2))

    result = connection.scalar(select(operation(left_expression, right_expression)))

    assert result is None


def test_fixed_divide_by_zero_sqlite(engine_sqlite: Engine) -> None:
    value = literal(Decimal(1), Fixed(3))

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(fixed_divide(value, 0)))

    assert result is None


def test_fixed_divide_by_zero_postgres(engine_postgres: Engine) -> None:
    value = literal(Decimal(1), Fixed(3))

    with engine_postgres.connect() as connection, pytest.raises(DBAPIError):
        connection.scalar(select(fixed_divide(value, 0)))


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


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
def test_fixed_arithmetic_rejects_non_fixed_left(operation: object) -> None:
    assert callable(operation)
    with pytest.raises(TypeError, match="both operands"):
        operation(literal(1), 2)


@pytest.mark.parametrize("operation", OPERATORS)
def test_fixed_arithmetic_rejects_overflowed_result(
    connection: Connection,
    operation: Callable[..., ColumnElement[Decimal | None]],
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
@pytest.mark.parametrize("operation", UNSUPPORTED_BINARY)
def test_fixed_unsupported_binary_arithmetic_raises(
    left: object,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises(NotImplementedError):
        operation(left, 2)


@pytest.mark.parametrize("right", OPERANDS)
@pytest.mark.parametrize("operation", UNSUPPORTED_BINARY)
def test_fixed_unsupported_reverse_arithmetic_raises(
    right: object,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises(NotImplementedError):
        operation(2, right)


@pytest.mark.parametrize("value", OPERANDS)
@pytest.mark.parametrize("operation", UNSUPPORTED_UNARY)
def test_fixed_unsupported_unary_arithmetic_raises(
    value: object,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises(NotImplementedError):
        operation(value)
