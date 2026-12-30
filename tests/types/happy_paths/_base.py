from __future__ import annotations

from typing import TYPE_CHECKING, Any, NamedTuple

import pytest
from sqlalchemy import literal

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.sql.elements import ColumnElement
    from sqlalchemy.types import TypeEngine


class HappyPaths:
    """Base for tests selected by supported operators."""


class ArithmeticCase(NamedTuple):
    """An arithmetic operand and its position relative to the tested type."""

    value: object
    reverse: bool = False
    as_expression: bool = False


class DivisionOperands(NamedTuple):
    """Nonzero operands for division tests."""

    left_values: list[object]
    right_cases: list[ArithmeticCase]


_binary_cases = pytest.mark.parametrize(
    "right_is_expression",
    [False, True],
    ids=["scalar", "sql"],
)


def ordered_operands(
    left: object,
    right: object,
    *,
    reverse: bool,
) -> tuple[object, object]:
    """Return operands in the order used by the operation."""
    return (right, left) if reverse else (left, right)


def _sql_operand(
    value: object,
    *,
    as_expression: bool,
    column_type: TypeEngine[Any] | None,
) -> object:
    """Prepare a scalar or typed SQL expression.

    Returns:
        The operand in the requested form.
    """
    if as_expression:
        return literal(value, type_=column_type)
    return value


def normalize_nullable(
    value: object,
    normalize: Callable[[Any], object],
) -> object:
    """Normalize a value while preserving null.

    Returns:
        The normalized value, or None.
    """
    return None if value is None else normalize(value)


class SQLFixtures:
    """Provide SQL expressions for the shared comparisons."""

    @pytest.fixture
    @staticmethod
    def identity_operand(
        identity_right: str,
        nullable_left_py: object,
        nullable_left_sql: ColumnElement[object],
        column_type: TypeEngine[Any],
    ) -> object:
        """Return the same expression, a different expression, or None."""
        if identity_right == "same":
            return nullable_left_sql
        if identity_right == "different":
            return literal(nullable_left_py, type_=column_type)
        return None

    @pytest.fixture
    @staticmethod
    def identity_value(
        identity_is_none: bool,
        nullable_left_sql: ColumnElement[object],
    ) -> object:
        """Return a SQL expression or None for Python identity checks."""
        return None if identity_is_none else nullable_left_sql

    @pytest.fixture
    @staticmethod
    def nullable_left_sql(
        nullable_left_py: object,
        column_type: TypeEngine[Any],
    ) -> ColumnElement[object]:
        """Return a SQL expression for a nullable left operand."""
        return literal(nullable_left_py, type_=column_type)

    @pytest.fixture
    @staticmethod
    def nullable_right_sql(
        nullable_right_input: object,
        right_is_expression: bool,
        column_type: TypeEngine[Any],
    ) -> object:
        """Return a nullable scalar or SQL expression."""
        return _sql_operand(
            nullable_right_input,
            as_expression=right_is_expression,
            column_type=column_type,
        )

    @pytest.fixture
    @staticmethod
    def left_sql(
        left_py: object,
        column_type: TypeEngine[Any],
    ) -> ColumnElement[object]:
        """Return the SQL expression for the left operand."""
        return literal(left_py, type_=column_type)

    @pytest.fixture
    @staticmethod
    def right_sql(
        right_input: object,
        right_is_expression: bool,
        column_type: TypeEngine[Any],
    ) -> object:
        """Return a scalar or SQL expression for the right operand."""
        return _sql_operand(
            right_input,
            as_expression=right_is_expression,
            column_type=column_type,
        )


def default_sql_type(
    _value: object,
    column_type: TypeEngine[Any],
) -> TypeEngine[Any]:
    """Select the default SQL type for an arithmetic operand.

    Returns:
        The SQL type selected for arithmetic operands.
    """
    return column_type
