"""Integer-backed enum storage."""

from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING, override

from sqlalchemy import Integer
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect


class SQLEnum[E: IntEnum](TypeDecorator[E]):
    """Store an IntEnum as an integer without custom parsing policies."""

    impl = Integer
    cache_ok = True

    def __init__(self, enum_type: type[E]) -> None:
        """Configure the enum class used to decode stored integers."""
        super().__init__()
        self.enum_type = enum_type

    @staticmethod
    def map[T: IntEnum](*enum_classes: type[T]) -> dict[type[T], SQLEnum[T]]:
        """Build a SQLAlchemy type annotation map for integer enums.

        Returns:
            A mapping from enum classes to integer-backed types.
        """
        return {enum_class: SQLEnum(enum_class) for enum_class in enum_classes}

    @property
    @override
    def python_type(self) -> type[E]:
        """The configured enum class."""
        return self.enum_type

    @override
    def process_bind_param(self, value: E | None, dialect: Dialect) -> int | None:
        """Convert an enum member to its integer value.

        Returns:
            The integer value, or None.
        """
        return None if value is None else value.value

    @override
    def process_result_value(self, value: int | None, dialect: Dialect) -> E | None:
        """Convert a stored integer to an enum member.

        Returns:
            The enum member, or None.
        """
        return None if value is None else self.enum_type(value)
