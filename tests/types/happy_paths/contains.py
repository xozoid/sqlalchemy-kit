from __future__ import annotations

from typing import TYPE_CHECKING, cast

from sqlalchemy import select

if TYPE_CHECKING:
    from collections.abc import Hashable

    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement


class ContainsHappyPath:
    """Check set membership against Python."""

    @staticmethod
    def test_contains_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_input: object,
    ) -> None:
        python_values = {cast("Hashable", right_py)}
        expected = left_py in python_values
        sql_values = {cast("Hashable", right_input)}

        result = connection.scalar(select(left_sql.in_(sql_values)))

        assert result == expected


class NotContainsHappyPath:
    """Check set non-membership against Python."""

    @staticmethod
    def test_not_contains_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_input: object,
    ) -> None:
        python_values = {cast("Hashable", right_py)}
        expected = left_py not in python_values
        sql_values = {cast("Hashable", right_input)}

        result = connection.scalar(select(left_sql.not_in(sql_values)))

        assert result == expected
