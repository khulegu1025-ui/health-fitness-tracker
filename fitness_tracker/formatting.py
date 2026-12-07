"""Small, shared helpers that turn numbers and dates into display text."""
from __future__ import annotations

from datetime import date

NONE_TEXT = "-"


def fmt_number(value: float | None, decimals: int = 0) -> str:
    """Format a number with thousands separators, e.g. ``1,234``."""
    if value is None:
        return NONE_TEXT
    return f"{value:,.{decimals}f}"


def fmt_kcal(value: float | None) -> str:
    return NONE_TEXT if value is None else f"{fmt_number(value)} kcal"


def fmt_signed_kcal(value: float) -> str:
    """Net calories with an explicit sign, e.g. ``+350 kcal`` or ``-120 kcal``."""
    return f"{value:+,.0f} kcal"


def fmt_minutes(minutes: float | None) -> str:
    """Format minutes as ``45 min`` or ``1 h 05 min``."""
    if minutes is None:
        return NONE_TEXT
    if 0 < minutes < 1:
        return f"{minutes:.1f} min"
    hours, mins = divmod(int(round(minutes)), 60)
    return f"{hours} h {mins:02d} min" if hours else f"{mins} min"


def fmt_weight(kg: float | None) -> str:
    return NONE_TEXT if kg is None else f"{kg:.1f} kg"


def fmt_date(d: date) -> str:
    """Long date, e.g. ``Sat, 05 Dec 2026``."""
    return d.strftime("%a, %d %b %Y")


def fmt_short_date(d: date) -> str:
    """Short date, e.g. ``05 Dec``."""
    return d.strftime("%d %b")


def fmt_optional(value: float | None, decimals: int = 1, suffix: str = "") -> str:
    """Format an optional value; empty string when missing (for table cells)."""
    if value is None:
        return ""
    return f"{value:,.{decimals}f}{suffix}"
