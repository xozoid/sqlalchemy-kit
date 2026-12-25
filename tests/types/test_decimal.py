from __future__ import annotations

from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Annotated

import pytest
from sqlalchemy import BigInteger, literal, type_coerce, update
from sqlalchemy.exc import DataError
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import Decimal as SQLDecimal
from tests.models import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


Decimal3 = Annotated[Decimal, mapped_column(SQLDecimal(precision=3))]
Decimal6 = Annotated[Decimal, mapped_column(SQLDecimal(precision=6))]
Decimal9 = Annotated[Decimal, mapped_column(SQLDecimal(precision=9))]
DecimalCustom = Annotated[Decimal, mapped_column(SQLDecimal(precision=2))]


class Amount3(Base):
    __tablename__ = "sqlalchemy_kit_test_amount3"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[Decimal3 | None]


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
        SQLDecimal(precision)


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
    column_type = SQLDecimal(precision=1)

    assert column_type.precision == 1


@pytest.mark.parametrize("precision", [1, 6, 9])
def test_decimal_annotation_map_uses_configured_precision(precision: int) -> None:
    result = SQLDecimal.map(precision=precision)

    assert result[Decimal].precision == precision


def test_decimal_annotation_map_defaults_to_six_places() -> None:
    result = SQLDecimal.map()

    assert result[Decimal].precision == 6


def test_decimal_truncates_on_newly_configured_mapper() -> None:
    class LateAmount(Base):
        __tablename__ = "sqlalchemy_kit_test_late_amount"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[Decimal] = mapped_column(SQLDecimal(precision=3))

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
    result = SQLDecimal(precision=2).process_bind_param(value, engine.dialect)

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
        stored = SQLDecimal().process_bind_param(value, engine.dialect)
        restored = SQLDecimal().process_result_value(stored, engine.dialect)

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
