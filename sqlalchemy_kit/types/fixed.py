"""Integer-backed fixed-point decimal types."""

from __future__ import annotations

import operator
from decimal import Decimal
from math import gcd
from typing import TYPE_CHECKING, Any, Literal, NamedTuple, cast, overload, override

from sqlalchemy import BigInteger, Boolean, Float, and_, literal, or_, type_coerce
from sqlalchemy import cast as sql_cast
from sqlalchemy.sql import SQLColumnExpression
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.functions import Function, register_function
from sqlalchemy.types import TypeDecorator

from sqlalchemy_kit.types import _base
from sqlalchemy_kit.types._base import BaseType

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect
    from sqlalchemy.sql.operators import OperatorType

DEFAULT_PRECISION = 6
_BIGINT_MIN = -(2**63)
_BIGINT_MAX = 2**63 - 1

type _Nullable = Decimal | None
type _Element = ColumnElement[_Nullable]
type _Column = SQLColumnExpression[_Nullable]
type _Scalar = int | Decimal | str


def _check_type(value: object) -> _Scalar:
    """Accept supported scalar values without accepting boolean integers.

    Returns:
        The validated scalar.

    Raises:
        TypeError: If the value is not a supported scalar.
    """
    if not isinstance(value, bool) and isinstance(value, (int, Decimal, str)):
        return value
    msg = "scalar must be an integer, Decimal, or decimal string"
    raise TypeError(msg)


def _from_scaled(value: int, precision: int) -> Decimal:
    """Convert a scaled integer without using the decimal context.

    Returns:
        The decimal at the requested precision.
    """
    sign, digits, _exponent = Decimal(value).as_tuple()
    return Decimal((sign, digits, -precision))


@overload
def _truncate(
    value: Decimal,
    precision: int,
    *,
    as_decimal: Literal[False] = False,
) -> int: ...


@overload
def _truncate(
    value: Decimal,
    precision: int,
    *,
    as_decimal: Literal[True],
) -> Decimal: ...


def _truncate(
    value: Decimal,
    precision: int,
    *,
    as_decimal: bool = False,
) -> int | Decimal:
    """Truncate toward zero without rounding through the decimal context.

    Returns:
        The scaled integer or the truncated decimal.
    """
    if not value.is_finite():
        return int(value)
    sign, digits, exponent = value.as_tuple()
    scaled = int(Decimal((sign, digits, cast("int", exponent) + precision)))
    return _from_scaled(scaled, precision) if as_decimal else scaled


class _Comparator(_base.BaseComparator[Decimal]):
    """Apply fixed-point scaling to SQL arithmetic operators."""

    @override
    def _compare(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        right_column = _base.column_element(other)
        if right_column is None or not self._different_precision(right_column):
            return super()._compare(op, other, **kwargs)

        left_type = cast("Fixed", self.expr.type)
        right_type = cast("Fixed", right_column.type)
        left = sql_cast(self.expr, BigInteger())
        right = sql_cast(right_column, BigInteger())
        if left_type.precision < right_type.precision:
            left *= right_type.factor // left_type.factor
        else:
            right *= left_type.factor // right_type.factor
        return op(left, right, **kwargs)

    def _different_precision(self, other: object) -> bool:
        right = _base.column_element(other)
        left_type = cast("Fixed", self.expr.type)
        return (
            right is not None
            and isinstance(right.type, Fixed)
            and left_type.precision != right.type.precision
        )

    @override
    def _contains(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        if not isinstance(other, (list, tuple)):
            return super()._contains(op, other, **kwargs)
        values = cast("list[object] | tuple[object, ...]", other)
        if not any(self._different_precision(value) for value in values):
            return super()._contains(op, values, **kwargs)
        result = or_(
            *(
                self._compare(
                    sql_operators.eq,
                    literal(None, type_=self.expr.type) if value is None else value,
                )
                for value in values
            ),
        )
        return (
            type_coerce(~result, Boolean()) if op is sql_operators.not_in_op else result
        )

    @override
    def _range(
        self,
        op: OperatorType,
        lower: object,
        upper: object,
        *,
        symmetric: bool = False,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        if not any(self._different_precision(value) for value in (lower, upper)):
            return super()._range(op, lower, upper, symmetric=symmetric, **kwargs)
        result = and_(
            self._compare(sql_operators.ge, lower),
            self._compare(sql_operators.le, upper),
        )
        if symmetric:
            result = or_(
                result,
                and_(
                    self._compare(sql_operators.ge, upper),
                    self._compare(sql_operators.le, lower),
                ),
            )
        result = type_coerce(result, Boolean())
        return ~result if op is sql_operators.not_between_op else result

    @override
    def _addition(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> _Element:
        subtract = op.__name__ in {"sub", "isub"}
        result = _fixed_add_sub(self.expr, other, subtract=subtract)
        return -result if subtract and reverse else result

    @override
    def _multiplication(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> _Element:
        operands = _fixed_operands(self.expr, other)
        product = sql_cast(self.expr, BigInteger()) * operands.right_value
        if operands.factor == 1:
            return type_coerce(product, operands.left_type)
        # NOTE: SQLAlchemy's true division converts the operands to numeric.
        scaled = product.op("/")(literal(operands.factor, BigInteger()))
        return type_coerce(scaled, operands.left_type)

    @override
    def _division(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> _Element:
        if op.__name__ not in {"mod", "imod"}:
            whole = op.__name__ in {"floordiv", "ifloordiv"}
            if reverse:
                return _fixed_reverse_divide(self.expr, other, whole=whole)
            return _fixed_divide(self.expr, other, whole=whole)

        operands = _fixed_operands(self.expr, other)
        if reverse:
            numerator = operands.right_value * operands.left_type.factor
            divisor = sql_cast(self.expr, BigInteger()) * operands.factor
        else:
            numerator = sql_cast(self.expr, BigInteger()) * literal(
                operands.factor,
                BigInteger(),
            )
            divisor = operands.right_value * literal(
                operands.left_type.factor,
                BigInteger(),
            )
        remainder = numerator.self_group() % divisor.self_group()
        scaled = remainder.self_group().op("/")(literal(operands.factor, BigInteger()))
        return type_coerce(scaled, operands.left_type)

    @override
    def _unary(self, op: OperatorType, **kwargs: object) -> ColumnElement[Any]:
        if op is operator.neg:
            return type_coerce(-sql_cast(self.expr, BigInteger()), self.expr.type)
        return super()._unary(op, **kwargs)


class Fixed(BaseType, TypeDecorator[Decimal]):
    """Store fixed-point decimals as scaled integers with configurable precision.

    Comparisons across precisions and arithmetic scale integers; intermediate values
    must fit in the signed 64-bit range.
    """

    impl = BigInteger
    cache_ok = True
    SUPPORTED_OPERATIONS = (
        *_base.ADDITIONS,
        *_base.MULTIPLICATIONS,
        *_base.DIVISIONS,
        *_base.UNARY,
        *_base.COMPARISONS,
        *_base.AGGREGATION,
        *_base.PYTHON_IDENTITY,
        *_base.IDENTITY,
        *_base.CONTAINS,
        *_base.RANGES,
        *_base.ORDERING,
        *_base.DISTINCT,
    )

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
    @override
    def map(*, precision: int = DEFAULT_PRECISION) -> dict[type[Decimal], Fixed]:
        return {Decimal: Fixed(precision=precision)}

    @override
    def process_bind_param(
        self,
        value: _Scalar | None,
        dialect: Dialect,
    ) -> int | None:
        return (
            None
            if value is None
            else _truncate(Decimal(_check_type(value)), self.precision)
        )

    def normalize(self, value: Decimal) -> Decimal:
        """Return the value at the configured precision.

        Returns:
            The value truncated toward zero.
        """
        return _truncate(value, self.precision, as_decimal=True)

    @override
    def process_result_value(
        self,
        value: object,
        dialect: Dialect,
    ) -> _Nullable:
        if value is None:
            return None
        if not isinstance(value, (int, Decimal)):
            msg = "Fixed result must be an integer; SQL arithmetic may have overflowed"
            raise TypeError(msg)
        return _from_scaled(int(value), self.precision)


class _AverageResult(TypeDecorator[Decimal]):
    """Convert an average of scaled values without truncating fractions."""

    impl = Float
    cache_ok = True

    def __init__(self, precision: int) -> None:
        self.precision = precision
        super().__init__()

    @override
    def process_result_value(self, value: object, dialect: Dialect) -> _Nullable:
        if value is None:
            return None
        if not isinstance(value, (int, float, Decimal)):
            msg = "Fixed average must be numeric"
            raise TypeError(msg)
        result = Decimal(str(value))
        if not result.is_finite():
            return result
        sign, digits, exponent = result.as_tuple()
        return Decimal((sign, digits, cast("int", exponent) - self.precision))


class _Average(Function[Any]):
    """Apply fixed-point scaling to averages when no result type is specified."""

    inherit_cache = True

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__("avg", *cast("Any", args), **cast("Any", kwargs))
        if kwargs.get("type_") is None:
            clauses = list(self.clauses)
            if len(clauses) == 1 and isinstance(clauses[0].type, Fixed):
                self.type = _AverageResult(clauses[0].type.precision)


register_function("avg", _Average)


class _Absolute(Function[Any]):
    """Preserve the fixed-point type for SQL absolute values."""

    inherit_cache = True

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__("abs", *cast("Any", args), **cast("Any", kwargs))
        if kwargs.get("type_") is None:
            clauses = list(self.clauses)
            if len(clauses) == 1 and isinstance(clauses[0].type, Fixed):
                self.type = clauses[0].type


register_function("abs", _Absolute)


class _FixedOperands(NamedTuple):
    """Prepared operands for fixed-point SQL arithmetic."""

    left_type: Fixed
    right_value: ColumnElement[int]
    factor: int


def _fixed_divide(left: _Column, right: object, *, whole: bool) -> _Element:
    """Divide scaled integers, optionally truncating to a whole value.

    Returns:
        The fixed-point SQL expression.
    """
    operands = _fixed_operands(left, right)
    numerator = sql_cast(left, BigInteger())
    if operands.factor != 1:
        numerator *= literal(operands.factor, BigInteger())
    quotient = numerator.op("/")(operands.right_value)
    if whole:
        factor = operands.left_type.factor
        quotient = quotient.self_group().op("/")(literal(factor, BigInteger()))
        quotient = quotient.self_group() * factor
    return type_coerce(quotient, operands.left_type)


def _fixed_reverse_divide(left: _Column, right: object, *, whole: bool) -> _Element:
    """Divide a scalar or column by a fixed-point expression.

    Returns:
        The fixed-point SQL expression.
    """
    operands = _fixed_operands(left, right)
    factor = operands.left_type.factor
    numerator = operands.right_value * literal(factor, BigInteger())
    if not whole:
        numerator *= literal(factor, BigInteger())
    denominator = sql_cast(left, BigInteger()) * literal(operands.factor, BigInteger())
    quotient = numerator.op("/")(denominator.self_group())
    if whole:
        quotient = quotient.self_group() * literal(factor, BigInteger())
    return type_coerce(quotient, operands.left_type)


def _fixed_add_sub(
    left: _Column,
    right: object,
    *,
    subtract: bool,
) -> _Element:
    """Align operand scales before adding or subtracting.

    Returns:
        The fixed-point SQL expression.
    """
    operands = _fixed_operands(left, right)
    left_scaled = sql_cast(left, BigInteger()) * literal(operands.factor, BigInteger())
    right_scaled = operands.right_value * literal(
        operands.left_type.factor,
        BigInteger(),
    )
    numerator = left_scaled - right_scaled if subtract else left_scaled + right_scaled
    scaled = numerator.self_group().op("/")(literal(operands.factor, BigInteger()))
    return type_coerce(scaled, operands.left_type)


def _fixed_operands(
    left: _Column,
    right: object,
) -> _FixedOperands:
    """Prepare a fixed-point column or exact scalar fraction for arithmetic.

    Returns:
        The left type, right integer expression, and right scale.

    Raises:
        TypeError: If a column does not have a Fixed type.
        ValueError: If a scalar is not finite.
    """
    left_type = sql_cast(left, BigInteger()).clause.type
    if not isinstance(left_type, Fixed):
        msg = "both operands must have Fixed types"
        raise TypeError(msg)
    if isinstance(right, SQLColumnExpression):
        right_value = sql_cast(cast("_Column", right), BigInteger())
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
    numerator = _truncate(value, precision)
    factor = 10**precision
    divisor = gcd(numerator, factor)
    numerator //= divisor
    factor //= divisor
    _check_bigint(numerator)
    _check_bigint(factor)
    return _FixedOperands(left_type, literal(numerator, BigInteger()), factor)


def _check_bigint(value: int) -> None:
    """Reject SQL integer operands outside the signed 64-bit range.

    Raises:
        OverflowError: If the value is outside the signed 64-bit range.
    """
    if not _BIGINT_MIN <= value <= _BIGINT_MAX:
        msg = "SQL arithmetic operand exceeds the signed 64-bit integer range"
        raise OverflowError(msg)


_Comparator.register(Fixed)
