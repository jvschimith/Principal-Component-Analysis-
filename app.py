"""Landing page for the artifact-only cooperative PCA dashboard."""

from __future__ import annotations

import streamlit as st

from pca_cooperativas.dashboard.content import (
    DISCLAIMER,
    PROVISIONAL_COMPONENTS,
)
from pca_cooperativas.dashboard.data_loader import (
    DashboardDataError,
    load_app_bundle,
)

st.set_page_config(
    page_title="PCA das Cooperativas de Crédito",
    page_icon="📊",
    layout="wide",
)

try:
    data = load_app_bundle()
except DashboardDataError as error:
    st.error(str(error))
    st.info(
        "Execute `.venv/bin/python -m "
        "pca_cooperativas.dashboard.generate_app_data`."
    )
    st.stop()

manifest = data["manifest"]
variance = data["pca_explained_variance_2024Q4"]
main_variance = variance.loc[variance["scenario"].eq("main_standard")]

st.title("PCA das cooperativas de crédito brasileiras")
st.subheader(
    "Como porte, estrutura de capital, depósitos, crédito e suas mudanças "
    "diferenciam as cooperativas singulares em dezembro de 2024?"
)
st.info(DISCLAIMER)

columns = st.columns(5)
columns[0].metric("Período", "2022–2024")
columns[1].metric("Observáveis em 2024Q4", manifest["observable_cooperatives"])
columns[2].metric("Incluídas no PCA", manifest["cooperatives_in_pca"])
columns[3].metric("Features", len(manifest["features"]))
columns[4].metric("Componentes retidos", manifest["retained_components"])
st.metric(
    "Variância acumulada em três componentes",
    f"{main_variance.iloc[2]['cumulative_explained_variance']:.2%}",
)

st.markdown(
    """
O PCA resume variáveis correlacionadas em eixos ortogonais. Cada componente é
uma combinação das features e representa uma direção de variação na amostra.
Ele foi usado para tornar visíveis estruturas financeiras multivariadas que
seriam difíceis de observar variável por variável. Os scores são coordenadas
nesses eixos — não notas, avaliações regulatórias ou medidas de desempenho.
"""
)
with st.expander("População do histórico do aplicativo"):
    st.write(
        f"O painel processado contém {manifest['source_panel_rows']:,} linhas. "
        f"O histórico compacto contém {manifest['app_history_rows']:,} linhas "
        "das 753 cooperativas com perfil observável em 2024Q4. Ele não é "
        "limitado às 751 complete cases do PCA e preserva séries incompletas. "
        f"As {manifest['excluded_rows']:,} linhas restantes continuam no "
        "painel processado e são documentadas na auditoria populacional."
    )

st.subheader("Resumo dos componentes — interpretações provisórias")
for component, label in PROVISIONAL_COMPONENTS.items():
    st.markdown(f"- **{component}:** {label}.")

st.caption(
    "Use o menu lateral para consultar dados, metodologia, resultados, "
    "cooperativas, sensibilidade e limitações."
)
