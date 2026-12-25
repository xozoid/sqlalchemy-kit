from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import event, insert, select
from sqlalchemy.exc import OperationalError, UnboundExecutionError
from sqlalchemy.orm import DeclarativeBase, Session

from sqlalchemy_kit import SessionMixin, SessionProvider
from tests.models import Base as SharedBase
from tests.models import Item

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from sqlalchemy import Engine


class Base(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


class Model(Base):
    __abstract__ = True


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


@pytest.mark.usefixtures("session")
def test_new_session_commits_on_success(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with _bound_session(provider, engine) as new_session:
        new_session.execute(insert(Item).values(id=1, name="a"))

    with Session(engine) as verify:
        result = verify.execute(select(Item.id)).scalars().all()

    assert result == [1]


@pytest.mark.usefixtures("session")
def test_new_session_rolls_back_on_exception(
    engine: Engine,
    provider: SessionProvider,
) -> None:

    def fail() -> None:
        with _bound_session(provider, engine) as new_session:
            new_session.execute(insert(Item).values(id=1, name="a"))
            msg = "failure"
            raise ValueError(msg)

    with pytest.raises(ValueError, match="failure"):
        fail()

    with Session(engine) as verify:
        result = verify.execute(select(Item.id)).scalars().all()

    assert result == []


@pytest.mark.usefixtures("session")
def test_independent_commit_survives_outer_rollback(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with Session(engine) as outer:
        outer.begin()
        with _bound_session(provider, engine) as inner:
            inner.execute(insert(Item).values(id=1, name="a"))
        outer.execute(insert(Item).values(id=2, name="b"))

        outer.rollback()

        result = outer.execute(select(Item.id)).scalars().all()

    assert result == [1]


@pytest.mark.usefixtures("session")
def test_savepoint_release_does_not_survive_outer_rollback(
    engine: Engine,
    provider: SessionProvider,
) -> None:
    with _bound_session(provider, engine) as new_session:
        new_session.execute(insert(Item).values(id=1, name="a"))
        with new_session.begin_nested():
            new_session.execute(insert(Item).values(id=2, name="b"))

        new_session.rollback()

    with Session(engine) as verify:
        result = verify.execute(select(Item.id)).scalars().all()
    assert result == []


def test_independent_sqlite_writer_raises_when_locked(
    engine_sqlite: Engine,
    provider: SessionProvider,
) -> None:
    SharedBase.metadata.create_all(engine_sqlite)
    with (
        _bound_session(provider, engine_sqlite) as outer,
        Session(engine_sqlite) as inner,
    ):
        outer.execute(insert(Item).values(id=1, name="a"))

        with pytest.raises(OperationalError, match="locked"):
            inner.execute(insert(Item).values(id=2, name="b"))


def test_independent_postgresql_writers_can_commit_separately(
    engine_postgres: Engine,
    provider: SessionProvider,
) -> None:
    SharedBase.metadata.create_all(engine_postgres)
    with _bound_session(provider, engine_postgres) as outer:
        outer.execute(insert(Item).values(id=1, name="a"))
        with _bound_session(provider, engine_postgres) as inner:
            inner.execute(insert(Item).values(id=2, name="b"))
        outer.rollback()

    with Session(engine_postgres) as verify:
        result = verify.scalars(select(Item.id)).all()

    assert result == [2]
