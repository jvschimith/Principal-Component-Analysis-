"""Discover the fields and raw value coverage available in IFData reports."""

from __future__ import annotations

import pandas as pd

GROUP_COLUMNS = [
    "TipoInstituicao",
    "NumeroRelatorio",
    "NomeRelatorio",
    "Grupo",
    "Conta",
    "NomeColuna",
    "DescricaoColuna",
]


def discover_report_columns(reports: pd.DataFrame) -> pd.DataFrame:
    """Summarize each distinct report field without interpreting balances."""
    required = set(GROUP_COLUMNS) | {"CodInst", "Saldo"}
    missing = required.difference(reports.columns)
    if missing:
        raise ValueError(f"reports missing columns: {sorted(missing)}")

    def original_examples(values: pd.Series) -> str:
        present = values.loc[values.notna() & values.astype(str).ne("")]
        return " | ".join(list(dict.fromkeys(present.astype(str)))[:3])

    def summarize(group: pd.DataFrame) -> pd.Series:
        has_value = group["Saldo"].notna() & group["Saldo"].astype(str).ne("")
        return pd.Series(
            {
                "quantidade_de_instituicoes_com_valor": group.loc[
                    has_value, "CodInst"
                ].nunique(),
                "quantidade_de_valores_nulos": int((~has_value).sum()),
                "exemplos_de_valores_originais": original_examples(group["Saldo"]),
            }
        )

    if reports.empty:
        return pd.DataFrame(
            columns=GROUP_COLUMNS
            + [
                "quantidade_de_instituicoes_com_valor",
                "quantidade_de_valores_nulos",
                "exemplos_de_valores_originais",
            ]
        )
    return (
        reports.groupby(GROUP_COLUMNS, dropna=False, sort=True)
        .apply(summarize, include_groups=False)
        .reset_index()
    )
