from __future__ import annotations

from decimal import Decimal

import pytest

from sqlalchemy_kit.types import Fixed
from sqlalchemy_kit.types.fixed import _truncate
from tests.types.happy_paths import happy_paths


@pytest.mark.parametrize(
    "column_type",
    [Fixed(3)],
)
class TestHappyPath(
    happy_paths(
        type_class=Fixed,
        left_values=[Decimal("-1.25"), Decimal(0), Decimal(2)],
        right_values=[
            Decimal("-1.25"),
            Decimal(0),
            Decimal(2),
            2,
            "-1.25",
        ],
        normalize_right=Decimal,
        normalize_expected=lambda value: _truncate(value, 3, as_decimal=True),
    ),
):
    """Exercise shared happy paths for fixed-point values."""
