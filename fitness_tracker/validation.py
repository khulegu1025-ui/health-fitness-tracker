"""Input parsing and validation helpers.

Two kinds of helpers live here:

* ``parse_*`` turn raw text from an entry box into a typed value (or ``None``).
* ``check_*`` / ``require_*`` enforce business rules such as ranges and lengths.

All of them raise :class:`~fitness_tracker.errors.ValidationError` with a
message that can be shown to the user as-is.
"""
from __future__ import annotations

import math
from datetime import date, datetime
from typing import TypeVar

from .config import EARLIEST_DATE
from .errors import ValidationError

Number = TypeVar("Number", int, float)


def _clean(text: object) -> str:
    return "" if text is None else str(text).strip()


def _fmt_limit(value: float) -> str:
    return f"{value:,.0f}" if float(value).is_integer() else f"{value:,g}"


# --- Parsing ------------------------------------------------------------------
def parse_optional_float(text: object, field: str) -> float | None:
    """Parse a decimal number; an empty box gives ``None``."""
    raw = _clean(text)
    if not raw:
        return None
    if "," in raw:
        raise ValidationError(f"{field}: use a dot for decimals and no thousands separators (e.g. 2.5).",
                              field=field)
    try:
        value = float(raw)
    except ValueError:
        raise ValidationError(f"{field} must be a number (you entered '{raw}').", field=field) from None
    if not math.isfinite(value):
        raise ValidationError(f"{field} must be a normal number, not '{raw}'.", field=field)
    return value


def parse_float(text: object, field: str) -> float:
    """Parse a required decimal number."""
    value = parse_optional_float(text, field)
    if value is None:
        raise ValidationError(f"{field} is required.", field=field)
    return value


def parse_optional_int(text: object, field: str) -> int | None:
    """Parse a whole number; an empty box gives ``None``. ``10.0`` is accepted as 10."""
    raw = _clean(text)
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    number = parse_optional_float(raw, field)
    if number is None or not number.is_integer():
        raise ValidationError(f"{field} must be a whole number (you entered '{raw}').", field=field)
    return int(number)


def parse_int(text: object, field: str) -> int:
    value = parse_optional_int(text, field)
    if value is None:
        raise ValidationError(f"{field} is required.", field=field)
    return value


def parse_optional_date(text: object, field: str = "Date") -> date | None:
    """Parse a ``YYYY-MM-DD`` date; an empty box gives ``None``."""
    raw = _clean(text)
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError(
            f"{field} must be a real date in the format YYYY-MM-DD (for example 2026-12-05).", field=field
        ) from None


def parse_date(text: object, field: str = "Date") -> date:
    value = parse_optional_date(text, field)
    if value is None:
        raise ValidationError(f"{field} is required.", field=field)
    return value


# --- Rules --------------------------------------------------------------------
def check_range(value: Number, field: str, low: float, high: float) -> Number:
    """Ensure ``low <= value <= high`` with a message that explains the problem."""
    if isinstance(value, float) and not math.isfinite(value):
        raise ValidationError(f"{field} must be a normal number.", field=field)
    if value < low:
        if value < 0 <= low:
            raise ValidationError(f"{field} cannot be negative.", field=field)
        if value == 0:
            raise ValidationError(f"{field} must be greater than zero.", field=field)
        raise ValidationError(f"{field} must be at least {_fmt_limit(low)}.", field=field)
    if value > high:
        raise ValidationError(f"{field} must not be more than {_fmt_limit(high)}.", field=field)
    return value


def require_text(text: object, field: str, max_length: int) -> str:
    """Return stripped text; it must not be empty or longer than *max_length*."""
    value = _clean(text)
    if not value:
        raise ValidationError(f"{field} is required.", field=field)
    if len(value) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters (it has {len(value)}).",
                              field=field)
    return value


def optional_text(text: object, field: str, max_length: int) -> str:
    value = _clean(text)
    if len(value) > max_length:
        raise ValidationError(f"{field} must be at most {max_length} characters (it has {len(value)}).",
                              field=field)
    return value


def check_log_date(value: object, today: date, field: str = "Date") -> date:
    """A date for a log entry: a real date, not before 2000 and not in the future."""
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        raise ValidationError(f"{field} is required.", field=field)
    if value < EARLIEST_DATE:
        raise ValidationError(f"{field} must be on or after {EARLIEST_DATE.isoformat()}.", field=field)
    if value > today:
        raise ValidationError(f"{field} cannot be in the future (today is {today.isoformat()}).", field=field)
    return value


def check_date_order(start: date | None, end: date | None) -> None:
    if start is not None and end is not None and start > end:
        raise ValidationError("The 'from' date must be on or before the 'to' date.", field="From date")
