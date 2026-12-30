from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import literal, select, union_all
from sqlalchemy.sql import operators as sql_operators

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement
    from sqlalchemy.types import TypeEngine


def _ordered_values(
    connection: Connection,
    column_type: TypeEngine[Any],
    values: Sequence[object],
    operation: Callable[[ColumnElement[Any]], ColumnElement[Any]],
    *,
    descending: bool = False,
) -> list[object]:
    """Return the values ordered by a SQL expression.

    Returns:
        The values in the order returned by the database.
    """
    rows = union_all(
        *(select(literal(value, type_=column_type).label("value")) for value in values),
    ).subquery()
    column = rows.c.value
    order_column = column.desc() if descending else column
    return list(connection.scalars(select(column).order_by(operation(order_column))))


class AscendingHappyPath:
    """Check ascending SQL ordering against Python."""

    @staticmethod
    def test_ascending_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        ordering_values: list[object],
    ) -> None:
        expected = sorted(cast("list[Any]", ordering_values))

        result = _ordered_values(
            connection,
            column_type,
            ordering_values,
            sql_operators.asc_op,
        )

        assert result == expected


class DescendingHappyPath:
    """Check descending SQL ordering against Python."""

    @staticmethod
    def test_descending_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        ordering_values: list[object],
    ) -> None:
        expected = sorted(cast("list[Any]", ordering_values), reverse=True)

        result = _ordered_values(
            connection,
            column_type,
            ordering_values,
            sql_operators.desc_op,
        )

        assert result == expected


class NullsFirstHappyPath:
    """Check ascending ordering with nulls first."""

    @staticmethod
    def test_nulls_first_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        ordering_values: list[object],
    ) -> None:
        expected = [None, *sorted(cast("list[Any]", ordering_values))]

        result = _ordered_values(
            connection,
            column_type,
            [*ordering_values, None],
            sql_operators.nulls_first_op,
        )

        assert result == expected


class NullsLastHappyPath:
    """Check ascending ordering with nulls last."""

    @staticmethod
    def test_nulls_last_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        ordering_values: list[object],
    ) -> None:
        expected = [*sorted(cast("list[Any]", ordering_values)), None]

        result = _ordered_values(
            connection,
            column_type,
            [*ordering_values, None],
            sql_operators.nulls_last_op,
        )

        assert result == expected


class NullsFirstDescendingHappyPath:
    """Check descending ordering with nulls first."""

    @staticmethod
    def test_nulls_first_descending_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        ordering_values: list[object],
    ) -> None:
        expected = [None, *sorted(cast("list[Any]", ordering_values), reverse=True)]

        result = _ordered_values(
            connection,
            column_type,
            [*ordering_values, None],
            sql_operators.nulls_first_op,
            descending=True,
        )

        assert result == expected


class NullsLastDescendingHappyPath:
    """Check descending ordering with nulls last."""

    @staticmethod
    def test_nulls_last_descending_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        ordering_values: list[object],
    ) -> None:
        expected = [*sorted(cast("list[Any]", ordering_values), reverse=True), None]

        result = _ordered_values(
            connection,
            column_type,
            [*ordering_values, None],
            sql_operators.nulls_last_op,
            descending=True,
        )

        assert result == expected
