# Test instructions

## Fixtures and database coverage

Read the applicable `conftest.py` files before adding fixtures. Reuse the configured
engine, connection, session, and observation fixtures in `tests/conftest.py` where they
fit the behavior under test.

The shared `engine`, `connection`, and `session` fixtures exercise SQLite and
PostgreSQL. Keep database behavior covered on both databases; SQLite-only results don't
establish PostgreSQL behavior. Use database-specific fixtures for intentionally
database-specific contracts.

PostgreSQL tests share a server and database per pytest worker. The PostgreSQL engine
fixture drops user schemas and recreates `public` before each test that uses it. Tests
that change database-wide settings must restore those settings themselves. Keep test
database operations within the fixture-managed database.

## Custom type tests

Type-specific tests live under `tests/types/`, split into focused topics such as
contracts, storage, normalization, and operations. Reuse the shared operator tests in
`tests/types/happy_paths/` when extending custom types.

The `happy_paths()` factory selects shared tests from a type's `SUPPORTED_OPERATIONS`.
When adding an operator, review the shared registry and its tests in
`tests/types/happy_paths/_top.py` and `test_registry.py`; declaring an operator alone
doesn't add a new shared test implementation. Keep type-specific edge cases and
unsupported-operation checks alongside the relevant type's tests. Verify persistence and
ORM state behavior in addition to SQL expression results where affected.

## Test selection and coverage

Mirror source ownership in test paths and run the focused tests for changed behavior.
Shared fixtures, comparators, or operator test changes can affect several modules;
include their affected consumers in verification.

Follow `CONTRIBUTING.md` for test and coverage commands. Preserve both the aggregate
branch coverage gate and the isolated 100% per-source-file gate configured in
`pyproject.toml`. Isolated coverage normally maps source modules to corresponding test
paths; maintain exceptions under `[tool.coverage-isolate.test-paths]` when needed.
Aggregate coverage also covers package initializers, which the default isolated report
excludes. Don't lower coverage requirements or remove database cases to make checks
pass.
