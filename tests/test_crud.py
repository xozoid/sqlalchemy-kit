from __future__ import annotations

from typing import TYPE_CHECKING, assert_type

import pytest
from sqlalchemy import Select, inspect, literal, select
from sqlalchemy.exc import InvalidRequestError, MultipleResultsFound, NoResultFound
from sqlalchemy.orm import Session, object_session

from sqlalchemy_kit import CRUDMixin, ResultStream
from tests.models import Item

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import ScalarResult
    from sqlalchemy.sql.elements import ColumnElement

    assert_type(Item.where(), Select[Item])
    assert_type(Item.with_(Item.name), Select[str])
    assert_type(Item.with_(Item.id, Item.name), Select[int, str])
    assert_type(
        Item.with_(Item.id, Item.name, Item.id, Item.name, Item.id, Item.name),
        Select[int, str, int, str, int, str],
    )
    assert_type(
        Item.with_(Item.id, Item.name, Item.id, Item.name, Item.id, Item.name, Item.id),
        Select[int, str, int, str, int, str, int],
    )
    assert_type(
        Item.with_(
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
        ),
        Select[int, str, int, str, int, str, int, str],
    )
    assert_type(
        Item.with_(
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
        ),
        Select[int, str, int, str, int, str, int, str, int],
    )
    assert_type(
        Item.with_(
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
            Item.id,
            Item.name,
        ),
        Select[int, str, int, str, int, str, int, str, int, str],
    )
    assert_type(Item.yield_(), ResultStream[Item])
    assert_type(Item.all(Item.id > 0), list[Item])
    assert_type(Item.one(), Item)
    assert_type(Item.one_or_none(), Item | None)
    assert_type(Item.first(), Item | None)
    assert_type(Item.any_(), bool)


def test_where_composes_select(session: Session, items: list[Item]) -> None:
    statement = Item.where(Item.name == "a").order_by(Item.id)

    result = session.scalars(statement).all()

    assert result == [items[0]]


@pytest.mark.usefixtures("items")
def test_with_selects_filtered_columns(session: Session) -> None:
    statement = Item.with_(Item.id, Item.name).where(Item.name == "a")

    result = session.execute(statement).all()

    assert result == [(1, "a")]


@pytest.mark.usefixtures("items")
def test_with_selects_ten_columns(session: Session) -> None:
    statement = Item.with_(
        Item.id,
        Item.name,
        Item.id,
        Item.name,
        Item.id,
        Item.name,
        Item.id,
        Item.name,
        Item.id,
        Item.name,
    ).where(Item.id == 1)

    result = session.execute(statement).one()

    assert tuple(result) == (1, "a", 1, "a", 1, "a", 1, "a", 1, "a")


@pytest.mark.usefixtures("items")
def test_with_retains_model_from_for_literal(session: Session) -> None:
    statement = Item.with_(literal(1))

    result = session.scalars(statement).all()

    assert result == [1, 1]


@pytest.mark.usefixtures("session")
def test_all_empty_returns_list() -> None:
    result = Item.all()

    assert result == []


def test_all_returns_all_items(items: list[Item]) -> None:
    result = Item.all()

    assert set(result) == set(items)


def test_all_filters_multiple_criteria(items: list[Item]) -> None:
    result = Item.all(Item.id > 0, Item.name == "a")

    assert result == [items[0]]


def test_yield_filters_matches(items: list[Item]) -> None:
    result = list(Item.yield_(Item.name == "a"))

    assert result == [items[0]]


def test_one_returns_match(items: list[Item]) -> None:
    result = Item.one(Item.name == "a")

    assert result is items[0]


@pytest.mark.usefixtures("items")
def test_one_missing_raises() -> None:
    with pytest.raises(NoResultFound):
        Item.one(Item.name == "missing")


@pytest.mark.usefixtures("items")
def test_one_multiple_raises() -> None:
    with pytest.raises(MultipleResultsFound):
        Item.one()


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize("method", [Item.one_or_none, Item.first])
def test_optional_query_missing_returns_none(
    method: Callable[[ColumnElement[bool]], Item | None],
) -> None:
    result = method(Item.name == "missing")

    assert result is None


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize(("name", "expected"), [("a", True), ("missing", False)])
def test_any_matches_criteria(name: str, expected: bool) -> None:
    result = Item.any_(Item.name == name, Item.id > 0)

    assert result is expected


@pytest.mark.usefixtures("session")
def test_any_empty_table_returns_false() -> None:
    result = Item.any_()

    assert result is False


@pytest.mark.usefixtures("items")
def test_any_without_criteria_returns_true() -> None:
    result = Item.any_()

    assert result is True


@pytest.mark.usefixtures("items")
def test_count_filters_matches() -> None:
    result = Item.count(Item.name == "a")

    assert result == 1


@pytest.mark.usefixtures("session")
def test_create_flushes() -> None:
    item = Item.create(name="a")

    assert item.id is not None


def test_update_synchronizes_matching_object(items: list[Item]) -> None:
    values: dict[str, str] = {"name": "x"}

    result = Item.update(values, Item.name == "a", Item.id > 0)

    assert result == 1
    assert items[0].name == "x"
    assert items[1].name == "b"


def test_update_all_updates_every_row(items: list[Item]) -> None:
    result = Item.update_all({"name": "y"})

    assert result == 2
    assert [item.name for item in items] == ["y", "y"]


def test_delete_filters_rows(session: Session, items: list[Item]) -> None:
    result = Item.delete(Item.id == items[0].id, Item.name == "a")

    assert result == 1
    assert session.scalars(select(Item)).all() == [items[1]]


@pytest.mark.usefixtures("items")
def test_delete_all_removes_rows(session: Session) -> None:
    result = Item.delete_all()

    assert result == 2
    assert session.scalars(select(Item)).all() == []


@pytest.fixture
def session_after_create(session: Session) -> Session:
    Item.create(name="a")
    return session


def test_create_does_not_commit(session_after_create: Session) -> None:
    session_after_create.rollback()

    assert session_after_create.scalars(select(Item)).all() == []


@pytest.mark.usefixtures("session")
def test_save_adds_transient_item() -> None:
    item = Item(name="a")

    item.save()

    assert inspect(item).pending


def test_save_adds_detached_item(session: Session, items: list[Item]) -> None:
    item = items[0]
    session.expunge(item)

    item.save()

    assert item in session


def test_refresh_restores_database_value(items: list[Item]) -> None:
    item = items[0]
    item.name = "changed"

    item.refresh()

    assert item.name == "a"


def test_delete_inst_flushes(items: list[Item]) -> None:
    item = items[0]

    item.delete_inst()

    assert inspect(item).deleted


def test_expunge_inst_detaches_object(session: Session, items: list[Item]) -> None:
    item = items[0]

    item.expunge_inst()

    assert item not in session


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize("method", [Item.refresh, Item.delete_inst, Item.expunge_inst])
def test_transient_instance_operation_raises(
    method: Callable[[Item], None],
) -> None:
    item = Item(name="a")

    with pytest.raises(InvalidRequestError):
        method(item)


@pytest.mark.usefixtures("session")
@pytest.mark.parametrize(
    "method",
    [Item.save, Item.refresh, Item.delete_inst, Item.expunge_inst],
)
def test_other_session_rejected(
    method: Callable[[Item], None],
) -> None:
    item = Item(name="a")
    with Session() as other:
        other.add(item)

        with pytest.raises(ValueError, match="different session"):
            method(item)


def test_unavailable_rowcount_raises() -> None:
    with pytest.raises(RuntimeError, match="row count"):
        CRUDMixin._rowcount(object())  # pyright: ignore[reportPrivateUsage]


@pytest.mark.usefixtures("items")
def test_yield_uses_class_batch_size(
    observed_yield_per: list[int | None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Item, "__yield_per__", 2)

    list(Item.yield_())

    assert observed_yield_per == [2]


@pytest.mark.usefixtures("items")
def test_yield_keeps_session_bound_at_creation(session: Session) -> None:
    with (
        Item.yield_() as stream,
        Session(session.get_bind()) as other,
        Item.set_session(other),
    ):
        item = next(stream)

    assert object_session(item) is session


@pytest.fixture
def session_after_bulk_update(session: Session, items: list[Item]) -> Session:
    Item.update({"name": "changed"}, Item.id == items[0].id)
    return session


def test_bulk_update_rollback_restores_rows(session_after_bulk_update: Session) -> None:
    session_after_bulk_update.rollback()
    names = session_after_bulk_update.scalars(
        select(Item.name).order_by(Item.id),
    ).all()

    assert names == ["a", "b"]


@pytest.fixture
def session_after_bulk_delete(session: Session, items: list[Item]) -> Session:
    Item.delete(Item.id == items[0].id)
    return session


def test_bulk_delete_rollback_restores_rows(session_after_bulk_delete: Session) -> None:
    session_after_bulk_delete.rollback()
    names = session_after_bulk_delete.scalars(
        select(Item.name).order_by(Item.id),
    ).all()

    assert names == ["a", "b"]


@pytest.fixture
def session_after_instance_delete(session: Session, items: list[Item]) -> Session:
    items[0].delete_inst()
    return session


def test_instance_delete_rollback_restores_row(
    session_after_instance_delete: Session,
) -> None:
    session_after_instance_delete.rollback()
    names = session_after_instance_delete.scalars(
        select(Item.name).order_by(Item.id),
    ).all()

    assert names == ["a", "b"]


@pytest.mark.usefixtures("items")
def test_yield_closes_result_after_partial_iteration(
    tracked_results: list[ScalarResult[object]],
) -> None:
    stream = Item.yield_()
    next(stream)

    stream.close()

    assert tracked_results[0].closed


@pytest.mark.usefixtures("items")
def test_yield_context_closes_after_break(
    tracked_results: list[ScalarResult[object]],
) -> None:
    with Item.yield_() as items:
        for _ in items:
            break

    assert tracked_results[0].closed


@pytest.mark.usefixtures("items")
def test_yield_context_propagates_exception(
    tracked_results: list[ScalarResult[object]],
) -> None:
    def fail_stream() -> None:
        with Item.yield_() as items:
            next(items)
            msg = "failure"
            raise ValueError(msg)

    with pytest.raises(ValueError, match="failure"):
        fail_stream()

    assert tracked_results[0].closed
