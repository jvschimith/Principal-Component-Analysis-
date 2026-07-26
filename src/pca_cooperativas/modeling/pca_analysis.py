"""Deterministic PCA fitting, validation, stability and scenario comparison."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.decomposition import PCA
from sklearn.preprocessing import RobustScaler, StandardScaler

IDENTIFIER_COLUMNS = ["AnoMes", "CodInst", "NomeInstituicao"]


@dataclass
class PCAResult:
    """All fitted objects and numerical outputs for one PCA scenario."""

    scenario: str
    identifiers: pd.DataFrame
    features: list[str]
    raw_features: pd.DataFrame
    scaled: np.ndarray
    scaler: StandardScaler | RobustScaler
    model: PCA
    scores: np.ndarray
    loadings: np.ndarray


def load_and_validate_matrix(
    path: Path,
    feature_order: list[str],
    scenario: str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, object]]:
    """Load a matrix unchanged and validate IDs and ordered numeric features."""
    frame = pd.read_csv(path, dtype={"AnoMes": str, "CodInst": str})
    missing_columns = set(IDENTIFIER_COLUMNS + feature_order) - set(frame.columns)
    if missing_columns:
        raise ValueError(f"missing matrix columns: {sorted(missing_columns)}")
    identifiers = frame[IDENTIFIER_COLUMNS].copy()
    features = frame[feature_order].apply(pd.to_numeric, errors="coerce")
    duplicate_entities = int(identifiers["CodInst"].duplicated().sum())
    missing_values = int(features.isna().sum().sum())
    infinite_values = int(np.isinf(features.to_numpy()).sum())
    finite_features = features.replace([np.inf, -np.inf], np.nan)
    variances = finite_features.var(ddof=0)
    constant = variances.loc[variances.eq(0)].index.tolist()
    near_zero = variances.loc[(variances.gt(0)) & (variances.lt(1e-12))].index.tolist()
    passed = not (
        duplicate_entities
        or missing_values
        or infinite_values
        or constant
        or near_zero
    )
    validation = {
        "scenario": scenario,
        "row_count": len(frame),
        "feature_count": len(feature_order),
        "duplicate_entities": duplicate_entities,
        "missing_values": missing_values,
        "infinite_values": infinite_values,
        "constant_features": " | ".join(constant),
        "near_zero_variance_features": " | ".join(near_zero),
        "validation_passed": passed,
        "notes": "deterministic feature order; identifiers excluded from PCA",
    }
    if not passed:
        raise ValueError(f"invalid PCA input for {scenario}: {validation}")
    return identifiers, features, validation


def make_scaler(name: str) -> StandardScaler | RobustScaler:
    """Create only a configured supported scaler."""
    if name == "standard":
        return StandardScaler()
    if name == "robust":
        return RobustScaler()
    raise ValueError(f"unsupported scaler: {name}")


def correlational_loadings(scaled: np.ndarray, scores: np.ndarray) -> np.ndarray:
    """Return feature-score correlations, not raw sklearn eigenvectors."""
    correlations = np.corrcoef(scaled.T, scores.T)
    feature_count = scaled.shape[1]
    return correlations[:feature_count, feature_count:]


def fit_pca_scenario(
    scenario: str,
    identifiers: pd.DataFrame,
    features: pd.DataFrame,
    scaler_name: str,
    random_seed: int = 42,
) -> PCAResult:
    """Scale feature columns only and fit all possible orthogonal components."""
    scaler = make_scaler(scaler_name)
    scaled = scaler.fit_transform(features.to_numpy())
    model = PCA(n_components=len(features.columns), random_state=random_seed)
    scores = model.fit_transform(scaled)
    loadings = correlational_loadings(scaled, scores)
    return PCAResult(
        scenario=scenario,
        identifiers=identifiers.reset_index(drop=True),
        features=list(features.columns),
        raw_features=features.reset_index(drop=True),
        scaled=scaled,
        scaler=scaler,
        model=model,
        scores=scores,
        loadings=loadings,
    )


def scaling_validation(result: PCAResult, scaler_name: str) -> dict[str, object]:
    """Summarize whether scaling matches its configured invariants."""
    means = result.scaled.mean(axis=0)
    standard_deviations = result.scaled.std(axis=0)
    medians = np.median(result.scaled, axis=0)
    q1, q3 = np.quantile(result.scaled, [0.25, 0.75], axis=0)
    if scaler_name == "standard":
        passed = np.allclose(means, 0, atol=1e-10) and np.allclose(
            standard_deviations, 1, atol=1e-10
        )
    else:
        passed = np.allclose(medians, 0, atol=1e-10) and np.allclose(
            q3 - q1, 1, atol=1e-10
        )
    return {
        "scenario": result.scenario,
        "scaler": scaler_name,
        "maximum_absolute_mean": float(np.max(np.abs(means))),
        "maximum_std_deviation_from_one": float(
            np.max(np.abs(standard_deviations - 1))
        ),
        "maximum_absolute_median": float(np.max(np.abs(medians))),
        "maximum_iqr_deviation_from_one": float(np.max(np.abs((q3 - q1) - 1))),
        "validation_passed": bool(passed),
        "notes": "scaler fitted only on ordered feature columns",
    }


def explained_variance_frame(
    result: PCAResult,
    parallel_retained: np.ndarray | None = None,
) -> pd.DataFrame:
    """Return eigenvalues and cumulative variance criteria."""
    ratios = result.model.explained_variance_ratio_
    cumulative = np.cumsum(ratios)
    retained = (
        parallel_retained
        if parallel_retained is not None
        else np.zeros(len(ratios), dtype=bool)
    )
    return pd.DataFrame(
        {
            "scenario": result.scenario,
            "component": [f"PC{index + 1}" for index in range(len(ratios))],
            "eigenvalue": result.model.explained_variance_,
            "explained_variance_ratio": ratios,
            "cumulative_explained_variance": cumulative,
            "kaiser_above_one": result.model.explained_variance_ > 1,
            "parallel_analysis_retained": retained,
            "cumulative_70_reached": cumulative >= 0.70,
            "cumulative_80_reached": cumulative >= 0.80,
        }
    )


def loadings_frame(
    result: PCAResult,
    strong: float = 0.50,
    moderate: float = 0.30,
) -> pd.DataFrame:
    """Return long correlational loadings and within-component contributions."""
    rows = []
    squared = result.loadings**2
    contribution_denominator = squared.sum(axis=0)
    for feature_index, feature in enumerate(result.features):
        for component_index in range(result.loadings.shape[1]):
            loading = result.loadings[feature_index, component_index]
            absolute = abs(loading)
            strength = (
                "strong"
                if absolute >= strong
                else "moderate"
                if absolute >= moderate
                else "weak"
            )
            rows.append(
                {
                    "scenario": result.scenario,
                    "component": f"PC{component_index + 1}",
                    "feature": feature,
                    "loading": loading,
                    "absolute_loading": absolute,
                    "loading_direction": "positive" if loading >= 0 else "negative",
                    "loading_strength": strength,
                    "squared_loading": loading**2,
                    "feature_contribution": (
                        loading**2 / contribution_denominator[component_index]
                    ),
                }
            )
    return pd.DataFrame(rows)


def observation_cos2(scores: np.ndarray) -> np.ndarray:
    """Calculate squared cosine quality of representation for every component."""
    denominator = np.square(scores).sum(axis=1, keepdims=True)
    return np.divide(
        np.square(scores),
        denominator,
        out=np.zeros_like(scores),
        where=denominator > 0,
    )


def reconstruct(
    result: PCAResult, component_count: int
) -> tuple[np.ndarray, np.ndarray]:
    """Reconstruct scaled observations from the first k components."""
    scores = result.scores[:, :component_count]
    reconstruction = (
        scores @ result.model.components_[:component_count]
        + result.model.mean_
    )
    error = np.mean(np.square(result.scaled - reconstruction), axis=1)
    return reconstruction, error


def reconstruction_curve(result: PCAResult) -> pd.DataFrame:
    """Calculate mean reconstruction error for every possible k."""
    return pd.DataFrame(
        [
            {
                "components": count,
                "mean_reconstruction_error": reconstruct(result, count)[1].mean(),
            }
            for count in range(1, len(result.features) + 1)
        ]
    )


def parallel_analysis(
    observed: PCAResult,
    simulations: int,
    percentile: float,
    random_seed: int,
) -> pd.DataFrame:
    """Run deterministic Horn parallel analysis with equivalent standardization."""
    generator = np.random.default_rng(random_seed)
    eigenvalues = np.empty((simulations, len(observed.features)))
    for iteration in range(simulations):
        random_data = generator.normal(size=observed.scaled.shape)
        random_scaled = StandardScaler().fit_transform(random_data)
        eigenvalues[iteration] = PCA(
            n_components=len(observed.features)
        ).fit(random_scaled).explained_variance_
    threshold = np.quantile(eigenvalues, percentile, axis=0)
    observed_values = observed.model.explained_variance_
    return pd.DataFrame(
        {
            "component": [
                f"PC{index + 1}" for index in range(len(observed.features))
            ],
            "observed_eigenvalue": observed_values,
            "simulated_mean_eigenvalue": eigenvalues.mean(axis=0),
            "simulated_percentile_95": threshold,
            "retained": observed_values > threshold,
            "simulations": simulations,
            "random_seed": random_seed,
        }
    )


def components_for_cumulative_variance(
    ratios: np.ndarray, threshold: float
) -> int:
    """Return the first component count reaching a cumulative threshold."""
    return int(np.searchsorted(np.cumsum(ratios), threshold) + 1)


def kaiser_component_count(eigenvalues: np.ndarray) -> int:
    """Count eigenvalues strictly above one."""
    return int(np.sum(eigenvalues > 1))


def loading_congruence(left: np.ndarray, right: np.ndarray) -> float:
    """Calculate cosine congruence between two loading vectors."""
    denominator = np.linalg.norm(left) * np.linalg.norm(right)
    return float(np.dot(left, right) / denominator) if denominator else 0.0


def match_components(
    reference_loadings: np.ndarray,
    comparison_loadings: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Match components with Hungarian assignment on absolute congruence."""
    similarities = np.empty(
        (reference_loadings.shape[1], comparison_loadings.shape[1])
    )
    for reference_index in range(reference_loadings.shape[1]):
        for comparison_index in range(comparison_loadings.shape[1]):
            similarities[reference_index, comparison_index] = abs(
                loading_congruence(
                    reference_loadings[:, reference_index],
                    comparison_loadings[:, comparison_index],
                )
            )
    reference_indices, comparison_indices = linear_sum_assignment(-similarities)
    signs = np.array(
        [
            np.sign(
                loading_congruence(
                    reference_loadings[:, reference],
                    comparison_loadings[:, comparison],
                )
            )
            or 1
            for reference, comparison in zip(
                reference_indices, comparison_indices, strict=True
            )
        ]
    )
    return comparison_indices, signs, similarities[
        reference_indices, comparison_indices
    ]


def align_component_signs(
    reference: np.ndarray, comparison: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Align already-corresponding component signs to a reference."""
    signs = np.array(
        [
            np.sign(loading_congruence(reference[:, index], comparison[:, index]))
            or 1
            for index in range(min(reference.shape[1], comparison.shape[1]))
        ]
    )
    aligned = comparison.copy()
    aligned[:, : len(signs)] *= signs
    return aligned, signs


def bootstrap_stability(
    result: PCAResult,
    iterations: int,
    random_seed: int,
) -> pd.DataFrame:
    """Bootstrap entities and align components by absolute loading similarity."""
    generator = np.random.default_rng(random_seed)
    component_count = len(result.features)
    congruences = [[] for _ in range(component_count)]
    sign_flips = np.zeros(component_count)
    match_counts = np.zeros(component_count)
    for _ in range(iterations):
        indices = generator.integers(
            0, len(result.raw_features), len(result.raw_features)
        )
        sample = result.raw_features.iloc[indices]
        bootstrap = fit_pca_scenario(
            "bootstrap",
            result.identifiers.iloc[indices],
            sample,
            "standard",
            random_seed,
        )
        matches, signs, similarities = match_components(
            result.loadings, bootstrap.loadings
        )
        for reference_index, (matched, sign, similarity) in enumerate(
            zip(matches, signs, similarities, strict=True)
        ):
            congruences[reference_index].append(similarity)
            sign_flips[reference_index] += sign < 0
            match_counts[reference_index] += matched == reference_index
    return pd.DataFrame(
        [
            {
                "component": f"PC{index + 1}",
                "bootstrap_iterations": iterations,
                "median_congruence": np.median(values),
                "percentile_5_congruence": np.quantile(values, 0.05),
                "percentile_95_congruence": np.quantile(values, 0.95),
                "sign_flip_frequency": sign_flips[index] / iterations,
                "component_match_frequency": match_counts[index] / iterations,
                "stable": np.quantile(values, 0.05) >= 0.85,
                "notes": "matched by absolute loading congruence; signs aligned",
            }
            for index, values in enumerate(congruences)
        ]
    )


def validate_same_population(results: list[PCAResult]) -> None:
    """Require identical ordered entity populations across principal scenarios."""
    reference = results[0].identifiers["CodInst"].tolist()
    populations_differ = any(
        result.identifiers["CodInst"].tolist() != reference
        for result in results[1:]
    )
    if populations_differ:
        raise ValueError("principal PCA scenarios do not share the same population")


def scenario_comparison(
    reference: PCAResult,
    comparison: PCAResult,
    recommended_reference: int,
    recommended_comparison: int,
) -> pd.DataFrame:
    """Align common-feature loadings and compare scores and variance."""
    common = [
        feature for feature in reference.features if feature in comparison.features
    ]
    reference_rows = [reference.features.index(feature) for feature in common]
    comparison_rows = [comparison.features.index(feature) for feature in common]
    matches, signs, congruences = match_components(
        reference.loadings[reference_rows],
        comparison.loadings[comparison_rows],
    )
    rows = []
    for reference_component, (matched, sign, congruence) in enumerate(
        zip(matches, signs, congruences, strict=True)
    ):
        score_correlation = np.corrcoef(
            reference.scores[:, reference_component],
            comparison.scores[:, matched] * sign,
        )[0, 1]
        reference_dominant = {
            common[index]
            for index in np.argsort(
                abs(reference.loadings[reference_rows, reference_component])
            )[-3:]
        }
        comparison_dominant = {
            common[index]
            for index in np.argsort(
                abs(comparison.loadings[comparison_rows, matched])
            )[-3:]
        }
        rows.append(
            {
                "reference_scenario": reference.scenario,
                "comparison_scenario": comparison.scenario,
                "reference_component": f"PC{reference_component + 1}",
                "matched_component": f"PC{matched + 1}",
                "loading_congruence": congruence,
                "score_correlation": score_correlation,
                "explained_variance_difference": (
                    comparison.model.explained_variance_ratio_[matched]
                    - reference.model.explained_variance_ratio_[reference_component]
                ),
                "dominant_features_changed": reference_dominant
                != comparison_dominant,
                "stable_interpretation": congruence >= 0.85,
                "notes": (
                    "component count recommendation changed"
                    if recommended_reference != recommended_comparison
                    else "component count recommendation unchanged"
                ),
            }
        )
    return pd.DataFrame(rows)
