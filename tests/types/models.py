from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from sqlalchemy.orm import Mapped, mapped_column

from sqlalchemy_kit.types import Fixed
from tests.models import Base

Decimal3 = Annotated[Decimal, mapped_column(Fixed(precision=3))]
EventDateTime = dt.datetime


class Amount3(Base):
    """A fixed-point amount with three fractional places."""

    __tablename__ = "sqlalchemy_kit_test_amount3"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[Decimal3 | None]


class Event(Base):
    """An event stored with whole-second precision."""

    __tablename__ = "sqlalchemy_kit_test_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[EventDateTime | None]
