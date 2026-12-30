from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import Integer
from sqlalchemy.orm import (
    DeclarativeBase,
    mapped_column,
    relationship,
)

from sqlalchemy_kit.types import Fixed, NormalizeOnRead, UTCDateTime

if TYPE_CHECKING:
    from tests.types.normalize.conftest import (
        LateChildProtocol,
        ModelProtocol,
        NodeProtocol,
        PlainProtocol,
        ProtectedProtocol,
    )


class PlainObject(NormalizeOnRead):
    value = "plain"


def test_unmapped_mixin_preserves_attributes() -> None:

    assert PlainObject().value == "plain"


def test_mapper_with_mixin_and_ordinary_column(
    orm_base: type[DeclarativeBase],
    model_protected: type[ProtectedProtocol],
) -> None:
    orm_base.registry.configure()
    item = model_protected(id=1, value=None)

    assert item.id == 1
    assert item.value is None


def test_mapped_model_exposes_normalized_columns(
    orm_base: type[DeclarativeBase],
    model_columns: type[ModelProtocol],
) -> None:
    orm_base.registry.configure()

    columns = model_columns.SQLALCHEMY_KIT_NORMALIZED_COLUMNS

    assert set(columns) == {"amount", "timestamp"}
    assert isinstance(columns["amount"], Fixed)
    assert isinstance(columns["timestamp"], UTCDateTime)


def test_mapper_without_normalized_columns_does_not_require_mixin(
    plain_orm_base: type[DeclarativeBase],
    model_plain: type[PlainProtocol],
) -> None:
    plain_orm_base.registry.configure()
    assert model_plain(id=1).id == 1


@pytest.mark.parametrize("column_type", [Fixed(), UTCDateTime()])
def test_mapper_requires_mixin(
    plain_orm_base: type[DeclarativeBase],
    model_unprotected: type[DeclarativeBase],
) -> None:
    assert model_unprotected.__tablename__ == "unprotected"
    with pytest.raises(
        TypeError,
        match=r"Unprotected\.value requires NormalizeOnRead",
    ):
        plain_orm_base.registry.configure()


def test_late_mapped_subclass_normalizes_inherited_columns(
    late_child: type[LateChildProtocol],
) -> None:
    item = late_child(
        value=Decimal("1.2349"),
        child_value=Decimal("2.345"),
    )

    assert item.value == Decimal("1.234")
    assert item.child_value == Decimal("2.34")


def test_column_added_after_configuration_is_normalized(
    orm_base: type[DeclarativeBase],
    model_dynamic: type[ModelProtocol],
) -> None:
    orm_base.registry.configure()
    name = "value"
    setattr(
        model_dynamic,
        name,
        mapped_column(Fixed(precision=3)),
    )
    item = model_dynamic(
        id=1,
        value=Decimal("1.2349"),
    )

    assert getattr(item, name) == Decimal("1.234")


def test_column_added_to_mapped_parent_is_normalized_in_child(
    orm_base: type[DeclarativeBase],
    model_parent: type[ModelProtocol],
    model_child: type[ModelProtocol],
) -> None:
    orm_base.registry.configure()
    name = "value"
    setattr(
        model_parent,
        name,
        mapped_column(Fixed(precision=3)),
    )
    item = model_child(
        id=1,
        value=Decimal("1.2349"),
    )

    assert getattr(item, name) == Decimal("1.234")


def test_dynamic_ordinary_columns_and_relationships_are_unchanged(
    orm_base: type[DeclarativeBase],
    model_node: type[NodeProtocol],
) -> None:
    orm_base.registry.configure()
    column_name = "number"
    relationship_name = "parent"
    setattr(
        model_node,
        column_name,
        mapped_column(Integer),
    )
    setattr(
        model_node,
        relationship_name,
        relationship(
            model_node,
            remote_side=[model_node.id],
        ),
    )
    item = model_node(id=1, number=42)

    assert getattr(item, column_name) == 42
    assert getattr(item, relationship_name) is None
