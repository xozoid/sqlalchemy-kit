from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy_kit.types import Set

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


def test_equal_float_zeros_have_same_storage(engine: Engine) -> None:
    typ = Set(float)

    result = typ.process_bind_param({-0.0}, engine.dialect)

    assert result == typ.process_bind_param({0.0}, engine.dialect)


def test_equal_float_zeros_have_same_membership_token() -> None:
    typ = Set(float)

    result = typ.encode(-0.0)

    assert result == typ.encode(0.0)
