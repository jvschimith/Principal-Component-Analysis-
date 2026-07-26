# Reprodutibilidade

## Ambiente

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Dados e sprints

Os dados públicos são obtidos do IFData do Banco Central. A coleta longitudinal
usa 12 trimestres explícitos e manifests SHA-256:

```bash
.venv/bin/python -m pca_cooperativas.longitudinal_panel --all-periods
.venv/bin/python -m pca_cooperativas.longitudinal_features
.venv/bin/python -m pca_cooperativas.pca_analysis
```

Os notebooks `01` a `06` documentam descoberta, contas, validação, painel,
features e PCA. Arquivos raw são imutáveis e não versionados.

## Geração dos artefatos do app

```bash
.venv/bin/python -m pca_cooperativas.dashboard.generate_app_data
```

O comando seleciona somente colunas públicas necessárias, gera Parquet/CSV
compactos e registra hashes no manifesto. Nenhum raw é copiado.

O filtro populacional inclui no histórico todas as linhas cujos `CodInst`
pertencem aos 753 perfis observáveis em 2024Q4, sem exigir os 12 períodos e sem
restringir o histórico aos 751 casos completos do PCA. O gerador reconcilia
cada chave com o painel completo, documenta exclusões e duplicidades em
`app_data/app_data_population_audit.csv` e atualiza os totais do manifesto.

## Verificações

```bash
.venv/bin/python -m pytest
.venv/bin/python -m ruff check .
git diff --check
```

Para uma validação curta de inicialização:

```bash
timeout 15s .venv/bin/python -m streamlit run app.py \
  --server.headless true --server.port 8502
```

O encerramento pelo `timeout` é esperado. Para uso normal:

```bash
streamlit run app.py
```
