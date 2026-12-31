from __future__ import annotations

import pytest

from sqlalchemy_kit.types import List
from tests.types.happy_paths import happy_paths


@pytest.mark.parametrize("column_type", [List(int)])
class TestHappyPath(
    happy_paths(
        type_class=List,
        left_values=[[], [1], [2, 1, 1]],
        right_values=[[], [1], [2, 1, 1]],
    ),
):
    """Exercise shared happy paths for lists."""
