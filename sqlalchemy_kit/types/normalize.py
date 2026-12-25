"""Normalize mapped values without changing SQLAlchemy's stored state."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, ClassVar, Protocol, cast

from sqlalchemy import event, inspect
from sqlalchemy.orm import ColumnProperty, InstrumentedAttribute, Mapper

from sqlalchemy_kit.types.datetime import UTCDateTime
from sqlalchemy_kit.types.fixed import Fixed

if TYPE_CHECKING:
    from collections.abc import Iterable


_CACHE_KEY = "sqlalchemy_kit.normalize_on_read"
_ColumnType = Fixed | UTCDateTime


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
            isinstance(prop.columns[0].type, (Fixed, UTCDateTime))
            and prop.key in state.dict
        ):
            value = state.dict[prop.key]
            cache[prop.key] = (value, value)


class NormalizeOnRead:
    """Normalize Fixed and UTCDateTime mapped attributes when read."""

    sqlalchemy_kit_normalized_columns: ClassVar[dict[str, _ColumnType]] = {}

    def __getattribute__(self, name: str) -> object:
        """Return normalized mapped values without replacing their raw state."""
        value = super().__getattribute__(name)
        cls = type(self)
        columns = cls.sqlalchemy_kit_normalized_columns
        column_type = columns.get(name)
        if column_type is None:
            # NOTE: Declarative models can gain mapped columns after configuration.
            attribute = vars(cls).get(name)
            if isinstance(attribute, InstrumentedAttribute):
                instrumented = cast("InstrumentedAttribute[object]", attribute)
                if isinstance(instrumented.property, ColumnProperty):
                    candidate = instrumented.property.columns[0].type
                    if isinstance(candidate, (Fixed, UTCDateTime)):
                        columns[name] = column_type = candidate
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
    if not (
        (isinstance(column_type, Fixed) and isinstance(value, Decimal))
        or (isinstance(column_type, UTCDateTime) and isinstance(value, dt.datetime))
    ):
        return value
    normalizer = cast("_Normalizer[Decimal | dt.datetime]", column_type)
    normalized = normalizer.normalize(value)
    # SQLAlchemy keeps the assigned object in state, including after flush.
    cache[name] = (value, normalized)
    return normalized


@event.listens_for(Mapper, "mapper_configured")
def _require_normalize_on_read(mapper: Mapper[object], model: type[object]) -> None:
    for attribute in mapper.column_attrs:
        if not issubclass(model, NormalizeOnRead) and any(
            isinstance(column.type, (Fixed, UTCDateTime))
            for column in attribute.columns
        ):
            msg = f"{model.__name__}.{attribute.key} requires NormalizeOnRead"
            raise TypeError(msg)
    if issubclass(model, NormalizeOnRead):
        # Cache metadata per mapped class, including private attribute keys.
        model.sqlalchemy_kit_normalized_columns = {
            attribute.key: typ
            for attribute in mapper.column_attrs
            if isinstance(typ := attribute.columns[0].type, (Fixed, UTCDateTime))
        }
        event.listen(model, "load", _cache_loaded)
        event.listen(model, "refresh", _cache_refreshed)
