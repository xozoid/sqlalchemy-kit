from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal

from sqlalchemy_kit.types import Fixed, UTCDateTime
from tests.types.models import Amount3

if TYPE_CHECKING:
    from collections.abc import Callable


class CallableInstance:
    def __call__(self) -> int:
        return 1


@pytest.mark.parametrize("value", [CallableInstance(), partial(int, "1")])
def test_unnamed_callable_uses_descriptive_id(
    value: Callable[[], int],
    request: pytest.FixtureRequest,
) -> None:
    expected = (
        "CallableInstance" if isinstance(value, CallableInstance) else "partial(int)"
    )
    assert request.node.name.endswith(f"[{expected}]")
    assert value() == 1


@pytest.mark.parametrize("value", [func.sum, func.min, func.max, func.avg])
def test_sql_function_uses_function_name_as_id(
    value: Callable[..., Any],
    request: pytest.FixtureRequest,
) -> None:
    function = value()
    name = function.name

    assert request.node.name.endswith(f"[{name}]")


class Color(StrEnum):
    RED = "red"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (literal(Decimal("2.400"), Fixed(3)), "literal(2.400, Fixed(precision=3))"),
        (literal(Decimal("2.400"), Fixed(2)), "literal(2.400, Fixed(precision=2))"),
        (literal(1), "literal(1, Integer())"),
        (Amount3.value, "Amount3.value"),
        (Fixed(), "Fixed(precision=6)"),
        (Fixed(2), "Fixed(precision=2)"),
        (Fixed(3), "Fixed(precision=3)"),
        (UTCDateTime(), "UTCDateTime()"),
        (Color.RED, "Color.RED"),
        (object(), "object"),
    ],
)
def test_parameter_uses_descriptive_id(
    value: object,
    expected: str,
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.name.endswith(f"[{expected}-{expected}]")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal(2), "Decimal('2')"),
        (2, "2"),
        (Decimal("-1.25"), "Decimal('-1.25')"),
        ("-1.25", "-1.25"),
    ],
)
def test_decimal_ids_distinguish_similar_values(
    value: Decimal | int | str,
    expected: str,
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.name.endswith(f"[{expected}-{expected}]")
