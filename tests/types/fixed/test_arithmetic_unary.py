from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal, select

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import _OP_UNARY
from tests.types.fixed.helpers import python_operation, truncate

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection


@pytest.mark.parametrize("operation", _OP_UNARY)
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


@pytest.mark.parametrize("value", [Decimal("1.2345"), None])
def test_negation_preserves_fixed_result_type(
    connection: Connection,
    value: Decimal | None,
) -> None:
    expression = -literal(value, Fixed(4))

    assert isinstance(expression.type, Fixed)
    assert expression.type.precision == 4
    assert connection.scalar(select(expression)) == (
        -value if value is not None else None
    )
