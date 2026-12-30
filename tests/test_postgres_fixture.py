from __future__ import annotations

from typing import TYPE_CHECKING, Any

from tests.conftest import reset_postgres

if TYPE_CHECKING:
    from psycopg import Connection


def test_reset_postgres_removes_user_schemas_and_data(
    postgres_database: Connection[Any],
) -> None:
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
