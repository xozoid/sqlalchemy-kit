"""Integer-backed fixed-point decimal types."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, NamedTuple, cast, override

from sqlalchemy import BigInteger, literal, type_coerce
from sqlalchemy import cast as sql_cast
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect
    from sqlalchemy.sql import SQLColumnExpression
    from sqlalchemy.sql.elements import ColumnElement

DEFAULT_PRECISION = 6


def _scale_and_truncate(value: Decimal, precision: int) -> int:
    if not value.is_finite():
        return int(value)
    sign, digits, exponent = value.as_tuple()
    return int(Decimal((sign, digits, cast("int", exponent) + precision)))


def _from_scaled(value: int, precision: int) -> Decimal:
    sign, digits, _exponent = Decimal(value).as_tuple()
    return Decimal((sign, digits, -precision))


class Fixed(TypeDecorator[Decimal]):
    """Store fixed-point decimals as scaled integers with configurable precision."""

    impl = BigInteger
    cache_ok = True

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
        value: Decimal | None,
        dialect: Dialect,
    ) -> int | None:
        """Scale and truncate a value toward zero.

        Returns:
            The scaled integer, or None.
        """
        return None if value is None else _scale_and_truncate(value, self.precision)

    def normalize(self, value: Decimal) -> Decimal:
        """Return the value at the configured precision.

        Returns:
            The value truncated toward zero.
        """
        return _from_scaled(_scale_and_truncate(value, self.precision), self.precision)

    @override
    def process_result_value(
        self,
        value: int | None,
        dialect: Dialect,
    ) -> Decimal | None:
        """Convert a scaled integer back to a decimal.

        Returns:
            The decimal value, or None.
        """
        return None if value is None else _from_scaled(value, self.precision)


class _FixedOperands(NamedTuple):
    """Prepared operands for fixed-point SQL arithmetic."""

    left_type: Fixed
    right_value: ColumnElement[int]
    factor: int


def fixed_multiply(
    left: SQLColumnExpression[Decimal | None],
    right: SQLColumnExpression[Decimal | None] | int | Decimal | str,
) -> ColumnElement[Decimal | None]:
    """Multiply fixed-point expressions, retaining the left operand's precision.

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
    left: SQLColumnExpression[Decimal | None],
    right: SQLColumnExpression[Decimal | None] | int | Decimal | str,
) -> ColumnElement[Decimal | None]:
    """Divide fixed-point expressions, retaining the left operand's precision.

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
    left: SQLColumnExpression[Decimal | None],
    right: SQLColumnExpression[Decimal | None] | int | Decimal | str,
) -> _FixedOperands:
    left_type = sql_cast(left, BigInteger()).clause.type
    if not isinstance(left_type, Fixed):
        msg = "both operands must have Fixed types"
        raise TypeError(msg)
    if not isinstance(right, (int, Decimal, str)):
        right_value = sql_cast(right, BigInteger())
        right_type = right_value.clause.type
        if not isinstance(right_type, Fixed):
            msg = "both operands must have Fixed types"
            raise TypeError(msg)
        return _FixedOperands(left_type, right_value, right_type.factor)

    value = Decimal(right)
    if not value.is_finite():
        msg = "scalar must be finite"
        raise ValueError(msg)
    if value == int(value):
        return _FixedOperands(left_type, literal(int(value), BigInteger()), 1)
    exponent = cast("int", value.as_tuple().exponent)
    right_type = Fixed(max(1, -exponent))
    right_value = sql_cast(literal(value, right_type), BigInteger())
    return _FixedOperands(left_type, right_value, right_type.factor)
