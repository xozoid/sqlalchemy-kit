from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from tests.types.happy_paths._base import _binary_cases, _sql_operand

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement
    from sqlalchemy.types import TypeEngine


class BetweenHappyPath:
    """Check inclusive ranges against Python equality."""

    @_binary_cases
    @staticmethod
    def test_between_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_is_expression: bool,
        column_type: TypeEngine[object],
    ) -> None:
        expected = left_py == right_py
        bound = _sql_operand(
            right_py,
            as_expression=right_is_expression,
            column_type=column_type,
        )
        result = connection.scalar(select(left_sql.between(bound, bound)))

        assert result == expected


class NotBetweenHappyPath:
    """Check negated inclusive ranges against Python inequality."""

    @_binary_cases
    @staticmethod
    def test_not_between_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_is_expression: bool,
        column_type: TypeEngine[object],
    ) -> None:
        expected = left_py != right_py
        bound = _sql_operand(
            right_py,
            as_expression=right_is_expression,
            column_type=column_type,
        )
        result = connection.scalar(select(~left_sql.between(bound, bound)))

        assert result == expected
