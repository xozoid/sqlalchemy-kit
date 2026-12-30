"""UTC-aware datetime storage."""

from __future__ import annotations

import datetime as dt
import operator
from typing import TYPE_CHECKING, Any, cast, override

from sqlalchemy import BigInteger, and_, literal, or_, type_coerce
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.sql.elements import BindParameter, ColumnElement
from sqlalchemy.types import TypeDecorator

from sqlalchemy_kit.types import _base
from sqlalchemy_kit.types._base import BaseType

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect
    from sqlalchemy.sql.operators import OperatorType


MICROSECONDS_PER_SECOND = 1_000_000


class _Timedelta(TypeDecorator[dt.timedelta]):
    """Convert integer microseconds to elapsed time."""

    impl = BigInteger
    cache_ok = True

    @override
    def process_result_value(
        self,
        value: int | None,
        dialect: Dialect,
    ) -> dt.timedelta | None:
        return None if value is None else dt.timedelta(microseconds=value)


class _Comparator(_base.BaseComparator[dt.datetime]):
    """Compare timestamps at a common precision and support elapsed-time arithmetic."""

    @override
    def _addition(
        self,
        op: OperatorType,
        other: object,
        *,
        reverse: bool = False,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        right = _base.column_element(other)
        value = right.value if isinstance(right, BindParameter) else other
        if isinstance(value, dt.timedelta):
            if reverse and op is not operator.add:
                msg = "UTCDateTime reverse subtraction requires a timestamp"
                raise TypeError(msg)
            micros = (value.days * 86400 + value.seconds) * MICROSECONDS_PER_SECOND
            micros += value.microseconds
            result = op(self._micros(self.expr), literal(micros), **kwargs)
            return type_coerce(result, UTCDateTime(microseconds=True))

        if op is operator.sub or op.__name__ == "isub":
            if isinstance(value, dt.datetime):
                right = literal(value, type_=self.expr.type)
            if right is not None and isinstance(right.type, UTCDateTime):
                left, right_operand = self._micros(self.expr), self._micros(right)
                if reverse:
                    left, right_operand = right_operand, left
                result = op(left, right_operand, **kwargs)
                return type_coerce(result, _Timedelta())
        msg = "UTCDateTime arithmetic requires a timedelta or timestamp subtraction"
        raise TypeError(msg)

    @override
    def _compare(
        self,
        op: OperatorType,
        other: object,
        **kwargs: object,
    ) -> ColumnElement[Any]:
        left_type = cast("UTCDateTime", self.expr.type)
        right = _base.column_element(other)
        if (
            isinstance(right, ColumnElement)
            and isinstance(right.type, UTCDateTime)
            and left_type.microseconds != right.type.microseconds
        ):
            return op(self._micros(self.expr), self._micros(right), **kwargs)
        return super()._compare(op, other, **kwargs)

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
        left_type = cast("UTCDateTime", self.expr.type)
        if not any(
            (right := _base.column_element(value)) is not None
            and isinstance(right.type, UTCDateTime)
            and right.type.microseconds != left_type.microseconds
            for value in values
        ):
            return super()._contains(op, values, **kwargs)

        # NOTE: Each timestamp may have a different storage precision.
        result = or_(
            *(
                self._compare(
                    sql_operators.eq,
                    literal(None, type_=left_type) if value is None else value,
                )
                for value in values
            ),
        )
        return ~result if op is sql_operators.not_in_op else result

    @staticmethod
    def _micros(column: ColumnElement[Any]) -> ColumnElement[int]:
        column_type = cast("UTCDateTime", column.type)
        raw = _base.integer_storage_expression(column)
        return raw if column_type.microseconds else raw * MICROSECONDS_PER_SECOND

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
        left_type = cast("UTCDateTime", self.expr.type)
        bounds = (_base.column_element(lower), _base.column_element(upper))
        if not any(
            bound is not None
            and isinstance(bound.type, UTCDateTime)
            and bound.type.microseconds != left_type.microseconds
            for bound in bounds
        ):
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
        return ~result if op is sql_operators.not_between_op else result


class UTCDateTime(BaseType, TypeDecorator[dt.datetime]):
    """Store aware datetimes as integer Unix seconds or microseconds."""

    impl = BigInteger
    cache_ok = True
    SUPPORTED_OPERATIONS = (
        *_base.COMPARISONS,
        *_base.IDENTITY,
        *_base.CONTAINS,
        *_base.RANGES,
        *_base.ORDERING,
        *_base.DISTINCT,
        *_base.ADDITIONS,
    )

    def __init__(self, *, microseconds: bool = False) -> None:
        """Use microsecond precision when requested; otherwise store whole seconds."""
        self.microseconds = microseconds
        super().__init__()

    @staticmethod
    @override
    def map(*, microseconds: bool = False) -> dict[type[dt.datetime], UTCDateTime]:
        return {dt.datetime: UTCDateTime(microseconds=microseconds)}

    @override
    def process_bind_param(
        self,
        value: dt.datetime | None,
        dialect: Dialect,
    ) -> int | None:
        if value is None:
            return None
        utc_value = self.normalize(value)
        seconds = int(utc_value.replace(microsecond=0).timestamp())
        if self.microseconds:
            return seconds * MICROSECONDS_PER_SECOND + utc_value.microsecond
        return seconds

    def normalize(self, value: dt.datetime | str) -> dt.datetime:
        """Normalize an aware value for attribute and database storage.

        Returns:
            A UTC datetime at the configured precision.

        Raises:
            ValueError: If the datetime is naive.
        """
        if isinstance(value, str):
            value = dt.datetime.fromisoformat(value)
        if value.utcoffset() is None:
            msg = "UTCDateTime requires an aware datetime"
            raise ValueError(msg)
        value = value.astimezone(dt.UTC)
        return value.replace(microsecond=value.microsecond if self.microseconds else 0)

    @override
    def compare_values(self, x: object, y: object) -> bool:
        if isinstance(x, dt.datetime) and isinstance(y, dt.datetime):
            # NOTE: Naive values must reach the bind processor for validation.
            if x.utcoffset() is None or y.utcoffset() is None:
                return False
            x_norm = self.normalize(x)
            y_norm = self.normalize(y)
            return x_norm == y_norm
        return super().compare_values(x, y)

    @override
    def process_result_value(
        self,
        value: int | None,
        dialect: Dialect,
    ) -> dt.datetime | None:
        if value is None:
            return None
        if not self.microseconds:
            return dt.datetime.fromtimestamp(value, tz=dt.UTC)
        seconds, microseconds = divmod(value, MICROSECONDS_PER_SECOND)
        return dt.datetime.fromtimestamp(seconds, tz=dt.UTC).replace(
            microsecond=microseconds,
        )


_Comparator.register(UTCDateTime)
