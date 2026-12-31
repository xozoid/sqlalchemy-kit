"""Text-backed sets with configurable element conversion."""

from __future__ import annotations

from types import GenericAlias, UnionType
from typing import TYPE_CHECKING, cast, override

from sqlalchemy import Text
from sqlalchemy.ext.mutable import MutableSet
from sqlalchemy.types import TypeDecorator

from sqlalchemy_kit.types._base import BaseType
from sqlalchemy_kit.types.list_ import List, _Comparator

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Dialect


class _SetComparator[T](_Comparator[T]):
    pass


class Set[T](BaseType, TypeDecorator[set[T]]):
    """Store sets using the same element encoding as List.

    Encoded elements are sorted for stable storage and SQL equality. In-place
    set mutations are tracked. Membership queries may require a table scan.
    Nullable elements and compact storage follow the List encoding; they cannot
    be combined. Compact storage requires a zero-argument constructor.
    """

    impl = Text
    cache_ok = False
    SUPPORTED_OPERATIONS = List.SUPPORTED_OPERATIONS

    def __init__(
        self,
        element_type: type[T] | UnionType,
        upgrader: Callable[[str], T] | None = None,
        *,
        compact: bool = False,
    ) -> None:
        """Configure the element type and optional element decoder.

        Args:
            element_type: Element class, optionally unioned with None.
            upgrader: Convert stored element text into an element.
            compact: Store values equal to the zero-argument element value as
                empty tokens. The element type must support zero arguments.

        Raises:
            TypeError: The element type is not a class.
            ValueError: Nullable elements and compact are both enabled.
        """  # ruff: ignore[extraneous-docstring-exception]
        self._codec = List[T](element_type, upgrader, compact=compact)
        self.element_type = element_type
        self.upgrader = upgrader
        self.compact = compact
        super().__init__()

    @staticmethod
    @override
    def map[U](
        element_type: type[U],
        upgrader: Callable[[str], U] | None = None,
    ) -> dict[GenericAlias, Set[U]]:
        return {GenericAlias(set, element_type): Set(element_type, upgrader)}

    @property
    @override
    def python_type(self) -> type[set[T]]:
        return set

    def encode(self, value: T) -> str:
        """Encode an element for storage and membership matching.

        Args:
            value: The element to encode.

        Returns:
            The encoded element.
        """
        # Equal floating-point zeros must have the same token in a set.
        if self._codec.element_type is float and isinstance(value, float) and not value:
            value = cast("T", 0.0)
        return self._codec.encode(value)

    @override
    def process_bind_param(self, value: set[T] | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        if not isinstance(cast("object", value), set):
            msg = "Set requires a set"
            raise TypeError(msg)
        tokens = sorted(self.encode(item) for item in value)
        return "%N" if tokens == [""] else ",".join(tokens)

    @override
    def process_result_value(
        self,
        value: str | None,
        dialect: Dialect,
    ) -> set[T] | None:
        result = self._codec.process_result_value(value, dialect)
        return None if result is None else set(result)


_SetComparator.register(Set)
MutableSet.associate_with(Set)
