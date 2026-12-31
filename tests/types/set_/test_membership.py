from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

import pytest
from sqlalchemy import column, literal, select

from sqlalchemy_kit.types import Set
from tests.types.set_.test_storage import Sample

if TYPE_CHECKING:
    from sqlalchemy import ColumnElement
    from sqlalchemy.orm import Session


class Membership(Protocol):
    """The set comparator's additional membership methods."""

    def contains_any(self, *values: str) -> ColumnElement[bool]: ...

    def contains_all(self, *values: str) -> ColumnElement[bool]: ...


@pytest.fixture
def label_rows(session: Session) -> Session:
    """Store values that distinguish exact matches from substrings.

    Returns:
        The database session.
    """
    session.add_all(
        [
            Sample(id=1, strings={"a,b", "100%", "a_b", "é"}),
            Sample(id=2, strings={"a", "1000", "axb", "É"}),
            Sample(id=3, strings=set()),
            Sample(id=4, strings=None),
        ],
    )
    session.flush()
    return session


@pytest.mark.parametrize(
    ("label", "expected"),
    [("a,b", [1]), ("a", [2]), ("100%", [1]), ("a_b", [1]), ("é", [1]), ("É", [2])],
)
def test_contains_matches_complete_encoded_values(
    label_rows: Session,
    label: str,
    expected: list[int],
) -> None:
    statement = select(Sample.id).where(Sample.strings.contains(label))

    result = label_rows.scalars(statement.order_by(Sample.id)).all()

    assert result == expected


def test_contains_any_matches_either_value(label_rows: Session) -> None:
    labels = cast("Membership", Sample.strings)
    statement = select(Sample.id).where(labels.contains_any("a,b", "a"))

    result = label_rows.scalars(statement.order_by(Sample.id)).all()

    assert result == [1, 2]


def test_contains_all_requires_every_value(label_rows: Session) -> None:
    labels = cast("Membership", Sample.strings)
    statement = select(Sample.id).where(labels.contains_all("a,b", "a_b"))

    result = label_rows.scalars(statement).all()

    assert result == [1]


@pytest.mark.parametrize("method", ["contains_any", "contains_all"])
def test_membership_requires_values(method: str) -> None:
    labels = cast("Membership", Sample.strings)

    with pytest.raises(ValueError, match="at least one"):
        getattr(labels, method)()


@pytest.mark.parametrize("options", [{"escape": "!"}, {"autoescape": True}])
def test_contains_rejects_string_matching_options(options: dict[str, object]) -> None:
    with pytest.raises(TypeError, match="does not accept string matching options"):
        Sample.strings.contains("a", **options)


@pytest.mark.parametrize(
    ("stored", "expected"),
    [("", False), ("%N", True), (",1", True), ("1", False), (None, None)],
)
def test_nullable_set_membership(
    session: Session,
    stored: str | None,
    expected: bool | None,
) -> None:
    typ = Set[int | None](int | None)
    expression = column("values", typ).contains(None)
    statement = select(expression).select_from(
        select(literal(stored).label("values")).subquery(),
    )

    result = session.scalar(statement)

    assert result is expected


@pytest.mark.parametrize(
    ("stored", "expected"),
    [("", False), ("%N", True), (",1", True), ("1", False)],
)
def test_compact_set_membership(session: Session, stored: str, expected: bool) -> None:
    typ = Set(int, compact=True)
    expression = column("values", typ).contains(0)
    statement = select(expression).select_from(
        select(literal(stored).label("values")).subquery(),
    )

    result = session.scalar(statement)

    assert result is expected
