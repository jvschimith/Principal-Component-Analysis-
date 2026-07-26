"""String-safe normalization for IFData identifiers."""

from __future__ import annotations

import pandas as pd

NULL_TEXT = {"", "nan", "none", "null", "<na>", "nat", "n/a", "na"}


def normalize_identifier(value: object) -> str:
    """Normalize an identifier without numeric conversion or loss of zeroes."""
    if value is None or pd.isna(value):
        return ""
    normalized = str(value).strip()
    return "" if normalized.casefold() in NULL_TEXT else normalized


def normalize_institution_code(value: object) -> str:
    """Normalize CodInst or a conglomerate code as a string."""
    return normalize_identifier(value)


def normalize_account(value: object) -> str:
    """Normalize an IFData account identifier as a string."""
    return normalize_identifier(value)


def normalize_year_month(value: object) -> str:
    """Normalize AnoMes to a six-character string, or return an empty value."""
    normalized = normalize_identifier(value)
    if not normalized:
        return ""
    if len(normalized) != 6 or not normalized.isdigit():
        raise ValueError("AnoMes must use the YYYYMM format")
    month = int(normalized[-2:])
    if month not in range(1, 13):
        raise ValueError("AnoMes must contain a valid month")
    return normalized
