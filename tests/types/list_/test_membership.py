from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

import pytest
from sqlalchemy import select

from tests.types.list_.test_storage import Sample

if TYPE_CHECKING:
    from sqlalchemy import ColumnElement
    from sqlalchemy.orm import Session


class Membership(Protocol):
    """The list comparator's additional membership methods."""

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
            Sample(
                id=1,
                strings=["a,b", "100%", "a_b", "é", "'quote'", '"quote"', "!", "?"],
            ),
            Sample(id=2, strings=["a", "1000", "axb", "É"]),
            Sample(id=3, strings=[]),
            Sample(id=4, strings=None),
            Sample(id=5, strings=["A", "A_B", "100X", "'QUOTE'"]),
        ],
    )
    session.flush()
    return session


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("a,b", [1]),
        ("a", [2]),
        ("A", [5]),
        ("100%", [1]),
        ("100X", [5]),
        ("a_b", [1]),
        ("A_B", [5]),
        ("axb", [2]),
        ("é", [1]),
        ("É", [2]),
        ("'quote'", [1]),
        ("'QUOTE'", [5]),
        ('"quote"', [1]),
        ("!", [1]),
        ("?", [1]),
    ],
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
