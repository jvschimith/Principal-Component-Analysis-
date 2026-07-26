"""Plotly chart preparation and rendering helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def prepare_score_scatter(
    scores: pd.DataFrame,
    x_component: str,
    y_component: str,
    influential: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Prepare score coordinates and optional influence flags by official ID."""
    columns = ["CodInst", "NomeInstituicao", x_component, y_component]
    output = scores[columns].copy()
    if influential is None:
        output["influential_observation_flag"] = False
    else:
        flags = influential[["CodInst", "influential_observation_flag"]].copy()
        flags["CodInst"] = flags["CodInst"].astype(str)
        output["CodInst"] = output["CodInst"].astype(str)
        output = output.merge(flags, on="CodInst", how="left", validate="one_to_one")
        output["influential_observation_flag"] = output[
            "influential_observation_flag"
        ].fillna(False)
    return output


def score_scatter(
    frame: pd.DataFrame,
    x_component: str,
    y_component: str,
    highlight_codinst: str | None = None,
) -> go.Figure:
    """Build a legible interactive score scatter without mass labels."""
    figure = px.scatter(
        frame,
        x=x_component,
        y=y_component,
        color="influential_observation_flag",
        hover_data=["NomeInstituicao", "CodInst"],
        labels={"influential_observation_flag": "Observação influente"},
    )
    if highlight_codinst:
        selected = frame.loc[frame["CodInst"].astype(str).eq(str(highlight_codinst))]
        if not selected.empty:
            figure.add_trace(
                go.Scatter(
                    x=selected[x_component],
                    y=selected[y_component],
                    mode="markers+text",
                    text=selected["NomeInstituicao"],
                    textposition="top center",
                    marker={"size": 14, "symbol": "diamond", "color": "#E45756"},
                    name="Cooperativa destacada",
                )
            )
    return figure


def prepare_biplot_vectors(
    loadings: pd.DataFrame,
    x_component: str,
    y_component: str,
    minimum_loading: float,
    scale_factor: float,
) -> pd.DataFrame:
    """Pivot correlational loadings into explicitly scaled biplot vectors."""
    selected = loadings.loc[
        loadings["component"].isin([x_component, y_component])
    ]
    pivoted = selected.pivot(index="feature", columns="component", values="loading")
    pivoted = pivoted.dropna(subset=[x_component, y_component]).reset_index()
    magnitude = pivoted[[x_component, y_component]].abs().max(axis=1)
    pivoted = pivoted.loc[magnitude.ge(minimum_loading)].copy()
    pivoted[f"{x_component}_scaled"] = pivoted[x_component] * scale_factor
    pivoted[f"{y_component}_scaled"] = pivoted[y_component] * scale_factor
    return pivoted


def biplot(
    scatter: pd.DataFrame,
    vectors: pd.DataFrame,
    x_component: str,
    y_component: str,
) -> go.Figure:
    """Combine scores and scaled feature vectors on one documented figure."""
    figure = score_scatter(scatter, x_component, y_component)
    for row in vectors.itertuples(index=False):
        x_end = getattr(row, f"{x_component}_scaled")
        y_end = getattr(row, f"{y_component}_scaled")
        figure.add_annotation(
            x=x_end,
            y=y_end,
            ax=0,
            ay=0,
            axref="x",
            ayref="y",
            showarrow=True,
            arrowhead=2,
            text=row.feature,
        )
    figure.update_layout(
        title="Biplot — vetores são reescalados e não compartilham a escala dos scores"
    )
    return figure


def explained_variance_chart(frame: pd.DataFrame) -> go.Figure:
    """Plot explained and cumulative variance."""
    figure = go.Figure()
    figure.add_bar(
        x=frame["component"],
        y=frame["explained_variance_ratio"],
        name="Variância individual",
    )
    figure.add_scatter(
        x=frame["component"],
        y=frame["cumulative_explained_variance"],
        name="Variância acumulada",
        mode="lines+markers",
    )
    figure.update_yaxes(tickformat=".0%")
    return figure


def loadings_heatmap(frame: pd.DataFrame) -> go.Figure:
    """Render a component-by-feature correlational loading heatmap."""
    pivoted = frame.pivot(index="feature", columns="component", values="loading")
    return px.imshow(
        pivoted,
        zmin=-1,
        zmax=1,
        color_continuous_scale="RdBu_r",
        aspect="auto",
        labels={"color": "Loading"},
    )


def history_chart(history: pd.DataFrame, columns: list[str]) -> go.Figure:
    """Plot selected quarterly series in chronological order."""
    melted = history.melt(
        id_vars=["AnoMes"], value_vars=columns, var_name="indicador", value_name="valor"
    )
    return px.line(melted, x="AnoMes", y="valor", color="indicador", markers=True)


def vector_scale(scores: pd.DataFrame, x: str, y: str) -> float:
    """Derive a readable biplot vector scale from score dispersion."""
    values = np.abs(scores[[x, y]].to_numpy())
    return float(np.quantile(values, 0.90) * 0.75)
