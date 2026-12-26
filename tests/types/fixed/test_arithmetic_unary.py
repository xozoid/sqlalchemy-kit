from __future__ import annotations

import operator as op
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal, select

from sqlalchemy_kit.types import Fixed
from tests.types.fixed.helpers import python_operation, truncate

if TYPE_CHECKING:
    from collections.abc import Callable
    from decimal import Decimal

    from sqlalchemy.engine import Connection


OPERATORS = [
    op.neg,
    func.abs,
]

UNSUPPORTED = [
    op.pos,
    op.abs,
]


@pytest.mark.parametrize("operation", OPERATORS)
def test_fixed_unary_arithmetic_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    left: Decimal,
) -> None:
    value = literal(left, Fixed(3))

    expression = operation(value)
    if isinstance(operation, type(func.abs)):
        expression = operation(value, type_=value.type)
    result = connection.scalar(select(expression))

    assert result == python_operation(operation)(truncate(left, 3))


@pytest.mark.parametrize("operation", UNSUPPORTED)
def test_fixed_unsupported_unary_arithmetic_raises(
    operation: Callable[..., Any],
) -> None:
    with pytest.raises(TypeError):
        operation(literal(1, Fixed(3)))
