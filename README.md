# sqlalchemy-kit

[![CI][ci-badge]][ci] [![PyPI publishing][pypi-badge]][pypi-url]

## Overview

SQLAlchemy Kit provides context-local session binding for SQLAlchemy 2.x on Python 3.12
through 3.15.

## Session binding

Give each independent model hierarchy its own provider. All subclasses inherit the
provider; separate bases are isolated unless they explicitly share one.

```python
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy_kit import SessionMixin, SessionProvider


class Base(SessionMixin, DeclarativeBase):
    __session_provider__ = SessionProvider()


with Session(engine) as session, session.begin(), Base.set_session(session):
    assert Base.session() is session
```

Alternatively, create and bind a transactional session from a factory. The context
commits on success, rolls back on error, and closes the session on exit.

```python
factory = sessionmaker(engine)
with Base.new_session(factory) as session:
    assert Base.session() is session
```

A standalone `SessionProvider` exposes the same session methods. An unbound lookup
raises SQLAlchemy's `UnboundExecutionError`. Nested bindings restore the previous
session even when an exception occurs. `set_session()` leaves the supplied session and
transaction under the caller's control. `new_session()` owns the session and transaction
it creates.

Context variables propagate into newly created asynchronous tasks, but that doesn't make
a synchronous session safe to share between concurrent tasks or threads. Bind a separate
session for each concurrent unit of work. Async sessions aren't supported. An
independently committed session can survive another session's rollback; a released
savepoint remains part of its outer transaction and can't. SQLite allows only one writer
at a time, so overlapping independent writes can fail with a lock error. SQLite
transaction configuration also affects savepoint behavior; start a real outer write or
configure explicit transaction control before relying on an enclosing rollback.

## Instance representation

`RepresentationMixin` provides an opt-in representation of mapped instances. List only
fields that are safe to expose in logs and debugging output:

```python
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy_kit import RepresentationMixin


class Base(DeclarativeBase):
    pass


class User(RepresentationMixin, Base):
    __tablename__ = "user"
    __repr_fields__ = ("id", "name")

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    password_hash: Mapped[str]


assert repr(User(id=1234, name="Arst")) == "<User(id=1234, name='Arst')>"
```

The default field list is empty. Only selected mapped column attributes already present
on the instance are shown; unloaded, expired, missing, and relationship attributes are
omitted without issuing queries. This also works for transient and detached instances.
Selected values use their normal Python representation, so never select credentials or
other sensitive data. The mixin doesn't change equality or hashing.

## Timestamps

`TimestampMixin` adds non-null UTC-aware `created_at` and `updated_at` columns to any
declarative model. It includes `NormalizeOnRead` and works independently of the session
and CRUD helpers:

```python
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy_kit import TimestampMixin


class Base(DeclarativeBase):
    pass


class Document(TimestampMixin, Base):
    __tablename__ = "document"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]


Base.metadata.create_all(engine)
```

Database defaults set both columns to statement time on insert. Explicit insert values
are allowed for imports. An actual database trigger sets `updated_at` on every SQL
UPDATE, including no-op updates, bulk ORM updates, Core statements, and writes from
other applications. Updates don't automatically change `created_at`; explicit changes
are allowed. Triggers persist in the database and don't require this package in the
writing application. The mixin doesn't commit, roll back, or manage sessions.

SQLite and PostgreSQL are supported; other dialects raise `CompileError` during table
creation. Both columns use `UTCDateTime(microseconds=True)`: `BIGINT` Unix microseconds.
PostgreSQL uses statement time, rather than transaction start time, and SQLite has
millisecond clock precision. Rapid updates can have identical timestamps; these fields
aren't version counters. In joined-table inheritance, only updates to the table
containing the timestamp columns change `updated_at`.

Normal ORM flushes mark `updated_at` as server-generated. Refresh instances after bulk
or external writes before reading timestamps. SQLite uses an AFTER UPDATE trigger, so
UPDATE RETURNING, including ORM eager defaults, can return the value from before the
trigger ran. Call `session.refresh(document)` to read the final value in that case.
PostgreSQL uses a BEFORE UPDATE trigger and returns the final value. See SQLAlchemy's
[trigger-generated value guidance](https://docs.sqlalchemy.org/en/20/orm/persistence_techniques.html#case-2-table-includes-trigger-generated-values-which-are-not-compatible-with-returning).

### Existing tables and migrations

`create_all()` installs triggers only when creating a table. It doesn't alter existing
tables or repair missing triggers. Migration tools such as Alembic don't automatically
include these custom DDL listeners in generated migrations. Add both non-null columns,
backfill existing rows, set their database insert defaults, and install the update
trigger explicitly in the migration:

```python
from typing import cast
from sqlalchemy import Table
from sqlalchemy_kit import create_timestamp_triggers

# After migrating the columns and their defaults, using a migration connection:
create_timestamp_triggers(cast(Table, Document.__table__), connection)
```

Call the installer once per existing table; it doesn't replace installed triggers.
SQLite defaults use integer Unix microseconds computed from `strftime('%s', 'now')` and
the millisecond fraction from `strftime('%f', 'now')`. PostgreSQL defaults use
`CAST(floor(extract(epoch FROM statement_timestamp()) * 1000000) AS BIGINT)`. Convert
existing timestamps to these units before adopting the mixin; reusing a column stored in
seconds or native SQL timestamps requires a data migration. Review generated migration
SQL and retain the defaults and triggers in schema backups. Dropping a mapped table
through SQLAlchemy removes its PostgreSQL trigger function as well; migrations that
issue raw DROP TABLE must also remove the function created by the installer.

## Development setup

Install Git, Python 3.12 or later, [uv](https://docs.astral.sh/uv/), Node.js 24 or later
with npm, and Vale. From the repository root, run:

```sh
tools/env.sh
```

The script synchronizes the locked Python dependencies, installs `prek` Git hooks,
installs Vale if it's missing (using a supported system package manager), downloads Vale
styles, installs npm dependencies with `npm ci`, and creates `.env` and `.env.leave` if
absent. They're for [`autoenv`](https://github.com/hyperupcall/autoenv): `.env`
activates the project virtual environment when you enter the repository, and
`.env.leave` deactivates it when you leave. Existing files stay in place.
`tools/env.sh --upgrade` first upgrades the Python lockfile, then syncs and performs the
same setup.

Common commands:

```sh
uv run pytest
uv run pytest --cov
uv run pytest --iso
tools/linters.sh
tools/formatters.sh
uv run prek run --all-files
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for dependency updates, checks, and release
steps.

## Releases

`hatch-vcs` uses setuptools-scm to derive versions from Git tags and history, including
development versions when a commit isn't exactly tagged. The configured `0.1.0` fallback
applies only if version detection fails. Publish a GitHub Release whose tag is a valid
version tag, optionally prefixed with `v` (for example, `v1.2.3`). Publishing the
release starts the publish workflow, which runs the CI workflow, builds the package, and
checks that the tag version matches the built package version. After validation, GitHub
Actions publishes to PyPI using trusted publishing. The workflow expects a PyPI project
matching the configured name and a GitHub environment named `pypi`.

[ci]:
  https://github.com/xozoid/sqlalchemy-kit/actions/workflows/ci.yml?query=branch%3Amain
[ci-badge]:
  https://github.com/xozoid/sqlalchemy-kit/actions/workflows/ci.yml/badge.svg?branch=main
[pypi-badge]: https://img.shields.io/pypi/v/sqlalchemy-kit.svg
[pypi-url]: https://pypi.org/project/sqlalchemy-kit/

## Engine configuration

Call `configure_utc_timezone(engine)` before using an engine to set PostgreSQL
connections to UTC when they're created. The helper can be called repeatedly and does
nothing for other database dialects. If application code changes a connection's session
timezone later, that setting persists across pool checkouts.

```python
from sqlalchemy import create_engine
from sqlalchemy_kit import (
    configure_all,
    configure_sqlite_foreign_keys,
    configure_utc_timezone,
)

engine = create_engine(database_url)
configure_utc_timezone(engine)
configure_sqlite_foreign_keys(engine)

# Or configure all hooks
configure_all(engine)
```

`configure_sqlite_foreign_keys(engine)` enables foreign-key enforcement on each new
SQLite connection. Like the timezone helper, it's idempotent and does nothing for other
database dialects.

## Query and lookup helpers

Mix `CRUDMixin` and/or `LookupMixin` into a declarative base and assign a
`SessionProvider` as described above. With a session bound, model classes can use
`where()` to build a SQLAlchemy `Select`, or `all()`, `yield_()`, `one()`,
`one_or_none()`, `first()`, `any_()`, and `count()` with SQL expression criteria. Native
SQLAlchemy statements remain available for joins and projections.
`Model.with_(Model.id, Model.name)` selects expressions while retaining the model as a
FROM clause; the returned statement can be composed with `.where()` and executed using
the session. Expressions from unrelated tables can introduce Cartesian products; add
appropriate joins or criteria when selecting them.

`all()` returns a list. `yield_()` returns a stream that fetches rows in batches of 100
by default; override `__yield_per__` on the model or base to change the batch size. The
bound session is captured when `yield_()` is called, and the query starts when the
stream is first advanced. Keep that session open while iterating. Exhaust the stream,
call `close()`, or use it as a context manager to release the result when stopping
early. The same lifetime rules apply to `col0()`. For example:

```python
with User.yield_() as users:
    for user in users:
        if user.name == "Alice":
            break
```

`create(**values)` adds and flushes the object, and `delete_inst()` deletes and flushes
it. `save()` adds an object without an explicit flush, although SQLAlchemy can flush it
automatically later. None of these operations commits. Constructor and update dictionary
keys are validated by SQLAlchemy at runtime, not statically checked against the model.

`update(values, *criteria)` and `delete(*criteria)` require at least one criterion. Use
`update_all(values)` or `delete_all()` to affect every row. A criterion that always
evaluates to true also affects every row. Bulk operations use SQLAlchemy's default
`auto` session synchronization. They bypass ORM per-instance cascades and events;
database foreign key cascades must be configured separately. The returned row count is
the matched count reported by the driver, which can vary by dialect; if unavailable, the
helper raises `RuntimeError` after executing the statement. Neither bulk nor instance
operations commit or roll back.

`save()` adds transient or detached objects, `refresh()` reloads a persistent object and
discards its attribute changes that haven’t been flushed, `delete_inst()` deletes an
object, and `expunge_inst()` detaches it. SQLAlchemy's normal state restrictions apply.
Objects attached to another session are rejected; detached objects may be attached to
the currently bound session. Bulk methods are class methods and should be called on the
model class.

`Model.lut(Model.id, Model.name, *criteria)` selects only those expressions and returns
a typed dictionary. `to_dict()` executes a two-column `Select` using an explicit
session, for example `to_dict(session, select(Model.id, Model.name))`. Both reject
duplicate keys with `ValueError` and perform no caching. All helpers use the bound
synchronous session and leave its lifecycle and transaction to the caller.

Standalone result helpers also accept a session and a `Select`. `col0()` iterates a
single selected column in batches of 100 by default (pass `yield_per` to change it).
`to_dict_tuple()` maps the first selected column to a tuple of the remaining columns and
rejects duplicate keys.

`first(session, statement)` returns the first selected value and adds a SQL limit. Pass
a statement without an existing limit or fetch clause: `first()` replaces either with a
limit of one. `any_(session, statement)` checks whether a statement has rows.
`count(session, Model, *criteria)` counts matching model rows with a direct aggregate.

## String constraints

Use `string_constraints()` in table arguments to add database checks independently of
any declarative base. Every check is optional:

```python
from sqlalchemy_kit import string_constraints


class User(Base):
    __tablename__ = "user"
    __table_args__ = (
        *string_constraints("name", min_length=2, max_length=80, trim=True),
        *string_constraints("email", lowercase=True),
    )
```

Lengths count database characters and include their bounds. `trim=True` rejects leading
or trailing ASCII spaces. `lowercase=True` and `uppercase=True` use the database's case
conversion and collation; SQLite's built-in case conversion handles ASCII only.
Configure the column separately to disallow SQL NULL, which passes checks. Constraint
names can be supplied by a SQLAlchemy metadata naming convention.

Use `clean_string()` in an ORM validator to normalize assigned values before the
database checks them:

```python
from sqlalchemy import orm
from sqlalchemy_kit import clean_string


class User(Base):
    # Define mapped columns and table constraints here.

    @orm.validates("email")
    def clean_email(self, key: str, value: str | None) -> str | None:
        return clean_string(value, trim=True, lowercase=True)
```

The cleaner preserves `None`, trims only ASCII spaces, and uses Python's Unicode case
conversion. Database case conversion and collation may differ, so a cleaned value can
still fail a check. The cleaner doesn't change or validate lengths. ORM validators run
on normal attribute assignment; database checks also protect other write paths.

## Column types

`List(float)` stores an ordered list of floats. Built-in strings, booleans, integers,
floats, enums, and integer enums have default conversions. Booleans use `0` and `1`;
floats retain their decimal representation and the sign of negative zero. Other types
use `repr` for storage and their constructor for reading. Pass `upgrader=` to override
conversion from stored text. Empty text represents an empty list and SQL `NULL`
represents `None`. Lists preserve duplicates. In-place list edits such as `append` and
element replacement are tracked automatically. Changes inside a mutable element aren't
tracked; mark the column after editing an element:

```python
from sqlalchemy.orm.attributes import flag_modified

record.items[0].name = "updated"
flag_modified(record, "items")
```

Call `flag_modified` before a flush or commit. The column must have a loaded value.

`Set(float)` uses the same element conversions for sets. It stores elements in a stable
order so SQL equality works regardless of insertion order, and tracks in-place changes
such as `add` and `discard`. Equal positive and negative floating-point zeros share an
encoding. Like lists, sets compare encoded values in SQL; custom conversions must encode
equal values consistently. Set elements must support hashing.

Use `column.contains(member)` to query membership without loading rows. Combine
predicates with SQLAlchemy's `or_` or `and_` for multiple members. `in_` compares the
whole column against a collection. Membership compares encoded values, so equal values
with different encodings don't match. It uses a parameterized SQL expression that can
scan the table. The storage format is an implementation detail; existing columns need
migration before adopting this type. Values written with an older encoding must also be
rewritten for equality and membership queries. SQL ordering comparisons and ordering
expressions aren't supported.

`sqlalchemy_kit.types` provides independent SQLAlchemy types:

- `UTCDateTime()` rejects naive input, normalizes mapped values to UTC, and truncates
  fractional seconds on read. It stores integer Unix seconds in a `BIGINT`.
  `UTCDateTime(microseconds=True)` preserves microseconds and stores integer Unix
  microseconds instead. Existing columns need migration if their units differ.
- `Fixed()` stores six fractional decimal places in a `BIGINT`; pass `precision` to
  select another positive number of places. Mapped attributes are truncated toward zero
  on read. The database or driver rejects overflow.
- `SQLEnum(MyIntEnum)` stores enum values in an `INTEGER` column, preserving the
  existing integer layout. `SQLEnum(MyStrEnum)` stores strings in a `VARCHAR` column.
  Binding requires a member of the configured enum; unknown stored values raise
  `ValueError`. Parsing external input belongs to the application. `SQLEnum.map()`
  accepts both enum families, including mixed annotation maps.

If SQLite support isn't needed, prefer SQLAlchemy's `Numeric` for fixed-point decimal
columns. When using `Numeric` across dialects, check each database's normalization and
rounding rules: they may differ from each other and from `Fixed`'s truncation toward
zero.

Mapped `Fixed` and `UTCDateTime` columns require `NormalizeOnRead` on the model or its
declarative base. Reads normalize values to their stored precision without changing
SQLAlchemy's raw attribute state or issuing a reload. Normalized values are cached per
instance until the assigned value changes; values loaded from the database are already
normalized. Invalid values raise on read or database binding. Core-only updates and
updates with `synchronize_session=False` follow SQLAlchemy's normal synchronization
rules. Once the mapper is configured, a model's `SQLALCHEMY_KIT_NORMALIZED_COLUMNS`
class attribute maps normalized attribute names to their column types.

Use the type annotation maps on a declarative base to apply these defaults without
specifying a column type on every model field:

```python
class Base(NormalizeOnRead, DeclarativeBase):
    type_annotation_map = {
        **Fixed.map(),
        **SQLEnum.map(Status),
        **UTCDateTime.map(),
    }
```

Pass `precision` to `Fixed.map()` or `microseconds=True` to `UTCDateTime.map()` to
change the defaults for that base. Use `Annotated` or an explicit mapped column for
fields that need a different configuration.

### SQL operators

Each type exposes its supported operators through the `SUPPORTED_OPERATIONS` class
attribute.

All three types support comparisons, `in_`, `not_in`, `between`, NULL checks, ordering,
NULL ordering, labels, distinct values, and `count`, `min`, and `max`. Negate a range
with `~column.between(lower, upper)`. Comparisons compose with SQL boolean operators.
SQL NULL follows the database's three-valued logic. Enum ordering uses the stored
integer or string ordering and the database collation. Comparing different enum classes
is rejected.

`Fixed` also supports arithmetic, SQL `func.abs`, and `sum` and `avg`. SQLAlchemy column
expressions don't support Python's `abs()` or unary `+`. `UTCDateTime` supports adding
or subtracting a Python `timedelta`, and subtracting timestamps in either order to
obtain a `timedelta`. A Python `timedelta` on the left of timestamp subtraction raises
`TypeError`. Unsupported operators raise `NotImplementedError`. Use `cast` or
`type_coerce` on a stored column to opt into operations on its underlying storage; the
caller must account for its encoding and result type.

Mixed-precision column comparisons and literal lists or range bounds are scaled to a
common precision. Membership subqueries and SQL expressions supplied as a whole aren't
rescaled automatically; compare compatible storage units explicitly. Scaling and
timestamp arithmetic require intermediate values to fit in a signed 64-bit integer.

For new structured data, use SQLAlchemy's native `JSON` type; `MutableList` and
`MutableDict` can track top-level in-place changes, but not nested changes
automatically. No CSV-list type is provided: the reviewed application models don't
establish a compatibility need or an unambiguous encoding for empty lists and empty
strings.

### Fixed-point SQL expressions

`Fixed(3)` stores `2.400` as `2400`. SQL operates on the stored integers. Comparisons
and arithmetic account for different column precisions. A `Decimal`, integer, or decimal
string in a comparison binds at the column's precision.

The following examples assume `Trade.amount` uses `Fixed(3)`.

```python
from decimal import Decimal

from sqlalchemy import func

adjusted = Trade.amount + Decimal("1.2")
doubled = Trade.amount * 2
total = func.sum(Trade.amount)  # SQLAlchemy retains the Fixed type.
average = func.avg(Trade.amount)
```

Arithmetic retains the scale of the left operand, as described below. `func.avg` returns
a `Decimal` with the stored scale removed, including fractional stored units, or `None`
for an empty result. SQLite computes averages using floating-point arithmetic, so its
results can be approximate. An explicit `type_` overrides this conversion and receives
the average of the stored integers. Importing `Fixed` registers an `avg` function with
SQLAlchemy globally.

For exact rounding rules beyond truncation toward zero, fetch the values and calculate
with `Decimal` in Python. Explicit SQL expressions must account for scale, integer
overflow, and the database's numeric behavior.

For SQL arithmetic on SQLite and PostgreSQL, `+`, `-`, `*`, and `/` accept a `Fixed`
expression on the left and a `Fixed` expression, integer, `Decimal`, or decimal string
on the right; floats and booleans are rejected. Expressions can have different
precisions. They return a `Fixed` expression at the precision of the left operand,
truncating toward zero. Scalar values retain their full precision and are reduced before
use. Scalar values or scale factors outside the signed 64-bit integer range are
rejected. Intermediate integer arithmetic must fit in a signed 64-bit integer. When a
scalar appears on the left and a `Fixed` expression on the right, reverse arithmetic
uses the precision of the `Fixed` expression. PostgreSQL raises an overflow error;
SQLite can promote an overflowing intermediate to floating point. Fetching a `Fixed`
result rejects floating-point values, but SQL filters, updates, and casts can use an
overflowed value before fetching it. Ensure intermediates fit before executing the
expression. Division by zero follows the database behavior (SQLite returns NULL;
PostgreSQL raises an error).

```python
rate = "1.25"
adjusted = Trade.amount * rate
ratio = Trade.amount / rate
tripled = Trade.with_(Trade.amount * 3)
```

Database-backed tests run against SQLite and PostgreSQL. `pytest-postgresql` starts a
local PostgreSQL server for the tests and requires PostgreSQL server binaries, including
`pg_ctl` and `initdb`, on the development machine. Run them with
`uv run --no-sync pytest tests/types`.
