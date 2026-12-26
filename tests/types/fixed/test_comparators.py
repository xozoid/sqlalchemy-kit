from __future__ import annotations

import operator as op
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import literal, select

from sqlalchemy_kit.types import Fixed
from tests.types.fixed.helpers import (
    prepare_right,
    truncate,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection

OPERATORS = [
    pytest.param(op.eq, marks=pytest.mark.xfail),
    pytest.param(op.ne, marks=pytest.mark.xfail),
    pytest.param(op.lt, marks=pytest.mark.xfail),
    pytest.param(op.le, marks=pytest.mark.xfail),
    pytest.param(op.gt, marks=pytest.mark.xfail),
    pytest.param(op.ge, marks=pytest.mark.xfail),
]


@pytest.mark.parametrize("operation", OPERATORS)
def test_fixed_comparison_matches_python(
    connection: Connection,
    operation: Callable[..., Any],
    left: Decimal,
    right: int | Decimal | str,
    right_precision: int | None,
) -> None:
    value = literal(left, Fixed(3))
    sql_right, python_right = prepare_right(right, right_precision, scalar_precision=3)
    expected = operation(truncate(left, 3), python_right)

    result = connection.scalar(select(operation(value, sql_right)))

    assert result == expected


@pytest.mark.parametrize("right", ["-1.25", -1, Decimal("-1.25")])
def test_fixed_comparison_binds_scalar(
    connection: Connection,
    right: int | Decimal | str,
) -> None:
    value = literal(Decimal(2), Fixed(3))

    result = connection.scalar(select(value > right))

    assert result is True
