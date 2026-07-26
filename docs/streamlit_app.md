# Aplicação Streamlit

A aplicação apresenta os artefatos previamente validados do PCA. Ela não chama
o IFData, não ajusta scalers, não recalibra PCA e não cria score agregado.

## Páginas

1. **Visão Geral:** população, amostra, variância e componentes provisórios.
2. **Dados e Metodologia:** linhagem dos dados, painel, contas e features.
3. **Resultados do PCA:** cenários, variância, loadings, scores e biplot.
4. **Explorar Cooperativas:** filtros, séries, quartis e scores individuais.
5. **Sensibilidade:** congruência, correspondência, scores e bootstrap.
6. **Limitações e Conclusões:** responsabilidade e síntese das evidências.

## Dados e validação

`app_data/app_manifest.json` registra dimensões, origem, período, commit e
SHA-256. Ao iniciar, o loader valida arquivos obrigatórios, schemas, strings de
`CodInst`, unicidade, complete case, PC1–PC3, coerência entre resultados,
hashes e população. Erros são convertidos em mensagens curtas sem stack trace.

O histórico compacto contém todas as observações do painel pertencentes às 753
cooperativas com perfil observável em 2024Q4. Portanto, não está limitado às
751 complete cases do PCA. Das 9.393 linhas do painel processado, 9.015 entram
no app; 378 observações históricas de 67 instituições fora da população
observável em 2024Q4 permanecem apenas no painel completo. Séries incompletas
são preservadas. A reconciliação por `CodInst × AnoMes` está em
`app_data_population_audit.csv`.

Leituras, tabelas derivadas e interpretações estáveis usam `st.cache_data`.
Filtros e controles não são cacheados.

## Interação e downloads

Plotly oferece hover, seleção de eixos, limiar de loading, destaque de uma
instituição e observações influentes. O biplot informa o fator aplicado aos
vetores. Downloads se limitam a scores, loadings, variância, features e
comparações compactas; raw, logs e informações locais não são expostos.

Execute com:

```bash
streamlit run app.py
```
