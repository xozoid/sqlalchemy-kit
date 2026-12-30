from __future__ import annotations

import operator as op_untyped
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar, cast

import pytest
from sqlalchemy import func
from sqlalchemy.sql import operators as sql_operators

from sqlalchemy_kit.types._base import BaseType, Operators
from sqlalchemy_kit.types.fixed import _truncate
from tests.types.happy_paths import (
    ArithmeticCase,
    _division_operands,
    _modulo_cases,
    happy_paths,
)

if TYPE_CHECKING:
    from collections.abc import Callable


_op: Any = op_untyped


class NoOperators(BaseType):
    """A type that declares no supported operators."""

    SUPPORTED_OPERATIONS: ClassVar[Operators] = ()


class IdentityOnly(BaseType):
    """A type that supports SQL null identity."""

    SUPPORTED_OPERATIONS: ClassVar[Operators] = (sql_operators.is_,)


class EqualityOnly(BaseType):
    """A type that supports equality."""

    SUPPORTED_OPERATIONS: ClassVar[Operators] = (_op.eq,)


class BothOperators(BaseType):
    """A type that supports both shared happy paths."""

    SUPPORTED_OPERATIONS: ClassVar[Operators] = (sql_operators.is_, _op.eq)


@pytest.mark.parametrize(
    ("type_class", "expected"),
    [
        (NoOperators, set[str]()),
        (IdentityOnly, {"test_is_none_matches_python"}),
        (EqualityOnly, {"test_equality_matches_python"}),
        (
            BothOperators,
            {"test_is_none_matches_python", "test_equality_matches_python"},
        ),
    ],
    ids=["none", "identity", "equality", "both"],
)
def test_happy_paths_register_only_supported_operators(
    type_class: type[BaseType],
    expected: set[str],
) -> None:
    tests = happy_paths(type_class=type_class, left_values=[1], right_values=[1])

    registered = {name for name in dir(tests) if name.startswith("test_")}

    assert registered == expected


@pytest.mark.parametrize(
    ("operation", "name"),
    cast(
        "list[tuple[Callable[..., object], str]]",
        [
            (func.sum, "test_sum_matches_python"),
            (func.min, "test_min_matches_python"),
            (func.max, "test_max_matches_python"),
            (func.avg, "test_average_matches_python"),
            (_op.is_, "test_python_is"),
            (_op.is_not, "test_python_is_not"),
            *(
                (cast("Callable[..., object]", vars(op_untyped)[name]), test_name)
                for name, test_name in (
                    ("is_none", "test_python_is_none"),
                    ("is_not_none", "test_python_is_not_none"),
                )
                if name in vars(_op)
            ),
            (sql_operators.is_, "test_is_none_matches_python"),
            (sql_operators.is_not, "test_is_not_none_matches_python"),
            (sql_operators.in_op, "test_contains_matches_python"),
            (sql_operators.not_in_op, "test_not_contains_matches_python"),
            (sql_operators.between_op, "test_between_matches_python"),
            (sql_operators.not_between_op, "test_not_between_matches_python"),
            (sql_operators.distinct_op, "test_distinct_matches_left_values"),
            (sql_operators.asc_op, "test_ascending_matches_python"),
            (sql_operators.desc_op, "test_descending_matches_python"),
            (sql_operators.nulls_first_op, "test_nulls_first_matches_python"),
            (sql_operators.nulls_last_op, "test_nulls_last_matches_python"),
            (sql_operators.is_distinct_from, "test_is_distinct_from_matches_python"),
            (
                sql_operators.is_not_distinct_from,
                "test_is_not_distinct_from_matches_python",
            ),
            (_op.eq, "test_equality_matches_python"),
            (_op.ne, "test_inequality_matches_python"),
            (_op.lt, "test_less_than_matches_python"),
            (_op.le, "test_less_or_equal_matches_python"),
            (_op.gt, "test_greater_than_matches_python"),
            (_op.ge, "test_greater_or_equal_matches_python"),
            (_op.neg, "test_negation_matches_python"),
            (_op.pos, "test_positive_matches_python"),
            (_op.abs, "test_absolute_matches_python"),
            (func.abs, "test_sql_absolute_matches_python"),
            (_op.add, "test_addition_matches_python"),
            (_op.sub, "test_subtraction_matches_python"),
            (_op.mul, "test_multiplication_matches_python"),
            (_op.truediv, "test_division_matches_python"),
            (_op.floordiv, "test_floor_division_matches_python"),
            (_op.mod, "test_modulo_matches_python"),
            (_op.iadd, "test_inplace_addition_matches_python"),
            (_op.isub, "test_inplace_subtraction_matches_python"),
            (_op.imul, "test_inplace_multiplication_matches_python"),
            (_op.itruediv, "test_inplace_division_matches_python"),
            (_op.ifloordiv, "test_inplace_floor_division_matches_python"),
            (_op.imod, "test_inplace_modulo_matches_python"),
        ],
    ),
)
def test_each_operation_registers_its_own_test(
    operation: Callable[..., Any],
    name: str,
) -> None:
    class OneOperator(BaseType):
        """Declare one selected _op."""

    OneOperator.SUPPORTED_OPERATIONS = (operation,)
    tests = happy_paths(type_class=OneOperator, left_values=[1], right_values=[1])

    registered = {test for test in dir(tests) if test.startswith("test_")}

    assert registered == {name}


@pytest.mark.parametrize(
    ("null_operator", "extra_test"),
    [
        (sql_operators.nulls_first_op, "test_nulls_first_descending_matches_python"),
        (sql_operators.nulls_last_op, "test_nulls_last_descending_matches_python"),
    ],
)
def test_descending_null_order_is_registered_for_both_operators(
    null_operator: Callable[..., Any],
    extra_test: str,
) -> None:
    class DescendingNullOrder(BaseType):
        """Declare descending and one null-order _op."""

    DescendingNullOrder.SUPPORTED_OPERATIONS = (sql_operators.desc_op, null_operator)

    tests = happy_paths(
        type_class=DescendingNullOrder,
        left_values=[1],
        right_values=[1],
    )

    assert extra_test in dir(tests)


def test_arithmetic_case_defaults() -> None:
    assert ArithmeticCase(2) == ArithmeticCase(2, reverse=False, as_expression=False)


def test_division_operands_exclude_values_that_normalize_to_zero() -> None:
    result = _division_operands(
        [Decimal(-1), Decimal(0), Decimal("0.0001")],
        ["-1", "0", "0.0001", "2"],
        Decimal,
        lambda value: _truncate(value, 3, as_decimal=True),
    )

    assert result.left_values == [Decimal(-1)]
    assert result.right_cases == [
        ArithmeticCase("-1"),
        ArithmeticCase("-1", reverse=True),
        ArithmeticCase("2"),
        ArithmeticCase("2", reverse=True),
    ]


def test_modulo_cases_exclude_reverse_scalar_string_formatting() -> None:
    result = _modulo_cases(
        [
            ArithmeticCase("2"),
            ArithmeticCase("2", reverse=True),
        ],
    )

    assert result == [
        ArithmeticCase("2"),
        ArithmeticCase("2", reverse=False, as_expression=True),
        ArithmeticCase("2", reverse=True, as_expression=True),
    ]
