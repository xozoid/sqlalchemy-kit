from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import create_engine, insert, select
from sqlalchemy.exc import OperationalError, UnboundExecutionError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from sqlalchemy_kit import SessionMixin, SessionProvider

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from sqlalchemy import Engine


class Base(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


class Model(Base):
    __abstract__ = True


class Item(Base):
    __tablename__ = "item"

    value: Mapped[int] = mapped_column(primary_key=True)


class OtherBase(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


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
    with Session() as session, Base.set_session(session):
        result = owner.session()

    assert result is session


def test_session_other_base_is_unbound() -> None:
    with (
        Session() as session,
        Base.set_session(session),
        pytest.raises(UnboundExecutionError),
    ):
        OtherBase.session()


def test_session_other_base_binding_is_independent() -> None:
    with (
        Session() as first,
        Session() as second,
        Base.set_session(first),
        OtherBase.set_session(second),
    ):
        result = Base.session()

    assert result is first


def test_session_nested_binding_uses_inner_session(provider: SessionProvider) -> None:
    with (
        Session() as outer,
        Session() as inner,
        provider.set_session(outer),
        provider.set_session(inner),
    ):
        result = provider.session()

    assert result is inner


def test_session_restores_nested_binding(provider: SessionProvider) -> None:
    with Session() as outer, Session() as inner, provider.set_session(outer):
        with provider.set_session(inner):
            pass

        result = provider.session()

    assert result is outer


def test_session_restores_binding_after_exception(provider: SessionProvider) -> None:
    with Session() as outer, Session() as inner, provider.set_session(outer):
        msg = "failure"
        with pytest.raises(ValueError, match="failure"), provider.set_session(inner):
            raise ValueError(msg)

        result = provider.session()

    assert result is outer


def test_session_unbound_after_context(provider: SessionProvider) -> None:
    with Session() as session, provider.set_session(session):
        pass

    with pytest.raises(UnboundExecutionError):
        provider.session()


def test_session_thread_isolation(provider: SessionProvider) -> None:
    barrier = Barrier(2)

    def work() -> bool:
        with Session() as session, provider.set_session(session):
            barrier.wait(timeout=5)
            return provider.session() is session

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(work) for _ in range(2)]
        result = [future.result(timeout=10) for future in futures]

    assert result == [True, True]


def test_session_task_isolation(provider: SessionProvider) -> None:
    async def run() -> list[bool]:
        async def work(session: Session) -> bool:
            with provider.set_session(session):
                await asyncio.sleep(0)
                return provider.session() is session

        with Session() as first, Session() as second:
            return list(await asyncio.gather(work(first), work(second)))

    result = asyncio.run(run())

    assert result == [True, True]


def test_independent_commit_survives_outer_rollback(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with Session(engine) as outer, Session(engine) as inner:
        outer.begin()
        with inner.begin(), provider.set_session(inner):
            inner.execute(insert(Item).values(value=1))
        outer.execute(insert(Item).values(value=2))

        outer.rollback()

        result = outer.execute(select(Item.value)).scalars().all()

    assert result == [1]


def test_savepoint_release_does_not_survive_outer_rollback(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with Session(engine) as session, session.begin(), provider.set_session(session):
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
        Session(engine) as outer,
        Session(engine) as inner,
        outer.begin(),
        provider.set_session(outer),
    ):
        outer.execute(insert(Item).values(value=1))

        with pytest.raises(OperationalError, match="locked"):
            inner.execute(insert(Item).values(value=2))
