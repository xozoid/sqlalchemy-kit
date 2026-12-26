from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal, select, union_all

from sqlalchemy_kit.types import Fixed
from tests.types.fixed.helpers import (
    python_operation,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection

OPERATORS = [
    func.sum,
    func.min,
    func.max,
    func.avg,
]


@pytest.mark.parametrize("operation", OPERATORS)
@pytest.mark.parametrize(
    "amounts",
    [
        (Decimal("2.400"), Decimal("2.401")),
        (Decimal("-2.400"), Decimal("1.200")),
        (Decimal("0.000"), Decimal("0.000")),
    ],
)
def test_fixed_aggregate_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    amounts: tuple[Decimal, Decimal],
) -> None:
    values = union_all(
        *(select(literal(amount, Fixed(3)).label("value")) for amount in amounts),
    ).subquery()
    aggregate = operation(values.c.value)
    expected = python_operation(operation)(amounts)

    result = connection.scalar(select(aggregate))

    assert result == expected
