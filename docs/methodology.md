# Metodologia de descoberta da fonte IFData

## Unidade institucional

Uma **instituição individual** (tipo 3 no IFData) representa a entidade
autorizada isoladamente, identificada por `CodInst`. Esse nível permite observar
cooperativas singulares, mas não deve ser tratado como equivalente a um
conglomerado.

Um **conglomerado financeiro** (tipo 2) reúne instituições conforme o perímetro
de consolidação financeiro. A ligação exploratória entre uma instituição
individual e esse perímetro usa exclusivamente `CodConglomeradoFinanceiro`.

Um **conglomerado prudencial** (tipo 1) segue o perímetro regulatório
prudencial, que pode diferir do conglomerado financeiro. A ligação usa
exclusivamente `CodConglomeradoPrudencial`.

## Por que os níveis não podem ser misturados diretamente

Uma linha individual, uma linha de conglomerado financeiro e uma linha de
conglomerado prudencial podem cobrir conjuntos diferentes de entidades. Juntar
relatórios por nome, ou supor que `CodInst` tenha o mesmo papel em todos os
níveis, pode duplicar instituições, atribuir capital de um grupo a uma
instituição isolada ou combinar numeradores e denominadores com perímetros
incompatíveis. Antes de integrar contabilidade, capital e crédito, é necessário
validar `CodInst`, os dois códigos de conglomerado, cobertura e cardinalidade.

## Recorte de dezembro de 2024

O sprint usa `AnoMes = 202412` como corte transversal recente do período do
projeto. Um único trimestre torna possível inventariar os relatórios, observar
os valores em sua representação original e medir a cobertura entre níveis antes
de ampliar a coleta para 12 trimestres. Esta etapa é exploratória: a heurística
textual com “cooper” apenas gera candidatos e não define a população final.

## Modelos candidatos

- **Modelo A — prudencial (tipo 1):** contabilidade e capital no perímetro
  prudencial. Favorece coerência com informações de capital, mas pode reduzir a
  granularidade institucional e a compatibilidade com crédito detalhado.

- **Modelo B — financeiro (tipo 2):** contabilidade e crédito detalhado no
  perímetro de conglomerados financeiros e instituições independentes. Exige
  avaliar cobertura de capital e a ligação com instituições individuais.

- **Modelo C — individual (tipo 3):** instituições individuais e apenas dados
  contábeis. Preserva granularidade, porém não incorpora automaticamente capital
  prudencial nem relatórios detalhados disponíveis em outro perímetro.

Nenhum modelo é escolhido neste sprint. A decisão depende da cobertura, das
cardinalidades e da disponibilidade real das colunas documentadas.

## Revisão da população institucional

A heurística textual inicial encontrou 2.390 linhas candidatas, mas esse total
mistura representações individuais, conglomerados e instituições sem situação
ativa. Portanto, ele não é denominador de cobertura nem contagem de entidades
econômicas únicas.

A classificação revisada usa primeiro os campos oficiais do cadastro:
`Tcb=B3S` identifica cooperativas singulares e `Tcb=B3C` identifica estruturas
centrais. Dentro de `B3C`, o nome apenas valida a distinção que o código não
oferece entre central e confederação. Bancos cooperativos exigem `Tcb=B1` e
validação pelo nome. Menções textuais incompatíveis com esses códigos ficam
como `a_validar`.

Para a população analítica, exige-se `Situacao=A`, classificação
`cooperativa_singular` e um único registro por `CodInst`. O cadastro de 202412
resulta em 754 singulares, uma a mais que o benchmark externo de 753 do Panorama
do SNCC. A diferença é documentada, não corrigida artificialmente.

As chaves de consolidação preservam identificadores como texto e zeros à
esquerda. Quando o código de conglomerado está ausente — inclusive quando a
fonte usa o literal `null` — utiliza-se `CodInst` como fallback de instituição
independente. Cobertura é calculada por `CodInst` singular único.

Um encontro de chave não autoriza repetição de saldos. Cada nível tem sua
cardinalidade auditada; relações muitos-para-um são esperadas em consolidação,
mas um saldo consolidado não pode ser replicado para todas as integrantes sem
uma decisão metodológica explícita.

## Dicionário contábil e indicadores

O Sprint 3 mantém quatro objetos distintos:

- **saldo contábil:** valor diretamente associado a uma conta IFData;
- **indicador calculado:** fórmula derivada de dois ou mais saldos;
- **índice fornecido pelo BCB:** razão já calculada na fonte, cuja escala ainda
  precisa ser confirmada;
- **variável de identificação:** código ou atributo cadastral, nunca convertido
  em medida numérica.

Os identificadores permanecem strings. Ausências, inclusive o literal `null`,
são normalizadas, mas zeros à esquerda são preservados. `Saldo` é convertido
somente na camada interim: o texto original, resultado numérico, sucesso e
motivo de falha ficam disponíveis para auditoria. As amostras de 202412
confirmaram vírgula decimal; o conversor também aceita notação decimal com
ponto e separador de milhar brasileiro de forma explícita.

O catálogo mede cobertura e distribuição para todas as contas. A busca de
indicadores é textual e retorna todas as possibilidades, sem escolher a
primeira. Somente itens `selected` e `source_confirmed=true` entram no snapshot.
As contas selecionadas no protótipo são ativo total, patrimônio líquido, lucro
líquido e depósitos totais do Tipo 3. Carteira, capital e risco permanecem
pendentes quando há mais de uma definição plausível ou escala não confirmada.

Validações contábeis apenas registram falhas. Nenhuma observação é imputada,
limitada, corrigida ou removida automaticamente. Um limiar de 10 intervalos
interquartis identifica valores extremos apenas como sinal exploratório.
