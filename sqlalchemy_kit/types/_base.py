"""Operator domains shared by SQL types."""

from __future__ import annotations

import operator as op_untyped
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, ClassVar, cast, override

from sqlalchemy import BigInteger, func, type_coerce
from sqlalchemy import cast as sql_cast
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.sql.elements import BindParameter, ColumnElement
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from sqlalchemy.sql.operators import OperatorType

# Some operator functions have incomplete annotations in Python's type stubs.
_op: Any = op_untyped

type Operator = Callable[..., object]
type Operators = tuple[Operator, ...]

_RANGE_BOUND_COUNT = 2


class BaseType(ABC):
    """Define a custom type and its supported operations."""

    SUPPORTED_OPERATIONS: ClassVar[Operators]

    @staticmethod
    @abstractmethod
    def map(*args: Any, **kwargs: Any) -> Mapping[Any, BaseType]:  # ruff: ignore[any-type]
        """Build a SQLAlchemy type annotation map."""


class BaseComparator[T](TypeDecorator.Comparator[T]):
    """Validate operators before dispatching to the type-specific implementation."""

    _type_class: ClassVar[type[BaseType]]

    @classmethod
    def register(cls, type_class: type[BaseType]) -> None:
        """Register the type and install this comparator as its factory."""
        cls._type_class = type_class
        cast("type[TypeDecorator[Any]]", type_class).comparator_factory = cls

    def _check_operation(self, op: OperatorType) -> None:
        if op not in self._type_class.SUPPORTED_OPERATIONS:
            msg = f"{self._type_class.__name__} does not support {op.__name__}"
            raise NotImplementedError(msg)

    def _check_operand(self, *other: object) -> None:
        """Validate operands before constructing an expression."""

    @override
    def operate(  # ruff: ignore[too-many-return-statements]
        self,
        op: OperatorType,
        *other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        self._check_operation(op)
        if isinstance(self.expr.type, self._type_class):
            self._check_operand(*other)
            if op in ADDITIONS and len(other) == 1:
                return self._addition(op, other[0], **kwargs, reverse=False)
            if op in MULTIPLICATIONS and len(other) == 1:
                return self._multiplication(op, other[0], **kwargs, reverse=False)
            if op in DIVISIONS and len(other) == 1:
                return self._division(op, other[0], **kwargs, reverse=False)
            if op in UNARY and not other:
                return self._unary(op, **kwargs)
            if op in COMPARISONS and len(other) == 1:
                return self._compare(op, other[0], **kwargs)
            if op in CONTAINS and len(other) == 1:
                return self._contains(op, other[0], **kwargs)
            if op in IDENTITY and len(other) == 1:
                return self._identity(op, other[0], **kwargs)
            if op in RANGES and len(other) == _RANGE_BOUND_COUNT:
                symmetric = cast("bool", kwargs.pop("symmetric", False))
                return self._range(
                    op,
                    other[0],
                    other[1],
                    symmetric=symmetric,
                    **kwargs,
                )
        return super().operate(op, *other, **kwargs)

    @override
    def reverse_operate(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        self._check_operation(op)
        self._check_operand(other)
        if isinstance(self.expr.type, self._type_class):
            if op in ADDITIONS:
                return self._addition(op, other, reverse=True, **kwargs)
            if op in MULTIPLICATIONS:
                return self._multiplication(op, other, reverse=True, **kwargs)
            if op in DIVISIONS:
                return self._division(op, other, reverse=True, **kwargs)
        return super().reverse_operate(op, other, **kwargs)

    def _addition(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        if reverse:
            return super().reverse_operate(op, other, **kwargs)
        return super().operate(op, other, **kwargs)

    def _compare(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        return super().operate(op, other, **kwargs)

    def _multiplication(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        if reverse:
            return super().reverse_operate(op, other, **kwargs)
        return super().operate(op, other, **kwargs)

    def _division(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        if reverse:
            return super().reverse_operate(op, other, **kwargs)
        return super().operate(op, other, **kwargs)

    def _unary(self, op: OperatorType, **kwargs: object) -> ColumnElement[Any]:
        return super().operate(op, **kwargs)

    def _contains(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        return super().operate(op, other, **kwargs)

    def _identity(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        if op in {sql_operators.is_distinct_from, sql_operators.is_not_distinct_from}:
            return self._compare(op, other, **kwargs)
        return super().operate(op, other, **kwargs)

    def _range(
        self,
        op: OperatorType,
        lower: object,
        upper: object,
        *,
        symmetric: bool = False,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        return super().operate(op, lower, upper, symmetric=symmetric, **kwargs)


def column_element(value: object) -> ColumnElement[object] | None:
    """Return a SQL column expression from a column or an instrumented attribute."""
    if not isinstance(value, ColumnElement):
        clause = getattr(value, "__clause_element__", None)
        if callable(clause):
            value = clause()
    return (
        cast("ColumnElement[object]", value)
        if isinstance(value, ColumnElement)
        else None
    )


def integer_storage_expression(column: ColumnElement[Any]) -> ColumnElement[int]:
    """Interpret integer-backed values while retaining bind processors.

    Returns:
        An integer SQL expression.
    """
    if isinstance(column, BindParameter):
        return sql_cast(column, BigInteger())
    return type_coerce(column, BigInteger())


COMPARISONS: Operators = (
    _op.eq,  # value == other
    _op.ne,  # value != other
    _op.lt,  # value < other
    _op.le,  # value <= other
    _op.gt,  # value > other
    _op.ge,  # value >= other
)
IDENTITY: Operators = (
    sql_operators.is_,  # column.is_(None)
    sql_operators.is_not,  # column.is_not(None)
    sql_operators.is_distinct_from,  # column.is_distinct_from(other)
    sql_operators.is_not_distinct_from,  # column.is_not_distinct_from(other)
)
PYTHON_IDENTITY: Operators = (
    _op.is_,  # value is other
    _op.is_not,  # value is not other
    # NOTE: These helpers are unavailable in some supported Python versions.
    *(
        cast("Operator", vars(op_untyped)[name])
        for name in ("is_none", "is_not_none")
        if hasattr(op_untyped, name)
    ),
    # Examples: op.is_none(value), op.is_not_none(value)
)
CONTAINS: Operators = (
    sql_operators.in_op,  # column.in_([1, 2])
    sql_operators.not_in_op,  # column.not_in([1, 2])
)
RANGES: Operators = (
    sql_operators.between_op,  # column.between(1, 2)
    sql_operators.not_between_op,  # ~column.between(1, 2)
)
ORDERING: Operators = (
    sql_operators.asc_op,  # column.asc()
    sql_operators.desc_op,  # column.desc()
    sql_operators.nulls_first_op,  # column.nulls_first()
    sql_operators.nulls_last_op,  # column.nulls_last()
)
DISTINCT: Operators = (sql_operators.distinct_op,)  # column.distinct()

ADDITIONS: Operators = (
    _op.add,  # value + other
    _op.iadd,  # value += other
    _op.sub,  # value - other
    _op.isub,  # value -= other
)
MULTIPLICATIONS: Operators = (
    _op.mul,  # value * other
    _op.imul,  # value *= other
)
POWERS: Operators = (
    _op.pow,  # value ** other
    _op.ipow,  # value **= other
)
MATRIX: Operators = (
    _op.matmul,  # matrix @ other
    _op.imatmul,  # matrix @= other
)
DIVISIONS: Operators = (
    _op.truediv,  # value / other
    _op.itruediv,  # value /= other
    _op.floordiv,  # value // other
    _op.ifloordiv,  # value //= other
    _op.mod,  # value % other
    _op.imod,  # value %= other
)
UNARY: Operators = (
    _op.neg,  # -value
    func.abs,  # func.abs(column)
)
PYTHON_UNARY: Operators = (
    _op.pos,  # +value
    _op.abs,  # abs(value)
)
AGGREGATION: Operators = (
    func.sum,  # func.sum(column)
    func.min,  # func.min(column)
    func.max,  # func.max(column)
    func.avg,  # func.avg(column)
)

BITWISE: Operators = (
    _op.and_,  # value & other
    _op.iand,  # value &= other
    _op.or_,  # value | other
    _op.ior,  # value |= other
    _op.xor,  # value ^ other
    _op.ixor,  # value ^= other
    _op.invert,  # ~value
    _op.inv,  # op.inv(value)
    _op.lshift,  # value << other
    _op.ilshift,  # value <<= other
    _op.rshift,  # value >> other
    _op.irshift,  # value >>= other
    # NOTE: SQL bitwise operators were added during the SQLAlchemy 2.0 series.
    *(
        getattr(sql_operators, name)
        for name in (
            "bitwise_and_op",  # column.bitwise_and(other)
            "bitwise_or_op",  # column.bitwise_or(other)
            "bitwise_xor_op",  # column.bitwise_xor(other)
            "bitwise_not_op",  # column.bitwise_not()
            "bitwise_lshift_op",  # column.bitwise_lshift(other)
            "bitwise_rshift_op",  # column.bitwise_rshift(other)
        )
        if hasattr(sql_operators, name)
    ),
)
BOOLEAN: Operators = (
    _op.not_,  # not value
    _op.truth,  # bool(value)
)
SEQUENCES: Operators = (
    _op.concat,  # op.concat(sequence, other)
    _op.iconcat,  # value = op.iconcat(value, other)
    _op.contains,  # item in sequence
    _op.countOf,  # op.countOf(sequence, item)
    _op.indexOf,  # op.indexOf(sequence, item)
    _op.getitem,  # value[key]
    _op.setitem,  # value[key] = item
    _op.delitem,  # del value[key]
    _op.index,  # op.index(value)
    sql_operators.concat_op,  # column.concat(other)
)
STRING_MATCHING: Operators = (
    sql_operators.like_op,  # column.like(pattern)
    sql_operators.not_like_op,  # column.not_like(pattern)
    sql_operators.ilike_op,  # column.ilike(pattern)
    sql_operators.not_ilike_op,  # column.not_ilike(pattern)
    sql_operators.contains_op,  # column.contains(text)
    sql_operators.not_contains_op,  # ~column.contains(text)
    sql_operators.icontains_op,  # column.icontains(text)
    sql_operators.not_icontains_op,  # ~column.icontains(text)
    sql_operators.startswith_op,  # column.startswith(text)
    sql_operators.not_startswith_op,  # ~column.startswith(text)
    sql_operators.istartswith_op,  # column.istartswith(text)
    sql_operators.not_istartswith_op,  # ~column.istartswith(text)
    sql_operators.endswith_op,  # column.endswith(text)
    sql_operators.not_endswith_op,  # ~column.endswith(text)
    sql_operators.iendswith_op,  # column.iendswith(text)
    sql_operators.not_iendswith_op,  # ~column.iendswith(text)
    sql_operators.match_op,  # column.match(query)
    sql_operators.not_match_op,  # ~column.match(query)
    sql_operators.regexp_match_op,  # column.regexp_match(pattern)
    sql_operators.not_regexp_match_op,  # ~column.regexp_match(pattern)
    sql_operators.regexp_replace_op,  # column.regexp_replace(pattern, replacement)
    sql_operators.collate,  # column.collate(collation)
)
SQL_EXPRESSIONS: Operators = (
    sql_operators.any_op,  # array.any_()
    sql_operators.all_op,  # array.all_()
)
CALLS: Operators = (_op.call,)  # op.call(function, argument)
