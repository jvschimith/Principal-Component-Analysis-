"""Engineer auditable 2024Q4 current-position and 12-month PCA candidates."""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

YEAR_MONTHS = (
    "202203",
    "202206",
    "202209",
    "202212",
    "202303",
    "202306",
    "202309",
    "202312",
    "202403",
    "202406",
    "202409",
    "202412",
)
TARGET_PERIOD = "202412"
MAIN_CANDIDATES = [
    "log_ativo_total",
    "crescimento_log_ativo_12m",
    "crescimento_log_credito_12m",
    "credito_liquido_sobre_ativo",
    "provisao_sobre_credito",
    "delta_provisao_sobre_credito_12m",
    "patrimonio_sobre_ativo",
    "delta_patrimonio_sobre_ativo_12m",
    "depositos_sobre_ativo",
    "roa_12m",
    "delta_roa_12m",
]
CONFIRMED_MAIN_FEATURES = [
    feature
    for feature in MAIN_CANDIDATES
    if feature not in {"roa_12m", "delta_roa_12m"}
]
SENSITIVITY_FEATURES = [
    "crescimento_log_depositos_12m",
    "roe_12m",
    "indice_basileia",
    "indice_imobilizacao",
    "credito_bruto_sobre_ativo",
    "roa_12m_quarterly_average",
    "roe_12m_quarterly_average",
]
RATIO_COMPONENTS = {
    "credito_liquido_sobre_ativo": ("carteira_credito_liquida", "ativo_total"),
    "provisao_sobre_credito": (
        "provisao_credito_contabil",
        "carteira_credito_bruta",
    ),
    "patrimonio_sobre_ativo": ("patrimonio_liquido", "ativo_total"),
    "depositos_sobre_ativo": ("depositos_total", "ativo_total"),
    "roa_12m": ("resultado_12m", "ativo_medio_12m"),
}


def validate_panel(panel: pd.DataFrame) -> pd.DataFrame:
    """Normalize time keys and reject duplicate entity-period observations."""
    result = panel.copy()
    result["AnoMes"] = result["AnoMes"].astype(str)
    result["CodInst"] = result["CodInst"].astype(str).str.strip()
    if result.duplicated(["CodInst", "AnoMes"]).any():
        raise ValueError("panel must be unique by CodInst × AnoMes")
    return result


def derive_quarterly_income(panel: pd.DataFrame) -> pd.DataFrame:
    """Derive quarterly income from an explicit within-year YTD hypothesis."""
    result = validate_panel(panel).sort_values(["CodInst", "year", "quarter_number"])
    previous = result.groupby(["CodInst", "year"])[
        "resultado_liquido_reportado"
    ].shift()
    result["resultado_liquido_trimestral_derivado"] = np.where(
        result["quarter_number"].eq(1),
        result["resultado_liquido_reportado"],
        result["resultado_liquido_reportado"] - previous,
    )
    result["quarterly_income_derivation_status"] = np.where(
        result["resultado_liquido_trimestral_derivado"].isna(),
        "missing_reported_or_previous_quarter",
        "derived_under_ytd_hypothesis",
    )
    return result


def _period_row(panel: pd.DataFrame, period: str) -> pd.DataFrame:
    return panel.loc[panel["AnoMes"].eq(period)].set_index("CodInst")


def _growth(
    current: pd.Series,
    previous: pd.Series,
    *,
    logarithmic: bool,
) -> tuple[pd.Series, pd.Series]:
    current, previous = current.align(previous)
    missing = current.isna() | previous.isna()
    if logarithmic:
        valid = ~missing & current.ge(0) & previous.ge(0)
        value = np.log1p(current.where(valid)) - np.log1p(previous.where(valid))
        reason = np.select(
            [missing, ~current.ge(0), ~previous.ge(0)],
            ["stock_missing", "current_negative", "prior_negative"],
            default="",
        )
    else:
        valid = ~missing & previous.gt(0)
        value = (current.where(valid) - previous.where(valid)) / previous.where(valid)
        reason = np.select(
            [missing, ~previous.gt(0)],
            ["stock_missing", "prior_denominator_not_positive"],
            default="",
        )
    return value, pd.Series(reason, index=current.index)


def _annual_metrics(
    panel: pd.DataFrame,
    target_period: str,
) -> pd.DataFrame:
    """Calculate one annual window ending in target_period."""
    target_index = YEAR_MONTHS.index(target_period)
    if target_index < 4:
        raise ValueError("target period does not have an exact four-quarter lag")
    lag_period = YEAR_MONTHS[target_index - 4]
    result_periods = YEAR_MONTHS[target_index - 3 : target_index + 1]
    balance_periods = YEAR_MONTHS[target_index - 4 : target_index + 1]
    current = _period_row(panel, target_period)
    lag = _period_row(panel, lag_period)
    result_window = panel.loc[panel["AnoMes"].isin(result_periods)].pivot(
        index="CodInst",
        columns="AnoMes",
        values="resultado_liquido_trimestral_derivado",
    )
    balance_assets = panel.loc[panel["AnoMes"].isin(balance_periods)].pivot(
        index="CodInst", columns="AnoMes", values="ativo_total"
    )
    balance_equity = panel.loc[panel["AnoMes"].isin(balance_periods)].pivot(
        index="CodInst", columns="AnoMes", values="patrimonio_liquido"
    )
    index = current.index
    output = pd.DataFrame(index=index)
    output["four_quarter_results_available"] = result_window.reindex(
        index
    ).notna().sum(axis=1).eq(4)
    output["resultado_12m"] = result_window.reindex(index).sum(
        axis=1, min_count=4
    )
    output["ativo_medio_12m"] = (
        lag["ativo_total"].reindex(index) + current["ativo_total"]
    ) / 2
    output["patrimonio_medio_12m"] = (
        lag["patrimonio_liquido"].reindex(index)
        + current["patrimonio_liquido"]
    ) / 2
    output["ativo_medio_trimestral_12m"] = balance_assets.reindex(index).mean(
        axis=1
    ).where(balance_assets.reindex(index).notna().sum(axis=1).eq(5))
    output["patrimonio_medio_trimestral_12m"] = balance_equity.reindex(
        index
    ).mean(axis=1).where(
        balance_equity.reindex(index).notna().sum(axis=1).eq(5)
    )
    valid_roa = (
        output["four_quarter_results_available"]
        & lag["ativo_total"].reindex(index).gt(0)
        & current["ativo_total"].gt(0)
    )
    equity_window = balance_equity.reindex(index)
    sign_change = (
        equity_window.apply(np.sign)
        .diff(axis=1)
        .fillna(0)
        .ne(0)
        .any(axis=1)
    )
    valid_roe = (
        output["four_quarter_results_available"]
        & output["patrimonio_medio_12m"].gt(0)
        & ~sign_change
    )
    output["equity_sign_changed_12m"] = sign_change
    output["roa_12m"] = (
        output["resultado_12m"] / output["ativo_medio_12m"]
    ).where(valid_roa)
    output["roe_12m"] = (
        output["resultado_12m"] / output["patrimonio_medio_12m"]
    ).where(valid_roe)
    output["roa_12m_quarterly_average"] = (
        output["resultado_12m"] / output["ativo_medio_trimestral_12m"]
    ).where(
        output["four_quarter_results_available"]
        & output["ativo_medio_trimestral_12m"].gt(0)
    )
    output["roe_12m_quarterly_average"] = (
        output["resultado_12m"] / output["patrimonio_medio_trimestral_12m"]
    ).where(
        output["four_quarter_results_available"]
        & output["patrimonio_medio_trimestral_12m"].gt(0)
        & ~sign_change
    )
    return output


def build_candidate_features(
    panel: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build 2024Q4 candidate features and a complete eligibility audit."""
    panel = derive_quarterly_income(panel)
    current = _period_row(panel, TARGET_PERIOD)
    lag = _period_row(panel, "202312")
    features = current[
        [
            "AnoMes",
            "NomeInstituicao",
            "Uf",
            "Municipio",
            "ativo_total",
            "log_ativo_total",
            "provisao_sobre_credito",
            "patrimonio_sobre_ativo",
            "depositos_sobre_ativo",
            "indice_basileia",
            "indice_imobilizacao",
        ]
    ].copy()
    features["credito_liquido_sobre_ativo"] = (
        current["carteira_credito_liquida"]
        / current["ativo_total"].where(current["ativo_total"].gt(0))
    )
    features["credito_bruto_sobre_ativo"] = (
        current["carteira_credito_bruta"]
        / current["ativo_total"].where(current["ativo_total"].gt(0))
    )
    annual = _annual_metrics(panel, TARGET_PERIOD)
    previous_annual = _annual_metrics(panel, "202312")
    features = features.join(annual)
    for stock, name in (
        ("ativo_total", "ativo"),
        ("carteira_credito_bruta", "credito"),
        ("depositos_total", "depositos"),
    ):
        log_growth, log_reason = _growth(
            current[stock], lag[stock].reindex(current.index), logarithmic=True
        )
        pct_growth, pct_reason = _growth(
            current[stock], lag[stock].reindex(current.index), logarithmic=False
        )
        features[f"crescimento_log_{name}_12m"] = log_growth
        features[f"crescimento_log_{name}_12m_missing_reason"] = log_reason
        features[f"crescimento_{name}_12m_pct"] = pct_growth
        features[f"crescimento_{name}_12m_pct_missing_reason"] = pct_reason
    lag_credit_net_ratio = (
        lag["carteira_credito_liquida"]
        / lag["ativo_total"].where(lag["ativo_total"].gt(0))
    )
    ratio_pairs = {
        "credito_liquido_sobre_ativo": lag_credit_net_ratio,
        "provisao_sobre_credito": lag["provisao_sobre_credito"],
        "patrimonio_sobre_ativo": lag["patrimonio_sobre_ativo"],
        "depositos_sobre_ativo": lag["depositos_sobre_ativo"],
    }
    for ratio, lag_values in ratio_pairs.items():
        delta_name = f"delta_{ratio}_12m"
        features[delta_name] = features[ratio] - lag_values.reindex(features.index)
        features[f"{delta_name}_percentage_points"] = features[delta_name] * 100
    features["delta_roa_12m"] = (
        features["roa_12m"] - previous_annual["roa_12m"].reindex(features.index)
    )
    features["delta_roa_12m_percentage_points"] = features["delta_roa_12m"] * 100
    observable_lag = features.index.isin(lag.index)
    initial_final_available = (
        current[["ativo_total", "patrimonio_liquido", "carteira_credito_bruta"]]
        .notna()
        .all(axis=1)
        & lag[
            ["ativo_total", "patrimonio_liquido", "carteira_credito_bruta"]
        ]
        .reindex(current.index)
        .notna()
        .all(axis=1)
    )
    eligibility = pd.DataFrame(index=current.index)
    eligibility["observable_202412"] = True
    eligibility["observable_202312"] = observable_lag
    eligibility["four_quarter_results_available"] = features[
        "four_quarter_results_available"
    ]
    eligibility["initial_final_stocks_available"] = initial_final_available
    eligibility["credit_reconciliation_passed"] = current[
        "credit_reconciliation_passed"
    ].fillna(False)
    eligibility["valid_provision_sign"] = ~current[
        "unexpected_provision_sign"
    ].fillna(True)
    eligibility["valid_average_equity"] = features["patrimonio_medio_12m"].gt(0)
    eligibility["main_features_available"] = features[MAIN_CANDIDATES].notna().sum(
        axis=1
    )
    eligibility["eligible_complete_matrix"] = features[MAIN_CANDIDATES].notna().all(
        axis=1
    )
    reason_columns = {
        "observable_202312": "not_observed_202312",
        "four_quarter_results_available": "quarterly_income_incomplete",
        "initial_final_stocks_available": "initial_or_final_stock_missing",
        "credit_reconciliation_passed": "credit_reconciliation_failed",
        "valid_provision_sign": "unexpected_provision_sign",
        "valid_average_equity": "invalid_average_equity",
        "eligible_complete_matrix": "main_feature_missing",
    }
    eligibility["ineligibility_reasons"] = eligibility.apply(
        lambda row: " | ".join(
            reason for column, reason in reason_columns.items() if not row[column]
        ),
        axis=1,
    )
    features["feature_eligibility"] = np.where(
        eligibility["eligible_complete_matrix"], "complete_case", "ineligible"
    )
    features["exclusion_reasons"] = eligibility["ineligibility_reasons"]
    return (
        features.reset_index(),
        eligibility.reset_index(),
    )


def feature_quality(
    features: pd.DataFrame, feature_columns: list[str]
) -> pd.DataFrame:
    """Calculate distribution and outlier diagnostics without treatment."""
    rows = []
    for feature in feature_columns:
        values = pd.to_numeric(features[feature], errors="coerce")
        available = values.dropna()
        q1, q3 = available.quantile([0.25, 0.75])
        iqr = q3 - q1
        variance = available.var()
        rows.append(
            {
                "feature": feature,
                "available_count": len(available),
                "missing_count": int(values.isna().sum()),
                "missing_percentage": round(100 * values.isna().mean(), 2),
                "zero_count": int(values.eq(0).sum()),
                "negative_count": int(values.lt(0).sum()),
                "minimum": available.min(),
                "percentile_1": available.quantile(0.01),
                "median": available.median(),
                "percentile_99": available.quantile(0.99),
                "maximum": available.max(),
                "mean": available.mean(),
                "standard_deviation": available.std(),
                "skewness": available.skew(),
                "kurtosis": available.kurt(),
                "unique_count": available.nunique(),
                "near_zero_variance": bool(pd.notna(variance) and variance < 1e-12),
                "outliers_3_iqr": int(
                    (~available.between(q1 - 3 * iqr, q3 + 3 * iqr)).sum()
                ),
                "outliers_10_iqr": int(
                    (~available.between(q1 - 10 * iqr, q3 + 10 * iqr)).sum()
                ),
            }
        )
    return pd.DataFrame(rows)


def _semantic_overlap(left: str, right: str) -> dict[str, object]:
    components = {
        "patrimonio_sobre_ativo": ("patrimonio_liquido", "ativo"),
        "depositos_sobre_ativo": ("depositos", "ativo"),
        "credito_liquido_sobre_ativo": ("credito_liquido", "ativo"),
        "credito_bruto_sobre_ativo": ("credito_bruto", "ativo"),
        "provisao_sobre_credito": ("provisao", "credito_bruto"),
        "roa_12m": ("resultado_12m", "ativo_medio"),
        "delta_roa_12m": ("delta_resultado_ativo", "ativo"),
    }
    left_parts, right_parts = set(components.get(left, ())), set(
        components.get(right, ())
    )
    shared = left_parts & right_parts
    return {
        "shared_numerator": bool(
            left_parts
            and right_parts
            and next(iter(left_parts)) == next(iter(right_parts))
        ),
        "shared_denominator": bool(shared & {"ativo", "credito_bruto"}),
        "algebraic_relation": left.replace("delta_", "") == right.replace(
            "delta_", ""
        ),
        "conceptual_overlap": bool(shared),
    }


def correlations_and_redundancy(
    complete: pd.DataFrame, feature_columns: list[str]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate Pearson/Spearman and semantic redundancy flags."""
    correlation_rows, redundancy_rows = [], []
    for left, right in combinations(feature_columns, 2):
        pair = complete[[left, right]].dropna()
        semantic = _semantic_overlap(left, right)
        pearson = pair[left].corr(pair[right], method="pearson")
        spearman = pair[left].corr(pair[right], method="spearman")
        for method, value in (("pearson", pearson), ("spearman", spearman)):
            correlation_rows.append(
                {
                    "feature_left": left,
                    "feature_right": right,
                    "method": method,
                    "correlation": value,
                    "observations": len(pair),
                    "absolute_above_0_80": abs(value) > 0.8,
                    "absolute_above_0_90": abs(value) > 0.9,
                }
            )
        redundancy_rows.append(
            {
                "feature_left": left,
                "feature_right": right,
                "pearson": pearson,
                "spearman": spearman,
                **semantic,
                "possible_dimension_duplication": (
                    abs(pearson) > 0.8 or abs(spearman) > 0.8
                )
                and semantic["conceptual_overlap"],
            }
        )
    return pd.DataFrame(correlation_rows), pd.DataFrame(redundancy_rows)


def correlation_sensitivity(
    complete: pd.DataFrame, feature_columns: list[str]
) -> pd.DataFrame:
    """Compare each Pearson/Spearman pair with two diagnostic exclusions."""
    rows = []
    for left, right in combinations(feature_columns, 2):
        pair = complete[["CodInst", left, right]].dropna()
        percentile_mask = pd.Series(True, index=pair.index)
        iqr_mask = pd.Series(True, index=pair.index)
        for feature in (left, right):
            low, high = pair[feature].quantile([0.01, 0.99])
            percentile_mask &= pair[feature].between(low, high)
            q1, q3 = pair[feature].quantile([0.25, 0.75])
            iqr = q3 - q1
            iqr_mask &= pair[feature].between(q1 - 10 * iqr, q3 + 10 * iqr)
        standardized = pair[[left, right]].apply(
            lambda values: (values - values.mean()) / values.std(ddof=0)
        )
        influential = pair.loc[
            standardized.abs().sum(axis=1).nlargest(5).index, "CodInst"
        ]
        for method in ("pearson", "spearman"):
            rows.append(
                {
                    "feature_left": left,
                    "feature_right": right,
                    "method": method,
                    "correlation_full": pair[left].corr(pair[right], method=method),
                    "correlation_without_percentiles_1_99": pair.loc[
                        percentile_mask, left
                    ].corr(pair.loc[percentile_mask, right], method=method),
                    "correlation_without_10_iqr": pair.loc[iqr_mask, left].corr(
                        pair.loc[iqr_mask, right], method=method
                    ),
                    "observations_full": len(pair),
                    "observations_without_percentiles_1_99": int(
                        percentile_mask.sum()
                    ),
                    "observations_without_10_iqr": int(iqr_mask.sum()),
                    "potentially_influential_CodInst": " | ".join(influential),
                }
            )
    return pd.DataFrame(rows)


def winsorize_frame(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Return a separate 1/99 clipped sensitivity frame."""
    result = frame.copy()
    for column in columns:
        lower, upper = result[column].quantile([0.01, 0.99])
        result[column] = result[column].clip(lower, upper)
    return result
