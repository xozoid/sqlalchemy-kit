from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from tests.types.fixed.helpers import LEFT_VALUES, RIGHT_PRECISIONS, RIGHT_VALUES

if TYPE_CHECKING:
    from decimal import Decimal


@pytest.fixture(params=LEFT_VALUES)
def left(request: pytest.FixtureRequest) -> Decimal:
    """Provide a left operand for fixed-point SQL tests.

    Returns:
        A decimal value to bind as a fixed-point expression.
    """
    return cast("Decimal", request.param)


@pytest.fixture(params=RIGHT_VALUES)
def right(request: pytest.FixtureRequest) -> int | Decimal | str:
    """Provide a right operand for fixed-point SQL tests.

    Returns:
        An integer, decimal, or decimal string.
    """
    return cast("int | Decimal | str", request.param)


@pytest.fixture(params=RIGHT_PRECISIONS)
def right_precision(request: pytest.FixtureRequest) -> int | None:
    """Provide the precision of a right-hand SQL expression.

    Returns:
        A precision, or None to use a scalar operand.
    """
    return cast("int | None", request.param)
