from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Iterable, Iterator
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from tests.models import Base, Item

if TYPE_CHECKING:
    from _pytest.fixtures import FixtureRequest
    from sqlalchemy import Select
    from sqlalchemy.engine import ScalarResult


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


@pytest.fixture
def session() -> Iterator[Session]:
    """Bind a session for the shared model hierarchy.

    Yields:
        The bound session.
    """
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session, Base.set_session(session):
        yield session
    engine.dispose()


@pytest.fixture
def items(session: Session) -> list[Item]:
    """Create and commit two items in the bound session.

    Returns:
        The created items.
    """
    items = [Item(id=1, name="a"), Item(id=2, name="b")]
    session.add_all(items)
    session.commit()
    return items


@pytest.fixture
def tracked_results(
    session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> list[ScalarResult[object]]:
    """Capture scalar results produced by the bound session.

    Returns:
        The captured results.
    """
    results: list[ScalarResult[object]] = []
    scalars = session.scalars

    def track[T](statement: Select[T]) -> ScalarResult[T]:
        result = scalars(statement)
        results.append(cast("ScalarResult[object]", result))
        return result

    monkeypatch.setattr(session, "scalars", track)
    return results
