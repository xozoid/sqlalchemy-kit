"""Shared mapped models for the ORM helper tests."""

from __future__ import annotations

from typing import ClassVar

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit import CRUDMixin, LookupMixin, SessionProvider
from sqlalchemy_kit.types import Decimal as SQLDecimal
from sqlalchemy_kit.types import NormalizeOnRead, UTCDateTime


class Base(NormalizeOnRead, CRUDMixin, LookupMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()
    type_annotation_map: ClassVar = {
        **SQLDecimal.map(),
        **UTCDateTime.map(),
    }


class Item(Base):
    __tablename__ = "item"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
