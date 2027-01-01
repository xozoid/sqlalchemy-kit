from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from functools import partial
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import func, literal

from sqlalchemy_kit.types import Fixed, UTCDateTime
from tests.conftest import reset_postgres
from tests.types.models import Amount

if TYPE_CHECKING:
    from psycopg import Connection


class CallableInstance:
    def __call__(self) -> int:
        return 1


class Color(StrEnum):
    RED = "red"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (CallableInstance(), "CallableInstance"),
        (partial(int, "1"), "partial(int)"),
        (func.sum, "sum"),
        (func.min, "min"),
        (func.max, "max"),
        (func.avg, "avg"),
        (literal(Decimal("2.400"), Fixed(3)), "literal(2.400, Fixed(precision=3))"),
        (literal(Decimal("2.400"), Fixed(2)), "literal(2.400, Fixed(precision=2))"),
        (literal(1), "literal(1, Integer())"),
        (Amount.value, "Amount.value"),
        (Fixed(), "Fixed(precision=6)"),
        (Fixed(2), "Fixed(precision=2)"),
        (Fixed(3), "Fixed(precision=3)"),
        (UTCDateTime(), "UTCDateTime()"),
        (Color.RED, "Color.RED"),
        (object(), "object"),
        (Decimal(2), "Decimal('2')"),
        (2, "2"),
        (Decimal("-1.25"), "Decimal('-1.25')"),
        ("-1.25", "-1.25"),
    ],
)
def test_parameter_uses_descriptive_id(
    value: object,
    expected: str,
    request: pytest.FixtureRequest,
) -> None:
    assert request.node.name.endswith(f"[{expected}-{expected}]")


def test_reset_postgres_drops_user_schemas_and_recreates_public(
    postgres_database: Connection[Any],
) -> None:
    reset_postgres(postgres_database)

    with postgres_database.cursor() as cursor:
        cursor.execute("CREATE TABLE public.fixture_test (id integer)")
        cursor.execute('CREATE SCHEMA "fixture test"')
        cursor.execute('CREATE TABLE "fixture test".items (id integer)')

    reset_postgres(postgres_database)

    with postgres_database.cursor() as cursor:
        cursor.execute("SELECT to_regclass('public.fixture_test')")
        assert cursor.fetchone() == (None,)
        cursor.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'fixture test'")
        assert cursor.fetchone() is None
        cursor.execute("CREATE TABLE public.fixture_test (id integer)")
