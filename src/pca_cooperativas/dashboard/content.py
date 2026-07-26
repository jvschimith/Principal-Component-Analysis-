"""Shared educational copy and the public feature dictionary."""

from __future__ import annotations

import pandas as pd
import streamlit as st

DISCLAIMER = (
    "Esta aplicação apresenta uma análise exploratória e educacional. "
    "Os componentes principais não representam classificação de risco, "
    "recomendação financeira ou avaliação de qualidade das instituições."
)

PROVISIONAL_COMPONENTS = {
    "PC1": "Estrutura de capitalização, porte e depósitos",
    "PC2": "Pressão de risco e recomposição patrimonial",
    "PC3": "Expansão e intensidade da carteira de crédito",
}


@st.cache_data(show_spinner=False)
def feature_dictionary() -> pd.DataFrame:
    """Return definitions for the nine features used in the main PCA."""
    rows = [
        ("log_ativo_total", "porte", "log1p(ativo)", "porte atual", "log", "escala"),
        (
            "crescimento_log_ativo_12m",
            "crescimento",
            "log1p(ativo_t)-log1p(ativo_t-4)",
            "mudança do porte",
            "log",
            "exige dois saldos",
        ),
        (
            "crescimento_log_credito_12m",
            "crescimento",
            "log1p(crédito_t)-log1p(crédito_t-4)",
            "expansão do crédito",
            "log",
            "exige dois saldos",
        ),
        (
            "credito_liquido_sobre_ativo",
            "crédito",
            "carteira líquida/ativo",
            "intensidade de crédito",
            "razão",
            "posição contábil",
        ),
        (
            "provisao_sobre_credito",
            "risco de crédito",
            "-provisão contábil/carteira bruta",
            "cobertura por provisão",
            "razão",
            "somente sinal válido",
        ),
        (
            "delta_provisao_sobre_credito_12m",
            "risco de crédito",
            "razão_t-razão_t-4",
            "mudança de provisionamento",
            "decimal",
            "não é fluxo",
        ),
        (
            "patrimonio_sobre_ativo",
            "capital",
            "patrimônio líquido/ativo",
            "capitalização contábil",
            "razão",
            "não é Basileia",
        ),
        (
            "delta_patrimonio_sobre_ativo_12m",
            "capital",
            "razão_t-razão_t-4",
            "mudança de capitalização",
            "decimal",
            "não é fluxo",
        ),
        (
            "depositos_sobre_ativo",
            "estrutura",
            "depósitos/ativo",
            "estrutura de captação",
            "razão",
            "zeros preservados",
        ),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "feature",
            "família",
            "fórmula",
            "interpretação",
            "unidade",
            "limitações",
        ],
    )
