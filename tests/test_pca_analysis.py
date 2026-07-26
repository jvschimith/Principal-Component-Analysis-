"""Unit tests for PCA validation, fitting and sensitivity mechanics."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pca_cooperativas.modeling.pca_analysis import (
    align_component_signs,
    bootstrap_stability,
    components_for_cumulative_variance,
    fit_pca_scenario,
    kaiser_component_count,
    load_and_validate_matrix,
    loadings_frame,
    match_components,
    observation_cos2,
    parallel_analysis,
    reconstruct,
    scaling_validation,
    validate_same_population,
)
from pca_cooperativas.pca_analysis import run_pca_analysis

FEATURES = ["feature_a", "feature_b", "feature_c"]


def synthetic_matrix(rows: int = 40) -> pd.DataFrame:
    """Create a deterministic full-rank test matrix."""
    generator = np.random.default_rng(7)
    base = generator.normal(size=rows)
    return pd.DataFrame(
        {
            "AnoMes": "202412",
            "CodInst": [f"{index:08d}" for index in range(rows)],
            "NomeInstituicao": [f"Cooperativa {index}" for index in range(rows)],
            "feature_a": base,
            "feature_b": base * 0.5 + generator.normal(size=rows),
            "feature_c": generator.normal(size=rows),
        }
    )


def fitted(tmp_path: Path, scaler: str = "standard"):
    path = tmp_path / "matrix.csv"
    synthetic_matrix().to_csv(path, index=False)
    identifiers, features, validation = load_and_validate_matrix(
        path, FEATURES, "test"
    )
    return fit_pca_scenario("test", identifiers, features, scaler), validation


def test_identifiers_are_excluded_and_input_is_unchanged(tmp_path: Path) -> None:
    path = tmp_path / "matrix.csv"
    frame = synthetic_matrix()
    frame.to_csv(path, index=False)
    before = path.read_bytes()
    identifiers, features, validation = load_and_validate_matrix(
        path, FEATURES, "main"
    )
    assert identifiers.columns.tolist() == ["AnoMes", "CodInst", "NomeInstituicao"]
    assert features.columns.tolist() == FEATURES
    assert validation["validation_passed"]
    assert path.read_bytes() == before


@pytest.mark.parametrize("bad_value", [np.nan, np.inf])
def test_missing_and_infinite_values_are_rejected(
    tmp_path: Path, bad_value: float
) -> None:
    frame = synthetic_matrix()
    frame.loc[0, "feature_a"] = bad_value
    path = tmp_path / "invalid.csv"
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="invalid PCA input"):
        load_and_validate_matrix(path, FEATURES, "invalid")


def test_standard_scaling_pca_invariants(tmp_path: Path) -> None:
    result, _ = fitted(tmp_path)
    assert scaling_validation(result, "standard")["validation_passed"]
    assert np.allclose(result.scaled.mean(axis=0), 0)
    assert np.allclose(result.scaled.std(axis=0), 1)
    assert np.isclose(result.model.explained_variance_ratio_.sum(), 1)
    assert np.allclose(result.model.components_ @ result.model.components_.T, np.eye(3))
    assert np.allclose(result.scores.mean(axis=0), 0)
    assert result.loadings.shape == (3, 3)
    assert result.scores.shape == (40, 3)


def test_robust_scaler_is_used_only_when_requested(tmp_path: Path) -> None:
    standard, _ = fitted(tmp_path, "standard")
    robust, _ = fitted(tmp_path, "robust")
    assert type(standard.scaler).__name__ == "StandardScaler"
    assert type(robust.scaler).__name__ == "RobustScaler"
    assert scaling_validation(robust, "robust")["validation_passed"]


def test_contributions_cos2_and_reconstruction(tmp_path: Path) -> None:
    result, _ = fitted(tmp_path)
    contributions = loadings_frame(result)
    assert np.allclose(
        contributions.groupby("component")["feature_contribution"].sum(), 1
    )
    assert np.allclose(observation_cos2(result.scores).sum(axis=1), 1)
    complete, error = reconstruct(result, 3)
    assert np.allclose(complete, result.scaled)
    assert np.allclose(error, 0)


def test_parallel_analysis_and_component_rules_are_deterministic(
    tmp_path: Path,
) -> None:
    result, _ = fitted(tmp_path)
    first = parallel_analysis(result, 12, 0.95, 42)
    second = parallel_analysis(result, 12, 0.95, 42)
    pd.testing.assert_frame_equal(first, second)
    assert kaiser_component_count(np.array([2.0, 1.01, 1.0, 0.5])) == 2
    assert components_for_cumulative_variance(np.array([0.5, 0.25, 0.25]), 0.7) == 2


def test_sign_alignment_and_component_matching() -> None:
    reference = np.array([[0.8, 0.1], [0.2, 0.9], [0.1, -0.2]])
    comparison = np.column_stack((-reference[:, 1], reference[:, 0]))
    matches, signs, similarities = match_components(reference, comparison)
    assert matches.tolist() == [1, 0]
    assert np.allclose(similarities, 1)
    aligned, aligned_signs = align_component_signs(reference, -reference)
    assert np.allclose(aligned, reference)
    assert aligned_signs.tolist() == [-1, -1]
    assert signs.tolist() == [1, -1]


def test_bootstrap_is_reproducible_with_fixed_seed(tmp_path: Path) -> None:
    result, _ = fitted(tmp_path)
    first = bootstrap_stability(result, 8, 42)
    second = bootstrap_stability(result, 8, 42)
    pd.testing.assert_frame_equal(first, second)


def test_population_validation() -> None:
    frame = synthetic_matrix(10)
    identifiers = frame[["AnoMes", "CodInst", "NomeInstituicao"]]
    features = frame[FEATURES]
    left = fit_pca_scenario("left", identifiers, features, "standard")
    right = fit_pca_scenario("right", identifiers, features, "standard")
    validate_same_population([left, right])
    right.identifiers.loc[0, "CodInst"] = "different"
    with pytest.raises(ValueError, match="same population"):
        validate_same_population([left, right])


def test_full_execution_preserves_winsorized_input_and_writes_outputs(
    tmp_path: Path,
) -> None:
    processed = tmp_path / "processed"
    interim = tmp_path / "interim"
    figures = tmp_path / "figures"
    processed.mkdir()
    matrix = synthetic_matrix()
    for name in ("main.csv", "robust.csv", "wins.csv"):
        matrix.to_csv(processed / name, index=False)
    wins_before = (processed / "wins.csv").read_bytes()
    config = tmp_path / "model.yaml"
    config.write_text(
        """
random_seed: 42
parallel_analysis_simulations: 8
parallel_analysis_percentile: 0.95
bootstrap_iterations: 6
loading_interpretation_threshold: {strong: 0.50, moderate: 0.30}
cumulative_variance_thresholds: [0.70, 0.80]
component_score_extremes: 2
features: [feature_a, feature_b, feature_c]
scenarios:
  main_standard: {input: main.csv, scaler: standard}
  robust_sensitivity: {input: robust.csv, scaler: robust}
  winsorized_sensitivity: {input: wins.csv, scaler: standard}
  reduced_without_deposits: {input: main.csv, scaler: standard}
  reduced_without_equity: {input: main.csv, scaler: standard}
""",
        encoding="utf-8",
    )
    output = run_pca_analysis(
        config, processed, interim, figures, parallel_simulations=8,
        bootstrap_iterations=6
    )
    assert len(output["scores"]) == len(matrix)
    assert (processed / "wins.csv").read_bytes() == wins_before
    csv_scores = pd.read_csv(
        processed / "pca_scores_2024Q4.csv",
        dtype={"AnoMes": str, "CodInst": str},
    )
    parquet_scores = pd.read_parquet(processed / "pca_scores_2024Q4.parquet")
    pd.testing.assert_frame_equal(csv_scores, parquet_scores, check_dtype=False)
    assert (figures / "scree_plot_main.png").stat().st_size > 0
    assert (figures / "loadings_heatmap_main.png").stat().st_size > 0
