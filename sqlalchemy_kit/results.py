"""Helpers for executing typed select statements."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING, cast

from sqlalchemy import func, literal, select

if TYPE_CHECKING:
    from collections.abc import Generator, Hashable
    from types import TracebackType

    from sqlalchemy import Select
    from sqlalchemy.orm import Session
    from sqlalchemy.sql.elements import ColumnElement

YIELD_PER = 100


class ResultStream[T](Iterator[T], AbstractContextManager["ResultStream[T]"]):
    """An iterator that closes its result on context exit or explicit close."""

    def __init__(self, generator: Generator[T, None, None]) -> None:
        """Wrap a result-producing generator."""
        self._generator = generator

    def __next__(self) -> T:
        """Return the next value from the stream."""
        return next(self._generator)

    def close(self) -> None:
        """Close the stream and release its result."""
        self._generator.close()

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the stream without suppressing exceptions."""
        self.close()


def to_dict[K: Hashable, V](session: Session, query: Select[K, V]) -> dict[K, V]:
    """Execute a two-column select and collect its rows.

    Returns:
        A dictionary of keys and values.

    Raises:
        ValueError: A key appears more than once.
    """
    result: dict[K, V] = {}
    for key, value in session.execute(query):
        if key in result:
            msg = f"Duplicate lookup key: {key!r}"
            raise ValueError(msg)
        result[key] = value
    return result


def to_dict_tuple[K: Hashable, V, *Ts](
    session: Session,
    query: Select[K, V, *Ts],
) -> dict[K, tuple[V, *Ts]]:
    """Map the first selected column to tuples of the remaining columns.

    Returns:
        A dictionary of keys and value tuples.

    Raises:
        ValueError: A key appears more than once.
    """
    result: dict[K, tuple[V, *Ts]] = {}
    for row in session.execute(query):
        key = row[0]
        if key in result:
            msg = f"Duplicate lookup key: {key!r}"
            raise ValueError(msg)
        result[key] = cast("tuple[V, *Ts]", tuple(row)[1:])
    return result


def col0[T](
    session: Session,
    query: Select[T],
    *,
    yield_per: int = YIELD_PER,
) -> ResultStream[T]:
    """Stream a single-column select using the supplied session.

    The query runs on first iteration. Keep the session open while consuming the
    stream. Exhaust it, close it, or use it as a context manager.

    Returns:
        A closeable iterator over the selected values.
    """

    def iterate() -> Generator[T, None, None]:
        result = session.scalars(query.execution_options(yield_per=yield_per))
        try:
            yield from result
        finally:
            result.close()

    return ResultStream(iterate())


def first[T](session: Session, query: Select[T]) -> T | None:
    """Return the first selected value, limiting the query to one row.

    Supply a statement without an existing limit or fetch clause.
    """
    return session.scalars(query.limit(1)).first()


def any_[*Ts](session: Session, query: Select[*Ts]) -> bool:
    """Return whether the query has any rows."""
    return session.scalar(select(literal(1)).where(query.exists())) is not None


def count[T](session: Session, model: type[T], *criteria: ColumnElement[bool]) -> int:
    """Count model rows matching the criteria.

    Returns:
        The number of matching rows.
    """
    return session.scalar(select(func.count()).select_from(model).where(*criteria)) or 0
