# Crescimento sob pressão: PCA para identificar perfis financeiros entre cooperativas de crédito brasileiras

## Problema de negócio

O crescimento acelerado da carteira de crédito pode ocorrer ao mesmo tempo que a
qualidade dos ativos, as provisões e a rentabilidade se deterioram. O projeto
pretende organizar uma análise comparável entre cooperativas de crédito para
identificar esses diferentes perfis financeiros.

## Pergunta de pesquisa

Quais combinações de indicadores contábeis, prudenciais e de risco distinguem
cooperativas de crédito que expandiram rapidamente suas carteiras, mas
apresentaram aumento de provisões, piora da qualidade do crédito ou redução da
rentabilidade entre 2022 e 2024?

## Justificativa

A análise de componentes principais (PCA) permite resumir indicadores
correlacionados em um conjunto menor de dimensões. Aplicada a uma base
trimestral, ela pode apoiar uma leitura didática e reprodutível das diferenças
entre cooperativas, sem substituir análises prudenciais ou avaliações
institucionais individuais.

## Fonte dos dados

Dados trimestrais do IFData, disponibilizados pelo Banco Central do Brasil. As
variáveis e definições efetivamente utilizadas serão registradas no dicionário
de dados após a inspeção da fonte, sem antecipar nomes de contas contábeis.

## Período analisado

Do primeiro trimestre de 2022 (`2022-03-31`) ao quarto trimestre de 2024
(`2024-12-31`). Cada observação representa uma cooperativa de crédito em um
trimestre.

## Etapas previstas

1. Documentar a fonte, as variáveis e os critérios de seleção.
2. Obter e preservar os dados brutos do IFData.
3. Limpar, padronizar e validar os dados trimestrais.
4. Construir indicadores contábeis, prudenciais e de risco.
5. Preparar as variáveis para a PCA.
6. Estimar e interpretar os componentes principais.
7. Visualizar, documentar e testar os resultados.

## Estrutura do repositório

```text
config/                              parâmetros do projeto
data/
├── raw/                             dados originais e imutáveis
├── interim/                         dados intermediários
├── processed/                       dados prontos para análise
└── external/                        dados auxiliares externos
docs/                                escopo e documentação dos dados
notebooks/                           análises exploratórias
reports/figures/                     figuras geradas
src/pca_cooperativas/
├── extraction/                      obtenção de dados
├── transformation/                  limpeza e transformação
├── indicators/                      construção de indicadores
├── modeling/                        preparação e modelagem
└── visualization/                   gráficos e recursos visuais
tests/                               testes automatizados
```

## Instalação provisória

Requer Python 3.11 ou superior. Enquanto o fluxo de desenvolvimento não estiver
consolidado, crie um ambiente virtual e instale o projeto no modo editável:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Execute as verificações com:

```bash
pytest
ruff check .
```

A extração dos dados e a implementação da PCA ainda não fazem parte desta
estrutura inicial.

