from __future__ import annotations

import datetime as dt

import pytest

from sqlalchemy_kit.types import UTCDateTime
from tests.types.happy_paths import ArithmeticCase, happy_paths

_EARLY = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
_LATE = dt.datetime(2024, 1, 2, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    "column_type",
    [UTCDateTime(), UTCDateTime(microseconds=True)],
    ids=["seconds", "microseconds"],
)
class TestHappyPath(
    happy_paths(
        type_class=UTCDateTime,
        left_values=[_EARLY, _LATE],
        right_values=[_EARLY, _LATE, _EARLY.isoformat(), _LATE.isoformat()],
        normalize_right=lambda value: (
            dt.datetime.fromisoformat(value) if isinstance(value, str) else value
        ),
        addition_cases=[
            ArithmeticCase(dt.timedelta(seconds=-1)),
            ArithmeticCase(dt.timedelta()),
            ArithmeticCase(dt.timedelta(seconds=1)),
        ],
        normalize_addition_right=lambda value: value,
        addition_sql_type=lambda _value, _column_type: None,
        subtraction_cases=[
            ArithmeticCase(dt.timedelta(seconds=-1)),
            ArithmeticCase(dt.timedelta()),
            ArithmeticCase(dt.timedelta(seconds=1)),
            ArithmeticCase(_EARLY),
            ArithmeticCase(_LATE),
            ArithmeticCase(_EARLY, reverse=True),
            ArithmeticCase(_LATE, reverse=True),
        ],
        subtraction_sql_type=lambda value, column_type: (
            column_type if isinstance(value, dt.datetime) else None
        ),
        normalize_subtraction_right=lambda value: value,
    ),
):
    """Exercise shared happy paths for datetime values."""
