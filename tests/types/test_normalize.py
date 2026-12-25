from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import ForeignKey, Integer, inspect, select, update
from sqlalchemy.exc import StatementError
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    load_only,
    mapped_column,
    relationship,
)

from sqlalchemy_kit.types import Fixed, NormalizeOnRead, UTCDateTime
from tests.types.models import Amount3, Event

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
        Fixed,
        "normalize",
        autospec=True,
        side_effect=Fixed.normalize,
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
        value: Mapped[Decimal | None] = mapped_column(Fixed())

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


@pytest.mark.parametrize("column_type", [Fixed(), UTCDateTime()])
def test_mapper_requires_mixin(column_type: Fixed | UTCDateTime) -> None:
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


def test_private_mapped_attributes_are_normalized() -> None:
    class PrivateBase(NormalizeOnRead, DeclarativeBase):
        pass

    class PrivateAmount(PrivateBase):
        __tablename__ = "private_amount"
        id: Mapped[int] = mapped_column(primary_key=True)
        _value: Mapped[Decimal] = mapped_column(Fixed(precision=3))

        def read_value(self) -> Decimal:
            return self._value

    value = Decimal("1.2349")
    item = PrivateAmount(_value=value)

    assert item.read_value() == Decimal("1.234")
    assert inspect(item).attrs["_value"].loaded_value is value
    PrivateBase.registry.dispose()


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

    loaded = session.get(Amount3, stored_amount.id)

    assert loaded is not None
    assert loaded.value == Decimal("1.234")
    normalize_spy.assert_not_called()


def test_deferred_database_read_skips_normalization(
    session: Session,
    stored_amount: Amount3,
    normalize_spy: MagicMock,
) -> None:
    session.expunge(stored_amount)
    loaded = session.scalars(select(Amount3).options(load_only(Amount3.id))).one()

    assert loaded.value == Decimal("1.234")
    normalize_spy.assert_not_called()


def test_deferred_datetime_read_skips_normalization(session: Session) -> None:
    value = dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    item = Event.create(value=value)
    session.expunge(item)
    loaded = session.scalars(select(Event).options(load_only(Event.id))).one()

    with patch.object(UTCDateTime, "normalize", autospec=True) as normalize:
        assert loaded.value == value
        normalize.assert_not_called()


def test_private_datetime_is_normalized_on_read() -> None:
    class PrivateBase(NormalizeOnRead, DeclarativeBase):
        pass

    class PrivateEvent(PrivateBase):
        __tablename__ = "private_event"
        id: Mapped[int] = mapped_column(primary_key=True)
        _value: Mapped[dt.datetime] = mapped_column(UTCDateTime())

        def read_value(self) -> dt.datetime:
            return self._value

    value = dt.datetime(2024, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2)))
    value = value.replace(microsecond=123)
    item = PrivateEvent(_value=value)

    assert item.read_value() == dt.datetime(2024, 1, 1, tzinfo=dt.UTC)
    assert inspect(item).attrs["_value"].loaded_value is value
    PrivateBase.registry.dispose()


def test_late_mapped_subclass_normalizes_inherited_columns() -> None:
    class ParentBase(NormalizeOnRead, DeclarativeBase):
        pass

    class Parent(ParentBase):
        __tablename__ = "normalize_parent"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[Decimal] = mapped_column(Fixed(precision=3))

    ParentBase.registry.configure()

    class Child(Parent):
        child_value: Mapped[Decimal | None] = mapped_column(Fixed(precision=2))

    item = Child(value=Decimal("1.2349"), child_value=Decimal("2.345"))

    assert item.value == Decimal("1.234")
    assert item.child_value == Decimal("2.34")
    ParentBase.registry.dispose()


def test_column_added_after_configuration_is_normalized() -> None:
    class DynamicBase(NormalizeOnRead, DeclarativeBase):
        pass

    class Dynamic(DynamicBase):
        __tablename__ = "normalize_dynamic"
        id: Mapped[int] = mapped_column(primary_key=True)

    DynamicBase.registry.configure()
    name = "value"
    setattr(Dynamic, name, mapped_column(Fixed(precision=3)))
    item = Dynamic(id=1, value=Decimal("1.2349"))

    assert getattr(item, name) == Decimal("1.234")
    DynamicBase.registry.dispose()


def test_column_added_to_mapped_parent_is_normalized_in_child() -> None:
    class DynamicBase(NormalizeOnRead, DeclarativeBase):
        pass

    class Parent(DynamicBase):
        __tablename__ = "normalize_dynamic_parent"
        id: Mapped[int] = mapped_column(primary_key=True)

    class Child(Parent):
        pass

    DynamicBase.registry.configure()
    name = "value"
    setattr(Parent, name, mapped_column(Fixed(precision=3)))
    item = Child(id=1, value=Decimal("1.2349"))

    assert getattr(item, name) == Decimal("1.234")
    DynamicBase.registry.dispose()


def test_dynamic_ordinary_columns_and_relationships_are_unchanged() -> None:
    class DynamicBase(NormalizeOnRead, DeclarativeBase):
        pass

    class Node(DynamicBase):
        __tablename__ = "normalize_dynamic_node"
        id: Mapped[int] = mapped_column(primary_key=True)
        parent_id: Mapped[int | None] = mapped_column(
            ForeignKey("normalize_dynamic_node.id"),
        )

    DynamicBase.registry.configure()
    column_name = "number"
    relationship_name = "parent"
    setattr(Node, column_name, mapped_column(Integer))
    setattr(Node, relationship_name, relationship(Node, remote_side=[Node.id]))
    item = Node(id=1, number=42)

    assert getattr(item, column_name) == 42
    assert getattr(item, relationship_name) is None
    DynamicBase.registry.dispose()


def test_binding_preserves_assigned_datetime_state(session: Session) -> None:
    value = dt.datetime(2024, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2)))
    value = value.replace(microsecond=123)
    item = Event(value=value)
    session.add(item)

    session.flush()

    assert inspect(item).attrs.value.loaded_value is value
    assert item.value == dt.datetime(2024, 1, 1, tzinfo=dt.UTC)


def test_binding_rejects_naive_datetime(session: Session) -> None:
    item = Event(value=dt.datetime(2024, 1, 1, tzinfo=dt.UTC).replace(tzinfo=None))
    session.add(item)

    with pytest.raises(StatementError, match="UTCDateTime requires an aware datetime"):
        session.flush()


@pytest.mark.parametrize(
    (
        "model",
        "raw",
        "normalized",
        "replacement",
        "normalized_replacement",
        "normalizer",
    ),
    [
        (
            Amount3,
            Decimal("1.2349"),
            Decimal("1.234"),
            Decimal("2.3459"),
            Decimal("2.345"),
            Fixed,
        ),
        (
            Event,
            dt.datetime(2024, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2))),
            dt.datetime(2024, 1, 1, tzinfo=dt.UTC),
            dt.datetime(2024, 1, 2, 2, tzinfo=dt.timezone(dt.timedelta(hours=2))),
            dt.datetime(2024, 1, 2, tzinfo=dt.UTC),
            UTCDateTime,
        ),
    ],
    ids=["fixed", "utc_datetime"],
)
def test_normalization_lifecycle(
    session: Session,
    model: type[Amount3 | Event],
    raw: Decimal | dt.datetime,
    normalized: Decimal | dt.datetime,
    replacement: Decimal | dt.datetime,
    normalized_replacement: Decimal | dt.datetime,
    normalizer: type[Fixed | UTCDateTime],
) -> None:
    name = "value"
    with patch.object(
        normalizer,
        "normalize",
        autospec=True,
        side_effect=normalizer.normalize,
    ) as normalize:
        item = model(**{name: raw})
        setattr(item, name, replacement)
        setattr(item, name, raw)
        normalize.assert_not_called()

        session.add(item)
        session.flush()
        # Fixed binds through its integer scaler, UTCDateTime through normalize.
        assert normalize.call_count == int(normalizer is UTCDateTime)
        assert inspect(item).attrs.value.loaded_value is raw
        assert item not in session.dirty

        normalize.reset_mock()
        assert item.value == normalized
        assert repr(item.value) == repr(normalized)
        assert item.value == normalized
        assert normalize.call_count == 1
        assert inspect(item).attrs.value.loaded_value is raw
        assert item not in session.dirty
        assert not session.is_modified(item)

        identity = item.id
        session.expunge(item)
        normalize.reset_mock()
        loaded = session.get(model, identity)
        assert loaded is not None
        assert loaded.value == normalized
        assert repr(loaded.value) == repr(normalized)
        normalize.assert_not_called()
        assert loaded not in session.dirty

        setattr(loaded, name, replacement)
        normalize.assert_not_called()
        assert loaded in session.dirty
        assert loaded.value == normalized_replacement
        assert repr(loaded.value) == repr(normalized_replacement)
        assert loaded.value == normalized_replacement
        assert normalize.call_count == 1
        assert inspect(loaded).attrs.value.loaded_value is replacement
        assert loaded in session.dirty
        assert session.is_modified(loaded)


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
