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
    """Optional arguments to the constraint factory."""

    min_length: NotRequired[int]
    max_length: NotRequired[int]
    trim: NotRequired[bool]
    lowercase: NotRequired[bool]
    uppercase: NotRequired[bool]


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
    assert (
        clean_string(
            value,
            trim=options.get("trim", False),
            lowercase=options.get("lowercase", False),
            uppercase=options.get("uppercase", False),
        )
        == expected
    )


def test_clean_string_rejects_conflicting_options() -> None:
    with pytest.raises(ValueError, match="lowercase and uppercase"):
        clean_string(None, lowercase=True, uppercase=True)


def test_clean_string_in_orm_validator() -> None:
    class Base(DeclarativeBase):
        pass

    class User(Base):
        __tablename__ = "users"
        id: Mapped[int] = mapped_column(primary_key=True)
        email: Mapped[str | None]

        @validates("email")
        def clean_email(self, _key: str, value: str | None) -> str | None:  # ruff: ignore[unused-self]
            return clean_string(value, trim=True, lowercase=True)

    user = User(email=" EXAMPLE ")
    assert user.email == "example"
    user.email = None
    assert user.email is None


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
