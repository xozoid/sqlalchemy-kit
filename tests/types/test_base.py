from __future__ import annotations

import operator
from inspect import isabstract, isroutine
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast, override
from unittest.mock import MagicMock

import pytest
from sqlalchemy import Integer, literal
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.types import TypeDecorator

from sqlalchemy_kit.types import _base

if TYPE_CHECKING:
    from sqlalchemy.sql.operators import OperatorType

_INTERNAL_SQL_OPERATORS = {
    "as_",
    "comma_op",
    "exists",
    "filter_op",
    "from_",
    "function_as_comparison_op",
    "is_false",
    "is_true",
    "json_getitem_op",
    "json_path_getitem_op",
    "null_op",
}


class RegisteredType(_base.BaseType, TypeDecorator[int]):
    """A type used to exercise the base comparator."""

    impl = Integer
    cache_ok = True
    SUPPORTED_OPERATIONS = _base.COMPARISONS

    @staticmethod
    @override
    def map() -> dict[type[int], RegisteredType]:
        return {int: RegisteredType()}


class RegisteredComparator(_base.BaseComparator[int]):
    """A comparator with the base operation implementations."""


RegisteredComparator.register(RegisteredType)


@pytest.mark.parametrize("method", ["operate", "reverse_operate"])
def test_comparator_rejects_unsupported_operation(method: str) -> None:
    comparator = literal(1, RegisteredType()).comparator

    with pytest.raises(
        NotImplementedError,
        match="RegisteredType does not support pow",
    ):
        getattr(comparator, method)(vars(operator)["pow"], 2)


@pytest.mark.parametrize("method", ["operate", "reverse_operate"])
def test_comparator_checks_operands(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    check = MagicMock()
    monkeypatch.setattr(RegisteredComparator, "_check_operand", check)
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    getattr(comparator, method)(operator.eq, 2)

    check.assert_called_once_with(2)


def test_register_installs_comparator_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(RegisteredType, "comparator_factory")

    RegisteredComparator.register(RegisteredType)

    assert RegisteredType.comparator_factory is RegisteredComparator


def test_base_type_requires_a_map() -> None:
    assert isabstract(_base.BaseType)


@pytest.mark.parametrize(
    ("method", "expected"),
    [("operate", "1 = 2"), ("reverse_operate", "2 = 1")],
)
def test_registered_comparator_dispatches_supported_operation(
    method: str,
    expected: str,
) -> None:
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    expression = getattr(comparator, method)(operator.eq, 2)

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == expected


@pytest.mark.parametrize(
    ("column_type", "op", "arguments"),
    [
        (RegisteredType(), operator.eq, ()),
        (RegisteredType(), operator.eq, (2, 3)),
        (RegisteredType(), operator.add, ()),
        (RegisteredType(), operator.add, (2, 3)),
        (Integer(), operator.eq, (2,)),
        (RegisteredType(), sql_operators.in_op, ()),
        (RegisteredType(), sql_operators.in_op, (1, 2)),
        (RegisteredType(), sql_operators.is_, ()),
        (RegisteredType(), sql_operators.is_, (1, 2)),
        (RegisteredType(), sql_operators.between_op, (1,)),
        (RegisteredType(), sql_operators.between_op, (1, 2, 3)),
    ],
)
def test_comparator_falls_back_for_other_operations_or_arity(
    monkeypatch: pytest.MonkeyPatch,
    column_type: TypeDecorator[int] | Integer,
    op: OperatorType,
    arguments: tuple[int, ...],
) -> None:
    monkeypatch.setattr(
        RegisteredType,
        "SUPPORTED_OPERATIONS",
        (
            *_base.COMPARISONS,
            *_base.CONTAINS,
            *_base.IDENTITY,
            *_base.RANGES,
            operator.add,
        ),
    )
    fallback = MagicMock(return_value=literal(1))
    monkeypatch.setattr(TypeDecorator.Comparator, "operate", fallback)
    comparator = RegisteredComparator(literal(1, column_type))

    comparator.operate(op, *arguments)

    fallback.assert_called_once_with(op, *arguments)


@pytest.mark.parametrize(
    ("op", "arguments", "handler", "kwargs"),
    [
        *((op, (2,), "_addition", {}) for op in _base.ADDITIONS),
        *((op, (2,), "_multiplication", {}) for op in _base.MULTIPLICATIONS),
        *((op, (2,), "_division", {}) for op in _base.DIVISIONS),
        (operator.neg, (), "_unary", {}),
        (sql_operators.in_op, ([1, 2],), "_contains", {}),
        (sql_operators.is_, (None,), "_identity", {}),
        (sql_operators.between_op, (1, 2), "_range", {"symmetric": False}),
        (sql_operators.between_op, (1, 2), "_range", {"symmetric": True}),
    ],
)
def test_comparator_dispatches_other_operator_groups(
    monkeypatch: pytest.MonkeyPatch,
    op: OperatorType,
    arguments: tuple[object, ...],
    handler: str,
    kwargs: dict[str, object],
) -> None:
    monkeypatch.setattr(
        RegisteredType,
        "SUPPORTED_OPERATIONS",
        (
            *_base.ADDITIONS,
            *_base.MULTIPLICATIONS,
            *_base.DIVISIONS,
            *_base.UNARY,
            *_base.CONTAINS,
            *_base.IDENTITY,
            *_base.RANGES,
        ),
    )
    callback = MagicMock(return_value=literal(1))
    monkeypatch.setattr(RegisteredComparator, handler, callback)
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    comparator.operate(op, *arguments, **kwargs)

    expected_kwargs = (
        {**kwargs, "reverse": False}
        if handler in {"_addition", "_multiplication", "_division"}
        else kwargs
    )
    callback.assert_called_once_with(op, *arguments, **expected_kwargs)


def test_addition_default_implementation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(RegisteredType, "SUPPORTED_OPERATIONS", _base.ADDITIONS)
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    expression = comparator.operate(operator.add, 2)

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == "1 + 2"


@pytest.mark.parametrize(
    ("op", "method", "expected"),
    [
        (operator.mul, "operate", "1 * 2"),
        (operator.mul, "reverse_operate", "2 * 1"),
        (operator.mod, "operate", "1 % 2"),
        (operator.mod, "reverse_operate", "2 % 1"),
    ],
)
def test_arithmetic_defaults_preserve_operand_order(
    monkeypatch: pytest.MonkeyPatch,
    op: OperatorType,
    method: str,
    expected: str,
) -> None:
    monkeypatch.setattr(
        RegisteredType,
        "SUPPORTED_OPERATIONS",
        (*_base.MULTIPLICATIONS, *_base.DIVISIONS),
    )
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    expression = getattr(comparator, method)(op, 2)

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == expected


def test_unary_default_implementation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(RegisteredType, "SUPPORTED_OPERATIONS", _base.UNARY)
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    expression = comparator.operate(operator.neg)

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == "-1"


def test_column_element_accepts_a_column() -> None:
    column = literal(1)

    result = _base.column_element(column)

    assert result is column


def test_column_element_rejects_non_column_clause_result() -> None:
    value = SimpleNamespace(__clause_element__=lambda: 1)

    result = _base.column_element(value)

    assert result is None


def test_column_element_converts_instrumented_attribute() -> None:
    class ModelBase(DeclarativeBase):
        pass

    class Model(ModelBase):
        __tablename__ = "base_test_model"
        id: Mapped[int] = mapped_column(primary_key=True)

    result = _base.column_element(Model.id)

    assert result is Model.id.__clause_element__()
    ModelBase.registry.dispose()


def test_column_element_leaves_non_expressions_unconverted() -> None:
    result = _base.column_element(object())

    assert result is None


def _registered_operators() -> set[Any]:
    return {
        operation
        for name, domain in vars(_base).items()
        if name.isupper() and isinstance(domain, tuple)
        for operation in cast("tuple[Any, ...]", domain)
    }


def test_every_public_python_operator_belongs_to_a_domain() -> None:
    operators = {
        value
        for name, value in vars(operator).items()
        if not name.startswith("_") and name != "length_hint" and isroutine(value)
    }

    missing = operators - _registered_operators()

    assert not missing, f"Unregistered Python operators: {sorted(map(str, missing))}"


def test_every_public_sql_expression_operator_belongs_to_a_domain() -> None:
    names = {
        "collate",
        "is_",
        "is_not",
        "is_distinct_from",
        "is_not_distinct_from",
    }
    operators = {
        value
        for name, value in vars(sql_operators).items()
        if not name.startswith("_")
        and isroutine(value)
        and (name.endswith("_op") or name in names)
        and name not in _INTERNAL_SQL_OPERATORS | {"commutative_op", "comparison_op"}
    }

    missing = operators - _registered_operators()

    assert not missing, f"Unregistered SQL operators: {sorted(map(str, missing))}"


def test_internal_sql_operators_are_excluded_from_domains() -> None:
    internal = {
        value
        for name, value in vars(sql_operators).items()
        if name in _INTERNAL_SQL_OPERATORS
    }

    assert internal.isdisjoint(_registered_operators())


@pytest.mark.parametrize(
    ("op", "handler"),
    [
        *((op, "_addition") for op in _base.ADDITIONS),
        *((op, "_multiplication") for op in _base.MULTIPLICATIONS),
        *((op, "_division") for op in _base.DIVISIONS),
    ],
)
def test_reverse_arithmetic_dispatches(
    monkeypatch: pytest.MonkeyPatch,
    op: OperatorType,
    handler: str,
) -> None:
    monkeypatch.setattr(
        RegisteredType,
        "SUPPORTED_OPERATIONS",
        (*_base.ADDITIONS, *_base.MULTIPLICATIONS, *_base.DIVISIONS),
    )
    callback = MagicMock(return_value=literal(1))
    monkeypatch.setattr(RegisteredComparator, handler, callback)
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    comparator.reverse_operate(op, 2)

    callback.assert_called_once_with(op, 2, reverse=True)


def test_reverse_addition_default_preserves_operand_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(RegisteredType, "SUPPORTED_OPERATIONS", _base.ADDITIONS)
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    expression = comparator.reverse_operate(operator.sub, 2)

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == "2 - 1"


def test_reverse_comparator_falls_back_for_unrelated_type() -> None:
    class OtherType(TypeDecorator[int]):
        impl = Integer
        cache_ok = True

    comparator = RegisteredComparator(literal(1, OtherType()))

    expression = comparator.reverse_operate(operator.eq, 2)

    compiled = str(expression.compile(compile_kwargs={"literal_binds": True}))
    assert compiled == "2 = 1"


def test_integer_storage_expression_coerces_column() -> None:
    column = literal(1, Integer()).label("value")

    expression = _base.integer_storage_expression(column)

    assert isinstance(expression.type, Integer)
    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == "1"


@pytest.mark.parametrize(
    ("op", "arguments", "expected"),
    [
        (sql_operators.in_op, ([1, 2],), "1 IN (1, 2)"),
        (sql_operators.is_, (None,), "1 IS NULL"),
        (sql_operators.is_distinct_from, (2,), "1 IS DISTINCT FROM 2"),
        (sql_operators.is_not_distinct_from, (2,), "1 IS NOT DISTINCT FROM 2"),
        (sql_operators.between_op, (2, 3), "1 BETWEEN 2 AND 3"),
    ],
)
def test_default_comparator_builds_predicates(
    monkeypatch: pytest.MonkeyPatch,
    op: OperatorType,
    arguments: tuple[object, ...],
    expected: str,
) -> None:
    monkeypatch.setattr(
        RegisteredType,
        "SUPPORTED_OPERATIONS",
        (*_base.CONTAINS, *_base.IDENTITY, *_base.RANGES),
    )
    comparator = RegisteredComparator(literal(1, RegisteredType()))

    expression = comparator.operate(op, *arguments)

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == expected


def test_integer_storage_expression_casts_bind_parameter() -> None:
    expression = _base.integer_storage_expression(literal(42, RegisteredType()))

    assert str(expression.compile(compile_kwargs={"literal_binds": True})) == (
        "CAST(42 AS BIGINT)"
    )
