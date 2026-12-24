from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

import pytest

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
