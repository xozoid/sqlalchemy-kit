"""Integer-backed fixed-point decimal types."""

from __future__ import annotations

from decimal import Decimal as PyDecimal
from functools import partial
from typing import TYPE_CHECKING, override

from sqlalchemy import BigInteger, event
from sqlalchemy.orm import Mapper
from sqlalchemy.types import TypeDecorator

if TYPE_CHECKING:
    from sqlalchemy.engine import Dialect

DEFAULT_PRECISION = 6


class Decimal(TypeDecorator[PyDecimal]):
    """Store fixed-point decimals as scaled integers with configurable precision."""

    impl = BigInteger
    cache_ok = True

    def __init__(self, precision: int = DEFAULT_PRECISION) -> None:
        """Set the number of fractional decimal places.

        Raises:
            ValueError: If precision is not positive.
        """
        if precision <= 0:
            msg = "precision must be positive"
            raise ValueError(msg)
        self.precision = precision
        self.factor = 10**precision
        super().__init__()

    @staticmethod
    def map(*, precision: int = DEFAULT_PRECISION) -> dict[type[PyDecimal], Decimal]:
        """Build an annotation map for Python decimals.

        Returns:
            A mapping to the configured fixed-point type.
        """
        return {PyDecimal: Decimal(precision=precision)}

    @override
    def process_bind_param(
        self,
        value: PyDecimal | None,
        dialect: Dialect,
    ) -> int | None:
        """Scale and truncate a value toward zero.

        Returns:
            The scaled integer, or None.
        """
        return None if value is None else int(value * self.factor)

    @override
    def process_result_value(
        self,
        value: int | None,
        dialect: Dialect,
    ) -> PyDecimal | None:
        """Convert a scaled integer back to a decimal.

        Returns:
            The decimal value, or None.
        """
        return None if value is None else PyDecimal(value).scaleb(-self.precision)


def _normalize_assignment(
    _target: object,
    value: object,
    _old_value: object,
    _initiator: object,
    *,
    factor: int,
    precision: int,
) -> object:
    if isinstance(value, PyDecimal):
        return PyDecimal(int(value * factor)).scaleb(-precision)
    return value


@event.listens_for(Mapper, "mapper_configured")
def _configure_decimal_attributes(
    mapper: Mapper[object],
    model: type[object],
) -> None:
    for attribute in mapper.column_attrs:
        for column in attribute.columns:
            if isinstance(column.type, Decimal):
                event.listen(
                    getattr(model, attribute.key),
                    "set",
                    partial(
                        _normalize_assignment,
                        factor=column.type.factor,
                        precision=column.type.precision,
                    ),
                    retval=True,
                )
                break
