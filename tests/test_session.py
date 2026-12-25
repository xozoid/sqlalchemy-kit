from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import create_engine, event, insert, select
from sqlalchemy.exc import OperationalError, UnboundExecutionError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from sqlalchemy_kit import SessionMixin, SessionProvider

if TYPE_CHECKING:
    from collections.abc import Iterator
    from contextlib import AbstractContextManager
    from pathlib import Path

    from sqlalchemy import Engine


class Base(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


class Model(Base):
    __abstract__ = True


class Item(Base):
    __tablename__ = "item"

    value: Mapped[int] = mapped_column(primary_key=True)


class TrackedSession(Session):
    closed = False

    def close(self) -> None:
        self.closed = True
        super().close()


class OtherBase(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


def _bound_session(
    owner: SessionProvider | type[SessionMixin],
    engine: Engine | None = None,
) -> AbstractContextManager[Session]:
    return owner.new_session(lambda: Session(engine))


@pytest.fixture
def provider() -> SessionProvider:
    return SessionProvider()


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"timeout": 0},
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.mark.parametrize("owner", [Base, Model, OtherBase])
def test_session_unbound_raises(owner: type[SessionMixin]) -> None:
    with pytest.raises(UnboundExecutionError, match="No session is bound"):
        owner.session()


def test_provider_unbound_raises(provider: SessionProvider) -> None:
    with pytest.raises(UnboundExecutionError, match="No session is bound"):
        provider.session()


@pytest.mark.parametrize("owner", [Base, Model])
def test_session_inherits_base_binding(owner: type[SessionMixin]) -> None:
    with _bound_session(Base) as session:
        result = owner.session()

    assert result is session


def test_session_other_base_is_unbound() -> None:
    with (
        _bound_session(Base),
        pytest.raises(UnboundExecutionError),
    ):
        OtherBase.session()


def test_session_other_base_binding_is_independent() -> None:
    with (
        _bound_session(Base) as first,
        _bound_session(OtherBase),
    ):
        result = Base.session()

    assert result is first


def test_session_nested_binding_uses_inner_session(provider: SessionProvider) -> None:
    with (
        _bound_session(provider),
        _bound_session(provider) as inner,
    ):
        result = provider.session()

    assert result is inner


def test_session_restores_nested_binding(provider: SessionProvider) -> None:
    with _bound_session(provider) as outer:
        with _bound_session(provider):
            pass

        result = provider.session()

    assert result is outer


def test_session_restores_binding_after_exception(provider: SessionProvider) -> None:
    with _bound_session(provider) as outer:
        msg = "failure"
        with pytest.raises(ValueError, match="failure"), _bound_session(provider):
            raise ValueError(msg)

        result = provider.session()

    assert result is outer


def test_session_unbound_after_context(provider: SessionProvider) -> None:
    with _bound_session(provider):
        pass

    with pytest.raises(UnboundExecutionError):
        provider.session()


def test_session_thread_isolation(provider: SessionProvider) -> None:
    barrier = Barrier(2)

    def work() -> bool:
        with _bound_session(provider) as session:
            barrier.wait(timeout=5)
            return provider.session() is session

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(work) for _ in range(2)]
        result = [future.result(timeout=10) for future in futures]

    assert result == [True, True]


def test_session_task_isolation(provider: SessionProvider) -> None:
    async def run() -> list[bool]:
        async def work() -> bool:
            with _bound_session(provider) as session:
                await asyncio.sleep(0)
                return provider.session() is session

        return list(await asyncio.gather(work(), work()))

    result = asyncio.run(run())

    assert result == [True, True]


def test_set_session_uses_caller_session() -> None:
    with Session() as session, Base.set_session(session):
        result = Base.session()

    assert result is session


def test_new_session_closes_created_session(provider: SessionProvider) -> None:
    with provider.new_session(TrackedSession) as session:
        pass

    assert session.closed


def test_new_session_bound_during_commit(provider: SessionProvider) -> None:
    session = Session()
    observed: list[Session] = []

    def record(_: Session) -> None:
        observed.append(provider.session())

    event.listen(session, "before_commit", record)

    with _bound_session(provider), provider.new_session(lambda: session):
        pass

    assert observed == [session]


def test_new_session_bound_during_rollback(provider: SessionProvider) -> None:
    session = Session()
    observed: list[Session] = []

    def record(_: Session) -> None:
        observed.append(provider.session())

    event.listen(session, "after_rollback", record)
    msg = "failure"

    with (
        _bound_session(provider),
        pytest.raises(ValueError, match="failure"),
        provider.new_session(lambda: session),
    ):
        raise ValueError(msg)

    assert observed == [session]


def test_new_session_commits_on_success(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with _bound_session(provider, engine) as session:
        session.execute(insert(Item).values(value=1))

    with Session(engine) as verify:
        result = verify.execute(select(Item.value)).scalars().all()

    assert result == [1]


def test_new_session_rolls_back_on_exception(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    def fail() -> None:
        with _bound_session(provider, engine) as session:
            session.execute(insert(Item).values(value=1))
            msg = "failure"
            raise ValueError(msg)

    with pytest.raises(ValueError, match="failure"):
        fail()

    with Session(engine) as verify:
        result = verify.execute(select(Item.value)).scalars().all()

    assert result == []


def test_independent_commit_survives_outer_rollback(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with Session(engine) as outer:
        outer.begin()
        with _bound_session(provider, engine) as inner:
            inner.execute(insert(Item).values(value=1))
        outer.execute(insert(Item).values(value=2))

        outer.rollback()

        result = outer.execute(select(Item.value)).scalars().all()

    assert result == [1]


def test_savepoint_release_does_not_survive_outer_rollback(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with _bound_session(provider, engine) as session:
        session.execute(insert(Item).values(value=1))
        with session.begin_nested():
            session.execute(insert(Item).values(value=2))

        session.rollback()

    with Session(engine) as verify:
        result = verify.execute(select(Item.value)).scalars().all()
    assert result == []


def test_independent_sqlite_writer_raises_when_locked(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with (
        _bound_session(provider, engine) as outer,
        Session(engine) as inner,
    ):
        outer.execute(insert(Item).values(value=1))

        with pytest.raises(OperationalError, match="locked"):
            inner.execute(insert(Item).values(value=2))
