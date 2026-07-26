"""Pure cooperative filters used by Streamlit controls and tests."""

from __future__ import annotations

import pandas as pd


def filter_cooperatives(
    frame: pd.DataFrame,
    *,
    codinst: str = "",
    name: str = "",
    uf: str = "",
) -> pd.DataFrame:
    """Filter profiles by exact/partial ID, accent-insensitive name and UF."""
    selected = frame.copy()
    if codinst.strip():
        selected = selected.loc[
            selected["CodInst"].astype(str).str.contains(codinst.strip(), regex=False)
        ]
    if name.strip():
        needle = _normalized(pd.Series([name])).iloc[0]
        selected = selected.loc[_normalized(selected["NomeInstituicao"]).str.contains(
            needle, regex=False
        )]
    if uf.strip():
        selected = selected.loc[selected["Uf"].fillna("").eq(uf.strip())]
    return selected


def _normalized(values: pd.Series) -> pd.Series:
    return (
        values.fillna("")
        .astype(str)
        .str.normalize("NFKD")
        .str.encode("ascii", errors="ignore")
        .str.decode("ascii")
        .str.casefold()
    )


def ordered_history(history: pd.DataFrame, codinst: str) -> pd.DataFrame:
    """Return one institution's observations in chronological order."""
    selected = history.loc[history["CodInst"].astype(str).eq(str(codinst))].copy()
    selected["AnoMes"] = pd.to_numeric(selected["AnoMes"], errors="coerce")
    return selected.sort_values("AnoMes").reset_index(drop=True)


def available_components(columns: list[str], maximum: int | None = None) -> list[str]:
    """Select ordered PC columns and optionally limit their count."""
    components = sorted(
        (column for column in columns if column.startswith("PC")),
        key=lambda value: int(value.removeprefix("PC")),
    )
    return components[:maximum]
