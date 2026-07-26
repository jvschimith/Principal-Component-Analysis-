# PCA das cooperativas de crédito brasileiras

Aplicação educacional e pipeline reproduzível para investigar como porte,
capitalização, depósitos, crédito, provisionamento e mudanças em 12 meses
diferenciam cooperativas singulares em dezembro de 2024.

> Esta análise é exploratória. Componentes e scores não são classificação de
> risco, recomendação financeira, parecer contábil ou avaliação de qualidade.

## Pergunta de pesquisa

Quais combinações das nove features financeiras sintetizam as diferenças entre
as cooperativas singulares observáveis em 2024Q4?

## Resultados principais

- 753 cooperativas possuem perfis observáveis; 751 formam a matriz complete case.
- PC1 explica 32,77%, PC2 28,43% e PC3 15,21%.
- Três componentes resumem 76,41% da variabilidade.
- As interpretações provisórias são: capitalização/porte/depósitos;
  provisionamento/recomposição patrimonial; expansão/intensidade do crédito.
- Treze observações foram sinalizadas como potencialmente influentes e mantidas.
- RobustScaler e winsorização alteram os eixos; a interpretação não é invariante
  ao pré-processamento.

## Aplicação Streamlit

Instale o projeto e inicie:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
streamlit run app.py
```

O app usa apenas `app_data/`: não chama a API do Banco Central nem recalibra o
PCA durante interações.

O histórico compacto contém 9.015 das 9.393 linhas do painel: todas as séries,
inclusive incompletas, das 753 cooperativas observáveis em 2024Q4. Ele não se
limita às 751 complete cases do PCA. As 378 exclusões são reconciliadas e
justificadas em `app_data/app_data_population_audit.csv`.

### Prévia visual

![Scores PC1 × PC2](reports/figures/pca/scores_PC1_PC2.png)
![Heatmap de loadings](reports/figures/pca/loadings_heatmap_main.png)

As visualizações do aplicativo são versões interativas em Plotly, com hover,
filtros e destaque seletivo.

## Arquitetura

```text
app.py                              página inicial
pages/                              seis páginas Streamlit
app_data/                           dados públicos compactos e manifesto
config/                             parâmetros de extração, features e PCA
data/{raw,interim,processed}/       pipeline local, ignorado pelo Git
docs/                               metodologia, resultados e reprodução
notebooks/                          auditorias dos sprints
reports/figures/pca/                figuras estáticas reproduzíveis
src/pca_cooperativas/
├── extraction/                     IFData e persistência raw
├── transformation/                 população, contas, painel e features
├── modeling/                       PCA e validações
└── dashboard/                      dados, filtros, métricas e gráficos do app
tests/                              testes sem chamadas HTTP
```

## Fonte e metodologia

Os dados são públicos e vêm do IFData do Banco Central do Brasil. O pipeline
classifica cooperativas singulares por trimestre, preserva um painel
desbalanceado entre 2022Q1 e 2024Q4, reconcilia
`78191 + 78192 = 78193`, constrói features sem imputação e aplica PCA
padronizado à seção transversal complete case de 2024Q4.

Detalhes:

- [Metodologia](docs/methodology.md)
- [Interpretação do PCA](docs/pca_interpretation.md)
- [Aplicação Streamlit](docs/streamlit_app.md)
- [Resumo dos resultados](docs/results_summary.md)
- [Reprodutibilidade](docs/reproducibility.md)

## Reprodução do pipeline

```bash
.venv/bin/python -m pca_cooperativas.longitudinal_panel --all-periods
.venv/bin/python -m pca_cooperativas.longitudinal_features
.venv/bin/python -m pca_cooperativas.pca_analysis
.venv/bin/python -m pca_cooperativas.dashboard.generate_app_data
```

A extração exige rede somente no primeiro comando. A geração do dashboard usa
artefatos locais validados.

## Testes

```bash
.venv/bin/python -m pytest
.venv/bin/python -m ruff check .
git diff --check
```

Os testes do dashboard não iniciam servidor ou navegador, não chamam HTTP e
confirmam que as páginas não recalculam PCA.

## Limitações

O PCA é descritivo e transversal, depende das features escolhidas, tem sinais
arbitrários e é sensível a observações influentes. O painel é desbalanceado,
índices prudenciais não integram o modelo principal e rentabilidade permanece
em sensibilidade. Resultados referem-se exclusivamente a dezembro de 2024.
