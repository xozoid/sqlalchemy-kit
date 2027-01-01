from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING, ClassVar, NamedTuple, Protocol, cast
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import ForeignKey, update
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit.types import Fixed, NormalizeOnRead, UTCDateTime
from tests.types.models import Amount, Event

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.orm import Session


class PlainProtocol(Protocol):
    id: Mapped[int]

    def __init__(self, **kwargs: object) -> None: ...


class ModelProtocol(PlainProtocol, Protocol):
    SQLALCHEMY_KIT_NORMALIZED_COLUMNS: ClassVar[dict[str, Fixed | UTCDateTime]]


class ProtectedProtocol(ModelProtocol, Protocol):
    value: Decimal | None


class PrivateAmountProtocol(ModelProtocol, Protocol):
    def read_value(self) -> Decimal: ...


class PrivateEventProtocol(ModelProtocol, Protocol):
    def read_value(self) -> dt.datetime: ...


class PrecisionEventProtocol(ModelProtocol, Protocol):
    value: dt.datetime


class LateParentProtocol(ModelProtocol, Protocol):
    value: Mapped[Decimal]


class LateChildProtocol(ModelProtocol, Protocol):
    value: Decimal
    child_value: Decimal | None


class NodeProtocol(ModelProtocol, Protocol):
    parent_id: int | None


class PendingAssignment(NamedTuple):
    """Describe the state produced by a persisted reassignment."""

    item: Amount | Event
    raw: object
    normalized: object
    normalize: MagicMock


@pytest.fixture
def orm_base() -> Iterator[type[DeclarativeBase]]:
    class Base(NormalizeOnRead, DeclarativeBase):
        pass

    yield Base
    Base.registry.dispose()


@pytest.fixture
def plain_orm_base() -> Iterator[type[DeclarativeBase]]:
    class Base(DeclarativeBase):
        pass

    yield Base
    Base.registry.dispose()


@pytest.fixture
def model_plain(plain_orm_base: type[DeclarativeBase]) -> type[PlainProtocol]:
    class Plain(plain_orm_base):
        __tablename__ = "plain"
        id: Mapped[int] = mapped_column(primary_key=True)

    return cast("type[PlainProtocol]", Plain)


@pytest.fixture
def model_unprotected(
    plain_orm_base: type[DeclarativeBase],
    column_type: Fixed | UTCDateTime,
) -> type[DeclarativeBase]:
    class Unprotected(plain_orm_base):
        __tablename__ = "unprotected"
        id: Mapped[int] = mapped_column(primary_key=True)
        value = mapped_column(column_type)

    return Unprotected


@pytest.fixture
def model_protected(orm_base: type[DeclarativeBase]) -> type[ProtectedProtocol]:
    class Protected(orm_base):
        __tablename__ = "protected"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[Decimal | None] = mapped_column(Fixed())

    return cast("type[ProtectedProtocol]", Protected)


@pytest.fixture
def model_columns(orm_base: type[DeclarativeBase]) -> type[ModelProtocol]:
    class Columns(orm_base):
        __tablename__ = "normalized_columns"
        id: Mapped[int] = mapped_column(primary_key=True)
        amount: Mapped[Decimal] = mapped_column(Fixed())
        timestamp: Mapped[dt.datetime] = mapped_column(UTCDateTime())

    return cast("type[ModelProtocol]", Columns)


@pytest.fixture
def model_dynamic(orm_base: type[DeclarativeBase]) -> type[ModelProtocol]:
    class Dynamic(orm_base):
        __tablename__ = "normalize_dynamic"
        id: Mapped[int] = mapped_column(primary_key=True)

    return cast("type[ModelProtocol]", Dynamic)


@pytest.fixture
def model_parent(orm_base: type[DeclarativeBase]) -> type[ModelProtocol]:
    class Parent(orm_base):
        __tablename__ = "normalize_dynamic_parent"
        id: Mapped[int] = mapped_column(primary_key=True)

    return cast("type[ModelProtocol]", Parent)


@pytest.fixture
def model_child(model_parent: type[ModelProtocol]) -> type[ModelProtocol]:
    class Child(model_parent):
        pass

    return cast("type[ModelProtocol]", Child)


@pytest.fixture
def model_node(orm_base: type[DeclarativeBase]) -> type[NodeProtocol]:
    class Node(orm_base):
        __tablename__ = "normalize_dynamic_node"
        id: Mapped[int] = mapped_column(primary_key=True)
        parent_id: Mapped[int | None] = mapped_column(
            ForeignKey("normalize_dynamic_node.id"),
        )

    return cast("type[NodeProtocol]", Node)


@pytest.fixture
def model_private_amount(
    orm_base: type[DeclarativeBase],
) -> type[PrivateAmountProtocol]:
    class PrivateAmount(orm_base):
        __tablename__ = "private_amount"
        id: Mapped[int] = mapped_column(primary_key=True)
        _value: Mapped[Decimal] = mapped_column(Fixed(precision=3))

        def read_value(self) -> Decimal:
            return self._value

    return cast("type[PrivateAmountProtocol]", PrivateAmount)


@pytest.fixture
def model_private_event(orm_base: type[DeclarativeBase]) -> type[PrivateEventProtocol]:
    class PrivateEvent(orm_base):
        __tablename__ = "private_event"
        id: Mapped[int] = mapped_column(primary_key=True)
        _value: Mapped[dt.datetime] = mapped_column(UTCDateTime())

        def read_value(self) -> dt.datetime:
            return self._value

    return cast("type[PrivateEventProtocol]", PrivateEvent)


@pytest.fixture
def model_seconds(orm_base: type[DeclarativeBase]) -> type[PrecisionEventProtocol]:
    class SecondEvent(orm_base):
        __tablename__ = "second_precision_event"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[dt.datetime] = mapped_column(UTCDateTime(microseconds=False))

    return cast("type[PrecisionEventProtocol]", SecondEvent)


@pytest.fixture
def model_microseconds(orm_base: type[DeclarativeBase]) -> type[PrecisionEventProtocol]:
    class MicrosecondEvent(orm_base):
        __tablename__ = "microsecond_precision_event"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[dt.datetime] = mapped_column(UTCDateTime(microseconds=True))

    return cast("type[PrecisionEventProtocol]", MicrosecondEvent)


@pytest.fixture
def late_parent(orm_base: type[DeclarativeBase]) -> type[LateParentProtocol]:
    class Parent(orm_base):
        __tablename__ = "normalize_parent"
        id: Mapped[int] = mapped_column(primary_key=True)
        value: Mapped[Decimal] = mapped_column(Fixed(precision=3))

    return cast("type[LateParentProtocol]", Parent)


@pytest.fixture
def late_child(
    orm_base: type[DeclarativeBase],
    late_parent: type[LateParentProtocol],
) -> type[LateChildProtocol]:
    orm_base.registry.configure()

    class Child(late_parent):
        child_value: Mapped[Decimal | None] = mapped_column(Fixed(precision=2))

    return cast("type[LateChildProtocol]", Child)


@pytest.fixture
def amount() -> Amount:
    """Provide an amount with more precision than its column stores.

    Returns:
        A transient amount.
    """
    return Amount(value=Decimal("1.2349"))


@pytest.fixture
def stored_amount(session: Session) -> Amount:
    """Persist an amount with more precision than its column stores.

    Returns:
        The persisted amount.
    """
    return Amount.create(value=Decimal("1.2349"))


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


@pytest.fixture(
    params=[
        (
            Amount,
            Decimal("1.2349"),
            Decimal("2.3459"),
            Decimal("2.345"),
            Fixed,
        ),
        (
            Event,
            dt.datetime(2024, 1, 1, 2, tzinfo=dt.timezone(dt.timedelta(hours=2))),
            dt.datetime(2024, 1, 2, 2, tzinfo=dt.timezone(dt.timedelta(hours=2))),
            dt.datetime(2024, 1, 2, tzinfo=dt.UTC),
            UTCDateTime,
        ),
    ],
    ids=["fixed", "utc_datetime"],
)
def pending_assignment(
    request: pytest.FixtureRequest,
    session: Session,
) -> Iterator[PendingAssignment]:
    model, original, replacement, normalized, normalizer = request.param
    with patch.object(
        normalizer,
        "normalize",
        autospec=True,
        side_effect=normalizer.normalize,
    ) as normalize:
        item = model.create(value=original)
        identity = item.id
        session.expunge(item)
        loaded = session.get(model, identity)
        assert loaded is not None
        normalize.reset_mock()
        loaded.value = replacement
        yield PendingAssignment(loaded, replacement, normalized, normalize)


@pytest.fixture
def refreshed_amount(
    session: Session,
    stored_amount: Amount,
    normalize_spy: MagicMock,
) -> Amount:
    assert stored_amount.value == Decimal("1.234")
    normalize_spy.reset_mock()
    session.refresh(stored_amount, ["value"])
    return stored_amount


@pytest.fixture
def bulk_updated_amount(session: Session) -> Amount:
    item = Amount.create(value=Decimal(1))
    session.execute(update(Amount).values(value=Decimal("3.1239")))
    return item
