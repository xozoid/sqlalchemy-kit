from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import literal, select
from sqlalchemy.exc import DBAPIError

from sqlalchemy_kit.types import Fixed, fixed_divide, fixed_multiply
from tests.types.models import Amount3

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection, Engine
    from sqlalchemy.sql.elements import ColumnElement


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [("2.345", "1.23", "2.884"), ("-2.345", "1.23", "-2.884")],
)
def test_fixed_multiply(
    connection: Connection,
    left: str,
    right: str,
    expected: str,
) -> None:
    a = literal(Decimal(left), Fixed(3))
    b = literal(Decimal(right), Fixed(2))

    result = connection.scalar(select(fixed_multiply(a, b)))

    assert result == Decimal(expected)


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [("1.000", "3.00", "0.333"), ("-1.000", "3.00", "-0.333")],
)
def test_fixed_divide(
    connection: Connection,
    left: str,
    right: str,
    expected: str,
) -> None:
    a = literal(Decimal(left), Fixed(3))
    b = literal(Decimal(right), Fixed(2))

    result = connection.scalar(select(fixed_divide(a, b)))

    assert result == Decimal(expected)


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
def test_fixed_arithmetic_rejects_non_fixed_operands(operation: object) -> None:
    assert callable(operation)
    with pytest.raises(TypeError, match="both operands must have Fixed types"):
        operation(literal(Decimal(1), Fixed(3)), literal(1))


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
def test_fixed_arithmetic_rejects_nonfinite_scalar(operation: object) -> None:
    assert callable(operation)
    with pytest.raises(ValueError, match="scalar must be finite"):
        operation(literal(Decimal(1), Fixed(3)), "NaN")


@pytest.mark.usefixtures("session")
def test_fixed_multiply_mapped_column() -> None:
    Amount3.create(value=Decimal("2.400"))

    result = Amount3.session().scalar(
        select(fixed_multiply(Amount3.value, literal(Decimal("1.25"), Fixed(2)))),
    )

    assert result == Decimal("3.000")


@pytest.mark.parametrize(
    ("right", "expected"),
    [(2, "4.690"), (Decimal("1.2345"), "2.894"), ("-1.25", "-2.931")],
)
def test_fixed_multiply_scalar(
    connection: Connection,
    right: int | Decimal | str,
    expected: str,
) -> None:
    value = literal(Decimal("2.345"), Fixed(3))

    result = connection.scalar(select(fixed_multiply(value, right)))

    assert result == Decimal(expected)


@pytest.mark.parametrize(
    ("right", "expected"),
    [(2, "1.172"), (Decimal("0.25"), "9.380"), ("-1.5", "-1.563")],
)
def test_fixed_divide_scalar(
    connection: Connection,
    right: int | Decimal | str,
    expected: str,
) -> None:
    value = literal(Decimal("2.345"), Fixed(3))

    result = connection.scalar(select(fixed_divide(value, right)))

    assert result == Decimal(expected)


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
def test_fixed_arithmetic_null_operand(
    connection: Connection,
    operation: Callable[..., ColumnElement[Decimal | None]],
) -> None:
    value = literal(None, Fixed(3))

    result = connection.scalar(select(operation(value, 2)))

    assert result is None


def test_fixed_arithmetic_chains_expressions(connection: Connection) -> None:
    value = literal(Decimal("2.400"), Fixed(3))

    result = connection.scalar(select(fixed_divide(fixed_multiply(value, "1.25"), 2)))

    assert result == Decimal("1.500")


def test_fixed_arithmetic_in_comparison(connection: Connection) -> None:
    value = literal(Decimal("2.400"), Fixed(3))

    result = connection.scalar(select(fixed_multiply(value, 2) == Decimal("4.800")))

    assert result is True


def test_fixed_divide_by_zero_sqlite(engine_sqlite: Engine) -> None:
    value = literal(Decimal(1), Fixed(3))

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(fixed_divide(value, 0)))

    assert result is None


def test_fixed_divide_by_zero_postgres(engine_postgres: Engine) -> None:
    value = literal(Decimal(1), Fixed(3))

    with engine_postgres.connect() as connection, pytest.raises(DBAPIError):
        connection.scalar(select(fixed_divide(value, 0)))


def test_fixed_multiply_reduces_scalar_fraction(connection: Connection) -> None:
    value = literal(Decimal("2.400"), Fixed(3))

    result = connection.scalar(select(fixed_multiply(value, "0.50000000000000000000")))

    assert result == Decimal("1.200")


@pytest.mark.parametrize("right", ["9223372036854775808", "0.0000000000000000001"])
def test_fixed_arithmetic_rejects_unrepresentable_scalar(right: str) -> None:
    value = literal(Decimal(1), Fixed(3))

    with pytest.raises(OverflowError, match="signed 64-bit"):
        fixed_multiply(value, right)


def test_fixed_arithmetic_rejects_unrepresentable_scale() -> None:
    left = literal(Decimal(1), Fixed(3))
    right = literal(Decimal(1), Fixed(19))

    with pytest.raises(OverflowError, match="signed 64-bit"):
        fixed_multiply(left, right)


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
def test_fixed_arithmetic_rejects_non_fixed_left(operation: object) -> None:
    assert callable(operation)
    with pytest.raises(TypeError, match="both operands"):
        operation(literal(1), 2)


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
def test_fixed_arithmetic_rejects_overflowed_result(
    connection: Connection,
    operation: Callable[..., ColumnElement[Decimal | None]],
) -> None:
    value = literal(Decimal(10_000_000), Fixed(6))
    right = literal(Decimal(10_000_000), Fixed(6))

    with pytest.raises((TypeError, DBAPIError)):
        connection.scalar(select(operation(value, right)))


@pytest.mark.usefixtures("session")
def test_fixed_operators_with_mapped_column() -> None:
    Amount3.create(value=Decimal("2.345"))

    result = (
        Amount3.session()
        .execute(
            Amount3.with_(Amount3.value * 3, Amount3.value / 2),
        )
        .one()
    )

    assert result == (Decimal("7.035"), Decimal("1.172"))


def test_fixed_operators_with_different_precisions(connection: Connection) -> None:
    left = literal(Decimal("-2.345"), Fixed(3))
    right = literal(Decimal("1.23"), Fixed(2))

    result = connection.execute(
        select(left * right, left / right, (left * 3) / 2),
    ).one()

    assert result == (Decimal("-2.884"), Decimal("-1.906"), Decimal("-3.517"))


@pytest.mark.parametrize(
    ("multiplier", "expected"),
    [(3, "7.035"), (Decimal("1.25"), "2.931"), ("1.25", "2.931")],
)
@pytest.mark.usefixtures("session")
def test_fixed_multiply_operator_scalar(
    multiplier: int | Decimal | str,
    expected: str,
) -> None:
    Amount3.create(value=Decimal("2.345"))

    result = Amount3.session().scalar(Amount3.with_(Amount3.value * multiplier))

    assert result == Decimal(expected)


@pytest.mark.parametrize("multiplier", [1.25, True, False])
def test_fixed_multiply_operator_rejects_float_and_bool(
    multiplier: float | bool,
) -> None:
    with pytest.raises(TypeError, match="scalar must be"):
        _ = Amount3.value * multiplier


@pytest.mark.parametrize("operation", [fixed_multiply, fixed_divide])
@pytest.mark.parametrize("right", [1.25, True, False, object()])
def test_fixed_helpers_reject_invalid_scalar(operation: object, right: object) -> None:
    assert callable(operation)
    with pytest.raises(TypeError, match="scalar must be"):
        operation(literal(Decimal(1), Fixed(3)), right)


@pytest.mark.parametrize("operation", ["__mul__", "__truediv__"])
def test_fixed_operator_rejects_non_fixed_column(operation: str) -> None:
    method = getattr(Amount3.value, operation)
    with pytest.raises(TypeError, match="both operands must have Fixed types"):
        method(literal(1))
