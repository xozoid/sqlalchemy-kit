from __future__ import annotations

from typing import TYPE_CHECKING, assert_type

import pytest
from sqlalchemy import literal

from tests.models import Item

if TYPE_CHECKING:
    from sqlalchemy.sql import SQLColumnExpression

    assert_type(Item.lut(Item.id, Item.name), dict[int, str])
    assert_type(Item.lut(Item.name, Item.id), dict[str, int])


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize(
    ("key", "value"),
    [
        pytest.param(Item.id, Item.name, id="columns"),
        pytest.param(literal(1), literal("a"), id="literals"),
    ],
)
def test_lut_filters_rows(
    key: SQLColumnExpression[int],
    value: SQLColumnExpression[str],
) -> None:
    result = Item.lut(key, value, Item.id == 1)

    assert result == {1: "a"}


@pytest.mark.usefixtures("items")
def test_lut_reverses_key_and_value() -> None:
    result = Item.lut(Item.name, Item.id)

    assert result == {"a": 1, "b": 2}


@pytest.mark.usefixtures("session")
def test_lut_literals_empty_table() -> None:
    result = Item.lut(literal(1), literal("a"))

    assert result == {}


@pytest.mark.usefixtures("items")
def test_lut_literals_reject_duplicate_keys() -> None:
    with pytest.raises(ValueError, match="Duplicate lookup key"):
        Item.lut(literal(1), literal("a"))
