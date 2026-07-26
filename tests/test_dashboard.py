"""Tests for the artifact-only Streamlit dashboard support layer."""

from __future__ import annotations

import importlib
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pca_cooperativas.dashboard.charts import (
    prepare_biplot_vectors,
    prepare_score_scatter,
)
from pca_cooperativas.dashboard.data_loader import (
    DashboardDataError,
    load_app_bundle,
    validate_app_data,
)
from pca_cooperativas.dashboard.filters import (
    available_components,
    filter_cooperatives,
    ordered_history,
)
from pca_cooperativas.dashboard.formatting import (
    format_currency,
    format_percentage,
)
from pca_cooperativas.dashboard.generate_app_data import build_population_audit
from pca_cooperativas.dashboard.metrics import interpretation_from_loadings

ROOT = Path(__file__).parents[1]
APP_DATA = ROOT / "app_data"


def test_load_and_validate_committed_app_data() -> None:
    manifest = validate_app_data(APP_DATA)
    bundle = load_app_bundle(str(APP_DATA))
    assert manifest["cooperatives_in_pca"] == 751
    assert len(bundle["pca_scores_2024Q4"]) == 751
    assert bundle["pca_scores_2024Q4"]["CodInst"].dtype.name == "string"


def test_app_history_has_unique_entity_period_keys() -> None:
    history = pd.read_parquet(APP_DATA / "cooperative_history_2022_2024.parquet")
    assert not history.duplicated(["CodInst", "AnoMes"]).any()


def test_population_reconciliation_has_no_rows_without_source() -> None:
    audit = pd.read_csv(APP_DATA / "app_data_population_audit.csv")
    assert audit.loc[audit["audit_section"].eq("app_only_row")].empty
    source_only = audit.loc[audit["audit_section"].eq("source_only_row")]
    assert len(source_only) == 378
    assert source_only["source_panel_present"].all()
    assert not source_only["app_history_present"].any()


def test_every_population_exclusion_has_a_reason() -> None:
    audit = pd.read_csv(APP_DATA / "app_data_population_audit.csv")
    excluded = audit.loc[audit["audit_section"].eq("source_only_row")]
    assert excluded["exclusion_reason"].notna().all()
    assert excluded["exclusion_reason"].str.strip().ne("").all()
    assert excluded["exclusion_reason"].nunique() == 1


def test_manifest_population_totals_match_public_files() -> None:
    manifest = json.loads((APP_DATA / "app_manifest.json").read_text())
    history = pd.read_parquet(APP_DATA / "cooperative_history_2022_2024.parquet")
    audit = pd.read_csv(APP_DATA / "app_data_population_audit.csv")
    excluded = audit["audit_section"].eq("source_only_row").sum()
    assert manifest["source_panel_rows"] == 9393
    assert manifest["app_history_rows"] == len(history) == 9015
    assert manifest["excluded_rows"] == excluded == 378
    assert manifest["included_institution_count"] == history["CodInst"].nunique()
    assert manifest["source_panel_rows"] == len(history) + excluded


def test_population_audit_reconciles_synthetic_unbalanced_panel() -> None:
    source = pd.DataFrame(
        {
            "CodInst": ["001", "001", "002"],
            "AnoMes": ["202203", "202206", "202203"],
        }
    )
    app = source.loc[source["CodInst"].eq("001")].copy()
    audit, summary = build_population_audit(source, app, {"001"})
    source_only = audit.loc[audit["audit_section"].eq("source_only_row")]
    assert summary["source_panel_rows"] == 3
    assert summary["app_history_rows"] == 2
    assert summary["excluded_rows"] == 1
    assert source_only[["CodInst", "AnoMes"]].values.tolist() == [["002", "202203"]]
    assert not audit["audit_section"].eq("app_only_row").any()


def test_manifest_hash_validation(tmp_path: Path) -> None:
    destination = tmp_path / "app_data"
    shutil.copytree(APP_DATA, destination)
    path = destination / "pca_feature_quality_2024Q4.csv"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(DashboardDataError, match="Hash inválido"):
        validate_app_data(destination)


def test_schema_validation(tmp_path: Path) -> None:
    destination = tmp_path / "app_data"
    shutil.copytree(APP_DATA, destination)
    path = destination / "pca_loadings_2024Q4.csv"
    frame = pd.read_csv(path).drop(columns="loading")
    frame.to_csv(path, index=False)
    # Schema is checked before the intentionally stale digest.
    with pytest.raises(DashboardDataError, match="Schema inválido"):
        validate_app_data(destination)


def test_missing_data_has_safe_message(tmp_path: Path) -> None:
    with pytest.raises(DashboardDataError, match="não encontrados"):
        validate_app_data(tmp_path)


def test_filters_by_id_name_and_uf() -> None:
    profiles = pd.DataFrame(
        {
            "CodInst": ["001", "002"],
            "NomeInstituicao": ["Cooperativa São João", "Crédito União"],
            "Uf": ["SP", "MG"],
        }
    )
    assert filter_cooperatives(profiles, codinst="001")["CodInst"].tolist() == ["001"]
    assert filter_cooperatives(profiles, name="sao joao")["CodInst"].tolist() == [
        "001"
    ]
    assert filter_cooperatives(profiles, uf="MG")["CodInst"].tolist() == ["002"]


def test_component_selection_and_scatter_preparation() -> None:
    assert available_components(["NomeInstituicao", "PC3", "PC1", "PC2"], 2) == [
        "PC1",
        "PC2",
    ]
    scores = pd.DataFrame(
        {
            "CodInst": ["001"],
            "NomeInstituicao": ["Coop"],
            "PC1": [1.0],
            "PC2": [-1.0],
        }
    )
    flags = pd.DataFrame(
        {"CodInst": ["001"], "influential_observation_flag": [True]}
    )
    output = prepare_score_scatter(scores, "PC1", "PC2", flags)
    assert output.loc[0, "influential_observation_flag"]


def test_biplot_preparation_applies_explicit_scale() -> None:
    loadings = pd.DataFrame(
        {
            "component": ["PC1", "PC2", "PC1", "PC2"],
            "feature": ["a", "a", "b", "b"],
            "loading": [0.8, 0.4, 0.1, 0.2],
        }
    )
    vectors = prepare_biplot_vectors(loadings, "PC1", "PC2", 0.3, 2.0)
    assert vectors["feature"].tolist() == ["a"]
    assert vectors.loc[0, "PC1_scaled"] == pytest.approx(1.6)


def test_loading_interpretation_is_neutral() -> None:
    scores = pd.Series({"PC1": 1.0, "PC2": -1.0, "PC3": 0.5})
    loadings = pd.DataFrame(
        {
            "component": np.repeat(["PC1", "PC2", "PC3"], 2),
            "feature": ["capital", "porte", "risco", "delta", "credito", "crescimento"],
            "loading": [0.8, -0.7, 0.9, -0.5, 0.7, 0.6],
            "absolute_loading": [0.8, 0.7, 0.9, 0.5, 0.7, 0.6],
        }
    )
    text = " ".join(interpretation_from_loadings(scores, loadings)).casefold()
    assert "melhor" not in text
    assert "pior" not in text
    assert "não causal" in text


def test_formatting() -> None:
    assert format_percentage(0.154, 1) == "15,4%"
    assert format_currency(1234567.8, 2) == "R$ 1.234.567,80"
    assert format_percentage(None) == "—"


def test_history_is_chronological() -> None:
    history = pd.DataFrame(
        {"CodInst": ["1", "1", "2"], "AnoMes": ["202412", "202203", "202203"]}
    )
    assert ordered_history(history, "1")["AnoMes"].tolist() == [202203, 202412]


def test_app_import_does_not_call_http(monkeypatch: pytest.MonkeyPatch) -> None:
    import requests

    def forbidden(*args: object, **kwargs: object) -> None:
        raise AssertionError("HTTP call attempted while importing app")

    monkeypatch.setattr(requests.sessions.Session, "request", forbidden)
    module = importlib.import_module("app")
    assert module.manifest["cooperatives_in_pca"] == 751


def test_pages_do_not_recalculate_pca_or_contain_rank_language() -> None:
    sources = [Path("app.py"), *sorted(Path("pages").glob("*.py"))]
    combined = "\n".join(
        path.read_text(encoding="utf-8").casefold() for path in sources
    )
    assert ".fit(" not in combined
    assert "sklearn" not in combined
    assert "ranking de desempenho" not in combined
    assert "melhores cooperativas" not in combined
    assert "piores cooperativas" not in combined
