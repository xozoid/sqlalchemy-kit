"""Integer- and string-backed enum storage."""

from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import TYPE_CHECKING, override

from sqlalchemy import Integer, String
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect
    from sqlalchemy.types import TypeEngine


def _valid_enum_type(enum_type: object) -> bool:
    return isinstance(enum_type, type) and issubclass(enum_type, (IntEnum, StrEnum))


def _is_member(value: object, enum_type: type[IntEnum | StrEnum]) -> bool:
    return isinstance(value, enum_type)


class SQLEnum[E: IntEnum | StrEnum](TypeDecorator[E]):
    """Store IntEnum and StrEnum members without custom parsing policies."""

    impl = Integer
    cache_ok = True

    def __init__(self, enum_type: type[E]) -> None:
        """Configure the enum class and its integer or string storage.

        Raises:
            TypeError: If the class is not a supported enum.
        """
        if not _valid_enum_type(enum_type):
            msg = "SQLEnum requires an IntEnum or StrEnum class"
            raise TypeError(msg)
        self.enum_type = enum_type
        super().__init__()

    @override
    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine[int] | TypeEngine[str]:
        """Select storage based on the configured enum family.

        Returns:
            The dialect storage type.
        """
        if issubclass(self.enum_type, IntEnum):
            return dialect.type_descriptor(Integer())
        return dialect.type_descriptor(String())

    @staticmethod
    def map[T: IntEnum | StrEnum](*enum_classes: type[T]) -> dict[type[T], SQLEnum[T]]:
        """Build a SQLAlchemy type annotation map for enum classes.

        Returns:
            A mapping of enum classes to their column types.
        """
        return {enum_class: SQLEnum(enum_class) for enum_class in enum_classes}

    @property
    @override
    def python_type(self) -> type[E]:
        """The configured enum class."""
        return self.enum_type

    @override
    def process_bind_param(self, value: E | None, dialect: Dialect) -> int | str | None:
        """Bind a member of the configured enum class, or None.

        Returns:
            The stored value, or None.

        Raises:
            TypeError: If the value is not a member of the configured enum.
        """
        if value is None:
            return None
        if not _is_member(value, self.enum_type):
            msg = f"SQLEnum requires a {self.enum_type.__name__} member"
            raise TypeError(msg)
        return value.value

    @override
    def process_result_value(
        self,
        value: int | str | None,
        dialect: Dialect,
    ) -> E | None:
        """Decode a stored value as a member of the configured enum.

        Returns:
            The enum member, or None.
        """
        return None if value is None else self.enum_type(value)
