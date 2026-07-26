"""Project overview page."""

from __future__ import annotations

import streamlit as st

from pca_cooperativas.dashboard.content import DISCLAIMER, PROVISIONAL_COMPONENTS
from pca_cooperativas.dashboard.data_loader import DashboardDataError, load_app_bundle

st.set_page_config(page_title="Visão Geral", layout="wide")
st.title("Visão Geral")
try:
    bundle = load_app_bundle()
except DashboardDataError as error:
    st.error(str(error))
    st.stop()

manifest = bundle["manifest"]
main = bundle["pca_explained_variance_2024Q4"].query(
    "scenario == 'main_standard'"
)
st.info(DISCLAIMER)
columns = st.columns(4)
columns[0].metric("Data-base", manifest["reference_date"])
columns[1].metric("Cooperativas observáveis", manifest["observable_cooperatives"])
columns[2].metric("Amostra PCA", manifest["cooperatives_in_pca"])
variance_three = main.iloc[2].cumulative_explained_variance
columns[3].metric("Variância em 3 PCs", f"{variance_three:.2%}")

st.markdown(
    "O PCA reduz nove features financeiras a eixos que sintetizam associações "
    "na amostra. Um componente é uma combinação estatística, não uma entidade "
    "contábil e não uma nota de qualidade."
)
for component, interpretation in PROVISIONAL_COMPONENTS.items():
    st.write(f"**{component} — interpretação provisória:** {interpretation}")
