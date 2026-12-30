from __future__ import annotations

import operator as op_untyped
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import literal, select

from tests.types.happy_paths._base import (
    ArithmeticCase,
    DivisionOperands,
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


class DivisionHappyPath:
    """Check true division with nonzero operands in both directions."""

    @_binary_cases
    @staticmethod
    def test_division_matches_python(
        connection: Connection,
        nonzero_left_py: object,
        nonzero_left_sql: ColumnElement[object],
        division_case: ArithmeticCase,
        division_right_py: object,
        division_right_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        python_operands = ordered_operands(
            nonzero_left_py,
            division_right_py,
            reverse=division_case.reverse,
        )
        sql_operands = ordered_operands(
            nonzero_left_sql,
            division_right_sql,
            reverse=division_case.reverse,
        )
        expected = _op.truediv(*python_operands)
        expression = _op.truediv(*sql_operands)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class FloorDivisionHappyPath:
    """Check floor division with nonzero operands in both directions."""

    @_binary_cases
    @staticmethod
    def test_floor_division_matches_python(
        connection: Connection,
        nonzero_left_py: object,
        nonzero_left_sql: ColumnElement[object],
        division_case: ArithmeticCase,
        division_right_py: object,
        division_right_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        python_operands = ordered_operands(
            nonzero_left_py,
            division_right_py,
            reverse=division_case.reverse,
        )
        sql_operands = ordered_operands(
            nonzero_left_sql,
            division_right_sql,
            reverse=division_case.reverse,
        )
        expected = _op.floordiv(*python_operands)
        expression = _op.floordiv(*sql_operands)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class ModuloHappyPath:
    """Check modulo with nonzero operands in both directions."""

    @staticmethod
    def test_modulo_matches_python(
        connection: Connection,
        nonzero_left_py: object,
        nonzero_left_sql: ColumnElement[object],
        modulo_case: ArithmeticCase,
        modulo_right_py: object,
        modulo_right_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        python_operands = ordered_operands(
            nonzero_left_py,
            modulo_right_py,
            reverse=modulo_case.reverse,
        )
        sql_operands = ordered_operands(
            nonzero_left_sql,
            modulo_right_sql,
            reverse=modulo_case.reverse,
        )
        expected = _op.mod(*python_operands)
        expression = _op.mod(*sql_operands)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class InplaceDivisionHappyPath:
    """Check in-place true division with nonzero operands."""

    @_binary_cases
    @staticmethod
    def test_inplace_division_matches_python(
        connection: Connection,
        nonzero_left_py: object,
        nonzero_left_sql: ColumnElement[object],
        inplace_division_py: object,
        inplace_division_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        expected = _op.itruediv(nonzero_left_py, inplace_division_py)
        expression = _op.itruediv(nonzero_left_sql, inplace_division_sql)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class InplaceFloorDivisionHappyPath:
    """Check in-place floor division with nonzero operands."""

    @_binary_cases
    @staticmethod
    def test_inplace_floor_division_matches_python(
        connection: Connection,
        nonzero_left_py: object,
        nonzero_left_sql: ColumnElement[object],
        inplace_division_py: object,
        inplace_division_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        expected = _op.ifloordiv(nonzero_left_py, inplace_division_py)
        expression = _op.ifloordiv(nonzero_left_sql, inplace_division_sql)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class InplaceModuloHappyPath:
    """Check in-place modulo with nonzero operands."""

    @_binary_cases
    @staticmethod
    def test_inplace_modulo_matches_python(
        connection: Connection,
        nonzero_left_py: object,
        nonzero_left_sql: ColumnElement[object],
        inplace_division_py: object,
        inplace_division_sql: object,
        normalize_result: Callable[[Any], object],
    ) -> None:
        expected = _op.imod(nonzero_left_py, inplace_division_py)
        expression = _op.imod(nonzero_left_sql, inplace_division_sql)
        result = connection.scalar(select(expression))

        assert result == normalize_result(expected)


class _MulDivFixtures:
    """Base for multiplication and division operand fixtures."""


def _division_operands(
    left_values: Sequence[object],
    right_values: Sequence[object],
    normalize: Callable[[Any], object],
    normalize_expected: Callable[[Any], object],
) -> DivisionOperands:
    """Build division operands after excluding values represented as zero.

    Returns:
        Nonzero left values and right cases for both directions.
    """
    return DivisionOperands(
        left_values=[value for value in left_values if normalize_expected(value) != 0],
        right_cases=[
            ArithmeticCase(value, reverse)
            for value in right_values
            if normalize_expected(normalize(value)) != 0
            for reverse in (False, True)
        ],
    )


def _modulo_cases(division_cases: Sequence[ArithmeticCase]) -> list[ArithmeticCase]:
    """Build modulo cases without reverse string formatting.

    Returns:
        Valid scalar and SQL-expression modulo cases.
    """
    # NOTE: A string on the left uses Python formatting instead of reverse modulo.
    return [
        ArithmeticCase(case.value, case.reverse, as_expression)
        for case in division_cases
        for as_expression in (False, True)
        if not (case.reverse and isinstance(case.value, str) and not as_expression)
    ]


class _ModuloFixtures:
    """Base for modulo operand fixtures."""


def _modulo_fixtures(
    division_cases: Sequence[ArithmeticCase],
    normalize: Callable[[Any], object],
) -> type[_ModuloFixtures]:
    """Create fixtures for nonzero modulo operands.

    Returns:
        A class providing modulo operands.
    """

    class ModuloFixtures(_ModuloFixtures):
        """Provide modulo operands in the valid forms."""

        @pytest.fixture(params=_modulo_cases(division_cases))
        @staticmethod
        def modulo_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a nonzero modulo operand, direction, and representation."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def modulo_right_py(modulo_case: ArithmeticCase) -> object:
            """Return the Python modulo operand."""
            return normalize(modulo_case.value)

        @pytest.fixture
        @staticmethod
        def modulo_right_sql(
            modulo_case: ArithmeticCase,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the SQL modulo operand."""
            return _sql_operand(
                modulo_case.value,
                as_expression=modulo_case.as_expression,
                column_type=column_type,
            )

    return ModuloFixtures


class _InplaceFixtures:
    """Base for in-place multiplication and division fixtures."""


def _inplace_fixtures(
    multiplication_cases: Sequence[ArithmeticCase],
    division_cases: Sequence[ArithmeticCase],
    normalize: Callable[[Any], object],
) -> type[_InplaceFixtures]:
    """Create operands for in-place multiplication and division.

    Returns:
        A class providing in-place operand fixtures.
    """
    multiplication_inputs = [case for case in multiplication_cases if not case.reverse]
    division_inputs = [case for case in division_cases if not case.reverse]

    class InplaceFixtures(_InplaceFixtures):
        """Provide normal-direction operands for augmented assignments."""

        @pytest.fixture(params=multiplication_inputs)
        @staticmethod
        def inplace_multiplication_case(
            request: pytest.FixtureRequest,
        ) -> ArithmeticCase:
            """Return a right operand for in-place multiplication."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def inplace_multiplication_py(
            inplace_multiplication_case: ArithmeticCase,
        ) -> object:
            """Return the Python in-place multiplication operand."""
            return normalize(inplace_multiplication_case.value)

        @pytest.fixture
        @staticmethod
        def inplace_multiplication_sql(
            inplace_multiplication_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the scalar or SQL in-place multiplication operand."""
            return _sql_operand(
                inplace_multiplication_case.value,
                as_expression=right_is_expression,
                column_type=column_type,
            )

        @pytest.fixture(params=division_inputs)
        @staticmethod
        def inplace_division_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a nonzero operand for in-place division."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def inplace_division_py(inplace_division_case: ArithmeticCase) -> object:
            """Return the Python in-place division operand."""
            return normalize(inplace_division_case.value)

        @pytest.fixture
        @staticmethod
        def inplace_division_sql(
            inplace_division_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the scalar or SQL in-place division operand."""
            return _sql_operand(
                inplace_division_case.value,
                as_expression=right_is_expression,
                column_type=column_type,
            )

    return InplaceFixtures


def mul_div_fixtures(
    left_values: Sequence[object],
    right_values: Sequence[object],
    normalize: Callable[[Any], object],
    normalize_expected: Callable[[Any], object],
    *,
    supports_division: bool,
) -> type[_MulDivFixtures]:
    """Create arithmetic fixtures, excluding zero operands from division cases.

    Returns:
        A class providing multiplication and division fixtures.
    """
    multiplication_cases = [
        ArithmeticCase(value, reverse)
        for value in right_values
        for reverse in (False, True)
    ]
    division = (
        _division_operands(left_values, right_values, normalize, normalize_expected)
        if supports_division
        else DivisionOperands([], [])
    )

    class MulDivFixtures(
        _MulDivFixtures,
        _modulo_fixtures(division.right_cases, normalize),
        _inplace_fixtures(multiplication_cases, division.right_cases, normalize),
    ):
        """Provide arithmetic operands and their directions."""

        @pytest.fixture(params=multiplication_cases)
        @staticmethod
        def multiplication_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a multiplication operand and direction."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def multiplication_right_py(multiplication_case: ArithmeticCase) -> object:
            """Return the Python multiplication operand."""
            return normalize(multiplication_case.value)

        @pytest.fixture
        @staticmethod
        def multiplication_right_sql(
            multiplication_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the SQL multiplication operand."""
            return _sql_operand(
                multiplication_case.value,
                as_expression=right_is_expression,
                column_type=column_type,
            )

        @pytest.fixture(params=division.left_values)
        @staticmethod
        def nonzero_left_py(request: pytest.FixtureRequest) -> object:
            """Return a nonzero left operand for division."""
            return cast("object", request.param)

        @pytest.fixture
        @staticmethod
        def nonzero_left_sql(
            nonzero_left_py: object,
            column_type: TypeEngine[Any],
        ) -> ColumnElement[object]:
            """Return the SQL expression for the nonzero left operand."""
            return literal(nonzero_left_py, type_=column_type)

        @pytest.fixture(params=division.right_cases)
        @staticmethod
        def division_case(request: pytest.FixtureRequest) -> ArithmeticCase:
            """Return a nonzero divisor operand and direction."""
            return cast("ArithmeticCase", request.param)

        @pytest.fixture
        @staticmethod
        def division_right_py(division_case: ArithmeticCase) -> object:
            """Return the Python division operand."""
            return normalize(division_case.value)

        @pytest.fixture
        @staticmethod
        def division_right_sql(
            division_case: ArithmeticCase,
            right_is_expression: bool,
            column_type: TypeEngine[Any],
        ) -> object:
            """Return the SQL division operand."""
            return _sql_operand(
                division_case.value,
                as_expression=right_is_expression,
                column_type=column_type,
            )

        @pytest.fixture
        @staticmethod
        def normalize_result() -> Callable[[Any], object]:
            """Return the expected-result normalization function."""
            return normalize_expected

    return MulDivFixtures
