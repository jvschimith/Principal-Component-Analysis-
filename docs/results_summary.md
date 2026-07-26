# Resumo dos resultados

## População e features

Há 753 cooperativas singulares observáveis em 2024Q4 e 751 complete cases no
PCA. As nove features representam porte, crescimento de ativo e crédito,
intensidade do crédito líquido, provisão, mudança da provisão, capitalização,
mudança da capitalização e depósitos sobre ativo.

## Componentes e variância

| Componente | Variância | Acumulada | Interpretação provisória |
|---|---:|---:|---|
| PC1 | 32,77% | 32,77% | capitalização, porte e depósitos |
| PC2 | 28,43% | 61,20% | provisionamento e recomposição patrimonial |
| PC3 | 15,21% | 76,41% | expansão e intensidade do crédito |

Loadings dominantes: PC1 tem patrimônio/ativo (+0,950), depósitos/ativo
(-0,870) e log do ativo (-0,809); PC2 tem mudança de provisão (+0,847),
mudança de patrimônio/ativo (-0,812) e provisão (+0,764); PC3 tem crescimento
do crédito (+0,819) e crédito líquido/ativo (+0,602). O sinal é arbitrário.

## Sensibilidade e influência

A congruência média dos três eixos retidos foi 0,983 sem patrimônio/ativo,
0,903 sem depósitos, 0,831 na matriz winsorizada e 0,799 com RobustScaler.
O bootstrap apresentou congruências medianas altas, mas percentis 5 abaixo do
limiar conservador. Treze cooperativas foram sinalizadas como potencialmente
influentes e nenhuma foi excluída.

## Limitações e conclusão

O PCA não é causal nem regulatório; scores não são qualidade. O painel é
desbalanceado, a especificação é sensível e rentabilidade/índices prudenciais
não integram o modelo principal. Ainda assim, três eixos fornecem uma síntese
útil e revisável de 76,41% da variação financeira em dezembro de 2024.
