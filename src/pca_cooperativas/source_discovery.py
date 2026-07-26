"""Orchestrate the December 2024 IFData source-discovery sprint."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from pca_cooperativas.extraction.ifdata_client import IFDataClient
from pca_cooperativas.extraction.raw_persistence import (
    REPORTS_BY_TYPE,
    download_source_discovery,
    raw_filename,
)
from pca_cooperativas.transformation.consolidation import (
    build_consolidation_comparison,
    summarize_join_coverage,
)
from pca_cooperativas.transformation.institution_population import (
    build_classification_audit,
    build_individual_cooperative_population,
    classify_institutions,
)
from pca_cooperativas.transformation.institution_registry import (
    cooperative_candidate_frequency,
    identify_candidate_institutions,
)
from pca_cooperativas.transformation.join_validation import (
    calculate_corrected_join_coverage,
)
from pca_cooperativas.transformation.report_discovery import discover_report_columns

LOGGER = logging.getLogger(__name__)
YEAR_MONTH = 202412


def load_raw_reports(raw_dir: Path, year_month: int = YEAR_MONTH) -> pd.DataFrame:
    """Load all expected report CSVs and concatenate their unchanged values."""
    frames = []
    for institution_type, report_numbers in REPORTS_BY_TYPE.items():
        for report_number in report_numbers:
            path = raw_dir / raw_filename(
                "report", year_month, institution_type, report_number
            )
            frames.append(pd.read_csv(path, dtype=str, keep_default_na=False))
    return pd.concat(frames, ignore_index=True)


def build_interim_outputs(
    raw_dir: Path,
    interim_dir: Path,
    year_month: int = YEAR_MONTH,
) -> dict[str, Path]:
    """Build all exploratory interim tables from previously persisted raw files."""
    interim_dir.mkdir(parents=True, exist_ok=True)
    registry = pd.read_csv(
        raw_dir / raw_filename("registry", year_month),
        dtype=str,
        keep_default_na=False,
    )
    reports = load_raw_reports(raw_dir, year_month)
    candidates = identify_candidate_institutions(registry)
    individual_population, reconciliation = build_individual_cooperative_population(
        registry
    )
    outputs = {
        "candidate_frequency": (
            interim_dir / f"cooperative_candidates_{year_month}.csv"
        ),
        "report_columns": (
            interim_dir / f"ifdata_report_columns_{year_month}.csv"
        ),
        "comparison": (
            interim_dir / f"consolidation_comparison_{year_month}.csv"
        ),
        "coverage": interim_dir / f"join_coverage_{year_month}.csv",
        "classification_audit": (
            interim_dir / f"institution_classification_audit_{year_month}.csv"
        ),
        "classified_registry": (
            interim_dir / f"institution_classification_{year_month}.csv"
        ),
        "individual_population": (
            interim_dir / f"individual_credit_cooperatives_{year_month}.csv"
        ),
        "population_reconciliation": (
            interim_dir / f"population_reconciliation_{year_month}.csv"
        ),
        "corrected_coverage": (
            interim_dir / f"join_coverage_corrected_{year_month}.csv"
        ),
        "unmatched": (
            interim_dir / f"unmatched_institutions_{year_month}.csv"
        ),
        "ambiguous": (
            interim_dir / f"ambiguous_join_relations_{year_month}.csv"
        ),
    }
    cooperative_candidate_frequency(registry).to_csv(
        outputs["candidate_frequency"], index=False, encoding="utf-8"
    )
    discover_report_columns(reports).to_csv(
        outputs["report_columns"], index=False, encoding="utf-8"
    )
    comparison = build_consolidation_comparison(candidates, reports)
    comparison.to_csv(outputs["comparison"], index=False, encoding="utf-8")
    summarize_join_coverage(candidates, comparison, reports).to_csv(
        outputs["coverage"], index=False, encoding="utf-8"
    )
    build_classification_audit(registry, reports).to_csv(
        outputs["classification_audit"], index=False, encoding="utf-8"
    )
    classify_institutions(registry).to_csv(
        outputs["classified_registry"], index=False, encoding="utf-8"
    )
    individual_population.to_csv(
        outputs["individual_population"], index=False, encoding="utf-8"
    )
    reconciliation.to_csv(
        outputs["population_reconciliation"], index=False, encoding="utf-8"
    )
    corrected_coverage, unmatched, ambiguous = calculate_corrected_join_coverage(
        individual_population, reports, registry
    )
    corrected_coverage.to_csv(
        outputs["corrected_coverage"], index=False, encoding="utf-8"
    )
    unmatched.to_csv(outputs["unmatched"], index=False, encoding="utf-8")
    ambiguous.to_csv(outputs["ambiguous"], index=False, encoding="utf-8")
    return outputs


def main() -> None:
    """Download raw IFData data and generate the sprint's interim artifacts."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="reuse existing raw files and only rebuild interim outputs",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raw_dir = Path("data/raw/ifdata/2024Q4")
    if not args.skip_download:
        download_source_discovery(IFDataClient(), raw_dir, YEAR_MONTH)
    outputs = build_interim_outputs(raw_dir, Path("data/interim"), YEAR_MONTH)
    LOGGER.info("Generated %d interim outputs", len(outputs))


if __name__ == "__main__":
    main()
