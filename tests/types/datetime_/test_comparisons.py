from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import literal, select
from sqlalchemy.sql import operators as sql_operators

from sqlalchemy_kit.types import UTCDateTime
from tests.types.happy_paths._base import ordered_operands

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.sql.operators import OperatorType

_EQUAL = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
_NAIVE = _EQUAL.replace(tzinfo=None)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        pytest.param(_NAIVE, _EQUAL, id="naive-left"),
        pytest.param(_EQUAL, _NAIVE, id="naive-right"),
    ],
)
def test_compare_values_rejects_naive_datetimes(
    left: dt.datetime,
    right: dt.datetime,
) -> None:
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


@pytest.mark.parametrize(
    "seconds_on_left",
    [True, False],
    ids=["seconds-left", "microseconds-left"],
)
@pytest.mark.parametrize(
    ("seconds_value", "microseconds_value", "operation", "expected"),
    [
        (_EQUAL, _EQUAL, "is_distinct_from", False),
        (_EQUAL, _EQUAL, "is_not_distinct_from", True),
        (_EQUAL, _EQUAL + dt.timedelta(seconds=1), "is_distinct_from", True),
        (_EQUAL, _EQUAL + dt.timedelta(seconds=1), "is_not_distinct_from", False),
        (None, _EQUAL, "is_distinct_from", True),
        (None, _EQUAL, "is_not_distinct_from", False),
        (None, None, "is_distinct_from", False),
        (None, None, "is_not_distinct_from", True),
    ],
)
def test_identity_scales_mixed_precision_columns(
    engine_sqlite: Engine,
    seconds_on_left: bool,
    seconds_value: dt.datetime | None,
    microseconds_value: dt.datetime | None,
    operation: str,
    expected: bool,
) -> None:
    seconds = literal(seconds_value, UTCDateTime())
    microseconds = literal(microseconds_value, UTCDateTime(microseconds=True))
    left, right = ordered_operands(seconds, microseconds, reverse=not seconds_on_left)

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(getattr(left, operation)(right)))

    assert result is expected
