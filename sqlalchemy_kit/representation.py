"""Spt-in representations for mapped instances."""

from __future__ import annotations

from typing import ClassVar

from sqlalchemy import inspect


class RepresentationMixin:
    """Represent explicitly selected, already-loaded mapped column attributes."""

    __repr_fields__: ClassVar[tuple[str, ...]] = ()

    def __repr__(self) -> str:
        """Return the selected column values without loading attributes."""
        state = inspect(self)
        values = state.dict
        columns = state.mapper.column_attrs
        fields = (
            f"{name}={values[name]!r}"
            for name in self.__repr_fields__
            if name in columns and name in values
        )
        return f"<{type(self).__name__}({', '.join(fields)})>"
