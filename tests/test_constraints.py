from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypedDict

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, validates

from sqlalchemy_kit import clean_string, string_constraints

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


class Options(TypedDict):
    min_length: NotRequired[int]
    max_length: NotRequired[int]
    trim: NotRequired[bool]
    lowercase: NotRequired[bool]
    uppercase: NotRequired[bool]


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None]

    @validates("email")
    def clean_email(self, _key: str, value: str | None) -> str | None:  # ruff: ignore[unused-self]
        return clean_string(value, trim=True, lowercase=True)


@pytest.mark.parametrize(
    ("value", "options", "expected"),
    [
        (None, {}, None),
        (" A ", {}, " A "),
        (" \tA\t ", {"trim": True}, "\tA\t"),
        (" Ä ", {"trim": True, "lowercase": True}, "ä"),
        (" ß ", {"trim": True, "uppercase": True}, "SS"),
    ],
)
def test_clean_string(
    value: str | None,
    options: Options,
    expected: str | None,
) -> None:
    result = clean_string(
        value,
        trim=options.get("trim", False),
        lowercase=options.get("lowercase", False),
        uppercase=options.get("uppercase", False),
    )

    assert result == expected


def test_clean_string_rejects_conflicting_options() -> None:
    with pytest.raises(ValueError, match="lowercase and uppercase"):
        clean_string(None, lowercase=True, uppercase=True)


def test_clean_string_in_orm_validator() -> None:
    user = User(email=" EXAMPLE ")

    assert user.email == "example"


def test_orm_validator_accepts_none_assignment() -> None:
    user = User(email="example")

    user.email = None

    assert user.email is None


@pytest.fixture
def string_table(request: pytest.FixtureRequest, engine: Engine) -> Table:
    options: Options = request.param
    metadata = MetaData()
    table = Table(
        "strings",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("select", String),
        *string_constraints("select", **options),
    )
    metadata.create_all(engine)
    return table


@pytest.mark.parametrize(
    ("string_table", "value"),
    [
        ({}, " a "),
        ({"min_length": 2}, "ab"),
        ({"max_length": 2}, "ab"),
        ({"trim": True}, "a b"),
        ({"lowercase": True}, "abc"),
        ({"uppercase": True}, "ABC"),
        ({"min_length": 2}, None),
    ],
    indirect=["string_table"],
)
def test_string_constraints_accept_valid_values(
    engine: Engine,
    string_table: Table,
    value: str | None,
) -> None:
    with engine.begin() as connection:
        connection.execute(insert(string_table).values({"select": value}))


@pytest.mark.parametrize(
    ("string_table", "value"),
    [
        ({"min_length": 2}, "a"),
        ({"max_length": 2}, "abc"),
        ({"trim": True}, " a"),
        ({"trim": True}, "a "),
        ({"lowercase": True}, "ABC"),
        ({"uppercase": True}, "abc"),
    ],
    indirect=["string_table"],
)
def test_string_constraints_reject_invalid_values(
    engine: Engine,
    string_table: Table,
    value: str,
) -> None:
    with engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(insert(string_table).values({"select": value}))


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
