from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal, select, union_all

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from sqlalchemy.engine import Connection
    from sqlalchemy.types import TypeEngine


class _AggregationFixtures:
    """Base class for aggregation fixtures."""


def aggregation_fixtures(
    left_values: Sequence[object],
    normalize_expected: Callable[[Any], object],
) -> type[_AggregationFixtures]:
    """Provide the full left operand list for aggregation checks.

    Returns:
        A class containing the aggregation fixtures.
    """

    class AggregationFixtures(_AggregationFixtures):
        """Provide SQL inputs and their stored Python values."""

        @pytest.fixture
        @staticmethod
        def aggregation_values() -> list[object]:
            """Return the left operands for SQL aggregation."""
            return list(left_values)

        @pytest.fixture
        @staticmethod
        def aggregation_expected(aggregation_values: list[object]) -> list[object]:
            """Return the values represented after storage."""
            return [normalize_expected(value) for value in aggregation_values]

    return AggregationFixtures


def _aggregate(
    connection: Connection,
    column_type: TypeEngine[Any],
    values: list[object],
    operation: Callable[..., Any],
) -> object:
    """Aggregate all values in SQL.

    Returns:
        The aggregate returned by the database.
    """
    rows = union_all(
        *(select(literal(value, column_type).label("value")) for value in values),
    ).subquery()
    return connection.scalar(select(operation(rows.c.value)))


class SumHappyPath:
    """Compare SQL sum with Python."""

    @staticmethod
    def test_sum_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        aggregation_values: list[object],
        aggregation_expected: list[Any],
    ) -> None:
        expected = sum(aggregation_expected)

        result = _aggregate(connection, column_type, aggregation_values, func.sum)

        assert result == expected


class MinHappyPath:
    """Compare SQL minimum with Python."""

    @staticmethod
    def test_min_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        aggregation_values: list[object],
        aggregation_expected: list[Any],
    ) -> None:
        expected = min(aggregation_expected)

        result = _aggregate(connection, column_type, aggregation_values, func.min)

        assert result == expected


class MaxHappyPath:
    """Compare SQL maximum with Python."""

    @staticmethod
    def test_max_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        aggregation_values: list[object],
        aggregation_expected: list[Any],
    ) -> None:
        expected = max(aggregation_expected)

        result = _aggregate(connection, column_type, aggregation_values, func.max)

        assert result == expected


class AverageHappyPath:
    """Compare SQL average with Python."""

    @staticmethod
    def test_average_matches_python(
        connection: Connection,
        column_type: TypeEngine[Any],
        aggregation_values: list[object],
        aggregation_expected: list[Any],
    ) -> None:
        expected = sum(aggregation_expected) / len(aggregation_expected)

        result = _aggregate(connection, column_type, aggregation_values, func.avg)

        assert result == expected
