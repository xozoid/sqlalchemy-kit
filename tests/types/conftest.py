from __future__ import annotations

import os
from typing import TYPE_CHECKING, ClassVar

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session

from sqlalchemy_kit import CRUDMixin, SessionProvider
from sqlalchemy_kit.types import Decimal as SQLDecimal
from sqlalchemy_kit.types import UTCDateTime

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.engine import Connection


class Base(CRUDMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()
    type_annotation_map: ClassVar = {
        **SQLDecimal.map(),
        **UTCDateTime.map(),
    }


@pytest.fixture(params=["sqlite", "postgresql"])
def connection(request: pytest.FixtureRequest) -> Iterator[Connection]:
    """Provide a connection with test models inside a rolled-back transaction.

    Yields:
        A connection with an active transaction.
    """
    if request.param == "postgresql":
        url = os.environ.get("SQLALCHEMY_KIT_POSTGRESQL_URL")
        if not url:
            pytest.skip("Set SQLALCHEMY_KIT_POSTGRESQL_URL to test PostgreSQL")
    else:
        url = "sqlite://"
    engine = create_engine(url)
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            if connection.dialect.name == "postgresql":
                connection.execute(text("SET TIME ZONE 'UTC'"))
            Base.metadata.create_all(connection, checkfirst=False)
            with Session(connection) as session, Base.set_session(session):
                yield connection
        finally:
            if transaction.is_active:
                transaction.rollback()
    engine.dispose()
