from __future__ import annotations

from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Annotated

import pytest
from sqlalchemy import (
    BigInteger,
    literal,
    type_coerce,
    update,
)
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import _truncate
from tests.models import Base
from tests.types.models import Amount

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


@pytest.mark.parametrize(
    ("value", "scaled", "decimal"),
    [
        (Decimal("1.239"), 123, Decimal("1.23")),
        (Decimal("-1.239"), -123, Decimal("-1.23")),
        (Decimal("0.009"), 0, Decimal("0.00")),
    ],
)
def test_truncate_returns_scaled_integer_or_decimal(
    value: Decimal,
    scaled: int,
    decimal: Decimal,
) -> None:
    assert _truncate(value, 2) == scaled
    result = _truncate(value, 2, as_decimal=True)
    assert result.as_tuple() == decimal.as_tuple()


Decimal2 = Annotated[Decimal, mapped_column(Fixed(precision=2))]


class Amount2(Base):
    __tablename__ = "sqlalchemy_kit_test_amount2"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[Decimal2 | None]


@pytest.fixture(params=[Amount, Amount2])
def decimal_model(
    request: pytest.FixtureRequest,
) -> type[Amount | Amount2]:
    """Provide a mapped model with a fixed-point field.

    Returns:
        A model configured with one of the tested precisions.
    """
    return request.param


@pytest.mark.parametrize(
    ("decimal_model", "value", "expected"),
    [
        (Amount2, Decimal("-1.239"), -123),
        (Amount, Decimal("-1.23456789"), -1234),
    ],
    indirect=["decimal_model"],
)
@pytest.mark.usefixtures("session")
def test_decimal_stores_scaled_integer(
    decimal_model: type[Amount | Amount2],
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
        (Amount2, Decimal("0.42")),
        (Amount, Decimal("0.042")),
    ],
    indirect=["decimal_model"],
)
@pytest.mark.usefixtures("session")
def test_decimal_reads_existing_integer(
    decimal_model: type[Amount | Amount2],
    expected: Decimal,
) -> None:
    decimal_model.create(value=literal(42, type_=BigInteger))
    decimal_model.session().expunge_all()

    result = decimal_model.one().value

    assert result == expected


@pytest.mark.usefixtures("session")
def test_decimal_reads_null(
    decimal_model: type[Amount | Amount2],
) -> None:
    decimal_model.create(value=literal(None, type_=BigInteger))
    decimal_model.session().expunge_all()

    result = decimal_model.one().value

    assert result is None


@pytest.mark.usefixtures("session")
def test_decimal_writes_null(
    decimal_model: type[Amount | Amount2],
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
    decimal_model: type[Amount | Amount2],
) -> None:
    with pytest.raises((OverflowError, DataError)):
        decimal_model.create(value=Decimal("1e30"))


@pytest.mark.parametrize(
    ("precision", "value", "stored", "restored"),
    [
        (6, Decimal("1.23456789"), 1234567, Decimal("1.234567")),
        (9, Decimal("-1.2345678999"), -1234567899, Decimal("-1.234567899")),
    ],
)
def test_decimal_storage_at_other_precisions(
    engine: Engine,
    precision: int,
    value: Decimal,
    stored: int,
    restored: Decimal,
) -> None:
    column_type = Fixed(precision)
    assert column_type.process_bind_param(value, engine.dialect) == stored
    assert column_type.process_result_value(stored, engine.dialect) == restored


@pytest.mark.parametrize("precision", [-1, 0])
def test_configurable_decimal_rejects_nonpositive_precision(precision: int) -> None:
    with pytest.raises(ValueError, match="precision must be positive"):
        Fixed(precision)


@pytest.mark.parametrize(
    ("model", "value", "expected"),
    [
        (Amount2, Decimal("-1.239"), Decimal("-1.23")),
        (Amount, Decimal("-0.0009"), Decimal("0.000")),
        (Amount, None, None),
    ],
)
def test_decimal_truncates_on_assignment(
    model: type[Amount | Amount2],
    value: Decimal | None,
    expected: Decimal | None,
) -> None:
    instance = model()

    instance.value = value

    assert instance.value == expected


def test_decimal_truncates_constructor_value() -> None:
    instance = Amount(value=Decimal("0.123456789"))

    assert instance.value == Decimal("0.123")


def test_decimal_truncates_reassignment() -> None:
    instance = Amount2(value=Decimal("1.00"))

    instance.value = Decimal("2.345")

    assert instance.value == Decimal("2.34")


def test_decimal_accepts_minimum_precision() -> None:
    column_type = Fixed(precision=1)

    assert column_type.precision == 1


@pytest.mark.parametrize(
    ("value", "precision", "expected"),
    [
        (Decimal("1.239"), 2, Decimal("1.23")),
        (Decimal("-1.239"), 1, Decimal("-1.2")),
        (Decimal("0.009"), 2, Decimal("0.00")),
    ],
)
def test_normalize_uses_instance_precision(
    value: Decimal,
    precision: int,
    expected: Decimal,
) -> None:
    result = Fixed(precision).normalize(value)

    assert result.as_tuple() == expected.as_tuple()


@pytest.mark.parametrize("precision", [1, 6, 9])
def test_decimal_annotation_map_uses_configured_precision(precision: int) -> None:
    result = Fixed.map(precision=precision)

    assert result[Decimal].precision == precision


def test_decimal_annotation_map_defaults_to_six_places() -> None:
    result = Fixed.map()

    assert result[Decimal].precision == 6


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


@pytest.mark.parametrize(
    "sign",
    [
        pytest.param("+", id="positive"),
        pytest.param("-", id="negative"),
    ],
)
def test_decimal_truncates_independently_of_decimal_context(
    engine: Engine,
    sign: str,
) -> None:
    value = Decimal(f"{sign}1.23456799999999999999999999999")
    expected = Decimal(f"{sign}1.234")
    with localcontext() as context:
        context.prec = 4
        instance = Amount(value=value)
        stored = Fixed(3).process_bind_param(value, engine.dialect)
        restored = Fixed(3).process_result_value(stored, engine.dialect)

    assert instance.value == expected
    assert stored == (-1234 if sign == "-" else 1234)
    assert restored == expected


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize("path", ["assignment", "crud", "native"])
def test_decimal_update_paths(path: str) -> None:
    item = Amount.create(value=Decimal(1))
    value = Decimal("-2.3459")
    if path == "assignment":
        item.value = value
        Amount.session().flush()
    elif path == "crud":
        Amount.update({"value": value}, Amount.id == item.id)
    else:
        Amount.session().execute(
            update(Amount).where(Amount.id == item.id).values(value=value),
        )
    assert item.value == Decimal("-2.345")
    Amount.session().expunge_all()
    assert Amount.one().value == Decimal("-2.345")


def test_decimal_rejects_nonfinite_value() -> None:
    instance = Amount(value=Decimal("NaN"))
    with pytest.raises(ValueError, match="NaN"):
        _ = instance.value
