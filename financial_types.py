"""Exact monetary conversion helpers for SQLite financial storage.

Persist money as INTEGER minor units (for PHP, centavos), never SQLite REAL.
Use Decimal/string inputs to avoid binary floating-point rounding.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def to_minor_units(amount, exponent=2):
    """Convert a decimal amount to integer minor units using half-up rounding."""
    if isinstance(amount, float):
        raise TypeError("Pass money as str, int, or Decimal; float is not accepted.")
    try:
        value = Decimal(str(amount))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError("Invalid monetary amount.") from error
    if not value.is_finite():
        raise ValueError("Monetary amount must be finite.")
    quantum = Decimal(1).scaleb(-exponent)
    rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
    return int(rounded.scaleb(exponent))


def from_minor_units(amount, exponent=2):
    """Convert integer minor units back to an exact Decimal amount."""
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError("Stored monetary values must be integers.")
    return Decimal(amount).scaleb(-exponent)


def format_minor_units(amount, currency="PHP", exponent=2):
    """Format a stored integer amount without converting through float."""
    value = from_minor_units(amount, exponent)
    return f"{currency} {value:,.{exponent}f}"
