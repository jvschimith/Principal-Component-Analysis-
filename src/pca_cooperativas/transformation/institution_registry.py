"""Exploratory identification of candidate credit cooperatives."""

from __future__ import annotations

import unicodedata

import pandas as pd


def _normalize_text(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    return "".join(char for char in text if not unicodedata.combining(char)).casefold()


def candidate_mask(registry: pd.DataFrame) -> pd.Series:
    """Flag rows mentioning ``cooper`` in activity or institution name."""
    required = {"Atividade", "NomeInstituicao"}
    missing = required.difference(registry.columns)
    if missing:
        raise ValueError(f"registry missing columns: {sorted(missing)}")
    activity = registry["Atividade"].fillna("").map(_normalize_text)
    name = registry["NomeInstituicao"].fillna("").map(_normalize_text)
    return activity.str.contains("cooper", regex=False) | name.str.contains(
        "cooper", regex=False
    )


def identify_candidate_institutions(registry: pd.DataFrame) -> pd.DataFrame:
    """Return candidate rows; this text heuristic is not a final classification."""
    result = registry.copy()
    result["candidate_credit_cooperative"] = candidate_mask(result)
    return result.loc[result["candidate_credit_cooperative"]].copy()


def cooperative_candidate_frequency(registry: pd.DataFrame) -> pd.DataFrame:
    """Summarize Tcb/activity/Td combinations and example institution names."""
    required = {"Tcb", "Atividade", "Td", "CodInst", "NomeInstituicao"}
    missing = required.difference(registry.columns)
    if missing:
        raise ValueError(f"registry missing columns: {sorted(missing)}")
    working = registry.copy()
    working["candidate_credit_cooperative"] = candidate_mask(working)

    def examples(values: pd.Series) -> str:
        unique = list(dict.fromkeys(v for v in values.astype(str) if v))
        return " | ".join(unique[:3])

    return (
        working.groupby(
            ["Tcb", "Atividade", "Td", "candidate_credit_cooperative"],
            dropna=False,
            as_index=False,
        )
        .agg(
            quantidade_de_CodInst=("CodInst", "nunique"),
            exemplos_de_NomeInstituicao=("NomeInstituicao", examples),
        )
        .sort_values(
            ["candidate_credit_cooperative", "quantidade_de_CodInst"],
            ascending=[False, False],
        )
        .reset_index(drop=True)
    )
