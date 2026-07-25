"""Generate Sprint 3 account mapping and December 2024 financial prototype."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from pca_cooperativas.source_discovery import load_raw_reports
from pca_cooperativas.transformation.account_mapping import (
    build_account_catalog,
    build_accounting_validations,
    build_financial_snapshot,
    calculate_snapshot_quality,
    find_indicator_candidates,
    load_indicator_mapping,
)

LOGGER = logging.getLogger(__name__)
YEAR_MONTH = 202412


def build_account_discovery_outputs(
    raw_dir: Path = Path("data/raw/ifdata/2024Q4"),
    interim_dir: Path = Path("data/interim"),
    mapping_path: Path = Path("config/indicator_mapping.yaml"),
) -> dict[str, Path]:
    """Build all Sprint 3 outputs without changing or downloading raw files."""
    interim_dir.mkdir(parents=True, exist_ok=True)
    reports = load_raw_reports(raw_dir, YEAR_MONTH)
    population = pd.read_csv(
        interim_dir / f"individual_credit_cooperatives_{YEAR_MONTH}.csv",
        dtype=str,
        keep_default_na=False,
    )
    mapping = load_indicator_mapping(mapping_path)
    catalog = build_account_catalog(reports)
    candidates = find_indicator_candidates(catalog)
    snapshot = build_financial_snapshot(population, reports, mapping)
    quality = calculate_snapshot_quality(snapshot, mapping)
    validations = build_accounting_validations(snapshot)
    outputs = {
        "catalog": interim_dir / f"account_catalog_{YEAR_MONTH}.csv",
        "candidates": interim_dir / f"indicator_candidates_{YEAR_MONTH}.csv",
        "snapshot": (
            interim_dir / f"cooperative_financial_snapshot_{YEAR_MONTH}.csv"
        ),
        "quality": interim_dir / f"snapshot_quality_{YEAR_MONTH}.csv",
        "validations": (
            interim_dir / f"accounting_validation_{YEAR_MONTH}.csv"
        ),
    }
    for name, frame in (
        ("catalog", catalog),
        ("candidates", candidates),
        ("snapshot", snapshot),
        ("quality", quality),
        ("validations", validations),
    ):
        frame.to_csv(outputs[name], index=False, encoding="utf-8")
        LOGGER.info("Saved %s with shape %s", outputs[name], frame.shape)
    return outputs


def main() -> None:
    """Run Sprint 3 locally from the persisted December 2024 raw layer."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    build_account_discovery_outputs()


if __name__ == "__main__":
    main()
