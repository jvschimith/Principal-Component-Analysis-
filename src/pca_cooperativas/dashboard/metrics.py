"""Stable derived tables and loading-based educational interpretations."""

from __future__ import annotations

import pandas as pd
import streamlit as st


@st.cache_data(show_spinner=False)
def population_by_quarter(history: pd.DataFrame) -> pd.DataFrame:
    """Count distinct observable cooperatives in each quarter."""
    return (
        history.groupby("AnoMes", as_index=False)["CodInst"]
        .nunique()
        .rename(columns={"CodInst": "cooperatives"})
        .sort_values("AnoMes")
    )


@st.cache_data(show_spinner=False)
def sample_benchmarks(
    profiles: pd.DataFrame, features: tuple[str, ...]
) -> pd.DataFrame:
    """Return quartile references for compact cooperative comparisons."""
    stats = profiles[list(features)].quantile([0.25, 0.5, 0.75]).T
    stats.columns = ["percentile_25", "median", "percentile_75"]
    return stats.reset_index(names="feature")


def interpretation_from_loadings(
    scores: pd.Series,
    loadings: pd.DataFrame,
    components: tuple[str, ...] = ("PC1", "PC2", "PC3"),
) -> list[str]:
    """Describe score direction from observed loadings without value judgements."""
    statements = []
    for component in components:
        component_loadings = loadings.loc[
            loadings["component"].eq(component)
        ].nlargest(2, "absolute_loading")
        positive = component_loadings.loc[
            component_loadings["loading"].gt(0), "feature"
        ]
        negative = component_loadings.loc[
            component_loadings["loading"].lt(0), "feature"
        ]
        direction = "positivo" if float(scores[component]) >= 0 else "negativo"
        statements.append(
            f"{component}: posição no sentido {direction} do eixo. "
            f"Associações positivas: {', '.join(positive) or 'nenhuma dominante'}; "
            f"associações negativas: {', '.join(negative) or 'nenhuma dominante'}. "
            "A posição é descritiva e não causal."
        )
    return statements
