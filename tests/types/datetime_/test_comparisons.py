from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import literal, select
from sqlalchemy.sql import operators as sql_operators

from sqlalchemy_kit.types import UTCDateTime

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.sql.operators import OperatorType


@pytest.mark.parametrize("naive_on_left", [False, True])
def test_compare_values_rejects_naive_datetimes(naive_on_left: bool) -> None:
    aware = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    naive = aware.replace(tzinfo=None)
    left, right = (naive, aware) if naive_on_left else (aware, naive)

    result = UTCDateTime().compare_values(left, right)

    assert result is False


def test_compare_values_handles_non_datetime_values() -> None:
    result = UTCDateTime().compare_values(None, None)

    assert result is True


@pytest.mark.parametrize(
    ("operation", "symmetric", "expected"),
    [
        (sql_operators.between_op, False, False),
        (sql_operators.between_op, True, True),
        (sql_operators.not_between_op, True, False),
    ],
)
def test_range_compares_mixed_precision_bounds(
    engine_sqlite: Engine,
    operation: OperatorType,
    symmetric: bool,
    expected: bool,
) -> None:
    value = dt.datetime(2024, 1, 2, tzinfo=dt.UTC)
    timestamp = literal(value, UTCDateTime())
    later = literal(value + dt.timedelta(days=1), UTCDateTime(microseconds=True))
    earlier = literal(value - dt.timedelta(days=1), UTCDateTime())
    expression = timestamp.comparator.operate(
        operation,
        later,
        earlier,
        symmetric=symmetric,
    )

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(expression))

    assert bool(result) is expected


def test_comparison_scales_mixed_precision_columns(engine_sqlite: Engine) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    seconds = literal(value, UTCDateTime())
    microseconds = literal(value, UTCDateTime(microseconds=True))
    expression = seconds == microseconds

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(expression))

    assert result is True
