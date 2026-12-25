from __future__ import annotations

from typing import TYPE_CHECKING, assert_type, cast

import pytest
from sqlalchemy import event, select
from sqlalchemy.dialects import mssql

from sqlalchemy_kit import (
    ResultStream,
    any_,
    col0,
    count,
    first,
    to_dict,
    to_dict_tuple,
)
from tests.models import Item

if TYPE_CHECKING:
    from sqlalchemy.engine import ScalarResult
    from sqlalchemy.orm import ORMExecuteState, Session
    from sqlalchemy.sql.elements import ClauseElement

    assert_type(to_dict(Session(), select(Item.id, Item.name)), dict[int, str])
    assert_type(col0(Session(), select(Item.name)), ResultStream[str])
    assert_type(first(Session(), select(Item.name)), str | None)
    assert_type(any_(Session(), select(Item.name)), bool)
    assert_type(count(Session(), Item), int)
    assert_type(
        to_dict_tuple(Session(), select(Item.id, Item.name, Item.id)),
        dict[int, tuple[str, int]],
    )


@pytest.mark.usefixtures("items")
def test_to_dict_tuple_maps_remaining_columns(session: Session) -> None:
    result = to_dict_tuple(session, select(Item.id, Item.name, Item.id))

    assert result == {1: ("a", 1), 2: ("b", 2)}


def test_to_dict_tuple_duplicate_keys_raise(session: Session) -> None:
    session.add_all([Item(id=1, name="a"), Item(id=2, name="a")])

    with pytest.raises(ValueError, match="Duplicate lookup key"):
        to_dict_tuple(session, select(Item.name, Item.id))


@pytest.mark.usefixtures("items")
def test_col0_returns_selected_values(session: Session) -> None:
    result = list(col0(session, select(Item.name).order_by(Item.id)))

    assert result == ["a", "b"]


@pytest.fixture
def observed_batch_sizes(session: Session) -> list[int | None]:
    sizes: list[int | None] = []

    def record(state: ORMExecuteState) -> None:
        sizes.append(state.execution_options.get("yield_per"))

    event.listen(session, "do_orm_execute", record)
    return sizes


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize("batch_size", [7, 100])
def test_col0_uses_requested_batch_size(
    session: Session,
    observed_batch_sizes: list[int | None],
    batch_size: int,
) -> None:

    list(col0(session, select(Item.name), yield_per=batch_size))

    assert observed_batch_sizes == [batch_size]


@pytest.mark.usefixtures("items")
def test_col0_defaults_to_batch_size_100(
    session: Session,
    observed_batch_sizes: list[int | None],
) -> None:

    list(col0(session, select(Item.name)))

    assert observed_batch_sizes == [100]


@pytest.mark.usefixtures("items")
def test_to_dict_executes_select(session: Session) -> None:
    result = to_dict(session, select(Item.id, Item.name))

    assert result == {1: "a", 2: "b"}


def test_to_dict_rejects_duplicate_keys(session: Session) -> None:
    session.add_all([Item(id=1, name="a"), Item(id=2, name="a")])

    with pytest.raises(ValueError, match="Duplicate lookup key"):
        to_dict(session, select(Item.name, Item.id))


@pytest.mark.usefixtures("items")
def test_first_returns_selected_value(session: Session) -> None:
    result = first(session, select(Item.name).order_by(Item.id))

    assert result == "a"


def test_first_empty_returns_none(session: Session) -> None:
    result = first(session, select(Item.name))

    assert result is None


@pytest.mark.usefixtures("items")
def test_first_limits_sql(session: Session) -> None:
    statements: list[str] = []

    def record(state: ORMExecuteState) -> None:
        statement = cast("ClauseElement", state.statement)
        compiled = statement.compile(compile_kwargs={"literal_binds": True})
        statements.append(str(compiled))

    event.listen(session, "do_orm_execute", record)

    first(session, select(Item.name))

    assert "LIMIT 1" in statements[0].upper()


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize(("name", "expected"), [("a", True), ("missing", False)])
def test_any_checks_query(session: Session, name: str, expected: bool) -> None:
    result = any_(session, select(Item.id).where(Item.name == name))

    assert result is expected


@pytest.mark.usefixtures("items")
def test_count_filters_model(session: Session) -> None:
    result = count(session, Item, Item.name == "a")

    assert result == 1


def test_count_empty_model(session: Session) -> None:
    result = count(session, Item)

    assert result == 0


@pytest.mark.usefixtures("items")
def test_any_compiles_for_sql_server(session: Session) -> None:
    statements: list[str] = []

    def record(state: ORMExecuteState) -> None:
        statement = cast("ClauseElement", state.statement)
        statements.append(str(statement.compile(dialect=mssql.dialect())))

    event.listen(session, "do_orm_execute", record)

    any_(session, select(Item.id))

    assert "WHERE EXISTS" in statements[0].upper()


@pytest.mark.usefixtures("items")
def test_col0_closes_result_after_partial_iteration(
    session: Session,
    tracked_results: list[ScalarResult[object]],
) -> None:
    stream = col0(session, select(Item.name))
    next(stream)

    stream.close()

    assert tracked_results[0].closed


@pytest.mark.usefixtures("items")
def test_col0_closes_result_after_exhaustion(
    session: Session,
    tracked_results: list[ScalarResult[object]],
) -> None:
    stream = col0(session, select(Item.name))

    list(stream)

    assert tracked_results[0].closed


def test_col0_close_before_iteration_does_not_execute(
    session: Session,
    tracked_results: list[ScalarResult[object]],
) -> None:
    stream = col0(session, select(Item.name))

    stream.close()

    assert tracked_results == []


@pytest.mark.usefixtures("items")
def test_col0_context_closes_after_break(
    session: Session,
    tracked_results: list[ScalarResult[object]],
) -> None:
    with col0(session, select(Item.name)) as values:
        for _ in values:
            break

    assert tracked_results[0].closed


def test_col0_context_without_iteration_does_not_execute(
    session: Session,
    tracked_results: list[ScalarResult[object]],
) -> None:
    with col0(session, select(Item.name)):
        pass

    assert tracked_results == []
