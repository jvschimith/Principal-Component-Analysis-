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

## Validação semântica e temporal dos indicadores

Valores absolutos mantêm a unidade da conta; razões dividem grandezas e não
devem herdar automaticamente unidade monetária. Índices prudenciais fornecidos
pelo BCB são preservados na escala observada. Em 202412, as medianas dos índices
de Basileia e imobilização indicam escala fracionária (por exemplo, `0,15`
representa 15% para exibição), mas extremos e sinais negativos permanecem sob
revisão.

Estoques representam uma posição na data-base e usam, em princípio, a última
observação do período. Fluxos podem representar trimestre, acumulado no ano ou
outra janela. Resultado líquido, receitas, despesas e despesas de provisão
permanecem com natureza temporal desconhecida até validação longitudinal.
Consequentemente, resultado/ativo e resultado/patrimônio não são chamados de
ROA ou ROE: essas métricas requerem fluxo temporalmente consistente,
anualização definida e ativo ou patrimônio médio.

Patrimônio negativo não é imputado nem excluído. A razão
resultado/patrimônio só é calculada quando o denominador é positivo. Depósitos
iguais a zero também são valores observados: componentes de depósitos,
captações, localização, porte e grupo devem ser auditados antes de interpretar
o zero como modelo operacional, erro ou ausência.

A política de outliers combina z-score, z-score robusto por MAD, limites de
1,5, 3 e 10 IQR e posição percentílica. Todos recebem inicialmente
`keep_pending_analysis`; nenhuma regra exclui, limita ou winsoriza valores.
Imputação é proibida sem justificativa contábil documentada, mecanismo
reprodutível e análise de sensibilidade.

Para crédito, a identidade observada `78191 + 78192 = 78193` confirma,
respectivamente, operação bruta, provisão com sinal negativo e carteira líquida
nos três níveis, com diferenças apenas de arredondamento. A conta `78183`
permanece um conceito distinto de carteira classificada e não substitui
automaticamente a carteira bruta.

O snapshot derivado preserva `provisao_credito_contabil` exatamente com o sinal
da conta 78192. A razão econômica é
`-provisao_credito_contabil / carteira_credito_bruta`, calculada somente quando
a carteira é positiva e a provisão é não positiva. Carteira zero e provisão
positiva geram missing com motivo explícito; não se aplica `abs()` de forma
silenciosa. A flag `unexpected_provision_sign` identifica provisões positivas.

Todas as razões são recalculadas por junção um-para-um em `CodInst`. Alinhamento
posicional por índice Pandas é proibido. A auditoria registra numerador,
denominador, valor armazenado, valor recalculado e diferença para cada
cooperativa.

## Painel longitudinal 2022–2024

O painel é desbalanceado e sua unidade é `CodInst × AnoMes`, nos 12 trimestres
explicitamente configurados entre 202203 e 202412. Cada cadastro é classificado
no próprio corte; a classificação de 202412 não é aplicada retroativamente.
Entradas e saídas descrevem somente o primeiro e último período observado.
Ausência não comprova encerramento, continuidade, fusão ou incorporação.

Arquivos raw válidos são reutilizados. Cada trimestre possui manifest com
endpoint, horário, dimensões, bytes, schema e SHA-256. Arquivos vazios,
incompletos ou com hash divergente são coletados novamente; `--force` permite
recarga explícita. A camada raw nunca é transformada.

O painel preserva valores reportados e missing reais. Não há imputação,
balanceamento artificial ou exclusão de instituições incompletas. Zeros
permanecem zero. Outliers e anomalias trimestrais recebem flags, mas não são
removidos, limitados ou winsorizados.

`resultado_liquido_reportado` mantém a DRE como publicada. Diferenças entre
períodos são apenas hipóteses de fluxo. A auditoria compara março, junho,
setembro e dezembro, mas não escolhe entre fluxo trimestral, acumulado semestral
ou anual apenas pela trajetória. Qualquer futuro fluxo derivado deve coexistir
com o valor reportado e registrar sua hipótese temporal.

A reconciliação `78191 + 78192 = 78193` é repetida por trimestre. Componentes
ausentes geram falha documentada, nunca preenchimento. Contas prudenciais são
condicionais e nenhum saldo consolidado é replicado entre integrantes.

## Features longitudinais para o corte de 2024Q4

A análise transversal usa uma linha por `CodInst` observável em 202412 e combina
posição atual com mudança entre 202312 e 202412. O lag é exatamente quatro
trimestres da lista configurada; não se usa deslocamento mensal.

Sob hipótese explícita de DRE acumulada no ano, Q1 é o resultado reportado e
Q2–Q4 são diferenças sequenciais. A soma desses quatro fluxos produz
`resultado_12m`. O valor reportado nunca é sobrescrito. Como a hipótese temporal
ainda exige confirmação, ROA, delta-ROA e ROE permanecem em revisão e fora do
conjunto principal automático.

O ativo e patrimônio médios principais usam a média dos saldos em `t-4` e `t`.
Uma análise de sensibilidade usa a média dos cinco saldos trimestrais. As duas
metodologias ficam em colunas e conjuntos distintos. ROE exige patrimônio médio
positivo e ausência de mudança de sinal.

Crescimento logarítmico usa a diferença de `log1p` e aceita estoques zero, mas
não negativos. Crescimento percentual exige denominador anterior positivo.
Missing nunca é convertido em zero e recebe motivo explícito. Mudanças de razões
ficam em escala decimal; versões em pontos percentuais são apenas para
apresentação.

A matriz candidata preserva todas as 753 observações de 2024Q4. Elegibilidade
complete case é auditada separadamente. A matriz principal não escalada contém
somente features confirmadas; razões dependentes da hipótese temporal são
sensibilidades. Nenhuma imputação é aplicada.

Três cenários são documentados sem executar PCA: escala padrão com outliers
preservados, escala robusta com outliers preservados e winsorização 1/99 apenas
como sensibilidade. As matrizes anteriores à padronização são sempre
preservadas. Correlações são comparadas na amostra completa, sem percentis 1/99
e sem flags de 10 IQR; essas exclusões são diagnósticas, não tratamentos.
# PCA transversal em 2024Q4

O PCA usa a população complete case observável em dezembro de 2024 e as nove
features confirmadas no Sprint 5. Identificadores nunca entram no ajuste. O
cenário principal aplica `StandardScaler`; as sensibilidades usam
`RobustScaler`, a matriz previamente winsorizada e especificações sem depósitos
ou sem patrimônio sobre ativo.

A retenção confronta Kaiser, scree plot, análise paralela, variância acumulada,
erro de reconstrução e interpretabilidade. Sinais e ordem dos componentes são
alinhados por congruência absoluta antes de comparações. Bootstrap e cenários
não autorizam exclusão automática de observações. Scores não são medidas de
qualidade, e interpretações financeiras não são causais. Consulte
`docs/pca_interpretation.md` para equações e definições.
