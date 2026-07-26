"""Data lineage and methods page."""

from __future__ import annotations

import streamlit as st

from pca_cooperativas.dashboard.content import feature_dictionary
from pca_cooperativas.dashboard.data_loader import DashboardDataError, load_app_bundle
from pca_cooperativas.dashboard.metrics import population_by_quarter

st.set_page_config(page_title="Dados e Metodologia", layout="wide")
st.title("Dados e Metodologia")
try:
    bundle = load_app_bundle()
except DashboardDataError as error:
    st.error(str(error))
    st.stop()

manifest = bundle["manifest"]
st.markdown(
    "**IFData → classificação institucional → cooperativas singulares → contas "
    "contábeis → painel trimestral → indicadores → padronização → PCA**"
)
st.info(
    f"O painel completo tem {manifest['source_panel_rows']:,} linhas; o app "
    f"inclui {manifest['app_history_rows']:,} linhas das "
    f"{manifest['included_institution_count']} cooperativas observáveis em "
    "2024Q4. O filtro não se restringe às 751 complete cases do PCA e não "
    "balanceia artificialmente as séries."
)
population = population_by_quarter(bundle["cooperative_history_2022_2024"])
st.plotly_chart(
    {
        "data": [
            {
                "type": "scatter",
                "x": population["AnoMes"],
                "y": population["cooperatives"],
            }
        ],
        "layout": {"title": "População observável por trimestre"},
    },
    use_container_width=True,
)

st.subheader("Dicionário das features")
dictionary = feature_dictionary()
st.dataframe(dictionary, hide_index=True, use_container_width=True)
st.download_button(
    "Baixar tabela compacta das features",
    dictionary.to_csv(index=False).encode(),
    "feature_dictionary.csv",
    "text/csv",
)

with st.expander("Contas e reconciliação"):
    st.markdown(
        """
- 78182: ativo total; 78186: patrimônio líquido; 78287: depósitos.
- 78191: crédito bruto; 78192: provisão contábil negativa; 78193: crédito líquido.
- Reconciliação: `78191 + 78192 = 78193`.
- Provisão econômica: `-provisão contábil / crédito bruto`, somente com sinal válido.
"""
    )
with st.expander("Painel, missing e outliers"):
    st.markdown(
        """
O painel é desbalanceado: presença em um trimestre não presume continuidade.
A matriz PCA usa complete case, sem imputação. Zeros válidos são preservados.
Outliers são mantidos no cenário principal; RobustScaler e winsorização
previamente produzida são apenas análises de sensibilidade.
"""
    )
with st.expander("Auditoria da população do app"):
    audit = bundle["app_data_population_audit"]
    st.dataframe(audit, use_container_width=True)
    st.download_button(
        "Baixar auditoria populacional",
        audit.to_csv(index=False).encode(),
        "app_data_population_audit.csv",
        "text/csv",
    )
with st.expander("Cenários de pré-processamento"):
    st.markdown(
        "`main_standard`, `robust_sensitivity`, `winsorized_sensitivity`, "
        "`reduced_without_deposits` e `reduced_without_equity`."
    )
