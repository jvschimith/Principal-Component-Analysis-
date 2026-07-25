"""Convert raw IFData monetary strings only outside the raw layer."""

from __future__ import annotations

import re

import pandas as pd

from pca_cooperativas.transformation.identifiers import NULL_TEXT

BRAZILIAN_NUMBER = re.compile(r"^[+-]?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?$")
DOT_DECIMAL_NUMBER = re.compile(r"^[+-]?\d+(?:\.\d+)?$")


def parse_ifdata_balance(value: object) -> tuple[float | None, bool, str]:
    """Parse a balance after observing IFData's decimal-comma CSV convention."""
    if value is None or pd.isna(value):
        return None, False, "valor_ausente"
    original = str(value)
    text = original.strip()
    if text.casefold() in NULL_TEXT:
        return None, False, "valor_ausente"
    if BRAZILIAN_NUMBER.fullmatch(text):
        normalized = text.replace(".", "").replace(",", ".")
    elif DOT_DECIMAL_NUMBER.fullmatch(text):
        normalized = text
    else:
        return None, False, "formato_numerico_invalido"
    try:
        return float(normalized), True, ""
    except (OverflowError, ValueError):
        return None, False, "falha_na_conversao_numerica"


def convert_balance_series(values: pd.Series) -> pd.DataFrame:
    """Preserve original balances alongside conversion results and failures."""
    parsed = values.map(parse_ifdata_balance)
    return pd.DataFrame(
        {
            "saldo_original": values.map(
                lambda value: "" if value is None or pd.isna(value) else str(value)
            ),
            "saldo_numerico": parsed.map(lambda item: item[0]),
            "conversao_valida": parsed.map(lambda item: item[1]),
            "motivo_falha_conversao": parsed.map(lambda item: item[2]),
        },
        index=values.index,
    )
