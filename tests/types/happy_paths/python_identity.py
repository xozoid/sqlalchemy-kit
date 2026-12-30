from __future__ import annotations

import operator
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from sqlalchemy.sql.elements import ColumnElement


class PythonIsHappyPath:
    """Check Python object identity for SQL expressions."""

    @pytest.mark.parametrize("identity_right", ["same", "different", "none"])
    @staticmethod
    def test_python_is(
        nullable_left_sql: ColumnElement[object],
        identity_right: str,
        identity_operand: object,
    ) -> None:
        result = operator.is_(nullable_left_sql, identity_operand)

        assert result is (identity_right == "same")


class PythonIsNotHappyPath:
    """Check Python object non-identity for SQL expressions."""

    @pytest.mark.parametrize("identity_right", ["same", "different", "none"])
    @staticmethod
    def test_python_is_not(
        nullable_left_sql: ColumnElement[object],
        identity_right: str,
        identity_operand: object,
    ) -> None:
        result = operator.is_not(nullable_left_sql, identity_operand)

        assert result is (identity_right != "same")


class PythonIsNoneHappyPath:
    """Check the Python is-none helper for SQL expressions and None."""

    @pytest.mark.parametrize("identity_is_none", [False, True], ids=["sql", "none"])
    @staticmethod
    def test_python_is_none(identity_is_none: bool, identity_value: object) -> None:
        result: bool = vars(operator)["is_none"](identity_value)

        assert result is identity_is_none


class PythonIsNotNoneHappyPath:
    """Check the Python is-not-none helper for SQL expressions and None."""

    @pytest.mark.parametrize("identity_is_none", [False, True], ids=["sql", "none"])
    @staticmethod
    def test_python_is_not_none(identity_is_none: bool, identity_value: object) -> None:
        result: bool = vars(operator)["is_not_none"](identity_value)

        assert result is (not identity_is_none)
