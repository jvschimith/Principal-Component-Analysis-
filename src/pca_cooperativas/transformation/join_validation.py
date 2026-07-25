"""Validate join coverage and cardinality for individual cooperatives."""

from __future__ import annotations

import pandas as pd

from pca_cooperativas.transformation.institution_population import normalize_code


def _destination_codes(reports: pd.DataFrame, level: int) -> set[str]:
    selected = reports.loc[
        pd.to_numeric(reports["TipoInstituicao"], errors="coerce").eq(level),
        "CodInst",
    ]
    return {code for code in selected.map(normalize_code) if code}


def _relations_for_level(
    population: pd.DataFrame,
    reports: pd.DataFrame,
    level: int,
) -> pd.DataFrame:
    destinations = _destination_codes(reports, level)
    join_column = {1: "prudential_join_code", 2: "financial_join_code", 3: "CodInst"}[
        level
    ]
    rows = []
    for row in population.itertuples(index=False):
        source = normalize_code(row.CodInst)
        join_code = normalize_code(getattr(row, join_column))
        if source in destinations:
            rows.append(
                {
                    "tipo_instituicao": level,
                    "source_CodInst": source,
                    "destination_code": source,
                    "match_method": "CodInst_direto",
                }
            )
        if level in {1, 2} and join_code in destinations and join_code != source:
            rows.append(
                {
                    "tipo_instituicao": level,
                    "source_CodInst": source,
                    "destination_code": join_code,
                    "match_method": "codigo_conglomerado",
                }
            )
    return pd.DataFrame(
        rows,
        columns=[
            "tipo_instituicao",
            "source_CodInst",
            "destination_code",
            "match_method",
        ],
    ).drop_duplicates()


def validate_no_automatic_consolidated_balance_repetition(
    relations: pd.DataFrame,
    *,
    allow_consolidated_repetition: bool = False,
) -> None:
    """Reject implicit replication of one consolidated target across members."""
    if relations.empty or allow_consolidated_repetition:
        return
    target_degree = relations.groupby("destination_code")["source_CodInst"].nunique()
    if target_degree.gt(1).any():
        raise ValueError(
            "consolidated balances cannot be repeated across member institutions"
        )


def calculate_corrected_join_coverage(
    population: pd.DataFrame,
    reports: pd.DataFrame,
    registry: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Calculate unique-source coverage and expose unmatched/ambiguous relations."""
    total = population["CodInst"].map(normalize_code).nunique()
    coverage_rows = []
    unmatched_frames = []
    ambiguous_frames = []
    for level in (1, 2, 3):
        relations = _relations_for_level(population, reports, level)
        direct_sources = set(
            relations.loc[
                relations["match_method"].eq("CodInst_direto"), "source_CodInst"
            ]
        )
        group_sources = set(
            relations.loc[
                relations["match_method"].eq("codigo_conglomerado"), "source_CodInst"
            ]
        )
        group_column = {
            1: "CodConglomeradoPrudencial",
            2: "CodConglomeradoFinanceiro",
            3: None,
        }[level]
        if group_column:
            has_group = population[group_column].map(normalize_code).ne("")
            fallback_sources = set(
                population.loc[~has_group, "CodInst"].map(normalize_code)
            )
            fallback_sources &= direct_sources
        else:
            fallback_sources = set()
        matched_sources = set(relations["source_CodInst"])
        source_degree = relations.groupby("source_CodInst")[
            "destination_code"
        ].nunique()
        target_degree = relations.groupby("destination_code")[
            "source_CodInst"
        ].nunique()
        one_to_many_sources = set(source_degree[source_degree.gt(1)].index)
        many_to_one_targets = set(target_degree[target_degree.gt(1)].index)
        one_to_one = relations.loc[
            relations["source_CodInst"].map(source_degree).eq(1)
            & relations["destination_code"].map(target_degree).eq(1)
        ]["source_CodInst"].nunique()
        duplicate_destinations = len(many_to_one_targets)
        coverage_rows.append(
            {
                "tipo_instituicao": level,
                "população_singular_total": total,
                "correspondências_por_CodInst_direto": len(direct_sources),
                "correspondências_por_código_de_conglomerado": len(group_sources),
                "correspondências_por_fallback_independente": len(fallback_sources),
                "correspondências_totais_únicas": len(matched_sources),
                "não_correspondências": total - len(matched_sources),
                "percentual_de_cobertura": (
                    round(100 * len(matched_sources) / total, 2) if total else 0.0
                ),
                "duplicidades_no_destino": duplicate_destinations,
                "relações_um_para_um": one_to_one,
                "relações_muitos_para_um": len(many_to_one_targets),
                "relações_um_para_muitos": len(one_to_many_sources),
            }
        )
        missing = population.loc[
            ~population["CodInst"].map(normalize_code).isin(matched_sources)
        ].copy()
        missing.insert(0, "tipo_instituicao", level)
        unmatched_frames.append(missing)
        if not relations.empty:
            relation_issues = relations.loc[
                relations["source_CodInst"].isin(one_to_many_sources)
                | relations["destination_code"].isin(many_to_one_targets)
            ].copy()
            relation_issues["ambiguity_reason"] = ""
            relation_issues.loc[
                relation_issues["source_CodInst"].isin(one_to_many_sources),
                "ambiguity_reason",
            ] += "um_para_muitos;"
            relation_issues.loc[
                relation_issues["destination_code"].isin(many_to_one_targets),
                "ambiguity_reason",
            ] += "muitos_para_um;"
            ambiguous_frames.append(relation_issues)

    names = registry[["CodInst", "NomeInstituicao"]].copy()
    names["CodInst"] = names["CodInst"].map(normalize_code)
    incompatible = (
        names.drop_duplicates()
        .groupby("CodInst")["NomeInstituicao"]
        .nunique()
        .loc[lambda values: values.gt(1)]
    )
    if not incompatible.empty:
        ambiguous_frames.append(
            pd.DataFrame(
                {
                    "tipo_instituicao": "cadastro",
                    "source_CodInst": "",
                    "destination_code": incompatible.index,
                    "match_method": "validação_de_nome",
                    "ambiguity_reason": "múltiplos_nomes_incompatíveis;",
                }
            )
        )
    unmatched = pd.concat(unmatched_frames, ignore_index=True)
    ambiguous = (
        pd.concat(ambiguous_frames, ignore_index=True)
        if ambiguous_frames
        else pd.DataFrame(
            columns=[
                "tipo_instituicao",
                "source_CodInst",
                "destination_code",
                "match_method",
                "ambiguity_reason",
            ]
        )
    )
    return pd.DataFrame(coverage_rows), unmatched, ambiguous
