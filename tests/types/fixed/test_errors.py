from __future__ import annotations

import operator
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Integer, column, func
from sqlalchemy.dialects.sqlite import dialect
from sqlalchemy.types import NullType

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import (
    _AverageResult,
    _check_type,
    _Comparator,
    _fixed_operands,
)


@pytest.mark.parametrize("value", [True, 1.5, object()])
def test_scalar_rejects_unsupported_types(value: object) -> None:
    with pytest.raises(TypeError, match="scalar must be"):
        _check_type(value)


@pytest.mark.parametrize("value", [Decimal("NaN"), Decimal("Infinity")])
def test_arithmetic_rejects_nonfinite_scalar(value: Decimal) -> None:
    with pytest.raises(ValueError, match="scalar must be finite"):
        _fixed_operands(column("value", Fixed()), value)


def test_arithmetic_rejects_nonfixed_left_column() -> None:
    with pytest.raises(TypeError, match="both operands must have Fixed types"):
        _fixed_operands(column("value"), 1)


def test_arithmetic_rejects_nonfixed_right_column() -> None:
    with pytest.raises(TypeError, match="both operands must have Fixed types"):
        _fixed_operands(column("value", Fixed()), column("other", Integer()))


@pytest.mark.parametrize("value", [2**63, -(2**63) - 1, Decimal("1e-19")])
def test_arithmetic_rejects_out_of_range_scalar(value: int | Decimal) -> None:
    with pytest.raises(OverflowError, match="signed 64-bit"):
        _fixed_operands(column("value", Fixed()), value)


def test_arithmetic_rejects_out_of_range_column_scale() -> None:
    with pytest.raises(OverflowError, match="signed 64-bit"):
        _fixed_operands(column("value", Fixed()), column("other", Fixed(19)))


def test_result_rejects_nonnumeric_value() -> None:
    with pytest.raises(TypeError, match="Fixed result must be an integer"):
        Fixed().process_result_value("invalid", dialect())


def test_average_accepts_null_result() -> None:
    result = _AverageResult(2).process_result_value(None, dialect())

    assert result is None


def test_average_rejects_nonnumeric_result() -> None:
    with pytest.raises(TypeError, match="Fixed average must be numeric"):
        _AverageResult(2).process_result_value("invalid", dialect())


def test_average_preserves_nonfinite_result() -> None:
    result = _AverageResult(2).process_result_value(float("inf"), dialect())

    assert result == Decimal("Infinity")


def test_average_respects_explicit_type() -> None:
    result = func.avg(column("value", Fixed()), type_=Integer())

    assert isinstance(result.type, Integer)


def test_average_preserves_default_nonfixed_type() -> None:
    result = func.avg(column("value", Integer()))

    assert isinstance(result.type, NullType)


def test_absolute_respects_explicit_type() -> None:
    result = func.abs(column("value", Fixed()), type_=Integer())

    assert isinstance(result.type, Integer)


def test_absolute_preserves_default_nonfixed_type() -> None:
    result = func.abs(column("value", Integer()))

    assert isinstance(result.type, NullType)


def test_python_unary_plus_and_absolute_are_not_supported() -> None:
    value: Any = column("value", Fixed())

    assert operator.pos not in Fixed.SUPPORTED_OPERATIONS
    assert operator.abs not in Fixed.SUPPORTED_OPERATIONS
    with pytest.raises(TypeError):
        operator.pos(value)
    with pytest.raises(TypeError):
        operator.abs(value)


def test_membership_with_same_precision_values() -> None:
    value = column("value", Fixed(2))

    result = value.in_([Decimal("1.25")])

    assert " IN " in str(result)


def test_other_unary_operator_uses_default_comparator() -> None:
    value = column("value", Fixed())
    comparator = _Comparator(value)

    result = comparator._unary(operator.inv)

    assert result is not None
