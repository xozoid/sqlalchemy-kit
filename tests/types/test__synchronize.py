from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from sqlalchemy import update
from sqlalchemy.orm import ORMExecuteState

from sqlalchemy_kit.types import _synchronize
from tests.models import Item
from tests.types.test_decimal import Amount3

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


def test_update_without_mapper() -> None:
    state = MagicMock(spec=ORMExecuteState)
    state.is_update = True
    state.is_orm_statement = True
    state.bind_mapper = None
    assert (
        _synchronize.expire_normalized_updates(state)
        is state.invoke_statement.return_value
    )


@pytest.mark.usefixtures("session")
def test_other_loaded_models_and_dirty_values(session: Session) -> None:
    amount = Amount3.create(value=Decimal(1))
    other = Item.create(name="other")
    amount.value = Decimal(2)
    with session.no_autoflush:
        session.execute(update(Amount3).values(id=Amount3.id))
    assert other.name == "other"
    assert amount.value == Decimal(2)


@pytest.mark.usefixtures("session")
def test_unsynchronized_update_keeps_loaded_value(session: Session) -> None:
    amount = Amount3.create(value=Decimal(1))
    session.execute(
        update(Amount3).values(value=Decimal("3.1234")),
        execution_options={"synchronize_session": False},
    )
    assert amount.value == Decimal(1)
    session.refresh(amount)
    assert amount.value == Decimal("3.123")


@pytest.mark.usefixtures("session")
def test_synchronized_update_expires_normalized_value(session: Session) -> None:
    amount = Amount3.create(value=Decimal(1))
    session.execute(update(Amount3).values(value=Decimal("3.1239")))
    assert amount.value == Decimal("3.123")
