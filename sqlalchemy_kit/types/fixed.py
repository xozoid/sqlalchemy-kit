"""Integer-backed fixed-point decimal types."""

from __future__ import annotations

from decimal import Decimal
from math import gcd
from operator import eq, ge, gt, le, lt, ne
from typing import TYPE_CHECKING, Any, NamedTuple, cast, override

from sqlalchemy import BigInteger, literal, type_coerce
from sqlalchemy import cast as sql_cast
from sqlalchemy.sql import SQLColumnExpression
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.types import TypeDecorator
from sqlalchemy.util import memoized_property

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect

DEFAULT_PRECISION = 6
_BIGINT_MIN = -(2**63)
_BIGINT_MAX = 2**63 - 1

type FixedColumn = SQLColumnExpression[Decimal | None]
type FixedScalar = int | Decimal | str
type FixedOperand = FixedColumn | FixedScalar


def _check_type(value: object) -> FixedScalar:
    if not isinstance(value, bool) and isinstance(value, (int, Decimal, str)):
        return value
    msg = "scalar must be an integer, Decimal, or decimal string"
    raise TypeError(msg)


def _scale_and_truncate(value: Decimal, precision: int) -> int:
    if not value.is_finite():
        return int(value)
    sign, digits, exponent = value.as_tuple()
    return int(Decimal((sign, digits, cast("int", exponent) + precision)))


def _from_scaled(value: int, precision: int) -> Decimal:
    sign, digits, _exponent = Decimal(value).as_tuple()
    return Decimal((sign, digits, -precision))


class Fixed(TypeDecorator[Decimal]):
    """Store fixed-point decimals as scaled integers with configurable precision.

    Comparisons across precisions scale integers and must fit in signed 64-bit range.
    """

    impl = BigInteger
    cache_ok = True

    class Comparator(TypeDecorator.Comparator[Decimal], BigInteger.Comparator[Decimal]):
        """Apply fixed-point scaling to SQL arithmetic operators."""

        @override
        def operate(self, op: Any, *others: Any, **kwargs: Any) -> Any:
            if op not in {eq, ne, lt, le, gt, ge} or len(others) != 1:
                return super().operate(op, *others, **kwargs)

            right_column = others[0]
            if not isinstance(right_column, ColumnElement):
                return super().operate(op, *others, **kwargs)

            right_column = cast("ColumnElement[Any]", right_column)
            left_type = self.expr.type
            right_type = right_column.type
            if (
                not isinstance(left_type, Fixed)
                or not isinstance(right_type, Fixed)
                or left_type.precision == right_type.precision
            ):
                return super().operate(op, *others, **kwargs)

            left = sql_cast(self.expr, BigInteger())
            right = sql_cast(right_column, BigInteger())
            if left_type.precision < right_type.precision:
                left *= right_type.factor // left_type.factor
            else:
                right *= left_type.factor // right_type.factor
            return op(left, right, **kwargs)

        @override
        def __mul__(self, other: Any) -> ColumnElement[Decimal | None]:
            return fixed_multiply(
                self.expr,
                other,
            )

        @override
        def __truediv__(self, other: Any) -> ColumnElement[Decimal | None]:
            return fixed_divide(
                self.expr,
                other,
            )

    @memoized_property
    @override
    def comparator_factory(self) -> type[Comparator]:
        """Return the comparator for fixed-point SQL expressions."""
        return self.Comparator

    def __init__(self, precision: int = DEFAULT_PRECISION) -> None:
        """Set the number of fractional decimal places.

        Raises:
            ValueError: If precision is not positive.
        """
        if precision <= 0:
            msg = "precision must be positive"
            raise ValueError(msg)
        self.precision = precision
        self.factor = 10**precision
        super().__init__()

    @staticmethod
    def map(*, precision: int = DEFAULT_PRECISION) -> dict[type[Decimal], Fixed]:
        """Build an annotation map for Python decimals.

        Returns:
            A mapping to the configured fixed-point type.
        """
        return {Decimal: Fixed(precision=precision)}

    @override
    def process_bind_param(
        self,
        value: FixedScalar | None,
        dialect: Dialect,
    ) -> int | None:
        """Scale and truncate a decimal, integer, or decimal string toward zero.

        Returns:
            The scaled integer, or None.
        """
        return (
            None
            if value is None
            else _scale_and_truncate(Decimal(_check_type(value)), self.precision)
        )

    def normalize(self, value: Decimal) -> Decimal:
        """Return the value at the configured precision.

        Returns:
            The value truncated toward zero.
        """
        return _from_scaled(_scale_and_truncate(value, self.precision), self.precision)

    @override
    def process_result_value(
        self,
        value: object,
        dialect: Dialect,
    ) -> Decimal | None:
        """Convert a scaled integer back to a decimal.

        Returns:
            The decimal value, or None.

        Raises:
            TypeError: If the database returns a non-integer numeric type.
        """
        if value is None:
            return None
        if not isinstance(value, (int, Decimal)):
            msg = "Fixed result must be an integer; SQL arithmetic may have overflowed"
            raise TypeError(msg)
        return _from_scaled(int(value), self.precision)


class _FixedOperands(NamedTuple):
    """Prepared operands for fixed-point SQL arithmetic."""

    left_type: Fixed
    right_value: ColumnElement[int]
    factor: int


def fixed_multiply(
    left: FixedColumn,
    right: FixedOperand,
) -> ColumnElement[Decimal | None]:
    """Multiply fixed-point expressions at the left operand's precision.

    Intermediate integer arithmetic must fit in a signed 64-bit integer.

    Returns:
        A fixed-point expression truncated toward zero.
    """
    operands = _fixed_operands(left, right)
    product = sql_cast(left, BigInteger()) * operands.right_value
    if operands.factor == 1:
        return type_coerce(product, operands.left_type)
    # Integer division avoids SQLAlchemy's true-division conversion to numeric.
    scaled = product.op("/")(literal(operands.factor, BigInteger()))
    return type_coerce(scaled, operands.left_type)


def fixed_divide(
    left: FixedColumn,
    right: FixedOperand,
) -> ColumnElement[Decimal | None]:
    """Divide fixed-point expressions at the left operand's precision.

    Intermediate integer arithmetic must fit in a signed 64-bit integer. Division
    by zero follows the database's behavior.

    Returns:
        A fixed-point expression truncated toward zero.
    """
    operands = _fixed_operands(left, right)
    numerator = sql_cast(left, BigInteger())
    if operands.factor != 1:
        numerator *= literal(operands.factor, BigInteger())
    scaled = numerator.op("/")(operands.right_value)
    return type_coerce(scaled, operands.left_type)


def _fixed_operands(
    left: FixedColumn,
    right: FixedOperand,
) -> _FixedOperands:
    left_type = sql_cast(left, BigInteger()).clause.type
    if not isinstance(left_type, Fixed):
        msg = "both operands must have Fixed types"
        raise TypeError(msg)
    if isinstance(right, SQLColumnExpression):
        right_value = sql_cast(right, BigInteger())
        right_type = right_value.clause.type
        if not isinstance(right_type, Fixed):
            msg = "both operands must have Fixed types"
            raise TypeError(msg)
        _check_bigint(right_type.factor)
        return _FixedOperands(left_type, right_value, right_type.factor)

    value = Decimal(_check_type(right))
    if not value.is_finite():
        msg = "scalar must be finite"
        raise ValueError(msg)
    exponent = cast("int", value.as_tuple().exponent)
    precision = max(0, -exponent)
    numerator = _scale_and_truncate(value, precision)
    factor = 10**precision
    divisor = gcd(numerator, factor)
    numerator //= divisor
    factor //= divisor
    _check_bigint(numerator)
    _check_bigint(factor)
    return _FixedOperands(left_type, literal(numerator, BigInteger()), factor)


def _check_bigint(value: int) -> None:
    if not _BIGINT_MIN <= value <= _BIGINT_MAX:
        msg = "SQL arithmetic operand exceeds the signed 64-bit integer range"
        raise OverflowError(msg)
