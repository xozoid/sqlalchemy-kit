from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import inspect, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit.types import Decimal as SQLDecimal
from sqlalchemy_kit.types import NormalizeOnRead, UTCDateTime
from tests.types.test_datetime import Event
from tests.types.test_decimal import Amount3

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.orm import Session


@pytest.fixture
def amount() -> Amount3:
    """Provide an amount with more precision than its column stores.

    Returns:
        A transient amount.
    """
    return Amount3(value=Decimal("1.2349"))


@pytest.fixture
def stored_amount(session: Session) -> Amount3:
    """Persist an amount with more precision than its column stores.

    Returns:
        The persisted amount.
    """
    return Amount3.create(value=Decimal("1.2349"))


@pytest.fixture
def normalize_spy() -> Iterator[MagicMock]:
    """Track decimal normalization calls while preserving their behavior.

    Yields:
        The normalization spy.
    """
    with patch.object(
        SQLDecimal,
        "normalize",
        autospec=True,
        side_effect=SQLDecimal.normalize,
    ) as normalize:
        yield normalize


def test_unmapped_mixin_preserves_attributes() -> None:
    class Plain(NormalizeOnRead):
        value = "plain"

    assert Plain().value == "plain"


def test_mapper_with_mixin_and_ordinary_column() -> None:
    class ProtectedBase(NormalizeOnRead, DeclarativeBase):
        pass

    class Protected(ProtectedBase):
        __tablename__ = "protected"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[Decimal | None] = mapped_column(SQLDecimal())

    ProtectedBase.registry.configure()
    item = Protected(id=1, value=None)

    assert item.id == 1
    assert item.value is None
    ProtectedBase.registry.dispose()


def test_mapper_without_normalized_columns_does_not_require_mixin() -> None:
    class PlainBase(DeclarativeBase):
        pass

    class Plain(PlainBase):
        __tablename__ = "plain"
        id: Mapped[int] = mapped_column(primary_key=True)

    PlainBase.registry.configure()

    assert Plain(id=1).id == 1
    PlainBase.registry.dispose()


@pytest.mark.parametrize("column_type", [SQLDecimal(), UTCDateTime()])
def test_mapper_requires_mixin(column_type: SQLDecimal | UTCDateTime) -> None:
    class UnprotectedBase(DeclarativeBase):
        pass

    class Unprotected(UnprotectedBase):
        __tablename__ = "unprotected"
        id: Mapped[int] = mapped_column(primary_key=True)
        value = mapped_column(column_type)

    assert Unprotected.__tablename__ == "unprotected"
    try:
        with pytest.raises(
            TypeError,
            match=r"Unprotected\.value requires NormalizeOnRead",
        ):
            UnprotectedBase.registry.configure()
    finally:
        UnprotectedBase.registry.dispose()


def test_read_preserves_assigned_decimal_state() -> None:
    value = Decimal("1.2349")
    item = Amount3(value=value)

    assert item.value == Decimal("1.234")
    assert inspect(item).attrs.value.loaded_value is value


def test_read_preserves_assigned_datetime_state() -> None:
    value = dt.datetime(
        2024,
        1,
        1,
        2,
        0,
        1,
        123456,
        tzinfo=dt.timezone(dt.timedelta(hours=2)),
    )
    item = Event(value=value)

    assert item.value == dt.datetime(2024, 1, 1, 0, 0, 1, tzinfo=dt.UTC)
    assert inspect(item).attrs.value.loaded_value is value


def test_repeated_reads_reuse_normalized_value(
    amount: Amount3,
    normalize_spy: MagicMock,
) -> None:
    assert amount.value == Decimal("1.234")
    assert amount.value == Decimal("1.234")

    assert normalize_spy.call_count == 1


def test_reassignment_invalidates_cache(amount: Amount3) -> None:
    assert amount.value == Decimal("1.234")

    amount.value = Decimal("2.3459")

    assert amount.value == Decimal("2.345")


def test_database_load_skips_normalization(
    session: Session,
    stored_amount: Amount3,
    normalize_spy: MagicMock,
) -> None:
    session.expunge(stored_amount)

    loaded = session.get_one(Amount3, stored_amount.id)

    assert loaded.value == Decimal("1.234")
    normalize_spy.assert_not_called()


def test_refresh_skips_normalization(
    session: Session,
    stored_amount: Amount3,
    normalize_spy: MagicMock,
) -> None:
    assert stored_amount.value == Decimal("1.234")
    normalize_spy.reset_mock()

    session.refresh(stored_amount, ["value"])

    assert stored_amount.value == Decimal("1.234")
    normalize_spy.assert_not_called()


@pytest.mark.usefixtures("session")
def test_bulk_update_read_does_not_expire_state(session: Session) -> None:
    item = Amount3.create(value=Decimal(1))
    assert item.value == Decimal(1)
    session.execute(update(Amount3).values(value=Decimal("3.1239")))

    assert item.value == Decimal("3.123")
    assert inspect(item).attrs.value.loaded_value == Decimal("3.1239")


@pytest.mark.usefixtures("session")
def test_unsynchronized_update_keeps_loaded_value(session: Session) -> None:
    item = Amount3.create(value=Decimal(1))
    session.execute(
        update(Amount3).values(value=Decimal("3.1239")),
        execution_options={"synchronize_session": False},
    )

    assert item.value == Decimal(1)
