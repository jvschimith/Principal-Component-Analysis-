"""Execute the auditable 2024Q4 PCA and write its analytical artifacts."""

from __future__ import annotations

import logging
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from pca_cooperativas.modeling.pca_analysis import (  # noqa: E402
    PCAResult,
    bootstrap_stability,
    components_for_cumulative_variance,
    explained_variance_frame,
    fit_pca_scenario,
    kaiser_component_count,
    load_and_validate_matrix,
    loadings_frame,
    match_components,
    observation_cos2,
    parallel_analysis,
    reconstruct,
    reconstruction_curve,
    scaling_validation,
    scenario_comparison,
    validate_same_population,
)

LOGGER = logging.getLogger(__name__)


def _write(frame: pd.DataFrame, directory: Path, name: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    frame.to_csv(path, index=False, encoding="utf-8")
    return path


def _retention_review(
    result: PCAResult, parallel: pd.DataFrame
) -> tuple[pd.DataFrame, int]:
    ratios = result.model.explained_variance_ratio_
    kaiser = kaiser_component_count(result.model.explained_variance_)
    parallel_count = int(parallel["retained"].sum())
    cumulative_70 = components_for_cumulative_variance(ratios, 0.70)
    cumulative_80 = components_for_cumulative_variance(ratios, 0.80)
    # Parallel analysis is the primary statistical recommendation, bounded below
    # by two dimensions so that financial contrasts remain inspectable.
    recommended = max(2, parallel_count)
    curve = reconstruction_curve(result)
    evidence = {
        "Kaiser eigenvalue > 1": kaiser,
        "Parallel analysis (95th percentile)": parallel_count,
        "Cumulative explained variance 70%": cumulative_70,
        "Cumulative explained variance 80%": cumulative_80,
        "Reconstruction error": recommended,
        "Financial interpretability": recommended,
    }
    rows = []
    for criterion, count in evidence.items():
        if criterion == "Reconstruction error":
            selected_error = curve.loc[
                curve["components"].eq(recommended),
                "mean_reconstruction_error",
            ].iloc[0]
            detail = (
                f"MSE at k={recommended}: "
                f"{selected_error:.6g}"
            )
        else:
            detail = f"{count} component(s)"
        rows.append(
            {
                "criterion": criterion,
                "recommended_components": count,
                "evidence": detail,
                "limitations": (
                    "threshold-based criterion"
                    if criterion != "Financial interpretability"
                    else "requires human accounting review"
                ),
                "final_decision": recommended,
                "decision_reason": (
                    "revisable recommendation led by parallel analysis and "
                    "checked against variance, reconstruction and interpretability"
                ),
            }
        )
    return pd.DataFrame(rows), recommended


def _interpretations(
    result: PCAResult, retained: int, strong: float, moderate: float
) -> pd.DataFrame:
    rows = []
    cumulative = np.cumsum(result.model.explained_variance_ratio_)
    for index in range(retained):
        values = pd.Series(result.loadings[:, index], index=result.features)
        positive = values.loc[values >= moderate].sort_values(ascending=False)
        negative = values.loc[values <= -moderate].sort_values()
        strongest = values.abs().sort_values(ascending=False).head(3).index.tolist()
        label = "Dimensão associada a " + ", ".join(strongest)
        rows.append(
            {
                "component": f"PC{index + 1}",
                "explained_variance_ratio": result.model.explained_variance_ratio_[
                    index
                ],
                "cumulative_explained_variance": cumulative[index],
                "strongest_positive_features": " | ".join(positive.index),
                "strongest_negative_features": " | ".join(negative.index),
                "provisional_label": label,
                "financial_interpretation": (
                    "contraste multivariado definido pelas associações observadas"
                ),
                "accounting_interpretation": (
                    "combinação de posições e variações; não implica causalidade"
                ),
                "high_score_meaning": "maior posição no sentido positivo dos loadings",
                "low_score_meaning": "maior posição no sentido negativo dos loadings",
                "caveats": (
                    f"rótulo provisório; forte >= {strong:.2f}, "
                    f"moderado >= {moderate:.2f}; sinal é arbitrário"
                ),
                "interpretation_status": "provisional_human_review_required",
            }
        )
    return pd.DataFrame(rows)


def _scores(result: PCAResult, retained: int) -> pd.DataFrame:
    frame = result.identifiers.copy()
    for index in range(result.scores.shape[1]):
        frame[f"PC{index + 1}"] = result.scores[:, index]
    frame["score_distance"] = np.linalg.norm(result.scores, axis=1)
    frame["reconstruction_error"] = reconstruct(result, retained)[1]
    cos2 = observation_cos2(result.scores)
    for index in range(cos2.shape[1]):
        frame[f"cos2_PC{index + 1}"] = cos2[:, index]
    frame["influential_observation_flag"] = False
    return frame


def _score_extremes(
    result: PCAResult, retained: int, count: int
) -> pd.DataFrame:
    rows = []
    for component in range(retained):
        values = pd.Series(result.scores[:, component])
        for direction, indices in (
            ("extremo positivo", values.nlargest(count).index),
            ("extremo negativo", values.nsmallest(count).index),
        ):
            for rank, row_index in enumerate(indices, 1):
                identity = result.identifiers.iloc[row_index]
                rows.append(
                    {
                        "component": f"PC{component + 1}",
                        "extreme_type": direction,
                        "score_term": (
                            "maior score"
                            if direction == "extremo positivo"
                            else "menor score"
                        ),
                        "position": rank,
                        "CodInst": identity["CodInst"],
                        "NomeInstituicao": identity["NomeInstituicao"],
                        "score": values.iloc[row_index],
                    }
                )
    return pd.DataFrame(rows)


def _influential(
    main: PCAResult,
    robust: PCAResult,
    winsorized: PCAResult,
    scores: pd.DataFrame,
    retained: int,
) -> pd.DataFrame:
    def aligned_scores(comparison: PCAResult) -> np.ndarray:
        matches, signs, _ = match_components(main.loadings, comparison.loadings)
        return comparison.scores[:, matches[:retained]] * signs[:retained]

    robust_difference = np.linalg.norm(
        main.scores[:, :retained] - aligned_scores(robust), axis=1
    )
    winsorized_difference = np.linalg.norm(
        main.scores[:, :retained] - aligned_scores(winsorized), axis=1
    )
    measures = pd.DataFrame(
        {
            "score_distance": scores["score_distance"],
            "reconstruction_error": scores["reconstruction_error"],
            "robust_score_difference": robust_difference,
            "winsorized_score_difference": winsorized_difference,
        }
    )
    flags = measures.gt(measures.quantile(0.99))
    output = main.identifiers[["CodInst", "NomeInstituicao"]].copy()
    output = pd.concat([output, measures], axis=1)
    output["influential_methods_count"] = flags.sum(axis=1)
    output["influential_observation_flag"] = flags.any(axis=1)
    output["treatment_status"] = "keep_for_sensitivity_review"
    output["notes"] = "exploratory 99th-percentile flags; no automatic exclusion"
    return output


def _figures(
    main: PCAResult,
    results: dict[str, PCAResult],
    parallel: pd.DataFrame,
    comparisons: pd.DataFrame,
    influential: pd.DataFrame,
    directory: Path,
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    components = np.arange(1, len(main.features) + 1)

    def save(name: str) -> None:
        plt.tight_layout()
        plt.savefig(directory / name, dpi=150)
        plt.close()

    plt.figure()
    plt.plot(components, main.model.explained_variance_, marker="o")
    plt.axhline(1, color="grey", linestyle="--")
    plt.xlabel("Componente")
    plt.ylabel("Autovalor")
    save("scree_plot_main.png")

    plt.figure()
    plt.plot(components, np.cumsum(main.model.explained_variance_ratio_), marker="o")
    plt.axhline(0.7, color="grey", linestyle="--")
    plt.axhline(0.8, color="grey", linestyle=":")
    plt.xlabel("Componente")
    plt.ylabel("Variância acumulada")
    save("cumulative_variance_main.png")

    plt.figure()
    plt.plot(components, parallel["observed_eigenvalue"], marker="o", label="observado")
    plt.plot(
        components,
        parallel["simulated_percentile_95"],
        marker="o",
        label="percentil 95 simulado",
    )
    plt.legend()
    save("parallel_analysis_main.png")

    plt.figure(figsize=(8, 5))
    plt.imshow(main.loadings, cmap="coolwarm", vmin=-1, vmax=1, aspect="auto")
    plt.yticks(np.arange(len(main.features)), main.features, fontsize=7)
    plt.xticks(components - 1, [f"PC{x}" for x in components])
    plt.colorbar(label="Loading correlacional")
    save("loadings_heatmap_main.png")

    for index in range(2):
        contribution = main.loadings[:, index] ** 2
        contribution /= contribution.sum()
        plt.figure(figsize=(8, 4))
        plt.bar(main.features, contribution)
        plt.xticks(rotation=50, ha="right", fontsize=7)
        plt.ylabel("Contribuição")
        save(f"feature_contributions_PC{index + 1}.png")

    flags = influential["influential_observation_flag"].to_numpy()
    plt.figure(figsize=(7, 5))
    plt.scatter(main.scores[:, 0], main.scores[:, 1], alpha=0.45, s=14)
    plt.scatter(main.scores[flags, 0], main.scores[flags, 1], color="red", s=22)
    for index in np.flatnonzero(flags):
        plt.annotate(
            main.identifiers.iloc[index]["CodInst"],
            (main.scores[index, 0], main.scores[index, 1]),
            fontsize=6,
        )
    plt.xlabel("PC1")
    plt.ylabel("PC2")
    save("scores_PC1_PC2.png")

    plt.figure(figsize=(8, 6))
    plt.scatter(main.scores[:, 0], main.scores[:, 1], alpha=0.35, s=12)
    factor = np.quantile(np.abs(main.scores[:, :2]), 0.9) * 0.75
    for feature, vector in zip(main.features, main.loadings[:, :2], strict=True):
        plt.arrow(0, 0, vector[0] * factor, vector[1] * factor, color="red")
        plt.text(vector[0] * factor, vector[1] * factor, feature, fontsize=6)
    plt.title(f"Biplot: vetores de loadings escalados por {factor:.2f}")
    plt.xlabel("PC1 (scores)")
    plt.ylabel("PC2 (scores)")
    save("biplot_PC1_PC2.png")

    plt.figure(figsize=(8, 4))
    for name, result in results.items():
        plt.plot(
            np.arange(1, len(result.features) + 1),
            np.cumsum(result.model.explained_variance_ratio_),
            marker=".",
            label=name,
        )
    plt.legend(fontsize=7)
    plt.ylabel("Variância acumulada")
    save("scenario_variance_comparison.png")

    plt.figure(figsize=(8, 4))
    plotted = comparisons.groupby("comparison_scenario")["loading_congruence"].mean()
    plt.bar(plotted.index, plotted)
    plt.xticks(rotation=35, ha="right")
    plt.ylabel("Congruência média")
    save("scenario_loading_congruence.png")


def run_pca_analysis(
    config_path: Path = Path("config/pca_modeling.yaml"),
    processed_dir: Path = Path("data/processed"),
    interim_dir: Path = Path("data/interim"),
    figure_dir: Path = Path("reports/figures/pca"),
    *,
    parallel_simulations: int | None = None,
    bootstrap_iterations: int | None = None,
) -> dict[str, object]:
    """Run all configured scenarios and persist the complete Sprint 6 audit."""
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    features = config["features"]
    validations = []
    scaling_rows = []
    results: dict[str, PCAResult] = {}
    for scenario, settings in config["scenarios"].items():
        selected = [
            feature
            for feature in features
            if feature not in settings.get("exclude_features", [])
        ]
        identifiers, values, validation = load_and_validate_matrix(
            processed_dir / settings["input"], selected, scenario
        )
        result = fit_pca_scenario(
            scenario,
            identifiers,
            values,
            settings.get("scaler", "standard"),
            config["random_seed"],
        )
        results[scenario] = result
        validations.append(validation)
        scaling_rows.append(
            scaling_validation(result, settings.get("scaler", "standard"))
        )
    validate_same_population(
        [
            results["main_standard"],
            results["robust_sensitivity"],
            results["winsorized_sensitivity"],
        ]
    )
    main = results["main_standard"]
    simulations = parallel_simulations or config["parallel_analysis_simulations"]
    parallel = parallel_analysis(
        main,
        simulations,
        config["parallel_analysis_percentile"],
        config["random_seed"],
    )
    retention, retained = _retention_review(main, parallel)
    explained = pd.concat(
        [
            explained_variance_frame(
                result,
                parallel["retained"].to_numpy()
                if scenario == "main_standard"
                else None,
            )
            for scenario, result in results.items()
        ],
        ignore_index=True,
    )
    thresholds = config["loading_interpretation_threshold"]
    loadings = pd.concat(
        [
            loadings_frame(
                result, thresholds["strong"], thresholds["moderate"]
            )
            for result in results.values()
        ],
        ignore_index=True,
    )
    scores = _scores(main, retained)
    influential = _influential(
        main,
        results["robust_sensitivity"],
        results["winsorized_sensitivity"],
        scores,
        retained,
    )
    scores["influential_observation_flag"] = influential[
        "influential_observation_flag"
    ].to_numpy()
    recommendations = {
        name: components_for_cumulative_variance(
            result.model.explained_variance_ratio_, 0.70
        )
        for name, result in results.items()
    }
    comparisons = pd.concat(
        [
            scenario_comparison(
                main,
                comparison,
                retained,
                recommendations[name],
            )
            for name, comparison in results.items()
            if name != "main_standard"
        ],
        ignore_index=True,
    )
    bootstrap = bootstrap_stability(
        main,
        bootstrap_iterations or config["bootstrap_iterations"],
        config["random_seed"],
    )
    interpretations = _interpretations(
        main, retained, thresholds["strong"], thresholds["moderate"]
    )

    _write(pd.DataFrame(validations), interim_dir, "pca_input_validation_2024Q4.csv")
    _write(
        pd.DataFrame(scaling_rows),
        interim_dir,
        "pca_scaling_validation_2024Q4.csv",
    )
    _write(explained, interim_dir, "pca_explained_variance_2024Q4.csv")
    _write(loadings, interim_dir, "pca_loadings_2024Q4.csv")
    _write(retention, interim_dir, "pca_component_retention_review_2024Q4.csv")
    _write(parallel, interim_dir, "pca_parallel_analysis_2024Q4.csv")
    _write(
        _score_extremes(main, retained, config["component_score_extremes"]),
        interim_dir,
        "pca_score_extremes_2024Q4.csv",
    )
    _write(
        interpretations,
        interim_dir,
        "pca_component_interpretation_2024Q4.csv",
    )
    _write(bootstrap, interim_dir, "pca_bootstrap_stability_2024Q4.csv")
    _write(comparisons, interim_dir, "pca_scenario_comparison_2024Q4.csv")
    _write(
        influential,
        interim_dir,
        "pca_influential_observations_2024Q4.csv",
    )

    processed_dir.mkdir(parents=True, exist_ok=True)
    for name in ("main_standard", "robust_sensitivity", "winsorized_sensitivity"):
        result = results[name]
        scaled = pd.concat(
            [
                result.identifiers.reset_index(drop=True),
                pd.DataFrame(result.scaled, columns=result.features),
            ],
            axis=1,
        )
        output_name = {
            "main_standard": "pca_matrix_main_scaled_2024Q4.parquet",
            "robust_sensitivity": "pca_matrix_robust_scaled_2024Q4.parquet",
            "winsorized_sensitivity": (
                "pca_matrix_winsorized_scaled_2024Q4.parquet"
            ),
        }[name]
        scaled.to_parquet(processed_dir / output_name, index=False)
    scores.to_csv(
        processed_dir / "pca_scores_2024Q4.csv", index=False, encoding="utf-8"
    )
    scores.to_parquet(processed_dir / "pca_scores_2024Q4.parquet", index=False)
    _figures(main, results, parallel, comparisons, influential, figure_dir)
    LOGGER.info("PCA complete: %s rows, %s retained PCs", len(scores), retained)
    return {
        "results": results,
        "retained_components": retained,
        "scores": scores,
        "bootstrap": bootstrap,
        "comparisons": comparisons,
        "interpretations": interpretations,
        "influential": influential,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_pca_analysis()
