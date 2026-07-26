"""Generate 2024Q4 longitudinal feature candidates without running PCA."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from pca_cooperativas.transformation.longitudinal_features import (
    CONFIRMED_MAIN_FEATURES,
    MAIN_CANDIDATES,
    SENSITIVITY_FEATURES,
    build_candidate_features,
    correlation_sensitivity,
    correlations_and_redundancy,
    feature_quality,
    winsorize_frame,
)

LOGGER = logging.getLogger(__name__)


def final_selection_review(quality: pd.DataFrame) -> pd.DataFrame:
    """Document preliminary inclusion without forcing low-quality features."""
    quality_index = quality.set_index("feature")
    families = {
        "log_ativo_total": "size_and_growth",
        "crescimento_log_ativo_12m": "size_and_growth",
        "crescimento_log_credito_12m": "size_and_growth",
        "crescimento_log_depositos_12m": "size_and_growth",
        "credito_liquido_sobre_ativo": "credit_risk",
        "credito_bruto_sobre_ativo": "credit_risk",
        "provisao_sobre_credito": "credit_risk",
        "delta_provisao_sobre_credito_12m": "credit_risk",
        "patrimonio_sobre_ativo": "capital_and_structure",
        "delta_patrimonio_sobre_ativo_12m": "capital_and_structure",
        "depositos_sobre_ativo": "capital_and_structure",
        "indice_basileia": "capital_and_structure",
        "indice_imobilizacao": "capital_and_structure",
        "roa_12m": "profitability_and_efficiency",
        "delta_roa_12m": "profitability_and_efficiency",
        "roe_12m": "profitability_and_efficiency",
        "roa_12m_quarterly_average": "profitability_and_efficiency",
        "roe_12m_quarterly_average": "profitability_and_efficiency",
    }
    rows = []
    for feature in MAIN_CANDIDATES + SENSITIVITY_FEATURES:
        metrics = quality_index.loc[feature]
        selected_main = feature in CONFIRMED_MAIN_FEATURES
        selected_sensitivity = feature in SENSITIVITY_FEATURES
        temporal_review = feature in {
            "roa_12m",
            "delta_roa_12m",
            "roe_12m",
            "roa_12m_quarterly_average",
            "roe_12m_quarterly_average",
        }
        status = (
            "needs_review"
            if temporal_review
            else "selected_main"
            if selected_main
            else "selected_sensitivity"
        )
        rows.append(
            {
                "feature": feature,
                "family": families[feature],
                "accounting_interpretation": (
                    "current_position"
                    if not feature.startswith(("crescimento_", "delta_"))
                    else "twelve_month_change"
                ),
                "current_or_change": (
                    "change"
                    if feature.startswith(("crescimento_", "delta_"))
                    else "current"
                ),
                "coverage": 100 - metrics["missing_percentage"],
                "missing_percentage": metrics["missing_percentage"],
                "outlier_sensitivity": (
                    "high" if metrics["outliers_10_iqr"] > 0 else "low"
                ),
                "redundancy_group": families[feature],
                "include_main": selected_main and not temporal_review,
                "include_sensitivity": selected_sensitivity or temporal_review,
                "inclusion_reason": (
                    "confirmed construction and sufficient coverage"
                    if selected_main and not temporal_review
                    else "retained for sensitivity or temporal validation"
                ),
                "exclusion_reason": (
                    "reported-income temporal convention remains under review"
                    if temporal_review
                    else ""
                ),
                "final_status": status,
            }
        )
    return pd.DataFrame(rows)


def write_candidate_formats(
    candidates: pd.DataFrame, processed_dir: Path
) -> tuple[Path, Path]:
    """Write equivalent candidate CSV and Parquet files."""
    csv_path = processed_dir / "pca_candidate_features_2024Q4.csv"
    parquet_path = processed_dir / "pca_candidate_features_2024Q4.parquet"
    candidates.to_csv(csv_path, index=False, encoding="utf-8")
    candidates.to_parquet(parquet_path, index=False)
    return csv_path, parquet_path


def build_longitudinal_feature_outputs(
    panel_path: Path = Path(
        "data/processed/cooperative_financial_panel_2022_2024.parquet"
    ),
    interim_dir: Path = Path("data/interim"),
    processed_dir: Path = Path("data/processed"),
) -> dict[str, pd.DataFrame]:
    """Build candidate, audit, correlation and unscaled scenario matrices."""
    panel = pd.read_parquet(panel_path)
    candidates, eligibility = build_candidate_features(panel)
    all_features = MAIN_CANDIDATES + SENSITIVITY_FEATURES
    quality = feature_quality(candidates, all_features)
    complete_candidates = candidates.loc[
        candidates["feature_eligibility"].eq("complete_case")
    ].copy()
    correlations, redundancy = correlations_and_redundancy(
        complete_candidates, MAIN_CANDIDATES
    )
    sensitivity = correlation_sensitivity(
        complete_candidates, MAIN_CANDIDATES
    )
    selection = final_selection_review(quality)
    identifier_columns = ["AnoMes", "CodInst", "NomeInstituicao"]
    main_complete = candidates.dropna(subset=CONFIRMED_MAIN_FEATURES)[
        identifier_columns + CONFIRMED_MAIN_FEATURES
    ].copy()
    robust_unscaled = main_complete.copy()
    winsorized = winsorize_frame(main_complete, CONFIRMED_MAIN_FEATURES)
    interim_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "eligibility": eligibility,
        "quality": quality,
        "correlations": correlations,
        "redundancy": redundancy,
        "correlation_sensitivity": sensitivity,
        "selection_review": selection,
        "main_unscaled": main_complete,
        "robust_unscaled": robust_unscaled,
        "winsorized_unscaled": winsorized,
        "candidates": candidates,
    }
    interim_names = {
        "eligibility": "pca_feature_eligibility_2024Q4.csv",
        "quality": "pca_feature_quality_2024Q4.csv",
        "correlations": "pca_feature_correlations_2024Q4.csv",
        "redundancy": "pca_feature_redundancy_2024Q4.csv",
        "correlation_sensitivity": "pca_correlation_sensitivity_2024Q4.csv",
        "selection_review": "final_feature_selection_review_2024Q4.csv",
    }
    for name, filename in interim_names.items():
        outputs[name].to_csv(interim_dir / filename, index=False, encoding="utf-8")
    processed_names = {
        "main_unscaled": "pca_matrix_main_unscaled_2024Q4.csv",
        "robust_unscaled": "pca_matrix_robust_unscaled_2024Q4.csv",
        "winsorized_unscaled": "pca_matrix_winsorized_unscaled_2024Q4.csv",
    }
    for name, filename in processed_names.items():
        outputs[name].to_csv(
            processed_dir / filename, index=False, encoding="utf-8"
        )
    write_candidate_formats(candidates, processed_dir)
    for name, frame in outputs.items():
        LOGGER.info("Built %s with shape %s", name, frame.shape)
    return outputs


def main() -> None:
    """Run longitudinal feature engineering from the processed panel."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    build_longitudinal_feature_outputs()


if __name__ == "__main__":
    main()
