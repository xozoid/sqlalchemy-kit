from __future__ import annotations

import operator as op_untyped
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import select

from tests.types.happy_paths._base import (
    ArithmeticCase,
    _binary_cases,
    _sql_operand,
    ordered_operands,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from sqlalchemy.engine import Connection
    from sqlalchemy.sql.elements import ColumnElement
    from sqlalchemy.types import TypeEngine

_op: Any = op_untyped


class AdditionHappyPath:
    """Check normal and reverse addition against Python."""

    @_binary_cases
    @staticmethod
    def test_addition_matches_python(
        connection: Connection,
        left_py: object,
        addition_right_py: object,
        left_sql: ColumnElement[object],
        addition_right_sql: object,
        addition_case: ArithmeticCase,
    ) -> None:
        python_operands = ordered_operands(
            left_py,
            addition_right_py,
            reverse=addition_case.reverse,
        )
        sql_operands = ordered_operands(
            left_sql,
            addition_right_sql,
            reverse=addition_case.reverse,
        )
        expected = _op.add(*python_operands)
        expression = _op.add(*sql_operands)
        result = connection.scalar(select(expression))

        assert result == expected


class SubtractionHappyPath:
    """Check subtraction against Python in each configured direction."""

    @_binary_cases
    @staticmethod
    def test_subtraction_matches_python(
        connection: Connection,
        left_py: object,
        subtraction_right_py: object,
        left_sql: ColumnElement[object],
        subtraction_right_sql: object,
        subtraction_case: ArithmeticCase,
    ) -> None:
        python_operands = ordered_operands(
            left_py,
            subtraction_right_py,
            reverse=subtraction_case.reverse,
        )
        sql_operands = ordered_operands(
            left_sql,
            subtraction_right_sql,
            reverse=subtraction_case.reverse,
        )
        expected = _op.sub(*python_operands)
        expression = _op.sub(*sql_operands)
        result = connection.scalar(select(expression))

        assert result == expected


class InplaceAdditionHappyPath:
    """Check in-place addition against Python."""

    @_binary_cases
    @staticmethod
    def test_inplace_addition_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        inplace_addition_py: object,
        inplace_addition_sql: object,
    ) -> None:
        expected = _op.iadd(left_py, inplace_addition_py)
        expression = _op.iadd(left_sql, inplace_addition_sql)
        result = connection.scalar(select(expression))

        assert result == expected


class InplaceSubtractionHappyPath:
    """Check in-place subtraction against Python."""

    @_binary_cases
    @staticmethod
    def test_inplace_subtraction_matches_python(
        connection: Connection,
        left_py: object,
        left_sql: ColumnElement[object],
        inplace_subtraction_py: object,
        inplace_subtraction_sql: object,
    ) -> None:
        expected = _op.isub(left_py, inplace_subtraction_py)
        expression = _op.isub(left_sql, inplace_subtraction_sql)
        result = connection.scalar(select(expression))

        assert result == expected


class _AdditionFixtures:
    """Base for addition operand fixtures."""


class _SubtractionFixtures:
    """Base for subtraction operand fixtures."""


def addition_fixtures(
    cases: Sequence[ArithmeticCase],
    normalize: Callable[[Any], object],
    sql_type: Callable[[object, TypeEngine[Any]], TypeEngine[Any] | None],
) -> type[_AdditionFixtures]:
    """Create addition operand fixtures for the requested cases.

    Returns:
        A class providing parametrized addition operands.
    """

    class AdditionFixtures(_AdditionFixtures):
        """Provide addition operands and their direction."""

        @pytest.fixture(params=cases)
        @staticmethod
        def addition_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return an addition operand and direction."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def addition_right_py(addition_case: ArithmeticCase) -> object:
            """Return the Python value of the addition operand."""
            return normalize(addition_case.value)

        @pytest.fixture
        @staticmethod
        def addition_right_sql(
            addition_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the scalar or SQL addition operand."""
            return _sql_operand(
                addition_case.value,
                as_expression=right_is_expression,
                column_type=sql_type(addition_case.value, column_type),
            )

        @pytest.fixture(params=[case for case in cases if not case.reverse])
        @staticmethod
        def inplace_addition_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a right operand for in-place addition."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def inplace_addition_py(inplace_addition_case: ArithmeticCase) -> object:
            """Return the Python in-place addition operand."""
            return normalize(inplace_addition_case.value)

        @pytest.fixture
        @staticmethod
        def inplace_addition_sql(
            inplace_addition_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the scalar or SQL in-place addition operand."""
            return _sql_operand(
                inplace_addition_case.value,
                as_expression=right_is_expression,
                column_type=sql_type(inplace_addition_case.value, column_type),
            )

    return AdditionFixtures


def subtraction_fixtures(
    cases: Sequence[ArithmeticCase],
    normalize: Callable[[Any], object],
    sql_type: Callable[[object, TypeEngine[Any]], TypeEngine[Any] | None],
) -> type[_SubtractionFixtures]:
    """Create subtraction operand fixtures for the requested cases.

    Returns:
        A class providing parametrized subtraction operands.
    """

    class SubtractionFixtures(_SubtractionFixtures):
        """Provide subtraction operands and their direction."""

        @pytest.fixture(params=cases)
        @staticmethod
        def subtraction_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a subtraction operand and direction."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def subtraction_right_py(subtraction_case: ArithmeticCase) -> object:
            """Return the Python value of the subtraction operand."""
            return normalize(subtraction_case.value)

        @pytest.fixture
        @staticmethod
        def subtraction_right_sql(
            subtraction_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the scalar or SQL subtraction operand."""
            return _sql_operand(
                subtraction_case.value,
                as_expression=right_is_expression,
                column_type=sql_type(subtraction_case.value, column_type),
            )

        @pytest.fixture(params=[case for case in cases if not case.reverse])
        @staticmethod
        def inplace_subtraction_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a right operand for in-place subtraction."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def inplace_subtraction_py(inplace_subtraction_case: ArithmeticCase) -> object:
            """Return the Python in-place subtraction operand."""
            return normalize(inplace_subtraction_case.value)

        @pytest.fixture
        @staticmethod
        def inplace_subtraction_sql(
            inplace_subtraction_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the scalar or SQL in-place subtraction operand."""
            return _sql_operand(
                inplace_subtraction_case.value,
                as_expression=right_is_expression,
                column_type=sql_type(inplace_subtraction_case.value, column_type),
            )

    return SubtractionFixtures
