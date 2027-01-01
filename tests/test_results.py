from __future__ import annotations

from typing import TYPE_CHECKING, assert_type

import pytest
from sqlalchemy import select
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
    from collections.abc import Callable

    from _pytest.fixtures import FixtureRequest
    from sqlalchemy.engine import ScalarResult
    from sqlalchemy.orm import Session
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


@pytest.fixture(params=["model", "column"], ids=["Item.yield_", "col0"])
def stream(
    request: FixtureRequest,
    session: Session,
    tracked_results: list[ScalarResult[object]],
) -> ResultStream[object]:
    if request.param == "model":
        return Item.yield_()
    return col0(session, select(Item.name))


@pytest.mark.usefixtures("items")
def test_to_dict_tuple_maps_remaining_columns(session: Session) -> None:
    result = to_dict_tuple(session, select(Item.id, Item.name, Item.id))

    assert result == {1: ("a", 1), 2: ("b", 2)}


@pytest.mark.parametrize(
    "converter",
    [
        pytest.param(to_dict, id="to_dict"),
        pytest.param(to_dict_tuple, id="to_dict_tuple"),
    ],
)
def test_dict_converters_reject_duplicate_keys(
    session: Session,
    converter: Callable[..., object],
) -> None:
    session.add_all([Item(id=1, name="a"), Item(id=2, name="a")])

    with pytest.raises(ValueError, match="Duplicate lookup key"):
        converter(session, select(Item.name, Item.id))


@pytest.mark.usefixtures("items")
def test_col0_returns_selected_values(session: Session) -> None:
    result = list(col0(session, select(Item.name).order_by(Item.id)))

    assert result == ["a", "b"]


@pytest.mark.usefixtures("items")
@pytest.mark.parametrize(
    ("options", "batch_size"),
    [
        ({}, 100),
        ({"yield_per": 7}, 7),
        ({"yield_per": 100}, 100),
    ],
)
def test_col0_uses_batch_size(
    session: Session,
    observed_yield_per: list[int | None],
    options: dict[str, int],
    batch_size: int,
) -> None:
    list(col0(session, select(Item.name), **options))

    assert observed_yield_per == [batch_size]


@pytest.mark.usefixtures("items")
def test_to_dict_executes_select(session: Session) -> None:
    result = to_dict(session, select(Item.id, Item.name))

    assert result == {1: "a", 2: "b"}


@pytest.mark.usefixtures("items")
def test_first_returns_selected_value(session: Session) -> None:
    result = first(session, select(Item.name).order_by(Item.id))

    assert result == "a"


def test_first_empty_returns_none(session: Session) -> None:
    result = first(session, select(Item.name))

    assert result is None


@pytest.mark.usefixtures("items")
def test_first_limits_sql(
    session: Session,
    observed_statements: list[ClauseElement],
) -> None:
    first(session, select(Item.name))

    statement = observed_statements[0].compile(compile_kwargs={"literal_binds": True})

    assert "LIMIT 1" in str(statement).upper()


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
def test_any_compiles_for_sql_server(
    session: Session,
    observed_statements: list[ClauseElement],
) -> None:
    any_(session, select(Item.id))

    statement = observed_statements[0].compile(dialect=mssql.dialect())

    assert "WHERE EXISTS" in str(statement).upper()


@pytest.mark.usefixtures("items")
def test_stream_closes_result_after_partial_iteration(
    tracked_results: list[ScalarResult[object]],
    stream: ResultStream[object],
) -> None:
    next(stream)

    stream.close()

    assert tracked_results[0].closed


@pytest.mark.usefixtures("items")
def test_stream_closes_result_after_exhaustion(
    tracked_results: list[ScalarResult[object]],
    stream: ResultStream[object],
) -> None:
    list(stream)

    assert tracked_results[0].closed


def test_stream_close_before_iteration_does_not_execute(
    tracked_results: list[ScalarResult[object]],
    stream: ResultStream[object],
) -> None:
    stream.close()

    assert tracked_results == []


@pytest.mark.usefixtures("items")
def test_stream_context_closes_after_break(
    tracked_results: list[ScalarResult[object]],
    stream: ResultStream[object],
) -> None:
    with stream as values:
        for _ in values:
            break

    assert tracked_results[0].closed


def test_stream_context_without_iteration_does_not_execute(
    tracked_results: list[ScalarResult[object]],
    stream: ResultStream[object],
) -> None:
    with stream:
        pass

    assert tracked_results == []


@pytest.mark.usefixtures("items")
def test_stream_context_propagates_exception(
    tracked_results: list[ScalarResult[object]],
    stream: ResultStream[object],
) -> None:
    next(stream)
    msg = "failure"

    with pytest.raises(ValueError, match="failure"), stream:
        raise ValueError(msg)

    assert tracked_results[0].closed
