from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import BigInteger, literal, type_coerce, update
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit import col0
from sqlalchemy_kit.types import UTCDateTime
from tests.models import Base

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


class Event(Base):
    __tablename__ = "sqlalchemy_kit_test_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[dt.datetime | None]


class MicrosecondEvent(Base):
    __tablename__ = "sqlalchemy_kit_test_microsecond_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[dt.datetime | None] = mapped_column(UTCDateTime(microseconds=True))


@pytest.mark.parametrize("fold", [0, 1])
@pytest.mark.usefixtures("session")
def test_datetime_round_trip_dst(
    fold: int,
) -> None:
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
    MicrosecondEvent.session().expunge_all()

    result = MicrosecondEvent.one().value

    assert result is not None
    assert result == value.astimezone(dt.UTC)
    assert result.tzinfo is dt.UTC


@pytest.mark.usefixtures("session")
def test_datetime_round_trip_null() -> None:
    Event.create(value=None)
    Event.session().expunge_all()

    result = Event.one().value

    assert result is None


@pytest.mark.usefixtures("session")
def test_datetime_reads_existing_value() -> None:
    value = dt.datetime(2020, 1, 2, 3, 4, 5, tzinfo=dt.UTC)

    Event.create(value=literal(1577934245, type_=BigInteger))
    Event.session().expunge_all()

    result = Event.one().value

    assert result == value


@pytest.mark.usefixtures("session")
def test_datetime_rejects_naive_value() -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)

    with pytest.raises(StatementError, match="requires an aware datetime"):
        Event.create(value=value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        (dt.datetime(1970, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2))), 0),
    ],
)
def test_datetime_bind_normalizes(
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
def test_datetime_result_normalizes(
    engine: Engine,
    value: int | None,
    expected: dt.datetime | None,
) -> None:
    result = UTCDateTime().process_result_value(value, engine.dialect)

    assert result == expected


@pytest.mark.usefixtures("session")
def test_datetime_stores_unix_microseconds() -> None:
    MicrosecondEvent.create(
        value=dt.datetime(1970, 1, 1, 0, 0, 1, 250000, tzinfo=dt.UTC),
    )

    result = list(
        col0(
            MicrosecondEvent.session(),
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
@pytest.mark.usefixtures("session")
def test_datetime_round_trip_extremes(
    value: dt.datetime,
) -> None:
    MicrosecondEvent.create(value=value)
    MicrosecondEvent.session().expunge_all()

    result = MicrosecondEvent.one().value

    assert result == value


class PreciseDateTime(dt.datetime):
    @property
    def nanosecond(self) -> int:
        return 789


def test_datetime_normalizes_on_assignment() -> None:
    value = PreciseDateTime(
        2024,
        1,
        1,
        2,
        0,
        0,
        123456,
        tzinfo=dt.timezone(dt.timedelta(hours=2)),
    )
    event = MicrosecondEvent()

    event.value = value

    result = event.value
    assert result is not None
    assert type(result) is dt.datetime
    assert result == dt.datetime(2024, 1, 1, 0, 0, 0, 123456, tzinfo=dt.UTC)
    assert result.tzinfo is dt.UTC


def test_datetime_normalizes_constructor_value() -> None:
    value = dt.datetime(2024, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2)))

    event = Event(value=value)

    assert event.value is not None
    assert event.value == dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    assert event.value.tzinfo is dt.UTC


def test_datetime_assignment_accepts_none() -> None:
    event = Event(value=dt.datetime(2024, 1, 1, tzinfo=dt.UTC))

    event.value = None

    assert event.value is None


def test_datetime_rejects_naive_binding(engine: Engine) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None)

    with pytest.raises(ValueError, match="requires an aware datetime"):
        UTCDateTime().process_bind_param(value, engine.dialect)


def test_datetime_truncates_seconds_on_assignment() -> None:
    event = Event()

    event.value = dt.datetime(
        2024,
        1,
        1,
        2,
        0,
        1,
        123456,
        tzinfo=dt.timezone(dt.timedelta(hours=2)),
    )

    assert event.value == dt.datetime(2024, 1, 1, 0, 0, 1, tzinfo=dt.UTC)


@pytest.mark.usefixtures("session")
def test_datetime_stores_unix_seconds() -> None:
    Event.create(value=dt.datetime(1970, 1, 1, 0, 0, 1, 250000, tzinfo=dt.UTC))

    result = list(
        col0(Event.session(), Event.with_(type_coerce(Event.value, BigInteger))),
    )

    assert result == [1]


def test_datetime_binds_microseconds_without_orm(engine: Engine) -> None:
    value = dt.datetime(1969, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)

    result = UTCDateTime(microseconds=True).process_bind_param(
        value,
        engine.dialect,
    )

    assert result == -1


def test_datetime_binds_seconds_without_orm(engine: Engine) -> None:
    value = dt.datetime(1969, 12, 31, 23, 59, 59, 999999, tzinfo=dt.UTC)

    result = UTCDateTime().process_bind_param(value, engine.dialect)

    assert result == -1


@pytest.mark.parametrize("microseconds", [False, True])
def test_datetime_annotation_map_uses_configured_precision(microseconds: bool) -> None:
    result = UTCDateTime.map(microseconds=microseconds)

    assert result[dt.datetime].microseconds is microseconds


def test_datetime_annotation_map_defaults_to_seconds() -> None:
    result = UTCDateTime.map()

    assert result[dt.datetime].microseconds is False


def test_datetime_normalizes_on_newly_configured_mapper() -> None:
    class LateEvent(Base):
        __tablename__ = "sqlalchemy_kit_test_late_event"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[dt.datetime]

    event = LateEvent(value=dt.datetime(2024, 1, 1, 0, 0, 1, 123456, tzinfo=dt.UTC))

    assert event.value == dt.datetime(2024, 1, 1, 0, 0, 1, tzinfo=dt.UTC)


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize("path", ["assignment", "crud", "native"])
def test_datetime_update_paths(path: str) -> None:
    item = Event.create(value=dt.datetime(2020, 1, 1, tzinfo=dt.UTC))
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
    if path == "assignment":
        item.value = value
        Event.session().flush()
    elif path == "crud":
        Event.update({"value": value}, Event.id == item.id)
    else:
        Event.session().execute(
            update(Event).where(Event.id == item.id).values(value=value),
        )
    assert item.value == dt.datetime(2024, 1, 1, 0, 0, 1, tzinfo=dt.UTC)
    assert item.value is not None
    assert item.value.tzinfo is dt.UTC
    Event.session().expunge_all()
    assert Event.one().value == dt.datetime(2024, 1, 1, 0, 0, 1, tzinfo=dt.UTC)
