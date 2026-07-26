"""Responsible limitations and evidence-based conclusions page."""

from __future__ import annotations

import streamlit as st

from pca_cooperativas.dashboard.content import DISCLAIMER

st.set_page_config(page_title="Limitações e Conclusões", layout="wide")
st.title("Limitações e Conclusões")
st.info(DISCLAIMER)

with st.expander("Limitações", expanded=True):
    st.markdown(
        """
- O PCA é descritivo, não causal; loadings dependem das variáveis selecionadas.
- O sinal dos componentes é arbitrário e scores não representam qualidade.
- Outliers podem alterar os eixos e foram mantidos para sensibilidade.
- O painel institucional é desbalanceado; três cooperativas tiveram ausência
  de relatórios em algum período.
- Treze observações foram consideradas potencialmente influentes.
- Índices prudenciais não participaram do modelo principal.
- Rentabilidade permaneceu na análise de sensibilidade.
- Os resultados referem-se à data-base de dezembro de 2024.
"""
    )

st.subheader("Conclusões centrais")
st.markdown(
    """
- Estrutura de capitalização, porte e depósitos forma a principal dimensão.
- Variações de provisão e capitalização formam uma segunda dimensão.
- Crescimento e intensidade do crédito formam uma terceira dimensão.
- Três componentes resumem **76,41%** da variabilidade das nove features.
"""
)
st.caption(
    "As conclusões são evidências exploratórias, não recomendação financeira, "
    "parecer contábil, avaliação regulatória ou diagnóstico de insolvência."
)
