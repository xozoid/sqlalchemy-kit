from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import select

from tests.types.happy_paths._base import _binary_cases

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement


class EqualityHappyPath:
    """Check equality against Python."""

    @_binary_cases
    @staticmethod
    def test_equality_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_sql: object,
    ) -> None:
        expected = left_py == right_py

        result = connection.scalar(select(left_sql == right_sql))

        assert result == expected


class InequalityHappyPath:
    """Check inequality against Python."""

    @_binary_cases
    @staticmethod
    def test_inequality_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_sql: object,
    ) -> None:
        expected = left_py != right_py

        result = connection.scalar(select(left_sql != right_sql))

        assert result == expected


class LessThanHappyPath:
    """Check less-than comparisons against Python."""

    @_binary_cases
    @staticmethod
    def test_less_than_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_sql: object,
    ) -> None:
        expected = cast("Any", left_py) < cast("Any", right_py)

        result = connection.scalar(select(left_sql < right_sql))

        assert result == expected


class LessOrEqualHappyPath:
    """Check less-than-or-equal comparisons against Python."""

    @_binary_cases
    @staticmethod
    def test_less_or_equal_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_sql: object,
    ) -> None:
        expected = cast("Any", left_py) <= cast("Any", right_py)

        result = connection.scalar(select(left_sql <= right_sql))

        assert result == expected


class GreaterThanHappyPath:
    """Check greater-than comparisons against Python."""

    @_binary_cases
    @staticmethod
    def test_greater_than_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_sql: object,
    ) -> None:
        expected = cast("Any", left_py) > cast("Any", right_py)

        result = connection.scalar(select(left_sql > right_sql))

        assert result == expected


class GreaterOrEqualHappyPath:
    """Check greater-than-or-equal comparisons against Python."""

    @_binary_cases
    @staticmethod
    def test_greater_or_equal_matches_python(
        connection: Connection,
        left_py: object,
        right_py: object,
        left_sql: ColumnElement[object],
        right_sql: object,
    ) -> None:
        expected = cast("Any", left_py) >= cast("Any", right_py)

        result = connection.scalar(select(left_sql >= right_sql))

        assert result == expected
