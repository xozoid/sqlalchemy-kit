from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import ANY, MagicMock, patch

import pytest
from sqlalchemy import inspect

from sqlalchemy_kit.types import UTCDateTime
from tests.types.models import Amount, Event

if TYPE_CHECKING:
    from tests.types.normalize.conftest import (
        PrecisionEventProtocol,
        PrivateAmountProtocol,
        PrivateEventProtocol,
    )


def test_read_preserves_assigned_decimal_state() -> None:
    value = Decimal("1.2349")
    item = Amount(value=value)

    assert item.value == Decimal("1.234")
    assert inspect(item).attrs.value.loaded_value is value


def test_private_mapped_attributes_are_normalized(
    model_private_amount: type[PrivateAmountProtocol],
) -> None:
    value = Decimal("1.2349")
    item = model_private_amount(_value=value)

    assert item.read_value() == Decimal("1.234")
    assert inspect(item).attrs["_value"].loaded_value is value


def test_read_preserves_assigned_datetime_state() -> None:
    value = dt.datetime(
        2024,
        1,
        1,
        2,
        0,
        1,
        123456,
        tzinfo=dt.timezone(dt.timedelta(hours=2)),
    )
    item = Event(value=value)

    assert item.value == dt.datetime(2024, 1, 1, 0, 0, 1, tzinfo=dt.UTC)
    assert inspect(item).attrs.value.loaded_value is value


def test_repeated_reads_reuse_normalized_value(
    amount: Amount,
    normalize_spy: MagicMock,
) -> None:
    assert amount.value == Decimal("1.234")
    assert amount.value == Decimal("1.234")

    assert normalize_spy.call_count == 1


@pytest.mark.parametrize(
    ("microseconds", "expected"),
    [(False, 0), (True, 123456)],
)
def test_datetime_read_passes_column_precision(
    microseconds: bool,
    expected: int,
    model_microseconds: type[PrecisionEventProtocol],
    model_seconds: type[PrecisionEventProtocol],
) -> None:
    value = dt.datetime(2024, 1, 1, 0, 0, 0, 123456, tzinfo=dt.UTC)
    model = model_microseconds if microseconds else model_seconds
    item = model(value=value)
    with patch.object(
        UTCDateTime,
        "normalize",
        autospec=True,
        side_effect=UTCDateTime.normalize,
    ) as normalize:
        result = item.value

    assert result.microsecond == expected
    normalize.assert_called_once_with(ANY, value)


def test_reassignment_invalidates_cache(amount: Amount) -> None:
    assert amount.value == Decimal("1.234")

    amount.value = Decimal("2.3459")

    assert amount.value == Decimal("2.345")


def test_private_datetime_is_normalized_on_read(
    model_private_event: type[PrivateEventProtocol],
) -> None:

    value = dt.datetime(2024, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2)))
    value = value.replace(microsecond=123)
    item = model_private_event(_value=value)

    assert item.read_value() == dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    assert inspect(item).attrs["_value"].loaded_value is value
