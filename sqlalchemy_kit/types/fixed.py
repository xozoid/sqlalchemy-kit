"""Integer-backed fixed-point decimal types."""

from __future__ import annotations

import operator
from decimal import Decimal
from math import gcd
from typing import TYPE_CHECKING, Any, NamedTuple, cast, override

from sqlalchemy import BigInteger, Float, func, literal, type_coerce
from sqlalchemy import cast as sql_cast
from sqlalchemy.sql import SQLColumnExpression
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.functions import Function, register_function
from sqlalchemy.types import TypeDecorator
from sqlalchemy.util import memoized_property

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Dialect

DEFAULT_PRECISION = 6
_BIGINT_MIN = -(2**63)
_BIGINT_MAX = 2**63 - 1

type _Nullable = Decimal | None
type _Element = ColumnElement[_Nullable]
type _Column = SQLColumnExpression[_Nullable]
type _Scalar = int | Decimal | str
type _Operand = _Column | _Scalar


def _check_type(value: object) -> _Scalar:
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


type _Callables = tuple[Callable[..., Any], ...]
_operators: Any = operator


_OP_COMPARATORS: _Callables = (
    operator.eq,
    operator.ne,
    operator.lt,
    operator.le,
    operator.gt,
    operator.ge,
)
_OP_ABS = func.abs
_OP_UNARY: _Callables = (
    operator.neg,
    _OP_ABS,
)
_OP_IDENTITY_NONE: _Callables = tuple(
    vars(operator)[name]
    for name in ("is_none", "is_not_none")
    if name in vars(operator)
)
_OP_BINARY_DIV: _Callables = (
    _operators.truediv,
    _operators.floordiv,
    _operators.mod,
)
_OP_BINARY: _Callables = (
    operator.add,
    operator.sub,
    operator.mul,
    *_OP_BINARY_DIV,
)
_OP_SUM = func.sum
_OP_MIN = func.min
_OP_MAX = func.max
_OP_AVG = func.avg
_OP_AGGREGATION: _Callables = (
    _OP_SUM,
    _OP_MIN,
    _OP_MAX,
    _OP_AVG,
)
_OP_SUPPORTED: _Callables = (
    *_OP_BINARY,
    *_OP_UNARY,
    *_OP_COMPARATORS,
    *_OP_AGGREGATION,
    operator.is_,
    operator.is_not,
    sql_operators.is_,
    sql_operators.is_not,
    *_OP_IDENTITY_NONE,
    # Python falls back to the corresponding binary operator for in-place arithmetic.
    _operators.iadd,
    _operators.isub,
    _operators.imul,
    _operators.itruediv,
    _operators.ifloordiv,
    _operators.imod,
)


class _Comparator(TypeDecorator.Comparator[Decimal], BigInteger.Comparator[Decimal]):
    """Apply fixed-point scaling to SQL arithmetic operators."""

    @override
    def operate(self, op: Any, *others: Any, **kwargs: Any) -> Any:
        if op not in _OP_SUPPORTED:
            msg = f"Fixed does not support {op.__name__}"
            raise NotImplementedError(msg)
        if op not in _OP_COMPARATORS or len(others) != 1:
            return super().operate(op, *others, **kwargs)

        right_column = others[0]
        if not isinstance(right_column, ColumnElement):
            clause_element = getattr(right_column, "__clause_element__", None)
            if callable(clause_element):
                right_column = clause_element()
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
    def reverse_operate(self, op: Any, other: Any, **kwargs: Any) -> Any:
        if op not in _OP_SUPPORTED:
            msg = f"Fixed does not support {op.__name__}"
            raise NotImplementedError(msg)
        name = op().name if isinstance(op, type(func.abs)) else op.__name__
        msg = f"Unexpected {name}: reverse operator methods are overridden"
        raise NotImplementedError(msg)

    @override
    def __add__(self, other: Any) -> _Element:
        return _fixed_add_sub(self.expr, other, subtract=False)

    @override
    def __radd__(self, other: Any) -> _Element:
        return self.__add__(other)

    @override
    def __sub__(self, other: Any) -> _Element:
        return _fixed_add_sub(self.expr, other, subtract=True)

    @override
    def __rsub__(self, other: Any) -> _Element:
        return -self.__sub__(other)

    @override
    def __neg__(self) -> _Element:
        return type_coerce(-sql_cast(self.expr, BigInteger()), self.expr.type)

    @override
    def __mul__(self, right: Any) -> _Element:
        left = self.expr
        operands = _fixed_operands(left, right)
        product = sql_cast(left, BigInteger()) * operands.right_value
        if operands.factor == 1:
            return type_coerce(product, operands.left_type)
        # Integer division avoids SQLAlchemy's true-division conversion to numeric.
        scaled = product.op("/")(literal(operands.factor, BigInteger()))
        return type_coerce(scaled, operands.left_type)

    @override
    def __rmul__(self, other: Any) -> _Element:
        return self.__mul__(other)

    @override
    def __truediv__(self, right: Any) -> _Element:
        return _fixed_divide(self.expr, right, whole=False)

    @override
    def __floordiv__(self, right: Any) -> _Element:
        return _fixed_divide(self.expr, right, whole=True)

    @override
    def __rtruediv__(self, other: Any) -> _Element:
        return _fixed_reverse_divide(self.expr, other, whole=False)

    @override
    def __rfloordiv__(self, other: Any) -> _Element:
        return _fixed_reverse_divide(self.expr, other, whole=True)

    @override
    def __mod__(self, right: Any) -> _Element:
        operands = _fixed_operands(self.expr, right)
        left = sql_cast(self.expr, BigInteger()) * literal(
            operands.factor,
            BigInteger(),
        )
        divisor = operands.right_value * literal(
            operands.left_type.factor,
            BigInteger(),
        )
        remainder = left % divisor
        scaled = remainder.self_group().op("/")(literal(operands.factor, BigInteger()))
        return type_coerce(scaled, operands.left_type)

    @override
    def __rmod__(self, other: Any) -> _Element:
        operands = _fixed_operands(self.expr, other)
        numerator = operands.right_value * operands.left_type.factor
        divisor = sql_cast(self.expr, BigInteger()) * operands.factor
        remainder = numerator.self_group() % divisor.self_group()
        scaled = remainder.self_group().op("/")(literal(operands.factor, BigInteger()))
        return type_coerce(scaled, operands.left_type)


class Fixed(TypeDecorator[Decimal]):
    """Store fixed-point decimals as scaled integers with configurable precision.

    Comparisons across precisions and arithmetic scale integers; intermediate values
    must fit in the signed 64-bit range.
    """

    impl = BigInteger
    cache_ok = True

    @memoized_property
    @override
    def comparator_factory(self) -> type[_Comparator]:
        """Return the comparator for fixed-point SQL expressions."""
        return _Comparator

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
        value: _Scalar | None,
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
    ) -> _Nullable:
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


class _FixedOperands(NamedTuple):
    """Prepared operands for fixed-point SQL arithmetic."""

    left_type: Fixed
    right_value: ColumnElement[int]
    factor: int


def _fixed_divide(left: _Column, right: _Operand, *, whole: bool) -> _Element:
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


def _fixed_reverse_divide(left: _Column, right: _Operand, *, whole: bool) -> _Element:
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
    right: _Operand,
    *,
    subtract: bool,
) -> _Element:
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
    right: _Operand,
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
