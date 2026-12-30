from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import literal, select

from tests.types.happy_paths._base import _binary_cases

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement
    from sqlalchemy.types import TypeEngine


class IsNoneHappyPath:
    """Check null identity against Python."""

    @staticmethod
    def test_is_none_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        nullable_left_py: object,
    ) -> None:
        left_sql = literal(nullable_left_py, type_=column_type)

        result = connection.scalar(select(left_sql.is_(None)))

        assert result is (nullable_left_py is None)


class IsNotNoneHappyPath:
    """Check non-null identity against Python."""

    @staticmethod
    def test_is_not_none_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        nullable_left_py: object,
    ) -> None:
        left_sql = literal(nullable_left_py, type_=column_type)

        result = connection.scalar(select(left_sql.is_not(None)))

        assert result is (nullable_left_py is not None)


class IsDistinctHappyPath:
    """Check null-safe inequality against Python."""

    @_binary_cases
    @staticmethod
    def test_is_distinct_from_matches_python(
        connection: Connection,
        nullable_left_py: object,
        nullable_right_py: object,
        nullable_left_sql: ColumnElement[object],
        nullable_right_sql: object,
    ) -> None:
        expected = nullable_left_py != nullable_right_py

        result = connection.scalar(
            select(nullable_left_sql.is_distinct_from(nullable_right_sql)),
        )

        assert result == expected


class IsNotDistinctHappyPath:
    """Check null-safe equality against Python."""

    @_binary_cases
    @staticmethod
    def test_is_not_distinct_from_matches_python(
        connection: Connection,
        nullable_left_py: object,
        nullable_right_py: object,
        nullable_left_sql: ColumnElement[object],
        nullable_right_sql: object,
    ) -> None:
        expected = nullable_left_py == nullable_right_py

        result = connection.scalar(
            select(nullable_left_sql.is_not_distinct_from(nullable_right_sql)),
        )

        assert result == expected
