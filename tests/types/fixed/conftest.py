from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
from sqlalchemy import literal

from sqlalchemy_kit.types import Fixed
from tests.types.fixed.helpers import LEFT_VALUES, RIGHT_PRECISIONS, RIGHT_VALUES

if TYPE_CHECKING:
    from decimal import Decimal

    from sqlalchemy_kit.types.fixed import _Element


@pytest.fixture(scope="session")
def value() -> _Element:
    return literal(1, Fixed(3))


@pytest.fixture(params=LEFT_VALUES, scope="session")
def left(request: pytest.FixtureRequest) -> Decimal:
    """Provide a left operand for fixed-point SQL tests.

    Returns:
        A decimal value to bind as a fixed-point expression.
    """
    return cast("Decimal", request.param)


@pytest.fixture(params=RIGHT_VALUES, scope="session")
def right(request: pytest.FixtureRequest) -> int | Decimal | str:
    """Provide a right operand for fixed-point SQL tests.

    Returns:
        An integer, decimal, or decimal string.
    """
    return cast("int | Decimal | str", request.param)


@pytest.fixture(params=RIGHT_PRECISIONS, scope="session")
def right_precision(request: pytest.FixtureRequest) -> int | None:
    """Provide the precision of a right-hand SQL expression.

    Returns:
        A precision, or None to use a scalar operand.
    """
    return cast("int | None", request.param)
