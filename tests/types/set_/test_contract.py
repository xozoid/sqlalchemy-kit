from __future__ import annotations

from types import GenericAlias
from typing import cast

import pytest
from sqlalchemy import column
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit.types import Set


def test_set_requires_an_element_type() -> None:
    with pytest.raises(TypeError, match="requires an element type"):
        Set(cast("type[int]", object()))


@pytest.mark.parametrize("value", ["1", True])
def test_integer_set_rejects_non_integer_elements(value: object) -> None:
    with pytest.raises(TypeError, match="elements of type int"):
        Set(int).encode(cast("int", value))


def test_map_registers_set_annotation() -> None:
    typ = Set.map(int)[GenericAlias(set, int)]

    assert isinstance(typ, Set)
    assert typ.element_type is int
    assert typ.python_type is set


def test_map_applies_to_mapped_set_annotation() -> None:
    class MappedBase(DeclarativeBase):
        """A base with a set annotation map."""

        type_annotation_map = Set.map(int)

    class MappedSample(MappedBase):
        """A row using the registered set type."""

        __tablename__ = "mapped_set_sample"

        id: Mapped[int] = mapped_column(primary_key=True)
        values: Mapped[set[int]]

    typ = MappedSample.__table__.c["values"].type

    assert isinstance(typ, Set)
    assert cast("Set[int]", typ).element_type is int
    MappedBase.registry.dispose()


@pytest.mark.parametrize(
    ("operation", "arguments"),
    [
        ("__lt__", ({1},)),
        ("__le__", ({1},)),
        ("__gt__", ({1},)),
        ("__ge__", ({1},)),
        ("asc", ()),
        ("desc", ()),
        ("nulls_first", ()),
        ("nulls_last", ()),
    ],
)
def test_set_rejects_sql_ordering(
    operation: str,
    arguments: tuple[object, ...],
) -> None:
    values = column("values", Set(int))

    with pytest.raises(NotImplementedError):
        getattr(values, operation)(*arguments)
