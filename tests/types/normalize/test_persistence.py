from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.orm import (
    load_only,
)

from sqlalchemy_kit.types import Fixed, UTCDateTime
from tests.types.models import Amount, Event

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from tests.types.normalize.conftest import PendingAssignment


def test_database_load_skips_normalization(
    session: Session,
    stored_amount: Amount,
    normalize_spy: MagicMock,
) -> None:
    session.expunge(stored_amount)

    loaded = session.get(Amount, stored_amount.id)

    assert loaded is not None
    assert loaded.value == Decimal("1.234")
    normalize_spy.assert_not_called()


def test_deferred_database_read_skips_normalization(
    session: Session,
    stored_amount: Amount,
    normalize_spy: MagicMock,
) -> None:
    session.expunge(stored_amount)
    loaded = session.scalars(select(Amount).options(load_only(Amount.id))).one()

    assert loaded.value == Decimal("1.234")
    normalize_spy.assert_not_called()


def test_deferred_datetime_read_skips_normalization(session: Session) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    item = Event.create(value=value)
    session.expunge(item)
    loaded = session.scalars(select(Event).options(load_only(Event.id))).one()

    with patch.object(UTCDateTime, "normalize", autospec=True) as normalize:
        assert loaded.value == value
        normalize.assert_not_called()


@pytest.mark.parametrize(
    ("model", "value", "normalized", "normalizer", "expected_calls"),
    [
        pytest.param(
            Amount,
            Decimal("1.2349"),
            Decimal("1.234"),
            Fixed,
            0,
            id="fixed",
        ),
        pytest.param(
            Event,
            dt.datetime(
                2024,
                1,
                1,
                2,
                0,
                0,
                123,
                tzinfo=dt.timezone(dt.timedelta(hours=2)),
            ),
            dt.datetime(2024, 1, 1, tzinfo=dt.UTC),
            UTCDateTime,
            1,
            id="utc_datetime",
        ),
    ],
)
def test_binding_preserves_assigned_state(
    session: Session,
    model: type[Amount | Event],
    value: Decimal | dt.datetime,
    normalized: Decimal | dt.datetime,
    normalizer: type[Fixed | UTCDateTime],
    expected_calls: int,
) -> None:
    with patch.object(
        normalizer,
        "normalize",
        autospec=True,
        side_effect=normalizer.normalize,
    ) as normalize:
        item = model(value=value)
        session.add(item)
        session.flush()

    assert inspect(item).attrs.value.loaded_value is value
    assert item.value == normalized
    assert normalize.call_count == expected_calls
    assert item not in session.dirty


def test_persisted_assignment_normalizes_on_first_read(
    session: Session,
    pending_assignment: PendingAssignment,
) -> None:
    pending_assignment.normalize.assert_not_called()

    result = pending_assignment.item.value

    assert result == pending_assignment.normalized
    assert repr(result) == repr(pending_assignment.normalized)
    assert pending_assignment.normalize.call_count == 1
    assert (
        inspect(pending_assignment.item).attrs.value.loaded_value
        is pending_assignment.raw
    )
    assert pending_assignment.item in session.dirty
    assert session.is_modified(pending_assignment.item)


def test_refresh_skips_normalization(
    refreshed_amount: Amount,
    normalize_spy: MagicMock,
) -> None:
    result = refreshed_amount.value

    assert result == Decimal("1.234")
    normalize_spy.assert_not_called()


def test_bulk_update_read_does_not_expire_state(bulk_updated_amount: Amount) -> None:
    result = bulk_updated_amount.value

    assert result == Decimal("3.123")
    assert inspect(bulk_updated_amount).attrs.value.loaded_value == Decimal("3.1239")
