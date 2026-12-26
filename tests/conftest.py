from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Callable, Iterable, Iterator
from decimal import Decimal
from enum import Enum
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import URL, create_engine, func
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import InstrumentedAttribute
from sqlalchemy.sql.elements import BindParameter
from sqlalchemy.types import TypeEngine

from sqlalchemy_kit.engine import configure_all
from sqlalchemy_kit.types import Fixed
from tests.models import Base, Item

if TYPE_CHECKING:
    from _pytest.fixtures import FixtureRequest
    from psycopg import Connection as PsycopgConnection
    from sqlalchemy import Select
    from sqlalchemy.engine import Connection, Engine, ScalarResult


def _sqlalchemy_parametrize_id(val: object) -> str | None:
    if isinstance(val, BindParameter):
        bind = cast("BindParameter[Any]", val)
        type_id = _sqlalchemy_parametrize_id(bind.type)
        return f"literal({bind.value!s}, {type_id})"
    if isinstance(val, InstrumentedAttribute):
        return str(cast("InstrumentedAttribute[Any]", val))
    if isinstance(val, Fixed):
        return f"{type(val).__name__}(precision={val.precision})"
    if isinstance(val, TypeEngine):
        return repr(cast("TypeEngine[Any]", val))
    return None


def _callable_parametrize_id(val: Callable[..., Any]) -> str | None:
    if isinstance(val, type(func.sum)):
        try:
            function: object = val()
        except TypeError:
            return None
        name: object = getattr(function, "name", None)
        return name if isinstance(name, str) else None
    if isinstance(val, partial):
        return f"partial({getattr(val.func, '__name__', type(val.func).__name__)})"
    callable_name: object = getattr(val, "__name__", None)
    return callable_name if isinstance(callable_name, str) else type(val).__name__


def pytest_make_parametrize_id(  # ruff: ignore[too-many-return-statements]
    config: pytest.Config,
    val: object,
    argname: str,
) -> str | None:
    if isinstance(val, Enum):
        return f"{type(val).__name__}.{val.name}"
    if sql_id := _sqlalchemy_parametrize_id(val):
        return sql_id
    if isinstance(val, dt.date):
        return val.isoformat()
    if isinstance(val, Decimal):
        return repr(val)
    if isinstance(val, Iterable | Path):
        return str(cast("object", val))
    if callable(val):
        return _callable_parametrize_id(val)
    return "object" if type(val) is object else None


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
def configured_engine() -> Iterator[Callable[..., Engine]]:
    """Create configured engines and dispose of them after the test.

    Yields:
        A factory for configured engines.
    """
    engines: list[Engine] = []

    def create(url: str | URL, **kwargs: object) -> Engine:
        engine = create_engine(url, **kwargs)
        engines.append(engine)
        configure_all(engine)
        return engine

    yield create
    for engine in engines:
        engine.dispose()


@pytest.fixture
def engine_sqlite(tmp_path: Path, configured_engine: Callable[..., Engine]) -> Engine:
    """Create a SQLite engine with foreign keys enabled.

    Returns:
        An engine connected to a fresh SQLite database.
    """
    return configured_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"timeout": 0},
    )


@pytest.fixture
def engine_postgres(
    postgresql: PsycopgConnection[tuple[object, ...]],
    configured_engine: Callable[..., Engine],
) -> Engine:
    """Create a PostgreSQL engine with a UTC session timezone.

    Returns:
        An engine connected to a fresh PostgreSQL database.
    """
    info = postgresql.info
    url = URL.create(
        "postgresql+psycopg",
        username=info.user,
        password=info.password,
        host=info.host,
        port=info.port,
        database=info.dbname,
    )
    return configured_engine(url)


@pytest.fixture(
    params=["engine_sqlite", "engine_postgres"],
    ids=["sqlite", "postgresql"],
)
def engine(request: FixtureRequest) -> Engine:
    """Provide an engine for each supported database.

    Returns:
        The selected database engine.
    """
    return cast("Engine", request.getfixturevalue(request.param))


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Open a connection to each supported database.

    Yields:
        The database connection.
    """
    with engine.connect() as connection:
        yield connection


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Bind a session for the shared models on each supported database.

    Yields:
        The bound database session.
    """
    Base.metadata.create_all(engine)
    with Session(engine) as session, Base.set_session(session):
        yield session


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
