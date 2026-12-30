from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import literal, select

from sqlalchemy_kit.types import Fixed

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection


def test_addition_with_different_precisions(connection: Connection) -> None:
    left = literal(Decimal("1.25"), Fixed(2))
    right = literal(Decimal("0.125"), Fixed(3))

    result = connection.scalar(select(left + right))

    assert result == Decimal("1.37")
