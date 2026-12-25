"""Keep loaded values consistent with normalized values after ORM bulk updates."""

from __future__ import annotations

from sqlalchemy import event, inspect
from sqlalchemy.orm import ORMExecuteState, Session

from sqlalchemy_kit.types.datetime import UTCDateTime
from sqlalchemy_kit.types.decimal import Decimal


@event.listens_for(Session, "do_orm_execute")
def expire_normalized_updates(state: ORMExecuteState) -> object:
    """Expire normalized attributes after synchronized ORM updates.

    Returns:
        The SQLAlchemy execution result.
    """
    # Filled in by the ORM for mapped UPDATE statements. Core-only statements are
    # outside ORM synchronization and retain SQLAlchemy's usual semantics.
    if not state.is_update or not state.is_orm_statement:
        return state.invoke_statement()
    mapper = state.bind_mapper
    if mapper is None:
        return state.invoke_statement()
    attributes = [
        prop.key
        for prop in mapper.column_attrs
        if any(
            isinstance(column.type, (Decimal, UTCDateTime)) for column in prop.columns
        )
    ]
    result = state.invoke_statement()
    if attributes and state.execution_options.get("synchronize_session") is not False:
        for obj in list(state.session.identity_map.values()):
            if isinstance(obj, mapper.class_):
                instance_state = inspect(obj)
                clean = [
                    key
                    for key in attributes
                    if not instance_state.attrs[key].history.has_changes()
                ]
                if clean:
                    state.session.expire(obj, clean)
    return result
