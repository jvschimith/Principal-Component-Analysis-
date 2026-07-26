"""Brazilian-friendly display formatting without changing analytical values."""

from __future__ import annotations

import math


def format_percentage(value: float | None, digits: int = 1) -> str:
    """Format a decimal ratio as percentage or an em dash when unavailable."""
    if value is None or not math.isfinite(float(value)):
        return "—"
    return f"{float(value):.{digits}%}".replace(".", ",")


def format_currency(value: float | None, digits: int = 0) -> str:
    """Format monetary values using Brazilian separators."""
    if value is None or not math.isfinite(float(value)):
        return "—"
    rendered = f"{float(value):,.{digits}f}"
    rendered = rendered.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {rendered}"


def format_number(value: float | None, digits: int = 2) -> str:
    """Format a general number using Brazilian separators."""
    if value is None or not math.isfinite(float(value)):
        return "—"
    rendered = f"{float(value):,.{digits}f}"
    return rendered.replace(",", "_").replace(".", ",").replace("_", ".")
