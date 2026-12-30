"""Integer- and string-backed enum storage."""

from __future__ import annotations

from enum import Enum, IntEnum, StrEnum
from typing import TYPE_CHECKING, cast, override

from sqlalchemy import Integer, String
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.types import TypeDecorator

from sqlalchemy_kit.types import _base
from sqlalchemy_kit.types._base import BaseType

if TYPE_CHECKING:
    from collections.abc import Iterable

    from sqlalchemy.engine import Dialect
    from sqlalchemy.types import TypeEngine

_EnumType = IntEnum | StrEnum


def _is_supported_enum(value: object) -> bool:
    return isinstance(value, type) and issubclass(value, _EnumType)


class _Comparator[E: _EnumType](_base.BaseComparator[E]):
    """Restrict enum expressions to supported SQL operators."""

    @override
    def _check_operand(self, *others: object) -> None:
        enum_type = cast("SQLEnum[E]", self.expr.type).enum_type
        for value in others:
            if isinstance(value, (list, tuple, set, frozenset)):
                self._check_operand(*cast("Iterable[object]", value))
                continue
            if isinstance(value, Enum) and not isinstance(value, enum_type):
                msg = (
                    f"SQLEnum cannot compare {enum_type.__name__} "
                    f"with {type(value).__name__}"
                )
                raise TypeError(msg)
            column = _base.column_element(value)
            if not isinstance(column, ColumnElement) or not isinstance(
                column.type,
                SQLEnum,
            ):
                continue
            other_type = cast("SQLEnum[_EnumType]", column.type).enum_type
            if other_type is not enum_type:
                msg = (
                    f"SQLEnum cannot compare {enum_type.__name__} "
                    f"with {other_type.__name__}"
                )
                raise TypeError(msg)


class SQLEnum[E: _EnumType](BaseType, TypeDecorator[E]):
    """Store IntEnum and StrEnum members without custom parsing policies."""

    impl = Integer
    cache_ok = True
    SUPPORTED_OPERATIONS = (
        *_base.COMPARISONS,
        *_base.IDENTITY,
        *_base.CONTAINS,
        *_base.RANGES,
        *_base.ORDERING,
        *_base.DISTINCT,
    )

    def __init__(self, enum_type: type[E]) -> None:
        """Configure the enum class and its integer or string storage.

        Raises:
            TypeError: If the class is not a supported enum.
        """
        if not _is_supported_enum(enum_type):
            msg = "SQLEnum requires an IntEnum or StrEnum class"
            raise TypeError(msg)
        self.enum_type = enum_type
        super().__init__()

    @override
    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[int] | TypeEngine[str]:
        if issubclass(self.enum_type, IntEnum):
            return dialect.type_descriptor(Integer())
        return dialect.type_descriptor(String())

    @staticmethod
    @override
    def map[T: _EnumType](*enum_classes: type[T]) -> dict[type[T], SQLEnum[T]]:
        return {enum_class: SQLEnum(enum_class) for enum_class in enum_classes}

    @property
    @override
    def python_type(self) -> type[E]:
        return self.enum_type

    @override
    def process_bind_param(self, value: E | None, dialect: Dialect) -> int | str | None:
        if value is None:
            return None
        if not isinstance(cast("object", value), self.enum_type):
            msg = f"SQLEnum requires a {self.enum_type.__name__} member"
            raise TypeError(msg)
        return value.value

    @override
    def process_result_value(
        self,
        value: int | str | None,
        dialect: Dialect,
    ) -> E | None:
        return None if value is None else self.enum_type(value)


_Comparator.register(SQLEnum)
