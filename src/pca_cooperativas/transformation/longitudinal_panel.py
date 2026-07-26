"""Build and audit an unbalanced quarterly IFData cooperative panel."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from pca_cooperativas.extraction.longitudinal import (
    LONGITUDINAL_REPORTS,
    YEAR_MONTHS,
    quarter_directory_name,
)
from pca_cooperativas.extraction.raw_persistence import raw_filename
from pca_cooperativas.transformation.identifiers import normalize_identifier
from pca_cooperativas.transformation.institution_population import (
    add_join_codes,
    classify_institutions,
)
from pca_cooperativas.transformation.monetary_values import convert_balance_series

ACCOUNT_DEFINITIONS = {
    "ativo_total": (3, 1, "78182"),
    "patrimonio_liquido": (3, 1, "78186"),
    "resultado_liquido_reportado": (3, 1, "78187"),
    "depositos_total": (3, 3, "78287"),
    "carteira_credito_bruta": (3, 2, "78191"),
    "provisao_credito_contabil": (3, 2, "78192"),
    "carteira_credito_liquida": (3, 2, "78193"),
    "patrimonio_referencia": (1, 5, "79649"),
    "indice_imobilizacao": (1, 5, "79662"),
    "indice_basileia": (1, 5, "79664"),
}
STOCK_COLUMNS = [
    "ativo_total",
    "patrimonio_liquido",
    "depositos_total",
    "carteira_credito_bruta",
]


def load_period_data(
    raw_root: Path, year_month: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load one quarter's registry and required reports as strings."""
    directory = raw_root / quarter_directory_name(year_month)
    registry = pd.read_csv(
        directory / raw_filename("registry", year_month),
        dtype=str,
        keep_default_na=False,
    )
    frames = []
    for institution_type, report_numbers in LONGITUDINAL_REPORTS.items():
        for report_number in report_numbers:
            frames.append(
                pd.read_csv(
                    directory
                    / raw_filename(
                        "report", year_month, institution_type, report_number
                    ),
                    dtype=str,
                    keep_default_na=False,
                )
            )
    return registry, pd.concat(frames, ignore_index=True)


def build_quarter_population(
    registry: pd.DataFrame,
    reports: pd.DataFrame,
    year_month: int,
) -> pd.DataFrame:
    """Classify each quarter independently and define its analytical population."""
    classified = classify_institutions(registry).drop_duplicates("CodInst").copy()
    classified = add_join_codes(classified)
    type3_codes = set(
        reports.loc[
            pd.to_numeric(reports["TipoInstituicao"], errors="coerce").eq(3),
            "CodInst",
        ].map(normalize_identifier)
    )
    classified.insert(0, "AnoMes", str(year_month))
    classified["active_in_period"] = classified["Situacao"].eq("A")
    singular = classified["institution_classification"].eq(
        "cooperativa_singular"
    )
    has_report = classified["CodInst"].map(normalize_identifier).isin(type3_codes)
    classified["included_in_analytical_population"] = (
        classified["active_in_period"] & singular & has_report
    )
    classified["exclusion_reason"] = np.select(
        [
            ~classified["active_in_period"],
            ~singular,
            ~has_report,
        ],
        [
            "inactive_in_period",
            "not_singular_cooperative",
            "no_type_3_report",
        ],
        default="",
    )
    columns = [
        "AnoMes",
        "CodInst",
        "NomeInstituicao",
        "Uf",
        "Municipio",
        "Tcb",
        "Td",
        "Tc",
        "Atividade",
        "Situacao",
        "institution_classification",
        "classification_reason",
        "active_in_period",
        "included_in_analytical_population",
        "exclusion_reason",
        "financial_join_code",
        "prudential_join_code",
    ]
    return classified[columns].sort_values("CodInst").reset_index(drop=True)


def validate_quarter_joins(
    population: pd.DataFrame,
    reports: pd.DataFrame,
    year_month: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Validate direct/fallback joins and expose unmatched or ambiguous relations."""
    singular = population.loc[
        population["active_in_period"]
        & population["institution_classification"].eq("cooperativa_singular")
    ].copy()
    coverage_rows = []
    unmatched = []
    ambiguous = []
    for level, join_column in (
        (1, "prudential_join_code"),
        (2, "financial_join_code"),
        (3, "CodInst"),
    ):
        destination = set(
            reports.loc[
                pd.to_numeric(reports["TipoInstituicao"], errors="coerce").eq(
                    level
                ),
                "CodInst",
            ].map(normalize_identifier)
        )
        edges = []
        for row in singular.itertuples(index=False):
            source = normalize_identifier(row.CodInst)
            join_code = normalize_identifier(getattr(row, join_column))
            if source in destination:
                edges.append((source, source, "direct"))
            if level in {1, 2} and join_code != source and join_code in destination:
                edges.append((source, join_code, "conglomerate"))
        edge_frame = pd.DataFrame(
            edges, columns=["CodInst", "destination_code", "match_method"]
        ).drop_duplicates()
        matched = set(edge_frame["CodInst"])
        source_degree = edge_frame.groupby("CodInst")["destination_code"].nunique()
        target_degree = edge_frame.groupby("destination_code")["CodInst"].nunique()
        one_to_many = set(source_degree[source_degree.gt(1)].index)
        many_to_one = set(target_degree[target_degree.gt(1)].index)
        coverage_rows.append(
            {
                "AnoMes": str(year_month),
                "TipoInstituicao": level,
                "population_total": singular["CodInst"].nunique(),
                "matched_unique": len(matched),
                "unmatched": singular["CodInst"].nunique() - len(matched),
                "missing_join_codes": int(
                    singular[join_column].map(normalize_identifier).eq("").sum()
                ),
                "one_to_one": int(
                    edge_frame.loc[
                        edge_frame["CodInst"].map(source_degree).eq(1)
                        & edge_frame["destination_code"].map(target_degree).eq(1),
                        "CodInst",
                    ].nunique()
                ),
                "many_to_one": len(many_to_one),
                "one_to_many": len(one_to_many),
                "potential_consolidated_balance_replication": len(many_to_one),
                "coverage_percentage": round(
                    100 * len(matched) / singular["CodInst"].nunique(), 2
                )
                if len(singular)
                else 0.0,
            }
        )
        missing = singular.loc[~singular["CodInst"].isin(matched)].copy()
        missing.insert(1, "TipoInstituicao", level)
        unmatched.append(missing)
        issues = edge_frame.loc[
            edge_frame["CodInst"].isin(one_to_many)
            | edge_frame["destination_code"].isin(many_to_one)
        ].copy()
        if not issues.empty:
            issues.insert(0, "AnoMes", str(year_month))
            issues["ambiguity_reason"] = np.where(
                issues["CodInst"].isin(one_to_many),
                "one_to_many",
                "many_to_one",
            )
            ambiguous.append(issues)
    return (
        pd.DataFrame(coverage_rows),
        pd.concat(unmatched, ignore_index=True),
        pd.concat(ambiguous, ignore_index=True)
        if ambiguous
        else pd.DataFrame(
            columns=[
                "AnoMes",
                "CodInst",
                "destination_code",
                "match_method",
                "ambiguity_reason",
            ]
        ),
    )


def extract_quarter_accounts(
    population: pd.DataFrame,
    reports: pd.DataFrame,
    year_month: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Extract confirmed/probable accounts with raw conversion audit fields."""
    base = population.loc[
        population["included_in_analytical_population"]
    ].drop_duplicates("CodInst")
    wide = base.copy()
    audit_frames = []
    report_types = pd.to_numeric(reports["TipoInstituicao"], errors="coerce")
    for output, (level, report_number, account) in ACCOUNT_DEFINITIONS.items():
        mask = (
            report_types.eq(level)
            & reports["NumeroRelatorio"].astype(str).eq(str(report_number))
            & reports["Conta"].astype(str).eq(account)
        )
        values = reports.loc[
            mask,
            [
                "TipoInstituicao",
                "CodInst",
                "NumeroRelatorio",
                "Conta",
                "Saldo",
            ],
        ].copy()
        values["CodInst"] = values["CodInst"].map(normalize_identifier)
        if values["CodInst"].duplicated().any():
            raise ValueError(
                f"duplicate destination for {year_month}, level {level}, {account}"
            )
        converted = convert_balance_series(values["Saldo"])
        values["AnoMes"] = str(year_month)
        values["indicator"] = output
        values["valor_original"] = converted["saldo_original"]
        values["valor_numerico"] = converted["saldo_numerico"]
        values["conversao_valida"] = converted["conversao_valida"]
        values["motivo_falha_conversao"] = converted[
            "motivo_falha_conversao"
        ]
        values["origem_correspondencia"] = "CodInst_direto_ou_fallback_independente"
        audit_frames.append(values)
        wide[output] = wide["CodInst"].map(
            values.set_index("CodInst")["valor_numerico"]
        )
    return wide, pd.concat(audit_frames, ignore_index=True)


def reconcile_quarter_credit(panel: pd.DataFrame) -> pd.DataFrame:
    """Validate 78191 + 78192 = 78193 for each entity-period."""
    result = panel[
        [
            "AnoMes",
            "CodInst",
            "carteira_credito_bruta",
            "provisao_credito_contabil",
            "carteira_credito_liquida",
        ]
    ].copy()
    result = result.rename(
        columns={
            "carteira_credito_bruta": "carteira_bruta",
            "provisao_credito_contabil": "provisao_contabil",
            "carteira_credito_liquida": "carteira_liquida",
        }
    )
    result["valor_recalculado"] = (
        result["carteira_bruta"] + result["provisao_contabil"]
    )
    result["residual"] = result["valor_recalculado"] - result["carteira_liquida"]
    result["absolute_residual"] = result["residual"].abs()
    result["missing_component"] = result[
        ["carteira_bruta", "provisao_contabil", "carteira_liquida"]
    ].isna().any(axis=1)
    result["validation_passed"] = (
        ~result["missing_component"] & result["absolute_residual"].le(0.01)
    )
    result["notes"] = np.where(
        result["missing_component"],
        "componente ausente; nenhuma correção aplicada",
        np.where(
            result["validation_passed"],
            "resíduo dentro da tolerância de arredondamento",
            "divergência preservada para investigação",
        ),
    )
    return result


def calculate_panel_indicators(panel: pd.DataFrame) -> pd.DataFrame:
    """Calculate safe per-period ratios while preserving reported income."""
    result = panel.copy()
    result["log_ativo_total"] = np.log1p(
        result["ativo_total"].where(result["ativo_total"].ge(0))
    )
    positive_assets = result["ativo_total"].where(result["ativo_total"].gt(0))
    result["patrimonio_sobre_ativo"] = (
        result["patrimonio_liquido"] / positive_assets
    )
    result["depositos_sobre_ativo"] = result["depositos_total"] / positive_assets
    result["resultado_reportado_sobre_ativo"] = (
        result["resultado_liquido_reportado"] / positive_assets
    )
    result["credito_sobre_ativo"] = (
        result["carteira_credito_bruta"] / positive_assets
    )
    valid_provision = result["carteira_credito_bruta"].gt(0) & result[
        "provisao_credito_contabil"
    ].le(0)
    result["provisao_sobre_credito"] = (
        -result["provisao_credito_contabil"].where(valid_provision)
        / result["carteira_credito_bruta"].where(valid_provision)
    )
    result["resultado_reportado_sobre_patrimonio"] = (
        result["resultado_liquido_reportado"]
        / result["patrimonio_liquido"].where(result["patrimonio_liquido"].gt(0))
    )
    result["negative_equity"] = result["patrimonio_liquido"].lt(0)
    result["negative_result"] = result["resultado_liquido_reportado"].lt(0)
    result["zero_deposits"] = result["depositos_total"].eq(0)
    result["zero_credit_portfolio"] = result["carteira_credito_bruta"].eq(0)
    result["unexpected_provision_sign"] = result[
        "provisao_credito_contabil"
    ].gt(0)
    result["capital_data_available"] = result[
        ["patrimonio_referencia", "indice_basileia", "indice_imobilizacao"]
    ].notna().all(axis=1)
    accounting_columns = [
        "ativo_total",
        "patrimonio_liquido",
        "resultado_liquido_reportado",
        "depositos_total",
        "carteira_credito_bruta",
        "provisao_credito_contabil",
        "carteira_credito_liquida",
    ]
    result["accounting_data_complete"] = result[accounting_columns].notna().all(
        axis=1
    )
    result["included_in_main_analysis"] = (
        result["accounting_data_complete"]
        & ~result["unexpected_provision_sign"]
    )
    result["year"] = result["AnoMes"].astype(str).str[:4].astype(int)
    result["quarter_number"] = (
        result["AnoMes"].astype(str).str[-2:].astype(int) // 3
    )
    result["quarter"] = (
        result["year"].astype(str)
        + "Q"
        + result["quarter_number"].astype(str)
    )
    return result


def build_population_reconciliation(
    population: pd.DataFrame,
    reports: pd.DataFrame,
    join_validation: pd.DataFrame,
) -> dict[str, object]:
    """Summarize one quarter's registry, population and report coverage."""
    active_singular = population.loc[
        population["active_in_period"]
        & population["institution_classification"].eq("cooperativa_singular")
    ]
    cooperative = population["institution_classification"].isin(
        [
            "cooperativa_singular",
            "cooperativa_central",
            "confederacao_cooperativa",
            "banco_cooperativo",
        ]
    )
    presence = join_validation.set_index("TipoInstituicao")["matched_unique"]
    return {
        "AnoMes": population["AnoMes"].iloc[0],
        "registros_cadastrais_totais": len(population),
        "entidades_cooperativas_totais": int(cooperative.sum()),
        "singulares_ativas": active_singular["CodInst"].nunique(),
        "singulares_presentes_tipo_1": int(presence.get(1, 0)),
        "singulares_presentes_tipo_2": int(presence.get(2, 0)),
        "singulares_presentes_tipo_3": int(presence.get(3, 0)),
        "população_analítica": int(
            population["included_in_analytical_population"].sum()
        ),
        "instituições_sem_relatórios": int(
            (
                population["active_in_period"]
                & population["institution_classification"].eq(
                    "cooperativa_singular"
                )
                & ~population["included_in_analytical_population"]
            ).sum()
        ),
        "duplicidades": int(population.duplicated("CodInst").sum()),
        "joins_ambíguos": int(
            join_validation[["many_to_one", "one_to_many"]].sum().sum()
        ),
        "cobertura_percentual": round(
            100
            * population["included_in_analytical_population"].sum()
            / active_singular["CodInst"].nunique(),
            2,
        )
        if len(active_singular)
        else 0.0,
    }


def build_entries_exits(populations: pd.DataFrame) -> pd.DataFrame:
    """Describe observation windows without equating absence with closure."""
    included = populations.loc[
        populations["included_in_analytical_population"]
    ].copy()
    rows = []
    first_window, last_window = str(YEAR_MONTHS[0]), str(YEAR_MONTHS[-1])
    for code, group in included.groupby("CodInst"):
        periods = sorted(group["AnoMes"].astype(str).unique())
        rows.append(
            {
                "CodInst": code,
                "NomeInstituicao": group.iloc[-1]["NomeInstituicao"],
                "first_observed_period": periods[0],
                "last_observed_period": periods[-1],
                "periods_observed": len(periods),
                "entered_during_window": periods[0] != first_window,
                "exited_during_window": periods[-1] != last_window,
                "name_changed": group["NomeInstituicao"].nunique() > 1,
                "status_changed": group["Situacao"].nunique() > 1,
                "possible_merger_or_incorporation": False,
                "notes": (
                    "ausência não é interpretada automaticamente como encerramento"
                ),
            }
        )
    return pd.DataFrame(rows)


def audit_income_temporal(panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare reported income through each year without replacing it by flows."""
    pivot = panel.pivot_table(
        index=["CodInst", "year"],
        columns="quarter_number",
        values="resultado_liquido_reportado",
        aggfunc="first",
    ).rename(
        columns={
            1: "march_value",
            2: "june_value",
            3: "september_value",
            4: "december_value",
        }
    )
    for column in (
        "march_value",
        "june_value",
        "september_value",
        "december_value",
    ):
        if column not in pivot:
            pivot[column] = np.nan
    audit = pivot.reset_index()
    audit["q2_difference"] = audit["june_value"] - audit["march_value"]
    audit["q3_candidate_value"] = audit["september_value"] - audit["june_value"]
    audit["q4_difference"] = audit["december_value"] - audit["september_value"]
    complete = audit[
        ["march_value", "june_value", "september_value", "december_value"]
    ].notna().all(axis=1)
    same_sign_progression = (
        audit["june_value"].abs().ge(audit["march_value"].abs())
        & audit["september_value"].abs().ge(audit["june_value"].abs())
        & audit["december_value"].abs().ge(audit["september_value"].abs())
    )
    audit["suspected_temporal_pattern"] = np.select(
        [~complete, same_sign_progression],
        ["insufficient_data", "possible_year_to_date"],
        default="other_or_quarterly",
    )
    audit["confidence"] = np.where(
        audit["suspected_temporal_pattern"].eq("possible_year_to_date"),
        "low",
        "low",
    )
    audit["evidence"] = (
        "comparação empírica de níveis e diferenças; monotonicidade não é prova"
    )
    audit["unresolved_issue"] = (
        "metadados e comportamento de receitas/despesas ainda necessários"
    )
    summary = (
        audit.groupby(["year", "suspected_temporal_pattern"], dropna=False)
        .size()
        .rename("institutions")
        .reset_index()
    )
    return audit, summary


def longitudinal_quality(panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate quarterly feature quality and retain all flagged outliers."""
    indicators = [
        "ativo_total",
        "patrimonio_liquido",
        "resultado_liquido_reportado",
        "depositos_total",
        "carteira_credito_bruta",
        "provisao_credito_contabil",
        "indice_basileia",
        "indice_imobilizacao",
        "log_ativo_total",
        "patrimonio_sobre_ativo",
        "depositos_sobre_ativo",
        "resultado_reportado_sobre_ativo",
        "credito_sobre_ativo",
        "provisao_sobre_credito",
    ]
    quality_rows, outlier_rows = [], []
    for (period, indicator), group in (
        panel.melt(
            id_vars=["AnoMes", "CodInst", "NomeInstituicao"],
            value_vars=indicators,
            var_name="indicator",
            value_name="value",
        ).groupby(["AnoMes", "indicator"], sort=True)
    ):
        values = pd.to_numeric(group["value"], errors="coerce")
        available = values.dropna()
        q1, q3 = available.quantile([0.25, 0.75])
        iqr = q3 - q1
        flag3 = ~values.between(q1 - 3 * iqr, q3 + 3 * iqr)
        flag10 = ~values.between(q1 - 10 * iqr, q3 + 10 * iqr)
        quality_rows.append(
            {
                "AnoMes": period,
                "indicator": indicator,
                "população_total": len(values),
                "valores_disponíveis": len(available),
                "missing": int(values.isna().sum()),
                "missing_percentage": round(100 * values.isna().mean(), 2),
                "zeros": int(values.eq(0).sum()),
                "negativos": int(values.lt(0).sum()),
                "minimum": available.min(),
                "percentile_1": available.quantile(0.01),
                "median": available.median(),
                "percentile_99": available.quantile(0.99),
                "maximum": available.max(),
                "mean": available.mean(),
                "standard_deviation": available.std(),
                "IQR": iqr,
                "outliers_3_IQR": int(flag3.fillna(False).sum()),
                "outliers_10_IQR": int(flag10.fillna(False).sum()),
            }
        )
        flagged = group.loc[(flag3 | flag10).fillna(False)].copy()
        flagged["flag_3_IQR"] = flag3.loc[flagged.index]
        flagged["flag_10_IQR"] = flag10.loc[flagged.index]
        flagged["treatment_status"] = "keep_pending_analysis"
        outlier_rows.append(flagged)
    return pd.DataFrame(quality_rows), pd.concat(outlier_rows, ignore_index=True)


def consecutive_period_pairs(panel: pd.DataFrame) -> pd.DataFrame:
    """Return only observations adjacent in the explicit quarterly sequence."""
    order = {str(period): index for index, period in enumerate(YEAR_MONTHS)}
    sorted_panel = panel.assign(
        _period_order=panel["AnoMes"].astype(str).map(order)
    ).sort_values(["CodInst", "_period_order"])
    sorted_panel["_previous_order"] = sorted_panel.groupby("CodInst")[
        "_period_order"
    ].shift()
    return sorted_panel.loc[
        sorted_panel["_period_order"].sub(sorted_panel["_previous_order"]).eq(1)
    ].copy()


def quarter_anomalies(
    panel: pd.DataFrame, thresholds: dict[str, float]
) -> pd.DataFrame:
    """Flag exploratory quarter-over-quarter anomalies without correction."""
    order = {str(period): index for index, period in enumerate(YEAR_MONTHS)}
    data = panel.assign(_order=panel["AnoMes"].astype(str).map(order)).sort_values(
        ["CodInst", "_order"]
    )
    rows = []
    for code, group in data.groupby("CodInst"):
        group = group.sort_values("_order")
        for current_index in range(1, len(group)):
            previous = group.iloc[current_index - 1]
            current = group.iloc[current_index]
            if current["_order"] - previous["_order"] != 1:
                continue
            flags = []
            for column in STOCK_COLUMNS:
                prior = previous[column]
                value = current[column]
                change = (
                    (value - prior) / abs(prior)
                    if pd.notna(prior) and pd.notna(value) and prior != 0
                    else np.nan
                )
                if pd.notna(change) and abs(change) > thresholds[column]:
                    flags.append(f"{column}_change")
            if (
                pd.notna(previous["patrimonio_liquido"])
                and pd.notna(current["patrimonio_liquido"])
                and np.sign(previous["patrimonio_liquido"])
                != np.sign(current["patrimonio_liquido"])
            ):
                flags.append("equity_sign_change")
            if current["carteira_credito_bruta"] > current["ativo_total"]:
                flags.append("credit_above_assets")
            if (
                current["carteira_credito_liquida"]
                > current["carteira_credito_bruta"]
            ):
                flags.append("net_credit_above_gross")
            if current["provisao_credito_contabil"] > 0:
                flags.append("positive_provision")
            if abs(current["indice_basileia"]) > thresholds[
                "indice_basileia_absolute"
            ]:
                flags.append("extreme_basel")
            for flag in flags:
                rows.append(
                    {
                        "CodInst": code,
                        "previous_AnoMes": previous["AnoMes"],
                        "AnoMes": current["AnoMes"],
                        "anomaly": flag,
                        "notes": "limite exploratório; nenhuma correção aplicada",
                    }
                )
    return pd.DataFrame(
        rows,
        columns=[
            "CodInst",
            "previous_AnoMes",
            "AnoMes",
            "anomaly",
            "notes",
        ],
    )


def panel_coverage(panel: pd.DataFrame) -> pd.DataFrame:
    """Summarize unbalanced coverage without excluding incomplete institutions."""
    all_periods = {str(period) for period in YEAR_MONTHS}
    rows = []
    for code, group in panel.groupby("CodInst"):
        periods = set(group["AnoMes"].astype(str))
        missing = sorted(all_periods - periods)
        latest = group.sort_values("AnoMes").iloc[-1]
        rows.append(
            {
                "CodInst": code,
                "NomeInstituicao": latest["NomeInstituicao"],
                "first_period": min(periods),
                "last_period": max(periods),
                "number_of_periods": len(periods),
                "complete_12_periods": len(periods) == 12,
                "missing_periods": " | ".join(missing),
                "accounting_complete_periods": int(
                    group["accounting_data_complete"].sum()
                ),
                "capital_available_periods": int(
                    group["capital_data_available"].sum()
                ),
                "credit_available_periods": int(
                    group["carteira_credito_bruta"].notna().sum()
                ),
                "eligible_for_cross_sectional_pca_2024Q4": bool(
                    (
                        group["AnoMes"].astype(str).eq("202412")
                        & group["included_in_main_analysis"]
                    ).any()
                ),
                "eligible_for_longitudinal_features": len(periods) >= 2,
                "exclusion_reasons": (
                    "" if len(periods) == 12 else "incomplete_panel_preserved"
                ),
            }
        )
    return pd.DataFrame(rows)
