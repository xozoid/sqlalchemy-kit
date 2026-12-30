from __future__ import annotations

import operator
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement


def _unary_result(
    connection: Connection,
    left_sql: ColumnElement[object],
    sql_operation: Callable[..., Any],
) -> object:
    """Return the value of a unary SQL expression."""
    return connection.scalar(select(sql_operation(left_sql)))


class NegationHappyPath:
    """Check unary negation against Python."""

    @staticmethod
    def test_negation_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        normalize_result: Callable[[Any], Any],
    ) -> None:
        expected = normalize_result(operator.neg(normalize_result(left_py)))

        result = _unary_result(connection, left_sql, operator.neg)

        assert result == expected


class PositiveHappyPath:
    """Check unary plus against Python."""

    @staticmethod
    def test_positive_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        normalize_result: Callable[[Any], Any],
    ) -> None:
        expected = normalize_result(operator.pos(normalize_result(left_py)))

        result = _unary_result(connection, left_sql, operator.pos)

        assert result == expected


class AbsoluteHappyPath:
    """Check Python absolute value against Python."""

    @staticmethod
    def test_absolute_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        normalize_result: Callable[[Any], Any],
    ) -> None:
        expected = normalize_result(operator.abs(normalize_result(left_py)))

        result = _unary_result(connection, left_sql, operator.abs)

        assert result == expected


class SQLAbsoluteHappyPath:
    """Check SQL absolute value against Python."""

    @staticmethod
    def test_sql_absolute_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        normalize_result: Callable[[Any], Any],
    ) -> None:
        expected = normalize_result(operator.abs(normalize_result(left_py)))

        result = _unary_result(connection, left_sql, func.abs)

        assert result == expected
