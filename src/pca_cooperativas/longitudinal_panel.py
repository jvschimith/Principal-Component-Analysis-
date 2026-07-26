"""CLI and orchestration for the 2022-2024 quarterly IFData panel."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd
import yaml

from pca_cooperativas.extraction.ifdata_client import IFDataClient
from pca_cooperativas.extraction.longitudinal import (
    YEAR_MONTHS,
    extract_period,
    quarter_directory_name,
)
from pca_cooperativas.transformation.longitudinal_panel import (
    audit_income_temporal,
    build_entries_exits,
    build_population_reconciliation,
    build_quarter_population,
    calculate_panel_indicators,
    extract_quarter_accounts,
    load_period_data,
    longitudinal_quality,
    panel_coverage,
    quarter_anomalies,
    reconcile_quarter_credit,
    validate_quarter_joins,
)

LOGGER = logging.getLogger(__name__)


def validate_manifests(raw_root: Path, periods: tuple[int, ...]) -> None:
    """Raise when a requested quarterly manifest contains invalid files."""
    for period in periods:
        path = raw_root / quarter_directory_name(period) / "manifest.json"
        if not path.exists():
            raise ValueError(f"missing manifest for {period}")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        invalid = [
            entry["file_name"]
            for entry in manifest["files"]
            if entry["validation_status"] != "valid"
        ]
        if invalid:
            raise ValueError(f"invalid files for {period}: {invalid}")


def write_panel_formats(panel: pd.DataFrame, processed_dir: Path) -> tuple[Path, Path]:
    """Write equivalent CSV and Parquet panel representations."""
    processed_dir.mkdir(parents=True, exist_ok=True)
    csv_path = processed_dir / "cooperative_financial_panel_2022_2024.csv"
    parquet_path = processed_dir / "cooperative_financial_panel_2022_2024.parquet"
    panel.to_csv(csv_path, index=False, encoding="utf-8")
    panel.to_parquet(parquet_path, index=False)
    return csv_path, parquet_path


def build_longitudinal_outputs(
    raw_root: Path = Path("data/raw/ifdata"),
    interim_dir: Path = Path("data/interim"),
    processed_dir: Path = Path("data/processed"),
    periods: tuple[int, ...] = YEAR_MONTHS,
) -> dict[str, pd.DataFrame]:
    """Build all panel and audit outputs from validated raw quarters."""
    populations = []
    panels = []
    account_audits = []
    reconciliations = []
    population_summaries = []
    join_frames = []
    unmatched_frames = []
    ambiguous_frames = []
    for period in periods:
        registry, reports = load_period_data(raw_root, period)
        population = build_quarter_population(registry, reports, period)
        join, unmatched, ambiguous = validate_quarter_joins(
            population, reports, period
        )
        quarter_panel, account_audit = extract_quarter_accounts(
            population, reports, period
        )
        credit = reconcile_quarter_credit(quarter_panel)
        quarter_panel = quarter_panel.merge(
            credit[["AnoMes", "CodInst", "validation_passed"]].rename(
                columns={"validation_passed": "credit_reconciliation_passed"}
            ),
            on=["AnoMes", "CodInst"],
            how="left",
            validate="one_to_one",
        )
        quarter_panel = calculate_panel_indicators(quarter_panel)
        populations.append(population)
        panels.append(quarter_panel)
        account_audits.append(account_audit)
        reconciliations.append(credit)
        population_summaries.append(
            build_population_reconciliation(population, reports, join)
        )
        join_frames.append(join)
        unmatched_frames.append(unmatched)
        ambiguous_frames.append(ambiguous)
    population_all = pd.concat(populations, ignore_index=True)
    panel = pd.concat(panels, ignore_index=True)
    if panel.duplicated(["AnoMes", "CodInst"]).any():
        raise ValueError("panel contains duplicate CodInst × AnoMes")
    panel = panel.sort_values(["AnoMes", "CodInst"]).reset_index(drop=True)
    income_audit, temporal_summary = audit_income_temporal(panel)
    quality, outliers = longitudinal_quality(panel)
    config = yaml.safe_load(Path("config/project.yaml").read_text(encoding="utf-8"))
    thresholds = config["longitudinal_panel"]["anomaly_thresholds"]
    anomalies = quarter_anomalies(panel, thresholds)
    coverage = panel_coverage(panel)
    outputs = {
        "institution_population_by_quarter": population_all,
        "population_reconciliation_by_quarter": pd.DataFrame(
            population_summaries
        ),
        "institution_entries_exits": build_entries_exits(population_all),
        "longitudinal_join_validation": pd.concat(
            join_frames, ignore_index=True
        ),
        "longitudinal_unmatched_institutions": pd.concat(
            unmatched_frames, ignore_index=True
        ),
        "longitudinal_ambiguous_relations": pd.concat(
            ambiguous_frames, ignore_index=True
        ),
        "longitudinal_account_values": pd.concat(
            account_audits, ignore_index=True
        ),
        "longitudinal_credit_reconciliation": pd.concat(
            reconciliations, ignore_index=True
        ),
        "income_statement_temporal_audit": income_audit,
        "temporal_pattern_summary": temporal_summary,
        "longitudinal_feature_quality": quality,
        "longitudinal_outliers": outliers,
        "quarter_over_quarter_anomalies": anomalies,
        "panel_coverage_by_institution": coverage,
        "panel": panel,
    }
    interim_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in outputs.items():
        if name == "panel":
            continue
        path = interim_dir / f"{name}.csv"
        frame.to_csv(path, index=False, encoding="utf-8")
        LOGGER.info("Saved %s with shape %s", path, frame.shape)
    write_panel_formats(panel, processed_dir)
    return outputs


def parse_periods(args: argparse.Namespace) -> tuple[int, ...]:
    """Resolve CLI period selection only from the explicit configured list."""
    if args.year_month:
        if args.year_month not in YEAR_MONTHS:
            raise ValueError("year-month is not one of the configured quarters")
        return (args.year_month,)
    if args.all_periods:
        return YEAR_MONTHS
    raise ValueError("use --year-month or --all-periods")


def main() -> None:
    """Extract, validate and build the longitudinal panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--year-month", type=int)
    selection.add_argument("--all-periods", action="store_true")
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    periods = parse_periods(args)
    raw_root = Path("data/raw/ifdata")
    if not args.skip_download and not args.validate_only:
        client = IFDataClient(timeout=90)
        for period in periods:
            extract_period(client, raw_root, period, force=args.force)
    validate_manifests(raw_root, periods)
    if args.validate_only:
        LOGGER.info("Validated manifests for %d periods", len(periods))
        return
    build_longitudinal_outputs(periods=periods)


if __name__ == "__main__":
    main()
