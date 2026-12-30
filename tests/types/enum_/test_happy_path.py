from __future__ import annotations

from enum import IntEnum, StrEnum

import pytest

from sqlalchemy_kit.types import SQLEnum
from tests.types.happy_paths import happy_paths


class Status(IntEnum):
    """Integer values for enum tests."""

    FIRST = 1
    SECOND = 2


class Color(StrEnum):
    """String values for enum tests."""

    FIRST = "first"
    SECOND = "second"


@pytest.mark.parametrize("column_type", [SQLEnum(Status)])
class TestIntegerHappyPath(
    happy_paths(
        type_class=SQLEnum,
        left_values=[Status.FIRST, Status.SECOND],
        right_values=[Status.FIRST, Status.SECOND],
    ),
):
    """Exercise shared happy paths for integer enum values."""


@pytest.mark.parametrize("column_type", [SQLEnum(Color)])
class TestStringHappyPath(
    happy_paths(
        type_class=SQLEnum,
        left_values=[Color.FIRST, Color.SECOND],
        right_values=[Color.FIRST, Color.SECOND],
    ),
):
    """Exercise shared happy paths for string enum values."""
