from __future__ import annotations

from typing import TYPE_CHECKING, assert_type

import pytest

from tests.models import Item

if TYPE_CHECKING:
    assert_type(Item.lut(Item.id, Item.name), dict[int, str])
    assert_type(Item.lut(Item.name, Item.id), dict[str, int])


@pytest.mark.usefixtures("items")
def test_lut_filters_rows() -> None:
    result = Item.lut(Item.id, Item.name, Item.id == 1)

    assert result == {1: "a"}


@pytest.mark.usefixtures("items")
def test_lut_reverses_key_and_value() -> None:
    result = Item.lut(Item.name, Item.id)

    assert result == {"a": 1, "b": 2}
