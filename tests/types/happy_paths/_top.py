from __future__ import annotations

import operator as op_untyped
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

import pytest
from sqlalchemy import func
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.types import TypeEngine

from tests.types.happy_paths._base import (
    ArithmeticCase,
    HappyPaths,
    SQLFixtures,
    default_sql_type,
    normalize_nullable,
)
from tests.types.happy_paths.additions import (
    AdditionHappyPath,
    InplaceAdditionHappyPath,
    InplaceSubtractionHappyPath,
    SubtractionHappyPath,
    addition_fixtures,
    subtraction_fixtures,
)
from tests.types.happy_paths.aggregations import (
    AverageHappyPath,
    MaxHappyPath,
    MinHappyPath,
    SumHappyPath,
    aggregation_fixtures,
)
from tests.types.happy_paths.comparisons import (
    EqualityHappyPath,
    GreaterOrEqualHappyPath,
    GreaterThanHappyPath,
    InequalityHappyPath,
    LessOrEqualHappyPath,
    LessThanHappyPath,
)
from tests.types.happy_paths.contains import ContainsHappyPath, NotContainsHappyPath
from tests.types.happy_paths.distinct import DistinctHappyPath
from tests.types.happy_paths.divisions import (
    DivisionHappyPath,
    FloorDivisionHappyPath,
    InplaceDivisionHappyPath,
    InplaceFloorDivisionHappyPath,
    InplaceModuloHappyPath,
    ModuloHappyPath,
    mul_div_fixtures,
)
from tests.types.happy_paths.identity import (
    IsDistinctHappyPath,
    IsNoneHappyPath,
    IsNotDistinctHappyPath,
    IsNotNoneHappyPath,
)
from tests.types.happy_paths.multiplications import (
    InplaceMultiplicationHappyPath,
    MultiplicationHappyPath,
)
from tests.types.happy_paths.ordering import (
    AscendingHappyPath,
    DescendingHappyPath,
    NullsFirstDescendingHappyPath,
    NullsFirstHappyPath,
    NullsLastDescendingHappyPath,
    NullsLastHappyPath,
)
from tests.types.happy_paths.python_identity import (
    PythonIsHappyPath,
    PythonIsNoneHappyPath,
    PythonIsNotHappyPath,
    PythonIsNotNoneHappyPath,
)
from tests.types.happy_paths.ranges import BetweenHappyPath, NotBetweenHappyPath
from tests.types.happy_paths.unary import (
    AbsoluteHappyPath,
    NegationHappyPath,
    PositiveHappyPath,
    SQLAbsoluteHappyPath,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy_kit.types._base import BaseType

_op: Any = op_untyped

_OPERATOR_TEST_CLASSES: tuple[tuple[Callable[..., object], type], ...] = (
    (func.sum, SumHappyPath),
    (func.min, MinHappyPath),
    (func.max, MaxHappyPath),
    (func.avg, AverageHappyPath),
    (_op.is_, PythonIsHappyPath),
    (_op.is_not, PythonIsNotHappyPath),
    *(
        (cast("Callable[..., object]", vars(op_untyped)[name]), test_class)
        for name, test_class in (
            ("is_none", PythonIsNoneHappyPath),
            ("is_not_none", PythonIsNotNoneHappyPath),
        )
        if name in vars(_op)
    ),
    (sql_operators.is_, IsNoneHappyPath),
    (sql_operators.is_not, IsNotNoneHappyPath),
    (sql_operators.is_distinct_from, IsDistinctHappyPath),
    (sql_operators.is_not_distinct_from, IsNotDistinctHappyPath),
    (sql_operators.in_op, ContainsHappyPath),
    (sql_operators.not_in_op, NotContainsHappyPath),
    (sql_operators.between_op, BetweenHappyPath),
    (sql_operators.not_between_op, NotBetweenHappyPath),
    (sql_operators.distinct_op, DistinctHappyPath),
    (sql_operators.asc_op, AscendingHappyPath),
    (sql_operators.desc_op, DescendingHappyPath),
    (sql_operators.nulls_first_op, NullsFirstHappyPath),
    (sql_operators.nulls_last_op, NullsLastHappyPath),
    (_op.eq, EqualityHappyPath),
    (_op.ne, InequalityHappyPath),
    (_op.lt, LessThanHappyPath),
    (_op.le, LessOrEqualHappyPath),
    (_op.gt, GreaterThanHappyPath),
    (_op.ge, GreaterOrEqualHappyPath),
    (_op.neg, NegationHappyPath),
    (_op.pos, PositiveHappyPath),
    (_op.abs, AbsoluteHappyPath),
    (func.abs, SQLAbsoluteHappyPath),
    (_op.add, AdditionHappyPath),
    (_op.iadd, InplaceAdditionHappyPath),
    (_op.sub, SubtractionHappyPath),
    (_op.isub, InplaceSubtractionHappyPath),
    (_op.mul, MultiplicationHappyPath),
    (_op.imul, InplaceMultiplicationHappyPath),
    (_op.truediv, DivisionHappyPath),
    (_op.itruediv, InplaceDivisionHappyPath),
    (_op.floordiv, FloorDivisionHappyPath),
    (_op.ifloordiv, InplaceFloorDivisionHappyPath),
    (_op.mod, ModuloHappyPath),
    (_op.imod, InplaceModuloHappyPath),
)


def _selected_test_classes(type_class: type[BaseType]) -> list[type]:
    """Select the test classes for a type's supported _ops.

    Returns:
        The test classes to include in collection.
    """
    selected: list[type] = [
        test_class
        for operation, test_class in _OPERATOR_TEST_CLASSES
        if any(
            _same_operation(operation, supported)
            for supported in type_class.SUPPORTED_OPERATIONS
        )
    ]
    if sql_operators.desc_op in type_class.SUPPORTED_OPERATIONS:
        selected.extend(
            test_class
            for operation, test_class in (
                (sql_operators.nulls_first_op, NullsFirstDescendingHappyPath),
                (sql_operators.nulls_last_op, NullsLastDescendingHappyPath),
            )
            if operation in type_class.SUPPORTED_OPERATIONS
        )
    return selected


def _same_operation(left: Callable[..., object], right: Callable[..., object]) -> bool:
    """Match SQL function generators by name and other operations by identity.

    Returns:
        Whether both callables represent the same operation.
    """
    if isinstance(left, type(func.sum)) and isinstance(right, type(func.sum)):
        return cast("str", cast("Any", left)().name) == cast(
            "str",
            cast("Any", right)().name,
        )
    return left is right


def _supports_division(type_class: type[BaseType]) -> bool:
    """Check whether division or modulo requires nonzero operands.

    Returns:
        Whether any division or modulo operation is supported.
    """
    operations = (
        _op.truediv,
        _op.floordiv,
        _op.mod,
        _op.itruediv,
        _op.ifloordiv,
        _op.imod,
    )
    return any(operation in type_class.SUPPORTED_OPERATIONS for operation in operations)


def _operand_cases(
    cases: Sequence[ArithmeticCase] | None,
    values: Sequence[object],
) -> Sequence[ArithmeticCase]:
    """Use supplied cases or build forward and reverse cases for each operand.

    Returns:
        Cases in operand order.
    """
    if cases is not None:
        return cases
    return [
        ArithmeticCase(value, reverse) for value in values for reverse in (False, True)
    ]


_call_normalize = Callable[[Any], object]
_call_sql_type = Callable[[object, TypeEngine[Any]], TypeEngine[Any] | None]


def happy_paths(
    *,
    type_class: type[BaseType],
    left_values: Sequence[object],
    right_values: Sequence[object],
    normalize_right: _call_normalize = lambda value: value,
    normalize_expected: _call_normalize = lambda value: value,
    addition_cases: Sequence[ArithmeticCase] | None = None,
    normalize_addition_right: _call_normalize | None = None,
    addition_sql_type: _call_sql_type | None = None,
    subtraction_cases: Sequence[ArithmeticCase] | None = None,
    normalize_subtraction_right: _call_normalize | None = None,
    subtraction_sql_type: _call_sql_type | None = None,
) -> type[HappyPaths]:
    """Create shared tests parameterized with a type's operands.

    Returns:
        A test base class with independent left and right fixtures.
    """
    addition_cases = _operand_cases(addition_cases, right_values)
    subtraction_cases = _operand_cases(subtraction_cases, right_values)

    class ParameterizedHappyPaths(
        HappyPaths,
        SQLFixtures,
        aggregation_fixtures(left_values, normalize_expected),
        mul_div_fixtures(
            left_values,
            right_values,
            normalize_right,
            normalize_expected,
            supports_division=_supports_division(type_class),
        ),
        addition_fixtures(
            addition_cases,
            normalize_addition_right or normalize_right,
            addition_sql_type or default_sql_type,
        ),
        subtraction_fixtures(
            subtraction_cases,
            normalize_subtraction_right or normalize_right,
            subtraction_sql_type or default_sql_type,
        ),
    ):
        """Provide operands for the shared _op checks."""

        @pytest.fixture
        @staticmethod
        def ordering_values() -> list[object]:
            """Return the values to order in SQL and Python."""
            return list(left_values)

        @pytest.fixture
        @staticmethod
        def distinct_values() -> list[object]:
            """Return the values to deduplicate in SQL."""
            return list(left_values)

        @pytest.fixture(params=[None, *left_values])
        @staticmethod
        def nullable_left_py(request: pytest.FixtureRequest) -> object:
            """Return a left operand, including null."""
            return cast("object", request.param)

        @pytest.fixture(params=left_values)
        @staticmethod
        def left_py(request: pytest.FixtureRequest) -> object:
            """Return a non-null left operand."""
            return cast("object", request.param)

        @pytest.fixture(params=right_values)
        @staticmethod
        def right_input(request: pytest.FixtureRequest) -> object:
            """Return a right operand."""
            return cast("object", request.param)

        @pytest.fixture
        @staticmethod
        def right_py(right_input: object) -> object:
            """Return the Python value represented by the right operand."""
            return normalize_right(right_input)

        @pytest.fixture(params=[None, *right_values])
        @staticmethod
        def nullable_right_input(request: pytest.FixtureRequest) -> object:
            """Return a right operand, including null."""
            return cast("object", request.param)

        @pytest.fixture
        @staticmethod
        def nullable_right_py(nullable_right_input: object) -> object:
            """Return a normalized right operand, preserving null."""
            return normalize_nullable(nullable_right_input, normalize_right)

    bases: list[type] = [ParameterizedHappyPaths]
    bases.extend(_selected_test_classes(type_class))
    return cast("type[HappyPaths]", type("SelectedHappyPaths", tuple(bases), {}))
