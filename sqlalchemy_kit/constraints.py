"""Optional SQL check constraints."""

from __future__ import annotations

from sqlalchemy import CheckConstraint, String, column, func


def _validate_lengths(min_length: int | None, max_length: int | None) -> None:
    if min_length is not None and min_length < 0:
        msg = "min_length must be nonnegative"
        raise ValueError(msg)
    if max_length is not None and max_length < 0:
        msg = "max_length must be nonnegative"
        raise ValueError(msg)
    if min_length is not None and max_length is not None and min_length > max_length:
        msg = "min_length must not exceed max_length"
        raise ValueError(msg)


def clean_string(
    value: str | None,
    *,
    trim: bool = False,
    lowercase: bool = False,
    uppercase: bool = False,
) -> str | None:
    """Clean a string for assignment to a mapped attribute.

    Trim removes ASCII spaces. Case conversion uses Python's Unicode rules,
    which may differ from the database's case conversion.

    Returns:
        The cleaned value, or None if the input is None.

    Raises:
        ValueError: If both case conversions are enabled.
    """
    if lowercase and uppercase:
        msg = "lowercase and uppercase cannot both be enabled"
        raise ValueError(msg)
    if value is None:
        return None
    if trim:
        value = value.strip(" ")
    if lowercase:
        value = value.lower()
    if uppercase:
        value = value.upper()
    return value


def string_constraints(  # ruff: ignore[too-many-parameters]
    name: str,
    *,
    min_length: int | None = None,
    max_length: int | None = None,
    trim: bool = False,
    lowercase: bool = False,
    uppercase: bool = False,
) -> tuple[CheckConstraint, ...]:
    """Build opt-in string checks for use in table arguments.

    Args:
        name: Database column name.
        min_length: Minimum character count, inclusive.
        max_length: Maximum character count, inclusive.
        trim: Reject leading or trailing ASCII spaces.
        lowercase: Require the database's lowercase representation.
        uppercase: Require the database's uppercase representation.

    Returns:
        Independent SQLAlchemy check constraints.

    Raises:
        ValueError: If lengths are negative, reversed, or both case checks are set.
    """
    _validate_lengths(min_length, max_length)
    if lowercase and uppercase:
        msg = "lowercase and uppercase cannot both be enabled"
        raise ValueError(msg)

    col = column(name, String())
    checks: list[CheckConstraint] = []
    if min_length is not None:
        checks.append(CheckConstraint(func.length(col) >= min_length))
    if max_length is not None:
        checks.append(CheckConstraint(func.length(col) <= max_length))
    if trim:
        checks.append(CheckConstraint(col == func.trim(col)))
    if lowercase:
        checks.append(CheckConstraint(col == func.lower(col)))
    if uppercase:
        checks.append(CheckConstraint(col == func.upper(col)))
    return tuple(checks)
