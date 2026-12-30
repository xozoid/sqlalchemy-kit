from __future__ import annotations

from enum import IntEnum, StrEnum
from typing import TYPE_CHECKING, cast

import pytest

from sqlalchemy_kit.types import SQLEnum

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


class Status(IntEnum):
    READY = 1
    DONE = 2


class Color(StrEnum):
    RED = "red"


class OtherColor(StrEnum):
    RED = "red"


@pytest.mark.parametrize(("value", "expected"), [(Status.DONE, 2), (None, None)])
def test_enum_binds_integer(
    value: Status | None,
    expected: int | None,
    engine: Engine,
) -> None:
    result = SQLEnum(Status).process_bind_param(value, engine.dialect)

    assert result == expected


@pytest.mark.parametrize(("stored", "expected"), [(1, Status.READY), (None, None)])
def test_enum_reads_integer(
    stored: int | None,
    expected: Status | None,
    engine: Engine,
) -> None:
    result = SQLEnum(Status).process_result_value(stored, engine.dialect)

    assert result is expected


def test_enum_rejects_unknown_integer(engine: Engine) -> None:
    with pytest.raises(ValueError, match="99 is not a valid Status"):
        SQLEnum(Status).process_result_value(99, engine.dialect)


@pytest.mark.parametrize("value", [Color.RED, None])
def test_string_enum_bind(value: Color | None, engine: Engine) -> None:
    result = SQLEnum(Color).process_bind_param(value, engine.dialect)

    assert result == (value.value if value is not None else None)


@pytest.mark.parametrize("value", [Color.RED, None])
def test_string_enum_reads_value(value: Color | None, engine: Engine) -> None:
    stored = value.value if value is not None else None

    result = SQLEnum(Color).process_result_value(stored, engine.dialect)

    assert result is value


def test_string_enum_rejects_unknown_value(engine: Engine) -> None:
    with pytest.raises(ValueError, match="not a valid Color"):
        SQLEnum(Color).process_result_value("missing", engine.dialect)


@pytest.mark.parametrize("value", ["red", 1, OtherColor.RED])
def test_enum_rejects_invalid_bind(value: object, engine: Engine) -> None:
    with pytest.raises(TypeError, match="Color member"):
        SQLEnum(Color).process_bind_param(cast("Color", value), engine.dialect)
