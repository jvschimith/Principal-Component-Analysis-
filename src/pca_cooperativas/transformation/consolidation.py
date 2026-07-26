"""Compare candidate institutions across IFData consolidation levels."""

from __future__ import annotations

import pandas as pd

BASE_COLUMNS = [
    "CodInst",
    "NomeInstituicao",
    "Tcb",
    "Atividade",
    "CodConglomeradoFinanceiro",
    "CodConglomeradoPrudencial",
]


def _clean_code(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip()


def build_consolidation_comparison(
    candidates: pd.DataFrame,
    reports: pd.DataFrame,
) -> pd.DataFrame:
    """Measure presence and distinct accounts using only official identifiers."""
    missing = set(BASE_COLUMNS).difference(candidates.columns)
    if missing:
        raise ValueError(f"candidates missing columns: {sorted(missing)}")
    report_missing = {"TipoInstituicao", "CodInst", "Conta"}.difference(
        reports.columns
    )
    if report_missing:
        raise ValueError(f"reports missing columns: {sorted(report_missing)}")
    result = candidates[BASE_COLUMNS].drop_duplicates("CodInst").copy()
    for institution_type in (1, 2, 3):
        subset = reports.loc[
            pd.to_numeric(reports["TipoInstituicao"], errors="coerce")
            == institution_type
        ].copy()
        subset["_key"] = _clean_code(subset["CodInst"])
        counts = subset.groupby("_key")["Conta"].nunique()
        keys = _clean_code(result["CodInst"])
        valid = keys.ne("")
        count_values = keys.map(counts).fillna(0).astype(int).where(valid, 0)
        result[f"presença_no_tipo_{institution_type}"] = count_values.gt(0)
        result[f"quantidade_de_contas_tipo_{institution_type}"] = count_values
    return result


def _relationship_counts(candidates: pd.DataFrame, code_column: str) -> dict[str, int]:
    pairs = candidates[["CodInst", code_column]].copy()
    pairs["CodInst"] = _clean_code(pairs["CodInst"])
    pairs[code_column] = _clean_code(pairs[code_column])
    pairs = pairs.loc[
        pairs["CodInst"].ne("") & pairs[code_column].ne("")
    ].drop_duplicates()
    per_institution = pairs.groupby("CodInst")[code_column].nunique()
    per_group = pairs.groupby(code_column)["CodInst"].nunique()
    one_to_many = set(per_institution[per_institution.gt(1)].index)
    many_to_one = set(per_group[per_group.gt(1)].index)
    one_to_one = pairs.loc[
        pairs["CodInst"].map(per_institution).eq(1)
        & pairs[code_column].map(per_group).eq(1)
    ]
    return {
        "um_para_um": len(one_to_one),
        "um_para_muitos": len(one_to_many),
        "muitos_para_um": len(many_to_one),
    }


def summarize_join_coverage(
    candidates: pd.DataFrame,
    comparison: pd.DataFrame,
    reports: pd.DataFrame,
) -> pd.DataFrame:
    """Return counts, coverage and relationship cardinality for official joins."""
    total = candidates["CodInst"].nunique()
    rows: list[dict[str, object]] = []
    definitions = (
        (1, "CodConglomeradoPrudencial", "individual_prudencial"),
        (2, "CodConglomeradoFinanceiro", "individual_financeiro"),
        (3, "CodInst", "individual"),
    )
    for institution_type, code_column, join_name in definitions:
        present = int(comparison[f"presença_no_tipo_{institution_type}"].sum())
        report_codes = set(
            _clean_code(
                reports.loc[
                    pd.to_numeric(reports["TipoInstituicao"], errors="coerce")
                    == institution_type,
                    "CodInst",
                ]
            )
        )
        matched = int(_clean_code(comparison[code_column]).isin(report_codes).sum())
        relationships = (
            _relationship_counts(candidates, code_column)
            if institution_type in {1, 2}
            else {"um_para_um": total, "um_para_muitos": 0, "muitos_para_um": 0}
        )
        rows.append(
            {
                "junção": join_name,
                "tipo_instituicao": institution_type,
                "numero_de_cooperativas_candidatas": total,
                "numero_presente_no_tipo": present,
                "numero_com_correspondencia": int(matched),
                "percentual_de_cobertura": (
                    round(100 * int(matched) / total, 2) if total else 0.0
                ),
                "relações_um_para_um": relationships["um_para_um"],
                "relações_um_para_muitos": relationships["um_para_muitos"],
                "relações_muitos_para_um": relationships["muitos_para_um"],
            }
        )
    return pd.DataFrame(rows)
