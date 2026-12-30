from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import BigInteger, literal, select, type_coerce
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import UTCDateTime
from tests.models import Base
from tests.types.models import Event

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.orm import Session


class MicrosecondEvent(Base):
    """An event stored with microsecond precision."""

    __tablename__ = "sqlalchemy_kit_test_microsecond_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(microseconds=True))


@pytest.mark.parametrize("fold", [0, 1])
def test_microsecond_value_round_trips_dst_fold(session: Session, fold: int) -> None:
    value = dt.datetime(
        2024,
        11,
        3,
        1,
        30,
        1,
        123456,
        tzinfo=ZoneInfo("America/New_York"),
        fold=fold,
    )
    MicrosecondEvent.create(value=value)
    session.expunge_all()

    result = MicrosecondEvent.one().value

    assert result == value.astimezone(dt.UTC)
    assert result is not None
    assert result.tzinfo is dt.UTC


def test_event_round_trips_null(session: Session) -> None:
    Event.create(value=None)
    session.expunge_all()

    result = Event.one().value

    assert result is None


def test_event_reads_existing_unix_seconds(session: Session) -> None:
    Event.create(value=literal(1577934245, type_=BigInteger))
    session.expunge_all()

    result = Event.one().value

    assert result == dt.datetime(2020, 1, 2, 3, 4, 5, tzinfo=dt.UTC)


def test_microsecond_storage_uses_unix_microseconds(session: Session) -> None:
    value = dt.datetime(1970, 1, 1, 0, 0, 1, 250000, tzinfo=dt.UTC)
    MicrosecondEvent.create(value=value)

    result = list(
        col0(
            session,
            MicrosecondEvent.with_(type_coerce(MicrosecondEvent.value, BigInteger)),
        ),
    )

    assert result == [1250000]


@pytest.mark.parametrize(
    "value",
    [
        dt.datetime(1969, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC),
        dt.datetime.min.replace(tzinfo=dt.UTC),
        dt.datetime.max.replace(tzinfo=dt.UTC),
    ],
)
def test_microsecond_round_trip_preserves_extreme_values(
    session: Session,
    value: dt.datetime,
) -> None:
    MicrosecondEvent.create(value=value)
    session.expunge_all()

    result = MicrosecondEvent.one().value

    assert result == value


def test_normalize_rejects_naive_datetime() -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)

    with pytest.raises(ValueError, match="requires an aware datetime"):
        UTCDateTime().normalize(value)


@pytest.mark.parametrize(("microseconds", "expected"), [(False, 0), (True, 123456)])
def test_normalize_uses_instance_precision(microseconds: bool, expected: int) -> None:
    value = dt.datetime(2024, 1, 1, microsecond=123456, tzinfo=dt.UTC)

    result = UTCDateTime(microseconds=microseconds).normalize(value)

    assert result.microsecond == expected


@pytest.mark.parametrize(("microseconds", "expected"), [(False, True), (True, False)])
def test_compare_values_uses_storage_precision(
    microseconds: bool,
    expected: bool,
) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    other = value.replace(microsecond=123456).astimezone(
        dt.timezone(dt.timedelta(hours=2)),
    )

    result = UTCDateTime(microseconds=microseconds).compare_values(value, other)

    assert result is expected


def test_compare_values_rejects_naive_datetime() -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)

    result = UTCDateTime().compare_values(value, value.replace(tzinfo=None))

    assert result is False


def test_compare_values_handles_nulls() -> None:
    result = UTCDateTime().compare_values(None, None)

    assert result is True


@pytest.mark.parametrize("negate", [False, True])
def test_membership_scales_mixed_precision(session: Session, negate: bool) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    seconds = literal(value, UTCDateTime())
    microseconds = literal(value, UTCDateTime(microseconds=True))
    expression = (
        seconds.not_in([microseconds]) if negate else seconds.in_([microseconds])
    )

    result = session.scalar(select(expression))

    assert result is not negate


def test_membership_with_matching_precision(session: Session) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    timestamp = literal(value, UTCDateTime())
    same = literal(value, UTCDateTime())

    result = session.scalar(select(timestamp.in_([same])))

    assert result is True


@pytest.mark.parametrize("negate", [False, True])
def test_mixed_precision_membership_preserves_null_semantics(
    session: Session,
    negate: bool,
) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    seconds = literal(value, UTCDateTime())
    different = literal(value + dt.timedelta(seconds=1), UTCDateTime(microseconds=True))
    expression = (
        seconds.not_in([different, None]) if negate else seconds.in_([different, None])
    )

    result = session.scalar(select(expression))

    assert result is None


def test_seconds_storage_uses_unix_seconds(session: Session) -> None:
    Event.create(value=dt.datetime(1970, 1, 1, 0, 0, 1, 250000, tzinfo=dt.UTC))

    result = list(
        col0(session, Event.with_(type_coerce(Event.value, BigInteger))),
    )

    assert result == [1]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (dt.datetime(1970, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2))), 0),
    ],
)
def test_bind_processor_normalizes_to_unix_seconds(
    engine: Engine,
    value: dt.datetime | None,
    expected: int | None,
) -> None:
    result = UTCDateTime().process_bind_param(value, engine.dialect)

    assert result == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), (0, dt.datetime(1970, 1, 1, tzinfo=dt.UTC))],
)
def test_result_processor_normalizes_to_utc(
    engine: Engine,
    value: int | None,
    expected: dt.datetime | None,
) -> None:
    result = UTCDateTime().process_result_value(value, engine.dialect)

    assert result == expected


def test_naive_bind_value_is_rejected(engine: Engine) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)

    with pytest.raises(ValueError, match="requires an aware datetime"):
        UTCDateTime().process_bind_param(value, engine.dialect)


@pytest.mark.parametrize("microseconds", [False, True])
def test_annotation_map_uses_configured_precision(microseconds: bool) -> None:
    result = UTCDateTime.map(microseconds=microseconds)

    assert result[dt.datetime].microseconds is microseconds


def test_annotation_map_defaults_to_seconds() -> None:
    result = UTCDateTime.map()

    assert result[dt.datetime].microseconds is False


@pytest.mark.usefixtures("session")
def test_database_create_rejects_naive_datetime() -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)

    with pytest.raises(StatementError, match="requires an aware datetime"):
        Event.create(value=value)


def test_normalize_accepts_iso_datetime() -> None:
    result = UTCDateTime(microseconds=True).normalize(
        "2024-01-01T02:00:00.123456+02:00",
    )

    assert result == dt.datetime(2024, 1, 1, microsecond=123456, tzinfo=dt.UTC)
