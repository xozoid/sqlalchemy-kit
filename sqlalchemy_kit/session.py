"""Context-local synchronous sessions."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, ClassVar

from sqlalchemy.exc import UnboundExecutionError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator
    from contextlib import AbstractContextManager

    from sqlalchemy.orm import Session


class SessionProvider:
    """Manage context-local bindings for synchronous sessions."""

    def __init__(self) -> None:
        """Create an independent binding provider."""
        self._session: ContextVar[Session | None] = ContextVar(
            "sqlalchemy_kit_session",
            default=None,
        )

    @contextmanager
    def set_session(self, session: Session) -> Generator[None, None, None]:
        """Bind a session until the context exits, restoring any prior binding."""
        token = self._session.set(session)
        try:
            yield
        finally:
            self._session.reset(token)

    @contextmanager
    def new_session[S: Session](
        self,
        factory: Callable[[], S],
    ) -> Generator[S, None, None]:
        """Create and bind a session within a transaction.

        Commit on success, roll back on error, and close the created session.

        Yields:
            The newly created session.
        """
        with factory() as session, session.begin(), self.set_session(session):
            yield session

    def session(self) -> Session:
        """Return the bound session.

        Raises:
            UnboundExecutionError: No session is bound in this context.
        """
        session = self._session.get()
        if session is None:
            msg = "No session is bound; use set_session() first."
            raise UnboundExecutionError(msg)
        return session


class SessionMixin:
    """Delegate session access to a provider shared by a model hierarchy.

    Set ``__session_provider__`` on each independent declarative base.
    """

    __session_provider__: ClassVar[SessionProvider]

    @classmethod
    def set_session(cls, session: Session) -> AbstractContextManager[None]:
        """Bind a session through the hierarchy's provider.

        Returns:
            A context manager that restores the prior binding.
        """
        return cls.__session_provider__.set_session(session)

    @classmethod
    def new_session[S: Session](
        cls,
        factory: Callable[[], S],
    ) -> AbstractContextManager[S]:
        """Create and bind a transactional session through the provider.

        Returns:
            A context manager that commits on success, rolls back on error, and closes
            the created session.
        """
        return cls.__session_provider__.new_session(factory)

    @classmethod
    def session(cls) -> Session:
        """Return the session bound to the hierarchy's provider."""
        return cls.__session_provider__.session()
