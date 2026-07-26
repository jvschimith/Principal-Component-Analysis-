"""Individual cooperative exploration without aggregate scoring."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from pca_cooperativas.dashboard.charts import history_chart
from pca_cooperativas.dashboard.data_loader import DashboardDataError, load_app_bundle
from pca_cooperativas.dashboard.filters import filter_cooperatives, ordered_history
from pca_cooperativas.dashboard.formatting import (
    format_currency,
    format_percentage,
)
from pca_cooperativas.dashboard.metrics import (
    interpretation_from_loadings,
    sample_benchmarks,
)

st.set_page_config(page_title="Explorar Cooperativas", layout="wide")
st.title("Explorar Cooperativas")
try:
    bundle = load_app_bundle()
except DashboardDataError as error:
    st.error(str(error))
    st.stop()

profiles = bundle["cooperative_profiles_2024Q4"]
scores = bundle["pca_scores_2024Q4"]
influential = bundle["pca_influential_observations_2024Q4"]
controls = st.columns(3)
name = controls[0].text_input("Nome da instituição")
codinst = controls[1].text_input("CodInst")
uf_options = [""] + sorted(profiles["Uf"].dropna().unique().tolist())
uf = controls[2].selectbox("UF", uf_options)
filtered = filter_cooperatives(profiles, codinst=codinst, name=name, uf=uf)
if filtered.empty:
    st.warning("Nenhuma cooperativa encontrada para os filtros.")
    st.stop()

options = filtered.sort_values("NomeInstituicao")
selected_id = st.selectbox(
    "Cooperativa",
    options["CodInst"].astype(str),
    format_func=lambda value: (
        options.loc[options["CodInst"].astype(str).eq(value), "NomeInstituicao"].iloc[0]
    ),
)
profile = profiles.loc[profiles["CodInst"].astype(str).eq(selected_id)].iloc[0]
score_rows = scores.loc[scores["CodInst"].astype(str).eq(selected_id)]
influence_rows = influential.loc[
    influential["CodInst"].astype(str).eq(selected_id),
    ["influential_observation_flag"],
]
has_pca_score = not score_rows.empty
score = (
    score_rows.iloc[0]
    if has_pca_score
    else pd.Series({"PC1": float("nan"), "PC2": float("nan"), "PC3": float("nan")})
)
flag = bool(influence_rows.iloc[0, 0]) if not influence_rows.empty else False

st.subheader(profile["NomeInstituicao"])
st.caption(f"CodInst {selected_id} · {profile['Municipio']}/{profile['Uf']}")
columns = st.columns(5)
columns[0].metric("Ativo total", format_currency(profile["ativo_total"]))
columns[1].metric(
    "Patrimônio / ativo", format_percentage(profile["patrimonio_sobre_ativo"])
)
columns[2].metric(
    "Depósitos / ativo", format_percentage(profile["depositos_sobre_ativo"])
)
columns[3].metric(
    "Crédito líquido / ativo",
    format_percentage(profile["credito_liquido_sobre_ativo"]),
)
columns[4].metric(
    "Provisão / crédito", format_percentage(profile["provisao_sobre_credito"])
)
st.write(
    f"Crescimento log do ativo: {profile['crescimento_log_ativo_12m']:.3f}; "
    f"crescimento log do crédito: {profile['crescimento_log_credito_12m']:.3f}."
)
if has_pca_score:
    st.write(
        f"PC1 {score['PC1']:.3f} · PC2 {score['PC2']:.3f} · "
        f"PC3 {score['PC3']:.3f} · observação influente: "
        f"{'sim' if flag else 'não'}."
    )
else:
    st.info("Cooperativa observável, mas ausente da matriz complete case do PCA.")

with st.expander("Interpretação descritiva dos scores", expanded=True):
    main_loadings = bundle["pca_loadings_2024Q4"].query(
        "scenario == 'main_standard'"
    )
    if has_pca_score:
        for statement in interpretation_from_loadings(score, main_loadings):
            st.write(statement)
    else:
        st.write("Não há scores a interpretar para esta cooperativa.")

history = ordered_history(bundle["cooperative_history_2022_2024"], selected_id)
stock_columns = [
    "ativo_total",
    "patrimonio_liquido",
    "depositos_total",
    "carteira_credito_bruta",
    "carteira_credito_liquida",
]
ratio_columns = [
    "provisao_sobre_credito",
    "patrimonio_sobre_ativo",
    "credito_liquido_sobre_ativo",
]
st.plotly_chart(history_chart(history, stock_columns), use_container_width=True)
st.plotly_chart(history_chart(history, ratio_columns), use_container_width=True)

benchmarked = sample_benchmarks(profiles, tuple(ratio_columns)).copy()
values = (
    profile[ratio_columns]
    .rename("cooperativa")
    .rename_axis("feature")
    .reset_index()
)
comparison = benchmarked.merge(values, on="feature")
st.plotly_chart(
    px.bar(
        comparison.melt(id_vars="feature", var_name="referência", value_name="valor"),
        x="feature",
        y="valor",
        color="referência",
        barmode="group",
        title="Cooperativa e distribuição da amostra",
    ),
    use_container_width=True,
)
