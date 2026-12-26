from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func

if TYPE_CHECKING:
    from collections.abc import Callable


class CallableInstance:
    def __call__(self) -> int:
        return 1


@pytest.mark.parametrize("value", [CallableInstance(), partial(int, "1")])
def test_unnamed_callable_uses_default_id(
    value: Callable[[], int],
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.name.startswith("test_unnamed_callable_uses_default_id[value")
    assert value() == 1


@pytest.mark.parametrize("value", [func.sum, func.min, func.max, func.avg])
def test_sql_function_uses_function_name_as_id(
    value: Callable[..., Any],
    request: pytest.FixtureRequest,
) -> None:
    function = value()
    name = function.name

    assert request.node.name.endswith(f"[{name}]")
