"""Normalize mapped values without changing SQLAlchemy's stored state."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, ClassVar, cast

from sqlalchemy import event, inspect
from sqlalchemy.orm import ColumnProperty, InstrumentedAttribute, Mapper

from sqlalchemy_kit.types.datetime_ import UTCDateTime
from sqlalchemy_kit.types.fixed import Fixed

if TYPE_CHECKING:
    from collections.abc import Iterable


_CACHE_KEY = "sqlalchemy_kit.normalize_on_read"
_ColumnType = Fixed | UTCDateTime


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
        if isinstance(prop.columns[0].type, _ColumnType) and prop.key in state.dict:
            value = state.dict[prop.key]
            cache[prop.key] = (value, value)


def _column_type(attribute: object) -> _ColumnType | None:
    if not isinstance(attribute, InstrumentedAttribute):
        return None
    instrumented = cast("InstrumentedAttribute[object]", attribute)
    if not isinstance(instrumented.property, ColumnProperty):
        return None
    candidate = instrumented.property.columns[0].type
    if not isinstance(candidate, _ColumnType):
        return None
    return candidate


class NormalizeOnRead:
    """Normalize Fixed and UTCDateTime mapped attributes when read."""

    SQLALCHEMY_KIT_NORMALIZED_COLUMNS: ClassVar[dict[str, _ColumnType]] = {}

    def __getattribute__(self, name: str) -> object:
        """Return normalized mapped values without replacing their raw state."""
        value = super().__getattribute__(name)
        cls = type(self)
        columns = cls.SQLALCHEMY_KIT_NORMALIZED_COLUMNS
        column_type = columns.get(name) or _column_type(vars(cls).get(name))
        if column_type is None:
            return value
        return _normalized(self, name, value, column_type)


def _normalized(
    target: object,
    name: str,
    value: object,
    column_type: _ColumnType,
) -> object:
    cache = _cache(target)
    cached = cache.get(name)
    if cached is not None and cached[0] is value:
        return cached[1]
    if isinstance(column_type, Fixed) and isinstance(value, Decimal):
        normalized = column_type.normalize(value)
    else:
        if not (
            isinstance(column_type, UTCDateTime) and isinstance(value, dt.datetime)
        ):
            return value
        normalized = column_type.normalize(value)
    # SQLAlchemy keeps the assigned object in state, including after flush.
    cache[name] = (value, normalized)
    return normalized


@event.listens_for(Mapper, "mapper_configured")
def _require_normalize_on_read(mapper: Mapper[object], model: type[object]) -> None:
    if issubclass(model, NormalizeOnRead):
        # Cache metadata per mapped class, including private attribute keys.
        model.SQLALCHEMY_KIT_NORMALIZED_COLUMNS = {
            attribute.key: typ
            for attribute in mapper.column_attrs
            if isinstance(typ := attribute.columns[0].type, _ColumnType)
        }
        event.listen(model, "load", _cache_loaded)
        event.listen(model, "refresh", _cache_refreshed)
        return
    for attribute in mapper.column_attrs:
        if any(isinstance(column.type, _ColumnType) for column in attribute.columns):
            msg = f"{model.__name__}.{attribute.key} requires NormalizeOnRead"
            raise TypeError(msg)
