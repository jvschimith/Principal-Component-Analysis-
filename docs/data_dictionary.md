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
