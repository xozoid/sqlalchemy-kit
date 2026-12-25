"""Shared mapped models for the ORM helper tests."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sqlalchemy_kit import CRUDMixin, LookupMixin, SessionProvider


class Base(CRUDMixin, LookupMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


class Item(Base):
    __tablename__ = "item"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
