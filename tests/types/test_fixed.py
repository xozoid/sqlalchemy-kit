from __future__ import annotations

from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Annotated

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
    update,
)
from sqlalchemy.exc import DataError, DBAPIError, StatementError
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import Fixed, fixed_divide, fixed_multiply
from tests.models import Base
from tests.types.models import Amount3

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection, Engine
    from sqlalchemy.sql.elements import ColumnElement


Decimal6 = Annotated[Decimal, mapped_column(Fixed(precision=6))]
Decimal9 = Annotated[Decimal, mapped_column(Fixed(precision=9))]
DecimalCustom = Annotated[Decimal, mapped_column(Fixed(precision=2))]


class Amount6(Base):
    __tablename__ = "sqlalchemy_kit_test_amount6"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[Decimal6 | None]


class Amount9(Base):
    __tablename__ = "sqlalchemy_kit_test_amount9"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[Decimal9 | None]


class AmountDefault(Base):
    __tablename__ = "sqlalchemy_kit_test_amount_default"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[Decimal | None]


class AmountCustom(Base):
    __tablename__ = "sqlalchemy_kit_test_amount_custom"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[DecimalCustom | None]


@pytest.fixture(params=[Amount3, Amount6, Amount9, AmountDefault, AmountCustom])
def decimal_model(
    request: pytest.FixtureRequest,
) -> type[Amount3 | Amount6 | Amount9 | AmountDefault | AmountCustom]:
    return request.param


@pytest.mark.parametrize(
    ("decimal_model", "value", "expected"),
    [
        (AmountDefault, Decimal("1.23456789"), 1234567),
        (AmountCustom, Decimal("-1.239"), -123),
        (Amount3, Decimal("-1.23456789"), -1234),
        (Amount6, Decimal("1.23456789"), 1234567),
        (Amount9, Decimal("-1.2345678999"), -1234567899),
    ],
    indirect=["decimal_model"],
)
@pytest.mark.usefixtures("session")
def test_decimal_stores_scaled_integer(
    decimal_model: type[Amount3 | Amount6 | Amount9 | AmountDefault | AmountCustom],
    value: Decimal,
    expected: int,
) -> None:
    decimal_model.create(value=value)

    result = list(
        col0(
            decimal_model.session(),
            decimal_model.with_(type_coerce(decimal_model.value, BigInteger)),
        ),
    )

    assert result == [expected]


@pytest.mark.parametrize(
    ("decimal_model", "expected"),
    [
        (AmountDefault, Decimal("0.000042")),
        (AmountCustom, Decimal("0.42")),
        (Amount3, Decimal("0.042")),
        (Amount6, Decimal("0.000042")),
        (Amount9, Decimal("0.000000042")),
    ],
    indirect=["decimal_model"],
)
@pytest.mark.usefixtures("session")
def test_decimal_reads_existing_integer(
    decimal_model: type[Amount3 | Amount6 | Amount9 | AmountDefault | AmountCustom],
    expected: Decimal,
) -> None:
    decimal_model.create(value=literal(42, type_=BigInteger))
    decimal_model.session().expunge_all()

    result = decimal_model.one().value

    assert result == expected


@pytest.mark.usefixtures("session")
def test_decimal_reads_null(
    decimal_model: type[Amount3 | Amount6 | Amount9 | AmountDefault | AmountCustom],
) -> None:
    decimal_model.create(value=literal(None, type_=BigInteger))
    decimal_model.session().expunge_all()

    result = decimal_model.one().value

    assert result is None


@pytest.mark.usefixtures("session")
def test_decimal_writes_null(
    decimal_model: type[Amount3 | Amount6 | Amount9 | AmountDefault | AmountCustom],
) -> None:
    decimal_model.create(value=None)

    result = list(
        col0(
            decimal_model.session(),
            decimal_model.with_(type_coerce(decimal_model.value, BigInteger)),
        ),
    )

    assert result == [None]


@pytest.mark.usefixtures("session")
def test_decimal_rejects_overflow(
    decimal_model: type[Amount3 | Amount6 | Amount9 | AmountDefault | AmountCustom],
) -> None:
    with pytest.raises((OverflowError, DataError)):
        decimal_model.create(value=Decimal("1e30"))


@pytest.mark.parametrize("precision", [-1, 0])
def test_configurable_decimal_rejects_nonpositive_precision(precision: int) -> None:
    with pytest.raises(ValueError, match="precision must be positive"):
        Fixed(precision)


@pytest.mark.parametrize(
    ("model", "value", "expected"),
    [
        (AmountDefault, Decimal("0.123456789"), Decimal("0.123456")),
        (AmountCustom, Decimal("-1.239"), Decimal("-1.23")),
        (Amount3, Decimal("-0.0009"), Decimal("0.000")),
        (Amount3, None, None),
    ],
)
def test_decimal_truncates_on_assignment(
    model: type[AmountDefault | AmountCustom | Amount3],
    value: Decimal | None,
    expected: Decimal | None,
) -> None:
    instance = model()

    instance.value = value

    assert instance.value == expected


def test_decimal_truncates_constructor_value() -> None:
    instance = AmountDefault(value=Decimal("0.123456789"))

    assert instance.value == Decimal("0.123456")


def test_decimal_truncates_reassignment() -> None:
    instance = AmountCustom(value=Decimal("1.00"))

    instance.value = Decimal("2.345")

    assert instance.value == Decimal("2.34")


def test_decimal_accepts_minimum_precision() -> None:
    column_type = Fixed(precision=1)

    assert column_type.precision == 1


@pytest.mark.parametrize("precision", [1, 6, 9])
def test_decimal_annotation_map_uses_configured_precision(precision: int) -> None:
    result = Fixed.map(precision=precision)

    assert result[Decimal].precision == precision


def test_decimal_annotation_map_defaults_to_six_places() -> None:
    result = Fixed.map()

    assert result[Decimal].precision == 6


def test_decimal_truncates_on_newly_configured_mapper() -> None:
    class LateAmount(Base):
        __tablename__ = "sqlalchemy_kit_test_late_amount"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[Decimal] = mapped_column(Fixed(precision=3))

    instance = LateAmount(value=Decimal("-1.2349"))

    assert instance.value == Decimal("-1.234")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(Decimal("-1.239"), -123), (Decimal("-0.009"), 0)],
)
def test_decimal_bind_truncates_negative_toward_zero(
    engine: Engine,
    value: Decimal,
    expected: int,
) -> None:
    result = Fixed(precision=2).process_bind_param(value, engine.dialect)

    assert result == expected


@pytest.mark.parametrize("sign", ["", "-"])
def test_decimal_truncates_independently_of_decimal_context(
    engine: Engine,
    sign: str,
) -> None:
    value = Decimal(f"{sign}1.23456799999999999999999999999")
    expected = Decimal(f"{sign}1.234567")
    with localcontext() as context:
        context.prec = 4
        instance = AmountDefault(value=value)
        stored = Fixed().process_bind_param(value, engine.dialect)
        restored = Fixed().process_result_value(stored, engine.dialect)

    assert instance.value == expected
    assert stored == (-1234567 if sign else 1234567)
    assert restored == expected


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize("path", ["assignment", "crud", "native"])
def test_decimal_update_paths(path: str) -> None:
    item = Amount3.create(value=Decimal(1))
    value = Decimal("-2.3459")
    if path == "assignment":
        item.value = value
        Amount3.session().flush()
    elif path == "crud":
        Amount3.update({"value": value}, Amount3.id == item.id)
    else:
        Amount3.session().execute(
            update(Amount3).where(Amount3.id == item.id).values(value=value),
        )
    assert item.value == Decimal("-2.345")
    Amount3.session().expunge_all()
    assert Amount3.one().value == Decimal("-2.345")


def test_decimal_rejects_nonfinite_value() -> None:
    instance = Amount3(value=Decimal("NaN"))
    with pytest.raises(ValueError, match="NaN"):
        _ = instance.value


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
