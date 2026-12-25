"""Normalize mapped values without changing SQLAlchemy's stored state."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as PyDecimal
from typing import TYPE_CHECKING, Protocol, cast

from sqlalchemy import event, inspect
from sqlalchemy.orm import Mapper

from sqlalchemy_kit.types.datetime import UTCDateTime
from sqlalchemy_kit.types.decimal import Decimal

if TYPE_CHECKING:
    from collections.abc import Iterable


_CACHE_KEY = "sqlalchemy_kit.normalize_on_read"


class _Normalizer[T](Protocol):
    def normalize(self, value: T) -> T:
        """Return the normalized value."""
        ...


def _cache(target: object) -> dict[str, tuple[object, object]]:
    return cast(
        "dict[str, tuple[object, object]]",
        inspect(target).info.setdefault(_CACHE_KEY, {}),
    )


def _cache_loaded(target: object, _context: object) -> None:
    _cache_refreshed(target, _context, None)


def _cache_refreshed(
    target: object,
    _context: object,
    attrs: Iterable[str] | None,
) -> None:
    state = inspect(target)
    cache = _cache(target)
    # ORM bulk synchronization also emits refresh, but without a load context.
    if _context is None:
        for key in attrs or cache.copy():
            cache.pop(key, None)
        return
    for prop in state.mapper.column_attrs:
        if attrs is not None and prop.key not in attrs:
            continue
        if (
            isinstance(prop.columns[0].type, (Decimal, UTCDateTime))
            and prop.key in state.dict
        ):
            value = state.dict[prop.key]
            cache[prop.key] = (value, value)


class NormalizeOnRead:
    """Normalize Decimal and UTCDateTime mapped attributes when read."""

    def __getattribute__(self, name: str) -> object:
        """Return normalized mapped values without replacing their raw state."""
        value = super().__getattribute__(name)
        if name.startswith("_"):
            return value
        mapper = inspect(type(self), raiseerr=False)
        if not isinstance(mapper, Mapper):
            return value
        prop = mapper.column_attrs.get(name)
        if prop is None:
            return value
        column_type = prop.columns[0].type
        return _normalized(self, name, value, column_type)


def _normalized(
    target: object,
    name: str,
    value: object,
    column_type: object,
) -> object:
    if not isinstance(column_type, (Decimal, UTCDateTime)):
        return value
    cache = _cache(target)
    cached = cache.get(name)
    if cached is not None and cached[0] is value:
        return cached[1]
    if not (
        (isinstance(column_type, Decimal) and isinstance(value, PyDecimal))
        or (isinstance(column_type, UTCDateTime) and isinstance(value, dt.datetime))
    ):
        return value
    normalizer = cast("_Normalizer[PyDecimal | dt.datetime]", column_type)
    normalized = normalizer.normalize(value)
    # SQLAlchemy keeps the assigned object in state, including after flush.
    cache[name] = (value, normalized)
    return normalized


@event.listens_for(Mapper, "mapper_configured")
def _require_normalize_on_read(mapper: Mapper[object], model: type[object]) -> None:
    for attribute in mapper.column_attrs:
        if not issubclass(model, NormalizeOnRead) and any(
            isinstance(column.type, (Decimal, UTCDateTime))
            for column in attribute.columns
        ):
            msg = f"{model.__name__}.{attribute.key} requires NormalizeOnRead"
            raise TypeError(msg)
    if issubclass(model, NormalizeOnRead):
        event.listen(model, "load", _cache_loaded)
        event.listen(model, "refresh", _cache_refreshed)
