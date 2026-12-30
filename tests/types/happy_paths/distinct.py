from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, Any

from sqlalchemy import literal, select, union_all

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection
    from sqlalchemy.types import TypeEngine


class DistinctHappyPath:
    """Check that SQL distinct removes duplicate values."""

    @staticmethod
    def test_distinct_matches_left_values(
        connection: Connection,
        column_type: TypeEngine[Any],
        distinct_values: list[object],
    ) -> None:
        rows = union_all(
            *(
                select(literal(value, type_=column_type).label("value"))
                for value in distinct_values
                for _ in range(2)
            ),
        ).subquery()

        result = list(connection.scalars(select(rows.c.value).distinct()))

        assert Counter(result) == Counter(distinct_values)
