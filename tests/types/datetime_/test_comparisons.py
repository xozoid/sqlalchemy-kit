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


@pytest.mark.parametrize(("operation", "expected"), [("in_", True), ("not_in", False)])
def test_membership_accepts_subquery(
    engine_sqlite: Engine,
    operation: str,
    expected: bool,
) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    timestamp = literal(value, UTCDateTime())
    values = select(literal(value, UTCDateTime()))
    expression = getattr(timestamp, operation)(values)

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(expression))

    assert result is expected


@pytest.mark.parametrize("seconds_on_left", [False, True])
@pytest.mark.parametrize("operation", ["is_distinct_from", "is_not_distinct_from"])
@pytest.mark.parametrize("case", ["equal", "different", "one_null", "both_null"])
def test_identity_scales_mixed_precision_columns(
    engine_sqlite: Engine,
    seconds_on_left: bool,
    operation: str,
    case: str,
) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    seconds_value = None if case in {"one_null", "both_null"} else value
    microseconds_value = (
        None
        if case == "both_null"
        else value + dt.timedelta(seconds=case == "different")
    )
    seconds = literal(seconds_value, UTCDateTime())
    microseconds = literal(microseconds_value, UTCDateTime(microseconds=True))
    left, right = (
        (seconds, microseconds) if seconds_on_left else (microseconds, seconds)
    )

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(getattr(left, operation)(right)))

    distinct = case in {"different", "one_null"}
    assert result is (distinct if operation == "is_distinct_from" else not distinct)
