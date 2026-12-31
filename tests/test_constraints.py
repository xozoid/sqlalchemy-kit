from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypedDict

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, insert
from sqlalchemy.exc import IntegrityError

from sqlalchemy_kit import string_constraints

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


class Options(TypedDict):
    """Optional arguments to the constraint factory."""

    min_length: NotRequired[int]
    max_length: NotRequired[int]
    trim: NotRequired[bool]
    lowercase: NotRequired[bool]
    uppercase: NotRequired[bool]


@pytest.mark.parametrize(
    ("options", "value", "valid"),
    [
        ({}, " a ", True),
        ({"min_length": 2}, "a", False),
        ({"min_length": 2}, "ab", True),
        ({"max_length": 2}, "abc", False),
        ({"max_length": 2}, "ab", True),
        ({"trim": True}, " a", False),
        ({"trim": True}, "a ", False),
        ({"trim": True}, "a b", True),
        ({"lowercase": True}, "ABC", False),
        ({"lowercase": True}, "abc", True),
        ({"uppercase": True}, "abc", False),
        ({"uppercase": True}, "ABC", True),
        ({"min_length": 2}, None, True),
    ],
)
def test_string_constraints(
    engine: Engine,
    options: Options,
    value: str | None,
    valid: bool,
) -> None:
    metadata = MetaData()
    table = Table(
        "strings",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("select", String),
        *string_constraints("select", **options),
    )
    metadata.create_all(engine)

    with engine.begin() as connection:
        if valid:
            connection.execute(insert(table).values({"select": value}))
        else:
            with pytest.raises(IntegrityError):
                connection.execute(insert(table).values({"select": value}))


@pytest.mark.parametrize(
    "options",
    [
        {"min_length": -1},
        {"max_length": -1},
        {"min_length": 3, "max_length": 2},
        {"lowercase": True, "uppercase": True},
    ],
)
def test_invalid_options(options: Options) -> None:
    with pytest.raises(ValueError, match=r"length|lowercase"):
        string_constraints("name", **options)
