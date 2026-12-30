from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from functools import partial

import pytest
from sqlalchemy import func, literal

from sqlalchemy_kit.types import Fixed, UTCDateTime
from tests.types.models import Amount


class CallableInstance:
    def __call__(self) -> int:
        return 1


class Color(StrEnum):
    RED = "red"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (CallableInstance(), "CallableInstance"),
        (partial(int, "1"), "partial(int)"),
        (func.sum, "sum"),
        (func.min, "min"),
        (func.max, "max"),
        (func.avg, "avg"),
        (literal(Decimal("2.400"), Fixed(3)), "literal(2.400, Fixed(precision=3))"),
        (literal(Decimal("2.400"), Fixed(2)), "literal(2.400, Fixed(precision=2))"),
        (literal(1), "literal(1, Integer())"),
        (Amount.value, "Amount.value"),
        (Fixed(), "Fixed(precision=6)"),
        (Fixed(2), "Fixed(precision=2)"),
        (Fixed(3), "Fixed(precision=3)"),
        (UTCDateTime(), "UTCDateTime()"),
        (Color.RED, "Color.RED"),
        (object(), "object"),
        (Decimal(2), "Decimal('2')"),
        (2, "2"),
        (Decimal("-1.25"), "Decimal('-1.25')"),
        ("-1.25", "-1.25"),
    ],
)
def test_parameter_uses_descriptive_id(
    value: object,
    expected: str,
    request: pytest.FixtureRequest,
) -> None:
    node_name = request.node.name

    assert node_name.endswith(f"[{expected}-{expected}]")
