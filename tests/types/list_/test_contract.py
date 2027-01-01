from __future__ import annotations

from types import GenericAlias
from typing import TYPE_CHECKING, cast

import pytest
from sqlalchemy import column
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit.types import List

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


def test_list_requires_an_element_type() -> None:
    with pytest.raises(TypeError, match="requires an element type"):
        List(cast("type[int]", object()))


@pytest.mark.parametrize("value", ["1", True])
def test_integer_list_rejects_non_integer_elements(value: object) -> None:
    with pytest.raises(TypeError, match="elements of type int"):
        List(int).encode(cast("int", value))


def test_list_bind_requires_a_list(engine: Engine) -> None:
    with pytest.raises(TypeError, match="requires a list"):
        List(int).process_bind_param(cast("list[int]", (1, 2)), engine.dialect)


def test_map_registers_list_annotation() -> None:
    typ = List.map(int)[GenericAlias(list, int)]

    assert isinstance(typ, List)
    assert typ.element_type is int
    assert typ.python_type is list


def test_map_applies_to_mapped_list_annotation() -> None:
    class MappedBase(DeclarativeBase):
        """A base with a list annotation map."""

        type_annotation_map = List.map(int)

    class MappedSample(MappedBase):
        """A row using the registered list type."""

        __tablename__ = "mapped_list_sample"

        id: Mapped[int] = mapped_column(primary_key=True)
        values: Mapped[list[int]]

    typ = MappedSample.__table__.c["values"].type

    assert isinstance(typ, List)
    assert cast("List[int]", typ).element_type is int
    MappedBase.registry.dispose()


@pytest.mark.parametrize(
    ("operation", "arguments"),
    [
        ("__lt__", ([1],)),
        ("__le__", ([1],)),
        ("__gt__", ([1],)),
        ("__ge__", ([1],)),
        ("asc", ()),
        ("desc", ()),
        ("nulls_first", ()),
        ("nulls_last", ()),
    ],
)
def test_list_rejects_sql_ordering(
    operation: str,
    arguments: tuple[object, ...],
) -> None:
    values = column("values", List(int))

    with pytest.raises(NotImplementedError):
        getattr(values, operation)(*arguments)
