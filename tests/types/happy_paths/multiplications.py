from __future__ import annotations

import operator as op_untyped
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from tests.types.happy_paths._base import (
    ArithmeticCase,
    _binary_cases,
    ordered_operands,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement

_op: Any = op_untyped


class MultiplicationHappyPath:
    """Check multiplication in both directions against Python."""

    @_binary_cases
    @staticmethod
    def test_multiplication_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        multiplication_case: ArithmeticCase,
        multiplication_right_py: object,
        multiplication_right_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        python_operands = ordered_operands(
            left_py,
            multiplication_right_py,
            reverse=multiplication_case.reverse,
        )
        sql_operands = ordered_operands(
            left_sql,
            multiplication_right_sql,
            reverse=multiplication_case.reverse,
        )
        expected = _op.mul(*python_operands)
        expression = _op.mul(*sql_operands)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class InplaceMultiplicationHappyPath:
    """Check in-place multiplication against Python."""

    @_binary_cases
    @staticmethod
    def test_inplace_multiplication_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        inplace_multiplication_py: object,
        inplace_multiplication_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        expected = _op.imul(left_py, inplace_multiplication_py)
        expression = _op.imul(left_sql, inplace_multiplication_sql)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)
