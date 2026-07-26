"""Generate Sprint 3.1 accounting and financial-indicator validation artifacts."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import yaml

from pca_cooperativas.source_discovery import load_raw_reports
from pca_cooperativas.transformation.account_mapping import load_indicator_mapping
from pca_cooperativas.transformation.indicator_validation import (
    audit_suspicious_correlation,
    audit_zero_deposits,
    build_derived_indicators,
    build_indicator_accounting_review,
    build_ratio_integrity_audit,
    build_temporal_review,
    calculate_outlier_audit,
    feature_correlations,
    preliminary_feature_set,
    reconcile_credit_accounts,
    review_capital_accounts,
)

LOGGER = logging.getLogger(__name__)
YEAR_MONTH = 202412


def build_indicator_validation_outputs(
    raw_dir: Path = Path("data/raw/ifdata/2024Q4"),
    interim_dir: Path = Path("data/interim"),
) -> dict[str, Path]:
    """Build Sprint 3.1 outputs locally without modifying the raw layer."""
    reports = load_raw_reports(raw_dir, YEAR_MONTH)
    catalog = pd.read_csv(interim_dir / f"account_catalog_{YEAR_MONTH}.csv")
    candidates = pd.read_csv(
        interim_dir / f"indicator_candidates_{YEAR_MONTH}.csv"
    )
    snapshot = pd.read_csv(
        interim_dir / f"cooperative_financial_snapshot_{YEAR_MONTH}.csv",
        dtype={"CodInst": str},
    )
    population = pd.read_csv(
        interim_dir / f"individual_credit_cooperatives_{YEAR_MONTH}.csv",
        dtype=str,
        keep_default_na=False,
    )
    mapping = load_indicator_mapping(Path("config/indicator_mapping.yaml"))
    derived_mapping = yaml.safe_load(
        Path("config/derived_indicator_mapping.yaml").read_text(encoding="utf-8")
    )["indicators"]
    review = build_indicator_accounting_review(catalog, candidates, mapping)
    credit = reconcile_credit_accounts(reports)
    capital = review_capital_accounts(reports)
    temporal = build_temporal_review(mapping)
    zero_deposits = audit_zero_deposits(snapshot, population, reports)
    selected = [
        str(item["id"]) for item in mapping if item["status"] == "selected"
    ]
    outliers = calculate_outlier_audit(snapshot, selected)
    derived = build_derived_indicators(snapshot, reports)
    ratio_audit = build_ratio_integrity_audit(snapshot, derived)
    suspicious_correlation = audit_suspicious_correlation(derived, ratio_audit)
    features = preliminary_feature_set()
    correlations = feature_correlations(
        derived, features, derived_mapping
    )
    frames = {
        "accounting_review": review,
        "credit_reconciliation": credit,
        "capital_review": capital,
        "temporal_review": temporal,
        "zero_deposits": zero_deposits,
        "outliers": outliers,
        "derived_values": derived,
        "ratio_audit": ratio_audit,
        "suspicious_correlation": suspicious_correlation,
        "feature_set": features,
        "correlations": correlations,
    }
    filenames = {
        "accounting_review": "indicator_accounting_review_202412.csv",
        "credit_reconciliation": "credit_account_reconciliation_202412.csv",
        "capital_review": "capital_account_review_202412.csv",
        "temporal_review": "temporal_nature_review_202412.csv",
        "zero_deposits": "zero_deposits_audit_202412.csv",
        "outliers": "financial_outliers_202412.csv",
        "derived_values": "derived_indicator_values_202412.csv",
        "ratio_audit": "ratio_integrity_audit_202412.csv",
        "suspicious_correlation": "suspicious_correlation_audit_202412.csv",
        "feature_set": "preliminary_pca_feature_set_202412.csv",
        "correlations": "preliminary_feature_correlations_202412.csv",
    }
    outputs = {}
    for name, frame in frames.items():
        output = interim_dir / filenames[name]
        frame.to_csv(output, index=False, encoding="utf-8")
        outputs[name] = output
        LOGGER.info("Saved %s with shape %s", output, frame.shape)
    return outputs


def main() -> None:
    """Run Sprint 3.1 from local December 2024 data."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    build_indicator_validation_outputs()


if __name__ == "__main__":
    main()
