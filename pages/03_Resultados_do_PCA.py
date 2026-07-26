"""Interactive PCA outputs page consuming precomputed artifacts."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from pca_cooperativas.dashboard.charts import (
    biplot,
    explained_variance_chart,
    loadings_heatmap,
    prepare_biplot_vectors,
    prepare_score_scatter,
    score_scatter,
    vector_scale,
)
from pca_cooperativas.dashboard.data_loader import DashboardDataError, load_app_bundle
from pca_cooperativas.dashboard.filters import available_components

st.set_page_config(page_title="Resultados do PCA", layout="wide")
st.title("Resultados do PCA")
try:
    bundle = load_app_bundle()
except DashboardDataError as error:
    st.error(str(error))
    st.stop()

loadings = bundle["pca_loadings_2024Q4"]
variance = bundle["pca_explained_variance_2024Q4"]
scores = bundle["pca_scores_2024Q4"]
influential = bundle["pca_influential_observations_2024Q4"]
scenarios = variance["scenario"].drop_duplicates().tolist()

controls = st.columns(5)
scenario = controls[0].selectbox("Cenário", scenarios)
components = available_components(scores.columns.tolist())
x_axis = controls[1].selectbox("Eixo X", components, index=0)
y_axis = controls[2].selectbox("Eixo Y", components, index=1)
shown = controls[3].slider("Componentes exibidos", 2, len(components), 3)
threshold = controls[4].slider("Loading mínimo", 0.0, 1.0, 0.30, 0.05)

scenario_variance = variance.query("scenario == @scenario").head(shown)
scenario_loadings = loadings.query("scenario == @scenario")
left, right = st.columns(2)
left.plotly_chart(explained_variance_chart(scenario_variance), use_container_width=True)
right.plotly_chart(loadings_heatmap(scenario_loadings), use_container_width=True)
st.plotly_chart(
    px.line(
        scenario_variance,
        x="component",
        y="eigenvalue",
        markers=True,
        title="Scree plot dos autovalores",
    ),
    use_container_width=True,
)

parallel = bundle.get("pca_parallel_analysis_2024Q4")
if parallel is not None:
    parallel_figure = px.line(
        parallel,
        x="component",
        y=["observed_eigenvalue", "simulated_percentile_95"],
        markers=True,
        title="Análise paralela",
    )
    st.plotly_chart(parallel_figure, use_container_width=True)

show_influential = st.checkbox("Destacar observações influentes", value=True)
highlight = st.selectbox(
    "Destacar uma cooperativa",
    [""] + scores.sort_values("NomeInstituicao")["CodInst"].astype(str).tolist(),
)
scatter_data = prepare_score_scatter(
    scores, x_axis, y_axis, influential if show_influential else None
)
if scenario != "main_standard":
    st.info(
        "Os scores individuais publicados pertencem ao cenário main_standard. "
        "A escolha de cenário acima altera variância e loadings; diferenças de "
        "scores são apresentadas na página Sensibilidade."
    )
st.plotly_chart(
    score_scatter(scatter_data, x_axis, y_axis, highlight or None),
    use_container_width=True,
)

show_vectors = st.checkbox("Exibir vetores das features no biplot", value=True)
if show_vectors and scenario == "main_standard":
    scale = vector_scale(scores, x_axis, y_axis)
    vectors = prepare_biplot_vectors(
        scenario_loadings, x_axis, y_axis, threshold, scale
    )
    st.plotly_chart(
        biplot(scatter_data, vectors, x_axis, y_axis), use_container_width=True
    )
    st.caption(f"Vetores de loadings reescalados por fator {scale:.2f}.")

component = st.selectbox("Contribuições do componente", components[:shown])
contributions = scenario_loadings.query("component == @component")
st.plotly_chart(
    px.bar(
        contributions.sort_values("feature_contribution", ascending=False),
        x="feature",
        y="feature_contribution",
    ),
    use_container_width=True,
)

with st.expander("Tabelas de loadings e interpretações"):
    visible = scenario_loadings.query("absolute_loading >= @threshold")
    st.dataframe(visible, use_container_width=True)
    st.dataframe(bundle["pca_component_interpretation_2024Q4"])
    st.download_button(
        "Baixar loadings",
        visible.to_csv(index=False).encode(),
        "pca_loadings_filtered.csv",
        "text/csv",
    )
with st.expander("Downloads públicos"):
    for label, frame, filename in (
        ("Scores", scores, "pca_scores.csv"),
        ("Variância explicada", variance, "pca_explained_variance.csv"),
    ):
        st.download_button(
            f"Baixar {label}",
            frame.to_csv(index=False).encode(),
            filename,
            "text/csv",
        )
