"""Typed two-column lookup helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from sqlalchemy_kit.results import to_dict
from sqlalchemy_kit.session import SessionMixin

if TYPE_CHECKING:
    from collections.abc import Hashable

    from sqlalchemy.sql.elements import ColumnElement, SQLColumnExpression


class LookupMixin(SessionMixin):
    """Build lookups from SQL expressions using the bound session."""

    @classmethod
    def lut[K: Hashable, V](
        cls,
        key: SQLColumnExpression[K],
        value: SQLColumnExpression[V],
        *criteria: ColumnElement[bool],
    ) -> dict[K, V]:
        """Select two expressions and collect their rows.

        Returns:
            A dictionary of keys and values.
        """
        return to_dict(
            cls.session(),
            select(key, value).select_from(cls).where(*criteria),
        )
