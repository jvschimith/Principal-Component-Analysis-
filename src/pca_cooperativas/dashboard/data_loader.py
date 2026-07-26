"""Cached loading and strict validation of the committed public app artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import streamlit as st

REQUIRED_SCHEMAS = {
    "cooperative_profiles_2024Q4.parquet": {
        "AnoMes",
        "CodInst",
        "NomeInstituicao",
        "Uf",
        "Municipio",
        "ativo_total",
        "log_ativo_total",
        "patrimonio_sobre_ativo",
        "depositos_sobre_ativo",
        "credito_liquido_sobre_ativo",
        "provisao_sobre_credito",
        "crescimento_log_ativo_12m",
        "crescimento_log_credito_12m",
    },
    "cooperative_history_2022_2024.parquet": {
        "AnoMes",
        "CodInst",
        "NomeInstituicao",
        "ativo_total",
        "patrimonio_liquido",
        "depositos_total",
        "carteira_credito_bruta",
        "carteira_credito_liquida",
        "provisao_sobre_credito",
        "patrimonio_sobre_ativo",
        "credito_liquido_sobre_ativo",
    },
    "pca_scores_2024Q4.parquet": {
        "AnoMes",
        "CodInst",
        "NomeInstituicao",
        "PC1",
        "PC2",
        "PC3",
    },
    "pca_loadings_2024Q4.csv": {
        "scenario",
        "component",
        "feature",
        "loading",
        "absolute_loading",
        "feature_contribution",
    },
    "pca_explained_variance_2024Q4.csv": {
        "scenario",
        "component",
        "explained_variance_ratio",
        "cumulative_explained_variance",
    },
    "pca_component_interpretation_2024Q4.csv": {
        "component",
        "provisional_label",
        "financial_interpretation",
    },
    "pca_scenario_comparison_2024Q4.csv": {
        "comparison_scenario",
        "reference_component",
        "matched_component",
        "loading_congruence",
        "score_correlation",
    },
    "pca_influential_observations_2024Q4.csv": {
        "CodInst",
        "influential_observation_flag",
    },
    "pca_feature_quality_2024Q4.csv": {
        "feature",
        "available_count",
        "missing_percentage",
    },
    "app_data_population_audit.csv": {
        "audit_section",
        "AnoMes",
        "CodInst",
        "metric",
        "value",
        "source_panel_present",
        "app_history_present",
        "exclusion_reason",
        "details",
    },
}

MAIN_FEATURES = [
    "log_ativo_total",
    "crescimento_log_ativo_12m",
    "crescimento_log_credito_12m",
    "credito_liquido_sobre_ativo",
    "provisao_sobre_credito",
    "delta_provisao_sobre_credito_12m",
    "patrimonio_sobre_ativo",
    "delta_patrimonio_sobre_ativo_12m",
    "depositos_sobre_ativo",
]


class DashboardDataError(RuntimeError):
    """Safe, user-facing app-data validation failure."""


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of one artifact."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read(path: Path) -> pd.DataFrame:
    if path.suffix == ".parquet":
        frame = pd.read_parquet(path)
    else:
        frame = pd.read_csv(path)
    if "CodInst" in frame:
        frame["CodInst"] = frame["CodInst"].astype("string")
    if "AnoMes" in frame:
        frame["AnoMes"] = frame["AnoMes"].astype("string")
    return frame


def validate_app_data(directory: Path) -> dict[str, object]:
    """Validate files, schemas, relationships, population and manifest hashes."""
    manifest_path = directory / "app_manifest.json"
    if not manifest_path.exists():
        raise DashboardDataError(
            "Dados da aplicação não encontrados. Gere app_data antes de iniciar."
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise DashboardDataError("Manifesto de dados inválido.") from error
    missing_files = [
        filename
        for filename in REQUIRED_SCHEMAS
        if not (directory / filename).exists()
    ]
    if missing_files:
        raise DashboardDataError(
            "Arquivos públicos ausentes: " + ", ".join(sorted(missing_files))
        )
    frames = {}
    for filename, schema in REQUIRED_SCHEMAS.items():
        try:
            frame = _read(directory / filename)
        except Exception as error:
            raise DashboardDataError(f"Não foi possível ler {filename}.") from error
        missing_columns = schema - set(frame.columns)
        if missing_columns:
            raise DashboardDataError(
                f"Schema inválido em {filename}: faltam "
                + ", ".join(sorted(missing_columns))
            )
        frames[filename] = frame
    hashes = manifest.get("files", {})
    for filename, metadata in hashes.items():
        artifact = directory / filename
        expected = metadata.get("sha256")
        if not artifact.exists():
            raise DashboardDataError(f"Arquivo do manifesto ausente: {filename}.")
        if not expected or sha256_file(artifact) != expected:
            raise DashboardDataError(f"Hash inválido para {filename}.")
    scores = frames["pca_scores_2024Q4.parquet"]
    profiles = frames["cooperative_profiles_2024Q4.parquet"]
    loadings = frames["pca_loadings_2024Q4.csv"]
    variance = frames["pca_explained_variance_2024Q4.csv"]
    if scores["CodInst"].duplicated().any():
        raise DashboardDataError("Existem cooperativas duplicadas nos scores.")
    pca_profile_features = profiles.loc[
        profiles["CodInst"].isin(scores["CodInst"]), MAIN_FEATURES
    ]
    if pca_profile_features.isna().any().any():
        raise DashboardDataError("Há valores ausentes nas features do PCA principal.")
    expected_count = int(manifest["cooperatives_in_pca"])
    if len(scores) != expected_count:
        raise DashboardDataError("Quantidade de cooperativas diverge do manifesto.")
    main_loadings = loadings.loc[loadings["scenario"].eq("main_standard")]
    main_variance = variance.loc[variance["scenario"].eq("main_standard")]
    history = frames["cooperative_history_2022_2024.parquet"]
    audit = frames["app_data_population_audit.csv"]
    score_components = {f"PC{index}" for index in range(1, 10)} & set(scores.columns)
    loading_components = set(main_loadings["component"])
    variance_components = set(main_variance["component"])
    if not {"PC1", "PC2", "PC3"}.issubset(score_components):
        raise DashboardDataError("PC1, PC2 e PC3 são obrigatórios nos scores.")
    if (
        score_components != loading_components
        or score_components != variance_components
    ):
        raise DashboardDataError("Scores, loadings e variância são incoerentes.")
    if history.duplicated(["CodInst", "AnoMes"]).any():
        raise DashboardDataError(
            "O histórico possui chaves CodInst × AnoMes duplicadas."
        )
    app_only = audit.loc[audit["audit_section"].eq("app_only_row")]
    source_only = audit.loc[audit["audit_section"].eq("source_only_row")]
    if not app_only.empty:
        raise DashboardDataError("O histórico contém linhas sem origem no painel.")
    if source_only["exclusion_reason"].fillna("").str.strip().eq("").any():
        raise DashboardDataError("Há exclusões sem justificativa na auditoria.")
    expected_manifest = {
        "app_history_rows": len(history),
        "included_institution_count": history["CodInst"].nunique(),
        "excluded_rows": len(source_only),
    }
    manifest_differs = any(
        int(manifest.get(key, -1)) != value
        for key, value in expected_manifest.items()
    )
    if manifest_differs:
        raise DashboardDataError(
            "Manifesto e auditoria populacional são inconsistentes."
        )
    return manifest


@st.cache_data(show_spinner=False)
def load_app_bundle(directory: str = "app_data") -> dict[str, object]:
    """Load the validated compact bundle without external calls or PCA fitting."""
    path = Path(directory)
    manifest = validate_app_data(path)
    bundle: dict[str, object] = {"manifest": manifest}
    for filename in REQUIRED_SCHEMAS:
        key = filename.rsplit(".", 1)[0]
        bundle[key] = _read(path / filename)
    for optional in (
        "pca_bootstrap_stability_2024Q4.csv",
        "pca_parallel_analysis_2024Q4.csv",
    ):
        optional_path = path / optional
        if optional_path.exists():
            bundle[optional.rsplit(".", 1)[0]] = _read(optional_path)
    return bundle
