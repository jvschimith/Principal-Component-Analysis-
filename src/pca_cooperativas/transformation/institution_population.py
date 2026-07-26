"""Classify IFData institutions and define the individual cooperative population."""

from __future__ import annotations

import unicodedata

import pandas as pd

CLASSIFICATIONS = {
    "cooperativa_singular",
    "cooperativa_central",
    "confederacao_cooperativa",
    "banco_cooperativo",
    "outro",
    "a_validar",
}
MISSING_CODES = {"", "nan", "none", "null", "<na>"}


def normalize_code(value: object) -> str:
    """Normalize an identifier as text, preserving leading zeroes."""
    if value is None or pd.isna(value):
        return ""
    code = str(value).strip()
    return "" if code.casefold() in MISSING_CODES else code


def coalesce_join_code(conglomerate_code: object, institution_code: object) -> str:
    """Use a valid conglomerate code, falling back to the institution code."""
    return normalize_code(conglomerate_code) or normalize_code(institution_code)


def _normalized_text(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    return "".join(
        character for character in text if not unicodedata.combining(character)
    ).casefold()


def classify_institutions(registry: pd.DataFrame) -> pd.DataFrame:
    """Classify institutions primarily from official IFData registry fields."""
    required = {
        "CodInst",
        "NomeInstituicao",
        "Tcb",
        "Td",
        "Tc",
        "Atividade",
    }
    missing = required.difference(registry.columns)
    if missing:
        raise ValueError(f"registry missing columns: {sorted(missing)}")
    result = registry.copy()

    def classify(row: pd.Series) -> tuple[str, str]:
        tcb = normalize_code(row["Tcb"]).upper()
        name = _normalized_text(row["NomeInstituicao"])
        activity = _normalized_text(row["Atividade"])
        if tcb == "B3S":
            return "cooperativa_singular", "Tcb=B3S (segmento singular oficial)"
        if tcb == "B3C" and "confedera" in name:
            return (
                "confederacao_cooperativa",
                "Tcb=B3C; nome valida estrutura de confederação",
            )
        if tcb == "B3C":
            return (
                "cooperativa_central",
                "Tcb=B3C; ausência de indicação de confederação no nome",
            )
        if tcb == "B1" and "banco cooperativo" in name:
            return (
                "banco_cooperativo",
                "Tcb=B1; nome valida banco cooperativo individual",
            )
        if "cooper" in name or "cooper" in activity:
            return (
                "a_validar",
                "menção textual a cooperativa sem código oficial conclusivo",
            )
        return "outro", "campos oficiais não indicam entidade cooperativa"

    classified = result.apply(classify, axis=1, result_type="expand")
    result[["institution_classification", "classification_reason"]] = classified
    return result


def add_join_codes(population: pd.DataFrame) -> pd.DataFrame:
    """Add prudential and financial join keys without numeric coercion."""
    result = population.copy()
    result["CodInst"] = result["CodInst"].map(normalize_code)
    result["prudential_join_code"] = [
        coalesce_join_code(group, institution)
        for group, institution in zip(
            result["CodConglomeradoPrudencial"],
            result["CodInst"],
            strict=True,
        )
    ]
    result["financial_join_code"] = [
        coalesce_join_code(group, institution)
        for group, institution in zip(
            result["CodConglomeradoFinanceiro"],
            result["CodInst"],
            strict=True,
        )
    ]
    return result


def build_individual_cooperative_population(
    registry: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return active singular cooperatives and transparent filter counts."""
    classified = classify_institutions(registry)
    total_raw = len(classified)
    deduplicated = classified.drop_duplicates("CodInst", keep="first")
    active = deduplicated.loc[deduplicated["Situacao"].eq("A")]
    singular = active.loc[
        active["institution_classification"].eq("cooperativa_singular")
    ].copy()
    singular = add_join_codes(singular).sort_values("CodInst").reset_index(drop=True)
    stages = pd.DataFrame(
        {
            "etapa": [
                "total_bruto",
                "após_remoção_de_duplicidades",
                "após_filtro_de_situação",
                "após_filtro_de_cooperativas_singulares",
            ],
            "quantidade": [
                total_raw,
                len(deduplicated),
                len(active),
                len(singular),
            ],
        }
    )
    stages["benchmark_singulares_sncc"] = 753
    stages["diferença_para_benchmark_753"] = stages["quantidade"] - 753
    return singular, stages


def build_classification_audit(
    registry: pd.DataFrame,
    reports: pd.DataFrame,
) -> pd.DataFrame:
    """Audit official classifications and direct presence in report levels."""
    classified = classify_institutions(registry)
    report_codes = {
        level: set(
            reports.loc[
                pd.to_numeric(reports["TipoInstituicao"], errors="coerce").eq(level),
                "CodInst",
            ].map(normalize_code)
        )
        for level in (1, 2, 3)
    }
    classified["_code"] = classified["CodInst"].map(normalize_code)
    for level in (1, 2, 3):
        classified[f"presença_no_tipo_{level}"] = classified["_code"].isin(
            report_codes[level]
        )

    def examples(values: pd.Series) -> str:
        return " | ".join(list(dict.fromkeys(values.astype(str)))[:3])

    group_columns = ["Tcb", "Td", "Tc", "Atividade", "Situacao"]
    aggregations: dict[str, tuple[str, object]] = {
        "quantidade_de_linhas": ("CodInst", "size"),
        "quantidade_de_CodInst_distintos": ("_code", "nunique"),
        "exemplos_de_NomeInstituicao": ("NomeInstituicao", examples),
    }
    for level in (1, 2, 3):
        aggregations[f"presença_no_tipo_{level}"] = (
            f"presença_no_tipo_{level}",
            "any",
        )
    return (
        classified.groupby(group_columns, dropna=False, as_index=False)
        .agg(**aggregations)
        .sort_values(group_columns)
        .reset_index(drop=True)
    )
