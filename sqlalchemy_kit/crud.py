"""Typed synchronous ORM query and mutation helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Self, overload

from sqlalchemy import delete, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import object_session

from sqlalchemy_kit import results
from sqlalchemy_kit.session import SessionMixin

if TYPE_CHECKING:
    from collections.abc import Mapping

    from sqlalchemy import Select
    from sqlalchemy.sql.elements import ColumnElement, SQLColumnExpression


class CRUDMixin(SessionMixin):
    """Add query and persistence helpers to a mapped model hierarchy."""

    __yield_per__: ClassVar[int] = results.YIELD_PER

    @classmethod
    def where(cls, *criteria: ColumnElement[bool]) -> Select[Self]:
        """Build a composable ORM select statement.

        Returns:
            The ORM select statement.
        """
        return select(cls).where(*criteria)

    @overload
    @classmethod
    def with_[T0](
        cls,
        c0: SQLColumnExpression[T0],
        /,
    ) -> Select[T0]: ...

    @overload
    @classmethod
    def with_[T0, T1](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        /,
    ) -> Select[T0, T1]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        /,
    ) -> Select[T0, T1, T2]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        /,
    ) -> Select[T0, T1, T2, T3]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3, T4](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        c4: SQLColumnExpression[T4],
        /,
    ) -> Select[T0, T1, T2, T3, T4]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3, T4, T5](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        c4: SQLColumnExpression[T4],
        c5: SQLColumnExpression[T5],
        /,
    ) -> Select[T0, T1, T2, T3, T4, T5]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3, T4, T5, T6](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        c4: SQLColumnExpression[T4],
        c5: SQLColumnExpression[T5],
        c6: SQLColumnExpression[T6],
        /,
    ) -> Select[T0, T1, T2, T3, T4, T5, T6]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3, T4, T5, T6, T7](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        c4: SQLColumnExpression[T4],
        c5: SQLColumnExpression[T5],
        c6: SQLColumnExpression[T6],
        c7: SQLColumnExpression[T7],
        /,
    ) -> Select[T0, T1, T2, T3, T4, T5, T6, T7]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3, T4, T5, T6, T7, T8](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        c4: SQLColumnExpression[T4],
        c5: SQLColumnExpression[T5],
        c6: SQLColumnExpression[T6],
        c7: SQLColumnExpression[T7],
        c8: SQLColumnExpression[T8],
        /,
    ) -> Select[T0, T1, T2, T3, T4, T5, T6, T7, T8]: ...

    @overload
    @classmethod
    def with_[T0, T1, T2, T3, T4, T5, T6, T7, T8, T9](
        cls,
        c0: SQLColumnExpression[T0],
        c1: SQLColumnExpression[T1],
        c2: SQLColumnExpression[T2],
        c3: SQLColumnExpression[T3],
        c4: SQLColumnExpression[T4],
        c5: SQLColumnExpression[T5],
        c6: SQLColumnExpression[T6],
        c7: SQLColumnExpression[T7],
        c8: SQLColumnExpression[T8],
        c9: SQLColumnExpression[T9],
        /,
    ) -> Select[T0, T1, T2, T3, T4, T5, T6, T7, T8, T9]: ...

    @classmethod
    def with_(
        cls,
        column: SQLColumnExpression[object],
        /,
        *columns: SQLColumnExpression[object],
    ) -> object:
        """Select expressions from the model, retaining its FROM clause.

        Unrelated tables in expressions can introduce Cartesian products.

        Returns:
            A composable SQLAlchemy select statement.
        """
        return select(cls).with_only_columns(
            column,
            *columns,
            maintain_column_froms=True,
        )

    @classmethod
    def yield_(cls, *criteria: ColumnElement[bool]) -> results.ResultStream[Self]:
        """Stream matches using the currently bound session and class batch size.

        Keep the session open and exhaust the stream, close it, or use it as a
        context manager.

        Returns:
            A closeable iterator over matching objects.
        """
        return results.col0(
            cls.session(),
            cls.where(*criteria),
            yield_per=cls.__yield_per__,
        )

    @classmethod
    def all(cls, *criteria: ColumnElement[bool]) -> list[Self]:
        """Return all matching objects as a list."""
        return list(cls.session().scalars(cls.where(*criteria)).all())

    @classmethod
    def one(cls, *criteria: ColumnElement[bool]) -> Self:
        """Return exactly one matching object."""
        return cls.session().scalars(cls.where(*criteria)).one()

    @classmethod
    def one_or_none(cls, *criteria: ColumnElement[bool]) -> Self | None:
        """Return at most one matching object."""
        return cls.session().scalars(cls.where(*criteria)).one_or_none()

    @classmethod
    def first(cls, *criteria: ColumnElement[bool]) -> Self | None:
        """Return the first match, limiting the SQL query to one row."""
        return results.first(cls.session(), cls.where(*criteria))

    @classmethod
    def any_(cls, *criteria: ColumnElement[bool]) -> bool:
        """Return whether any row matches the criteria."""
        return results.any_(cls.session(), cls.where(*criteria))

    @classmethod
    def count(cls, *criteria: ColumnElement[bool]) -> int:
        """Count matching rows.

        Returns:
            The number of matching rows.
        """
        return results.count(cls.session(), cls, *criteria)

    @classmethod
    def create(cls, **values: object) -> Self:
        """Add and flush a new instance without committing.

        Returns:
            The new instance.
        """
        instance = cls(**values)
        instance.save()
        cls.session().flush()
        return instance

    @classmethod
    def update(
        cls,
        values: Mapping[str, object],
        criterion: ColumnElement[bool],
        *criteria: ColumnElement[bool],
    ) -> int:
        """Update matching rows.

        Returns:
            The affected row count.
        """
        return cls._update(values, criterion, *criteria)

    @classmethod
    def update_all(cls, values: Mapping[str, object]) -> int:
        """Update every row explicitly.

        Returns:
            The affected row count.
        """
        return cls._update(values)

    @classmethod
    def _update(
        cls,
        values: Mapping[str, object],
        *criteria: ColumnElement[bool],
    ) -> int:
        result = cls.session().execute(update(cls).where(*criteria).values(values))
        return cls._rowcount(result)

    @classmethod
    def delete(
        cls,
        criterion: ColumnElement[bool],
        *criteria: ColumnElement[bool],
    ) -> int:
        """Delete matching rows.

        Returns:
            The affected row count.
        """
        return cls._delete(criterion, *criteria)

    @classmethod
    def delete_all(cls) -> int:
        """Delete every row explicitly.

        Returns:
            The affected row count.
        """
        return cls._delete()

    @classmethod
    def _delete(cls, *criteria: ColumnElement[bool]) -> int:
        return cls._rowcount(cls.session().execute(delete(cls).where(*criteria)))

    @staticmethod
    def _rowcount(result: object) -> int:
        if not isinstance(result, CursorResult) or result.rowcount < 0:
            msg = "The database did not provide a row count."
            raise RuntimeError(msg)
        return result.rowcount

    def _check_session(self) -> None:
        owner = object_session(self)
        if owner is not None and owner is not self.session():
            msg = "Object belongs to a different session."
            raise ValueError(msg)

    def save(self) -> None:
        """Add a transient or detached object to the bound session."""
        self._check_session()
        self.session().add(self)

    def refresh(self) -> None:
        """Reload a persistent object, discarding unflushed attribute changes."""
        self._check_session()
        self.session().refresh(self)

    def delete_inst(self) -> None:
        """Delete and flush a persistent or detached object without committing."""
        self._check_session()
        self.session().delete(self)
        self.session().flush()

    def expunge_inst(self) -> None:
        """Remove an object from the bound session."""
        self._check_session()
        self.session().expunge(self)
