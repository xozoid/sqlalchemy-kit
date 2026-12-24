from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

if TYPE_CHECKING:
    from _pytest.fixtures import FixtureRequest


def pytest_make_parametrize_id(
    config: pytest.Config,
    val: object,
    argname: str,
) -> str | None:
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, Iterable | Decimal | Path):
        return str(cast("object", val))
    if callable(val):
        name: object = getattr(val, "__name__", None)
        return name if isinstance(name, str) else None
    return None


@pytest.fixture(scope="session")
def data_dir() -> Path:
    """Return the directory containing test data."""
    return Path(__file__).parent / "data"


@pytest.fixture
def data(tmp_path: Path, request: FixtureRequest, data_dir: Path) -> Path:
    """Copy the selected test data into a temporary directory.

    Returns:
        The temporary directory.
    """
    topic = request.path.stem.removeprefix("test_")
    default = request.node.name.removeprefix("test_")
    case = cast("str", getattr(request, "param", default))
    source = data_dir / topic / case
    if source.is_dir():
        shutil.copytree(source, tmp_path, dirs_exist_ok=True)
    else:
        shutil.copyfile(source, tmp_path / source.name)
    return tmp_path
