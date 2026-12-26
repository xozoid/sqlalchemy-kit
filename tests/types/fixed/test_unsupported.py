from __future__ import annotations

from inspect import signature
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import literal

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import _OP_SUPPORTED, _Element
from tests.types.fixed.helpers import ALL_OPERATORS

if TYPE_CHECKING:
    from collections.abc import Callable


def _accepts_arguments(operation: Callable[..., Any], count: int) -> bool:
    try:
        signature(operation).bind(*([None] * count))
    except TypeError:
        return False
    return True


UNSUPPORTED = [
    operation for operation in ALL_OPERATORS if operation not in _OP_SUPPORTED
]
UNARY = [operation for operation in UNSUPPORTED if _accepts_arguments(operation, 1)]
BINARY = [operation for operation in UNSUPPORTED if _accepts_arguments(operation, 2)]


@pytest.fixture(scope="session")
def value() -> _Element:
    return literal(1, Fixed(3))


@pytest.mark.parametrize("operation", UNARY)
def test_unsupported_unary_comparator_operation(
    value: _Element,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises((NotImplementedError, TypeError)):
        operation(value)


@pytest.mark.parametrize("operation", BINARY)
def test_unsupported_binary_comparator_operation(
    value: _Element,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises((NotImplementedError, TypeError)):
        operation(value, 2)


@pytest.mark.parametrize("operation", BINARY)
def test_unsupported_reverse_comparator_operation(
    value: _Element,
    operation: Callable[..., Any],
) -> None:
    with pytest.raises((NotImplementedError, TypeError)):
        operation(2, value)
