"""Text-backed lists with configurable element conversion."""

from __future__ import annotations

import operator
from enum import Enum, IntEnum
from types import GenericAlias
from typing import TYPE_CHECKING, cast, override
from urllib.parse import unquote_to_bytes

from sqlalchemy import Text, and_, func, literal, or_, type_coerce
from sqlalchemy.ext.mutable import MutableList
from sqlalchemy.types import TypeDecorator

from sqlalchemy_kit.types import _base
from sqlalchemy_kit.types._base import BaseType

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Dialect
    from sqlalchemy.sql.elements import ColumnElement


class _Comparator[T](_base.BaseComparator[list[T]]):
    def _member(self, value: T) -> ColumnElement[bool]:
        typ = cast("List[T]", self.expr.type)
        token = typ.encode(value)
        padded = literal(",") + type_coerce(self.expr, Text()) + literal(",")
        # REPLACE is case-sensitive on both supported databases, unlike SQLite LIKE.
        return func.length(func.replace(padded, f",{token},", "")) < func.length(
            padded,
        )

    @override
    def contains(self, other: object, **kwargs: object) -> ColumnElement[bool]:
        if kwargs.pop("escape", None) is not None or kwargs:
            msg = "List membership does not accept string matching options"
            raise TypeError(msg)
        return self._member(cast("T", other))

    def contains_any(self, *values: T) -> ColumnElement[bool]:
        """Match lists containing at least one supplied value.

        Returns:
            A SQL predicate.

        Raises:
            ValueError: No values were supplied.
        """
        if not values:
            msg = "contains_any requires at least one value"
            raise ValueError(msg)
        return or_(*(self._member(value) for value in values))

    def contains_all(self, *values: T) -> ColumnElement[bool]:
        """Match lists containing every supplied value.

        Returns:
            A SQL predicate.

        Raises:
            ValueError: No values were supplied.
        """
        if not values:
            msg = "contains_all requires at least one value"
            raise ValueError(msg)
        return and_(*(self._member(value) for value in values))


class List[T](BaseType, TypeDecorator[list[T]]):
    """Store lists as comma-separated, percent-encoded element values.

    SQL NULL represents None and empty text represents an empty list. Printable
    ASCII remains readable except commas and percent signs. These, control
    characters, and non-ASCII UTF-8 bytes are percent-encoded. Order and
    duplicates are preserved. The upgrader receives the
    element text. Built-in strings, booleans, floats, and enums have dedicated
    conversions; other types default to repr and the element type constructor.
    List mutations are tracked; changes inside elements require flag_modified.
    Membership compares encoded tokens and may require a table scan.
    """

    impl = Text
    # Callable upgrader objects need not be hashable for SQLAlchemy's cache key.
    cache_ok = False
    SUPPORTED_OPERATIONS = (
        operator.eq,
        operator.ne,
        *_base.IDENTITY,
        *_base.CONTAINS,
        *_base.DISTINCT,
    )

    def __init__(
        self,
        element_type: type[T],
        upgrader: Callable[[str], T] | None = None,
    ) -> None:
        """Configure the element type and optional element decoder.

        Raises:
            TypeError: The element type is not a class.
        """
        if not isinstance(cast("object", element_type), type):
            msg = "List requires an element type"
            raise TypeError(msg)
        self.element_type = element_type
        self.upgrader = upgrader
        super().__init__()

    @staticmethod
    @override
    def map[U](
        element_type: type[U],
        upgrader: Callable[[str], U] | None = None,
    ) -> dict[GenericAlias, List[U]]:
        return {GenericAlias(list, element_type): List(element_type, upgrader)}

    @property
    @override
    def python_type(self) -> type[list[T]]:
        return list

    def encode(self, value: T) -> str:
        """Encode one element for storage and membership matching.

        Returns:
            The percent encoding of the element's text.

        Raises:
            TypeError: The value does not have the configured element type.
        """
        if not isinstance(value, self.element_type):
            msg = f"List requires elements of type {self.element_type.__name__}"
            raise TypeError(msg)
        if self.element_type is int and isinstance(value, bool):
            msg = "List requires elements of type int"
            raise TypeError(msg)
        if isinstance(value, IntEnum):
            raw = str(value.value)
        elif isinstance(value, Enum):
            raw = value.name
        elif isinstance(value, bool):
            raw = "1" if value else "0"
        elif isinstance(value, str):
            raw = value
        else:
            raw = repr(value)
        token = "".join(
            chr(byte)
            if ord(" ") <= byte <= ord("~") and byte not in b",%"
            else f"%{byte:02X}"
            for byte in raw.encode()
        )
        # Reserve a token for an empty repr so it cannot be confused with [].
        return token or "%"

    @override
    def process_bind_param(self, value: list[T] | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if not isinstance(cast("object", value), list):
            msg = "List requires a list"
            raise TypeError(msg)
        tokens = [self.encode(item) for item in value]
        return ",".join(tokens)

    @override
    def process_result_value(
        self,
        value: str | None,
        dialect: Dialect,
    ) -> list[T] | None:
        if value is None:
            return None
        if not value:
            return []
        return [
            self._upgrade("" if encoded == "%" else unquote_to_bytes(encoded).decode())
            for encoded in value.split(",")
        ]

    def _upgrade(self, raw: str) -> T:
        if self.upgrader is not None:
            return self.upgrader(raw)
        if self.element_type is bool:
            if raw == "0":
                result = False
                return cast("T", result)
            if raw == "1":
                result = True
                return cast("T", result)
            msg = "List boolean values must be 0 or 1"
            raise ValueError(msg)
        if issubclass(self.element_type, IntEnum):
            return self.element_type(int(raw))
        if issubclass(self.element_type, Enum):
            return self.element_type[raw]
        return cast("Callable[[str], T]", self.element_type)(raw)


_Comparator.register(List)
MutableList.associate_with(List)
