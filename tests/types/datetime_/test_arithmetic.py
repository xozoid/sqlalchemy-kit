from __future__ import annotations

import datetime as dt
import operator
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import literal, select

from sqlalchemy_kit.types import UTCDateTime

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.sql.operators import OperatorType


@pytest.mark.parametrize("microseconds", [False, True])
def test_reverse_datetime_arithmetic(engine_sqlite: Engine, microseconds: bool) -> None:
    value = dt.datetime(2024, 1, 2, tzinfo=dt.UTC)
    earlier = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    delta = dt.timedelta(microseconds=1)
    timestamp = literal(value, UTCDateTime(microseconds=microseconds))

    reverse_addition = timestamp.comparator.reverse_operate(operator.add, delta)
    with engine_sqlite.connect() as connection:
        assert connection.scalar(select(reverse_addition)) == value + delta
        assert connection.scalar(select(earlier - timestamp)) == earlier - value

    with pytest.raises(TypeError, match="reverse subtraction requires a timestamp"):
        _ = delta - timestamp


@pytest.mark.parametrize("operation", [operator.add, operator.sub])
def test_arithmetic_rejects_non_temporal_values(operation: OperatorType) -> None:
    timestamp = literal(dt.datetime(2024, 1, 1, tzinfo=dt.UTC), UTCDateTime())

    with pytest.raises(TypeError, match="arithmetic requires a timedelta"):
        timestamp.comparator.operate(operation, 1)


def test_subtraction_accepts_datetime_value(engine_sqlite: Engine) -> None:
    later = dt.datetime(2024, 1, 2, tzinfo=dt.UTC)
    earlier = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    timestamp = literal(later, UTCDateTime())
    expression = timestamp.comparator.operate(operator.sub, earlier)

    with engine_sqlite.connect() as connection:
        result = connection.scalar(select(expression))

    assert result == later - earlier
