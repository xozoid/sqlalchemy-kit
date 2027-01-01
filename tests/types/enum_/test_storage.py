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


@pytest.mark.parametrize(
    ("enum_type", "value", "expected"),
    [
        (Status, Status.DONE, 2),
        (Status, None, None),
        (Color, Color.RED, "red"),
        (Color, None, None),
    ],
)
def test_enum_binds_value(
    enum_type: type[IntEnum | StrEnum],
    value: IntEnum | StrEnum | None,
    expected: int | str | None,
    engine: Engine,
) -> None:
    result = SQLEnum(enum_type).process_bind_param(value, engine.dialect)

    assert result == expected


@pytest.mark.parametrize(
    ("enum_type", "stored", "expected"),
    [
        (Status, 1, Status.READY),
        (Status, None, None),
        (Color, "red", Color.RED),
        (Color, None, None),
    ],
)
def test_enum_reads_value(
    enum_type: type[IntEnum | StrEnum],
    stored: int | str | None,
    expected: IntEnum | StrEnum | None,
    engine: Engine,
) -> None:
    result = SQLEnum(enum_type).process_result_value(stored, engine.dialect)

    assert result is expected


@pytest.mark.parametrize(
    ("enum_type", "value", "message"),
    [(Status, 99, "99 is not a valid Status"), (Color, "missing", "not a valid Color")],
)
def test_enum_rejects_unknown_value(
    enum_type: type[IntEnum | StrEnum],
    value: int | str,
    message: str,
    engine: Engine,
) -> None:
    with pytest.raises(ValueError, match=message):
        SQLEnum(enum_type).process_result_value(value, engine.dialect)


@pytest.mark.parametrize("value", ["red", 1, OtherColor.RED])
def test_enum_rejects_invalid_bind(value: object, engine: Engine) -> None:
    with pytest.raises(TypeError, match="Color member"):
        SQLEnum(Color).process_bind_param(cast("Color", value), engine.dialect)
