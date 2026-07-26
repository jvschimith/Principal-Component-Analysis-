"""Generate the compact, public, hash-validated Streamlit data bundle."""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from pca_cooperativas.dashboard.data_loader import MAIN_FEATURES, sha256_file

PROFILE_COLUMNS = [
    "AnoMes",
    "CodInst",
    "NomeInstituicao",
    "Uf",
    "Municipio",
    "ativo_total",
    *MAIN_FEATURES,
]
HISTORY_COLUMNS = [
    "AnoMes",
    "CodInst",
    "NomeInstituicao",
    "Uf",
    "Municipio",
    "ativo_total",
    "patrimonio_liquido",
    "depositos_total",
    "carteira_credito_bruta",
    "carteira_credito_liquida",
    "provisao_sobre_credito",
    "patrimonio_sobre_ativo",
    "credito_sobre_ativo",
]
KEY_COLUMNS = ["CodInst", "AnoMes"]


def build_population_audit(
    source_panel: pd.DataFrame,
    app_history: pd.DataFrame,
    included_ids: set[str],
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Reconcile the unbalanced app history to every source panel row."""
    source = source_panel.copy()
    app = app_history.copy()
    for frame in (source, app):
        frame["CodInst"] = frame["CodInst"].astype("string")
        frame["AnoMes"] = frame["AnoMes"].astype("string")
    source_duplicates = source.loc[
        source.duplicated(KEY_COLUMNS, keep=False), KEY_COLUMNS
    ]
    app_duplicates = app.loc[app.duplicated(KEY_COLUMNS, keep=False), KEY_COLUMNS]
    source_keys = source[KEY_COLUMNS].drop_duplicates()
    app_keys = app[KEY_COLUMNS].drop_duplicates()
    reconciliation = source_keys.merge(
        app_keys,
        on=KEY_COLUMNS,
        how="outer",
        indicator=True,
        validate="one_to_one",
    )
    source_only = reconciliation.loc[reconciliation["_merge"].eq("left_only")].copy()
    app_only = reconciliation.loc[reconciliation["_merge"].eq("right_only")].copy()
    rows: list[dict[str, object]] = []

    def add(
        section: str,
        *,
        year_month: str = "",
        codinst: str = "",
        metric: str = "",
        value: object = "",
        source_present: bool | None = None,
        app_present: bool | None = None,
        reason: str = "",
        details: str = "",
    ) -> None:
        rows.append(
            {
                "audit_section": section,
                "AnoMes": year_month,
                "CodInst": codinst,
                "metric": metric,
                "value": value,
                "source_panel_present": source_present,
                "app_history_present": app_present,
                "exclusion_reason": reason,
                "details": details,
            }
        )

    summaries = {
        "source_panel_rows": len(source),
        "app_history_rows": len(app),
        "excluded_rows": len(source_only),
        "included_institution_count": app["CodInst"].nunique(),
        "source_institution_count": source["CodInst"].nunique(),
        "source_only_rows": len(source_only),
        "app_only_rows": len(app_only),
        "source_duplicate_keys": len(source_duplicates),
        "app_duplicate_keys": len(app_duplicates),
    }
    for metric, value in summaries.items():
        add("population_summary", metric=metric, value=value)
    add(
        "population_definition",
        metric="source_population",
        value="processed longitudinal panel",
        details=(
            "data/processed/cooperative_financial_panel_2022_2024.parquet; "
            "unbalanced CodInst × AnoMes panel"
        ),
    )
    add(
        "population_definition",
        metric="population_filter",
        value="observable_2024Q4_profiles",
        details=(
            "include every source row whose CodInst belongs to the 753 "
            "cooperative profiles observable in 2024Q4; not restricted to "
            "the 751 PCA complete cases"
        ),
    )

    source_quarter = source.groupby("AnoMes")["CodInst"].agg(["size", "nunique"])
    app_quarter = app.groupby("AnoMes")["CodInst"].agg(["size", "nunique"])
    for period in sorted(set(source_quarter.index) | set(app_quarter.index)):
        app_rows = (
            int(app_quarter.loc[period, "size"])
            if period in app_quarter.index
            else 0
        )
        app_distinct = (
            int(app_quarter.loc[period, "nunique"])
            if period in app_quarter.index
            else 0
        )
        add(
            "quarter_count",
            year_month=str(period),
            metric="rows_and_distinct_institutions",
            value=app_rows,
            details=(
                f"source_rows={int(source_quarter.loc[period, 'size'])}; "
                f"source_distinct={int(source_quarter.loc[period, 'nunique'])}; "
                f"app_distinct={app_distinct}"
            ),
        )

    source_periods = source.groupby("CodInst")["AnoMes"].nunique()
    app_periods = app.groupby("CodInst")["AnoMes"].nunique()
    for codinst in sorted(set(source_periods.index) | set(app_periods.index)):
        add(
            "institution_period_count",
            codinst=str(codinst),
            metric="observed_periods",
            value=int(app_periods.get(codinst, 0)),
            source_present=codinst in source_periods.index,
            app_present=codinst in app_periods.index,
            reason=(
                ""
                if codinst in included_ids
                else "institution_not_in_observable_2024Q4_profile_population"
            ),
            details=f"source_periods={int(source_periods.get(codinst, 0))}",
        )

    for row in source_only.itertuples(index=False):
        add(
            "source_only_row",
            year_month=str(row.AnoMes),
            codinst=str(row.CodInst),
            metric="key_reconciliation",
            value=1,
            source_present=True,
            app_present=False,
            reason="institution_not_in_observable_2024Q4_profile_population",
            details=(
                "historically valid source observation retained in the full "
                "panel; excluded only from the compact app population"
            ),
        )
    for row in app_only.itertuples(index=False):
        add(
            "app_only_row",
            year_month=str(row.AnoMes),
            codinst=str(row.CodInst),
            metric="key_reconciliation",
            value=1,
            source_present=False,
            app_present=True,
            reason="invalid_app_row_without_source",
        )
    for label, duplicates in (
        ("source_duplicate_key", source_duplicates),
        ("app_duplicate_key", app_duplicates),
    ):
        for row in duplicates.itertuples(index=False):
            add(
                label,
                year_month=str(row.AnoMes),
                codinst=str(row.CodInst),
                metric="duplicate_CodInst_AnoMes",
                value=1,
            )
    summary = {
        **summaries,
        "population_filter": (
            "CodInst belongs to the 753 cooperative profiles observable in "
            "2024Q4; historical series remain unbalanced and are not limited "
            "to the 751 PCA complete cases"
        ),
        "exclusion_reasons_summary": {
            "institution_not_in_observable_2024Q4_profile_population": len(
                source_only
            )
        },
    }
    return pd.DataFrame(rows), summary


def _commit_hash() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "unavailable"


def generate_app_data(
    processed_dir: Path = Path("data/processed"),
    interim_dir: Path = Path("data/interim"),
    output_dir: Path = Path("app_data"),
) -> dict[str, object]:
    """Create compact artifacts from validated pipeline outputs, never raw data."""
    output_dir.mkdir(parents=True, exist_ok=True)
    profiles = pd.read_parquet(
        processed_dir / "pca_candidate_features_2024Q4.parquet"
    )[PROFILE_COLUMNS].copy()
    profiles["CodInst"] = profiles["CodInst"].astype("string")
    profiles.to_parquet(
        output_dir / "cooperative_profiles_2024Q4.parquet", index=False
    )

    source_panel = pd.read_parquet(
        processed_dir / "cooperative_financial_panel_2022_2024.parquet"
    )
    source_panel["CodInst"] = source_panel["CodInst"].astype("string")
    included_ids = set(profiles["CodInst"].astype(str))
    history = source_panel.loc[source_panel["CodInst"].isin(included_ids)].copy()
    history = history[HISTORY_COLUMNS].rename(
        columns={"credito_sobre_ativo": "credito_liquido_sobre_ativo"}
    )
    history["CodInst"] = history["CodInst"].astype("string")
    history.to_parquet(
        output_dir / "cooperative_history_2022_2024.parquet", index=False
    )
    audit, audit_summary = build_population_audit(
        source_panel, history, included_ids
    )
    audit.to_csv(
        output_dir / "app_data_population_audit.csv",
        index=False,
        encoding="utf-8",
    )

    scores = pd.read_parquet(processed_dir / "pca_scores_2024Q4.parquet")
    scores["CodInst"] = scores["CodInst"].astype("string")
    scores.to_parquet(output_dir / "pca_scores_2024Q4.parquet", index=False)

    source_files = [
        "pca_loadings_2024Q4.csv",
        "pca_explained_variance_2024Q4.csv",
        "pca_component_interpretation_2024Q4.csv",
        "pca_scenario_comparison_2024Q4.csv",
        "pca_influential_observations_2024Q4.csv",
        "pca_feature_quality_2024Q4.csv",
        "pca_bootstrap_stability_2024Q4.csv",
        "pca_parallel_analysis_2024Q4.csv",
    ]
    for filename in source_files:
        frame = pd.read_csv(interim_dir / filename, dtype={"CodInst": "string"})
        frame.to_csv(output_dir / filename, index=False, encoding="utf-8")

    generated = [
        "cooperative_profiles_2024Q4.parquet",
        "cooperative_history_2022_2024.parquet",
        "pca_scores_2024Q4.parquet",
        "app_data_population_audit.csv",
        *source_files,
    ]
    manifest = {
        "reference_date": "2024Q4",
        "year_month": "202412",
        "historical_period": {"start": "2022Q1", "end": "2024Q4"},
        "observable_cooperatives": int(profiles["CodInst"].nunique()),
        "cooperatives_in_pca": int(scores["CodInst"].nunique()),
        "historical_observations": int(len(history)),
        "source_panel_rows": audit_summary["source_panel_rows"],
        "app_history_rows": audit_summary["app_history_rows"],
        "excluded_rows": audit_summary["excluded_rows"],
        "included_institution_count": audit_summary[
            "included_institution_count"
        ],
        "population_filter": audit_summary["population_filter"],
        "exclusion_reasons_summary": audit_summary[
            "exclusion_reasons_summary"
        ],
        "features": MAIN_FEATURES,
        "retained_components": 3,
        "source_commit": _commit_hash(),
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "source": "IFData, Banco Central do Brasil",
        "public_data_note": (
            "Dados públicos agregados e compactos; arquivos raw não são incluídos."
        ),
        "files": {},
    }
    for filename in generated:
        path = output_dir / filename
        if path.suffix == ".parquet":
            rows = len(pd.read_parquet(path))
        else:
            rows = len(pd.read_csv(path))
        manifest["files"][filename] = {
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "rows": rows,
        }
    (output_dir / "app_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    """CLI entry point for reproducible bundle generation."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--processed-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--interim-dir", type=Path, default=Path("data/interim"))
    parser.add_argument("--output-dir", type=Path, default=Path("app_data"))
    arguments = parser.parse_args()
    manifest = generate_app_data(
        arguments.processed_dir, arguments.interim_dir, arguments.output_dir
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
