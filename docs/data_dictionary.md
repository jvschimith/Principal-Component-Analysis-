# Dicionário de dados

Este documento será preenchido após a inspeção dos dados e da documentação do
IFData. Nenhum nome de conta contábil é presumido nesta etapa.

| nome_original | nome_padronizado | relatório_origem | definição | unidade | fórmula | tratamento | observações |
|---|---|---|---|---|---|---|---|
| TipoInstituicao | tipo_instituicao | todos os relatórios IFData | Nível de consolidação (1, 2 ou 3 neste sprint) | a validar | a validar | a validar | Código oficial do IFData |
| CodInst | codigo_instituicao | cadastro e todos os relatórios | Identificador informado pelo IFData | a validar | a validar | a validar | Não relacionar por nome |
| AnoMes | ano_mes | todos os relatórios IFData | Data-base no formato YYYYMM | a validar | a validar | a validar | Recorte 202412 |
| NomeRelatorio | nome_relatorio | todos os relatórios IFData | Nome oficial do relatório | a validar | a validar | a validar | Descoberto na fonte |
| NumeroRelatorio | numero_relatorio | todos os relatórios IFData | Número oficial do relatório | a validar | a validar | a validar | Relatórios 1–5, 8 e 10 conforme o nível |
| Grupo | grupo | todos os relatórios IFData | Agrupamento informado no relatório | a validar | a validar | a validar | Sem interpretação neste sprint |
| Conta | conta | todos os relatórios IFData | Código de conta/campo informado | a validar | a validar | a validar | Nenhuma conta financeira foi selecionada |
| NomeColuna | nome_coluna | todos os relatórios IFData | Nome do campo no relatório | a validar | a validar | a validar | Inventariado no arquivo interim |
| DescricaoColuna | descricao_coluna | todos os relatórios IFData | Descrição oficial do campo | a validar | a validar | a validar | Inventariado no arquivo interim |
| Saldo | saldo_original | todos os relatórios IFData | Valor retornado pela fonte | a validar | a validar | a validar | Preservado como texto na camada raw |
| Tcb | tcb | cadastro IFData | Classificação informada pelo cadastro | a validar | a validar | a validar | Não presumida como regra de cooperativa |
| Atividade | atividade | cadastro IFData | Atividade informada pelo cadastro | a validar | a validar | a validar | Usada apenas na heurística textual |
| Td | td | cadastro IFData | Classificação informada pelo cadastro | a validar | a validar | a validar | Frequência exploratória |
| CodConglomeradoFinanceiro | codigo_conglomerado_financeiro | cadastro IFData | Ligação oficial ao conglomerado financeiro | a validar | a validar | a validar | Usado para comparar tipo 2 |
| CodConglomeradoPrudencial | codigo_conglomerado_prudencial | cadastro IFData | Ligação oficial ao conglomerado prudencial | a validar | a validar | a validar | Usado para comparar tipo 1 |
| institution_classification | classificacao_institucional | derivado do cadastro | Classe institucional baseada prioritariamente em Tcb | não se aplica | regra de classificação | a validar | Nome usado apenas para validar subclasses não separadas pelo código |
| classification_reason | motivo_classificacao | derivado do cadastro | Regra aplicada à classificação institucional | não se aplica | a validar | sem transformação | Rastreabilidade da classificação |
| prudential_join_code | chave_juncao_prudencial | derivado do cadastro | Código prudencial ou CodInst para instituição independente | não se aplica | coalesce(CodConglomeradoPrudencial, CodInst) | texto; ausências normalizadas | Preserva zeros à esquerda |
| financial_join_code | chave_juncao_financeira | derivado do cadastro | Código financeiro ou CodInst para instituição independente | não se aplica | coalesce(CodConglomeradoFinanceiro, CodInst) | texto; ausências normalizadas | Preserva zeros à esquerda |

## Indicadores do protótipo de dezembro de 2024

| conceito | conta | relatório | nível institucional | fórmula | unidade | natureza | tratamento | situação da validação | observações |
|---|---|---|---|---|---|---|---|---|---|
| Ativo total | 78182 | 1 — Resumo | Tipo 3 individual | [10000007] + [20000004] | BRL | saldo contábil | conversão decimal na camada interim | selected; fonte confirmada | Estoque |
| Patrimônio líquido | 78186 | 1 — Resumo | Tipo 3 individual | [60000002] + [70000009] + [80000006] | BRL | saldo contábil | conversão decimal na camada interim | selected; fonte confirmada | Pode assumir valor negativo |
| Resultado líquido | 78187 | 1 — Resumo | Tipo 3 individual | [70000009] + [80000006] - [81956001] | BRL | resultado contábil | conversão decimal na camada interim | selected; fonte confirmada | Fluxo; período acumulado requer atenção |
| Depósitos totais | 78287 | 3 — Passivo | Tipo 3 individual | [41000007] | BRL | saldo contábil | conversão decimal na camada interim | selected; fonte confirmada | Estoque; zeros são preservados |
| Carteira de crédito | a validar | 1/2 — Resumo/Ativo | Tipo 3 individual | a validar | BRL | saldo contábil | nenhum no snapshot | needs_review | Contas 78183, 78191 e 78193 têm conceitos distintos |
| Índice de Basileia | 79664 | 1 — Resumo | Tipo 1 prudencial | PR/RWA, a validar | razão, escala a validar | índice fornecido pelo BCB | nenhum no snapshot | candidate | Confirmar escala e perímetro |
| Patrimônio de referência | 79649 | 1 — Resumo | Tipo 1 prudencial | Capital Nível I + Nível II | a validar | saldo regulatório | nenhum no snapshot | candidate | Confirmar unidade |
| Inadimplência | a validar | crédito | Tipo 2 financeiro | vencidos/carteira, parâmetros a validar | razão | indicador calculado | não calculado | needs_review | Definir prazo e denominador |
| CodInst | não se aplica | cadastro | instituição individual | não se aplica | não se aplica | variável de identificação | string; zeros preservados | confirmado | Chave, não medida financeira |
| AnoMes | não se aplica | cadastro/relatórios | todos | YYYYMM | não se aplica | variável de identificação | string validada | confirmado | Unidade temporal |

## Indicadores derivados em validação

| conceito | fórmula | natureza temporal | condição | situação | observações |
|---|---|---|---|---|---|
| Log do ativo | log1p(ativo_total) | estoque transformado | ativo >= 0 | confirmed | Indicador de porte |
| Patrimônio/ativo | patrimonio_liquido / ativo_total | razão entre estoques | ativo > 0 | confirmed | Patrimônio negativo é preservado |
| Depósitos/ativo | depositos_total / ativo_total | razão entre estoques | ativo > 0 | confirmed | Depósito zero continua zero |
| Resultado/ativo | resultado_liquido / ativo_total | fluxo desconhecido/estoque final | ativo > 0 | probable | Não denominar ROA; requer ativo médio e natureza temporal |
| Crédito/ativo | carteira_credito_bruta / ativo_total | razão entre estoques | ativo > 0 | probable | Crédito bruto usa 78191 |
| Provisão/crédito | -provisao_credito_contabil / carteira_credito_bruta | razão entre estoques | crédito > 0 e provisão <= 0 | probable | O sinal original de 78192 é preservado; provisão positiva gera flag e missing |
| Resultado/patrimônio | resultado_liquido / patrimonio_liquido | fluxo desconhecido/estoque final | patrimônio > 0 | probable | Não denominar ROE; negativos ficam sem razão |
| Índice de Basileia | fornecido pelo BCB | ratio | correspondência prudencial válida | probable | Escala fracionária; extremos sob revisão |
| Índice de imobilização | fornecido pelo BCB | ratio | correspondência prudencial válida | probable | Escala fracionária |

## Painel longitudinal

| campo | tipo | definição | temporalidade | tratamento |
|---|---|---|---|---|
| AnoMes | identificação | trimestre explícito YYYYMM | time key | string; sem geração mensal |
| CodInst | identificação | código da cooperativa singular | entity key | string; zeros preservados |
| resultado_liquido_reportado | saldo reportado | conta 78187 publicada | natureza da DRE pendente | não diferenciado nem anualizado |
| resultado_reportado_sobre_ativo | razão provisória | resultado reportado / ativo final | fluxo desconhecido sobre estoque | não denominar ROA |
| resultado_reportado_sobre_patrimonio | razão provisória | resultado / patrimônio final positivo | fluxo desconhecido sobre estoque | não denominar ROE |
| credit_reconciliation_passed | flag | valida 78191 + 78192 = 78193 | por trimestre | tolerância 0,01; sem correção |
| accounting_data_complete | flag | sete contas contábeis disponíveis | por trimestre | missing preservado |
| capital_data_available | flag | três contas prudenciais disponíveis | por trimestre | dado condicional |
| included_in_main_analysis | flag | contabilidade completa e sinal esperado | por trimestre | não remove linha do painel |

## Features longitudinais de 2024Q4

| feature | definição | condição | escala | situação |
|---|---|---|---|---|
| resultado_liquido_trimestral_derivado | Q1 reportado; Q2–Q4 por diferença sequencial | hipótese YTD | BRL | needs_review |
| resultado_12m | soma dos quatro resultados trimestrais derivados | quatro trimestres disponíveis | BRL | needs_review |
| ativo_medio_12m | (ativo em t-4 + ativo em t) / 2 | ambos positivos para ROA | BRL | confirmed |
| patrimonio_medio_12m | (PL em t-4 + PL em t) / 2 | positivo e sem mudança de sinal para ROE | BRL | confirmed |
| crescimento_log_ativo_12m | log1p(ativo t) - log1p(ativo t-4) | estoques não negativos | decimal | selected_main |
| crescimento_log_credito_12m | log1p(crédito t) - log1p(crédito t-4) | estoques não negativos | decimal | selected_main |
| crescimento_log_depositos_12m | log1p(depósitos t) - log1p(depósitos t-4) | estoques não negativos | decimal | sensitivity |
| crescimento_ativo_12m_pct | (ativo t - ativo t-4) / ativo t-4 | denominador anterior positivo | decimal | audit |
| delta_provisao_sobre_credito_12m | razão t - razão t-4 | ambas disponíveis | decimal | selected_main |
| roa_12m | resultado_12m / ativo médio de extremos | hipótese temporal válida | decimal | needs_review |
| roe_12m | resultado_12m / patrimônio médio de extremos | PL médio positivo; sem troca de sinal | decimal | needs_review |
# Artefatos do PCA

| Campo | Tipo | Definição |
|---|---|---|
| `PC1` … `PC9` | score | Coordenada da cooperativa no componente; não é nota de qualidade |
| `loading` | carga correlacional | Correlação entre feature padronizada e score |
| `feature_contribution` | proporção | Loading ao quadrado normalizado no componente |
| `cos2_PC1` … `cos2_PC9` | proporção | Qualidade relativa de representação no eixo |
| `eigenvalue` | variância | Variância explicada pelo componente |
| `explained_variance_ratio` | proporção | Parcela da variância total |
| `score_distance` | distância | Norma dos scores, usada somente para influência |
| `reconstruction_error` | erro | MSE da reconstrução com componentes retidos |
| `influential_observation_flag` | flag | Sinalização exploratória; não exclui a observação |

`components_` contém autovetores, não os loadings correlacionais publicados.
Os identificadores `AnoMes`, `CodInst` e `NomeInstituicao` são preservados
apenas para rastreabilidade.
