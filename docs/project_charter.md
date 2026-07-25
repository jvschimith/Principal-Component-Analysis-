# Termo de abertura do projeto

## Identificação

**Projeto:** Crescimento sob pressão: PCA para identificar perfis financeiros
entre cooperativas de crédito brasileiras.

**Objetivo:** construir um estudo didático e reprodutível que use dados
trimestrais do IFData do Banco Central do Brasil para identificar, por meio de
análise de componentes principais (PCA), perfis financeiros de cooperativas de
crédito.

## Pergunta de pesquisa

Quais combinações de indicadores contábeis, prudenciais e de risco distinguem
cooperativas de crédito que expandiram rapidamente suas carteiras, mas
apresentaram aumento de provisões, piora da qualidade do crédito ou redução da
rentabilidade entre 2022 e 2024?

## Escopo

### Incluído

- Dados trimestrais do IFData entre `2022-03-31` e `2024-12-31`.
- Cooperativas de crédito identificáveis e comparáveis na fonte selecionada.
- Uma observação por cooperativa de crédito e trimestre.
- Documentação e validação da obtenção e transformação dos dados.
- Seleção transparente de indicadores contábeis, prudenciais e de risco.
- Tratamento de valores ausentes, extremos e diferenças de escala.
- Aplicação, diagnóstico e interpretação da PCA.
- Código, testes, configurações e resultados necessários à reprodução.

### Não incluído nesta etapa inicial

- Implementação da extração de dados.
- Definição antecipada de contas contábeis ou campos do IFData.
- Implementação ou estimação da PCA.
- Inferência causal, previsão de insolvência ou classificação regulatória.
- Avaliação individual com finalidade de supervisão ou recomendação financeira.

## Unidade de análise

Cada observação representa uma cooperativa de crédito em um trimestre. A chave
analítica e os critérios para lidar com mudanças cadastrais serão definidos após
a inspeção e documentação da fonte.

## Entregáveis previstos

- Base bruta preservada e base analítica reproduzível.
- Dicionário de dados com origem, definição e tratamento das variáveis.
- Rotinas testadas de preparação, indicadores, modelagem e visualização.
- Notebooks ou relatórios que expliquem as decisões e os resultados.
- Figuras que apoiem a interpretação dos componentes e dos perfis.

## Critérios de qualidade

- Rastreabilidade entre dado original, transformação e variável analítica.
- Ausência de nomes ou definições de contas não confirmados na documentação.
- Configuração explícita do período e da unidade de análise.
- Testes automatizados para regras críticas.
- Execução reprodutível em Python 3.11 ou superior.

## Riscos e limitações

- Mudanças de layout, disponibilidade ou definição nos arquivos de origem.
- Fusões, incorporações, encerramentos ou alterações cadastrais no período.
- Dados ausentes e diferenças estruturais entre cooperativas.
- Sensibilidade da PCA à escala, a valores extremos e à seleção de variáveis.
- Componentes estatísticos não implicam causalidade nem juízo prudencial.

