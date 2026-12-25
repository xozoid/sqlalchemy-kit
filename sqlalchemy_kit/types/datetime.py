"""UTC-aware datetime storage."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, override

from sqlalchemy import BigInteger
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect


MICROSECONDS_PER_SECOND = 1_000_000


class UTCDateTime(TypeDecorator[dt.datetime]):
    """Store aware datetimes as integer Unix seconds or microseconds."""

    impl = BigInteger
    cache_ok = True

    def __init__(self, *, microseconds: bool = False) -> None:
        """Use microsecond precision when requested; otherwise store whole seconds."""
        self.microseconds = microseconds
        super().__init__()

    @staticmethod
    def map(*, microseconds: bool = False) -> dict[type[dt.datetime], UTCDateTime]:
        """Build an annotation map for Python datetimes.

        Returns:
            A mapping to the configured UTC datetime type.
        """
        return {dt.datetime: UTCDateTime(microseconds=microseconds)}

    @override
    def process_bind_param(
        self,
        value: dt.datetime | None,
        dialect: Dialect,
    ) -> int | None:
        """Convert an aware datetime to integer Unix time.

        Returns:
            Unix seconds or microseconds, or None.
        """
        if value is None:
            return None
        value = self.normalize(value)
        utc_value = value
        seconds = int(utc_value.replace(microsecond=0).timestamp())
        if self.microseconds:
            return seconds * MICROSECONDS_PER_SECOND + utc_value.microsecond
        return seconds

    def normalize(self, value: dt.datetime) -> dt.datetime:
        """Normalize an aware value for attribute and database storage.

        Returns:
            A UTC datetime at the configured precision.

        Raises:
            ValueError: If the datetime is naive.
        """
        if value.utcoffset() is None:
            msg = "UTCDateTime requires an aware datetime"
            raise ValueError(msg)
        value = value.astimezone(dt.UTC)
        return dt.datetime(
            value.year,
            value.month,
            value.day,
            value.hour,
            value.minute,
            value.second,
            value.microsecond if self.microseconds else 0,
            tzinfo=dt.UTC,
        )

    @override
    def compare_values(self, x: object, y: object) -> bool:
        if isinstance(x, dt.datetime) and isinstance(y, dt.datetime):
            # NOTE: Naive values must reach the bind processor for validation.
            if x.utcoffset() is None or y.utcoffset() is None:
                return False
            return self.normalize(x) == self.normalize(y)
        return super().compare_values(x, y)

    @override
    def process_result_value(
        self,
        value: int | None,
        dialect: Dialect,
    ) -> dt.datetime | None:
        """Convert integer Unix time to an aware UTC datetime.

        Returns:
            The UTC value, or None.
        """
        if value is None:
            return None
        if not self.microseconds:
            return dt.datetime.fromtimestamp(value, tz=dt.UTC)
        seconds, microseconds = divmod(value, MICROSECONDS_PER_SECOND)
        return dt.datetime.fromtimestamp(seconds, tz=dt.UTC).replace(
            microsecond=microseconds,
        )
