# Interpretação do PCA

O PCA de dezembro de 2024 usa uma cooperativa singular por linha e nove
features financeiras. Ele descreve associações multivariadas; não identifica
causas, desempenho, qualidade ou risco futuro.

## Padronização e matriz analisada

As features têm unidades e amplitudes distintas. No cenário principal,
`StandardScaler` transforma cada variável em

\[
z_{ij} = \frac{x_{ij}-\bar{x}_j}{s_j}.
\]

Assim, o PCA equivale à decomposição da matriz de correlações. Um PCA sobre a
matriz de covariâncias sem padronização seria dominado pelas variáveis de maior
escala. O cenário robusto centraliza pela mediana e escala pelo intervalo
interquartil. O cenário winsorizado usa exclusivamente a matriz produzida no
Sprint 5 e não repete a winsorização.

## Decomposição e medidas

Para a matriz padronizada \(Z\), a matriz de correlação é decomposta como

\[
R = V\Lambda V^\top.
\]

Os autovalores \(\lambda_k\) medem a variância de cada componente; os
autovetores em \(V\) definem suas direções. A proporção explicada é
\(\lambda_k/\sum_j\lambda_j\). Os `components_` do scikit-learn são os
autovetores, enquanto os loadings aqui publicados são correlações entre cada
feature e cada score:

\[
\ell_{jk} = \operatorname{corr}(Z_j, PC_k).
\]

Scores são coordenadas das observações, \(T=ZV\), e não notas de qualidade.
A contribuição da feature \(j\) no componente \(k\) é
\(\ell_{jk}^2/\sum_j\ell_{jk}^2\). O cos² mede a qualidade relativa da
representação de uma observação em cada eixo:

\[
\cos^2_{ik}=\frac{t_{ik}^2}{\sum_h t_{ih}^2}.
\]

O erro de reconstrução compara \(Z\) com
\(\hat Z_K=T_KV_K^\top\). Nenhuma observação é removida com base nesse erro.

## Retenção e estabilidade

A recomendação confronta Kaiser (\(\lambda>1\)), scree plot, análise paralela
no percentil 95, 70% e 80% de variância acumulada, reconstrução e
interpretabilidade financeira. Ela é revisável e não deriva automaticamente de
um único limiar. Na análise paralela, dados gaussianos com a mesma dimensão são
padronizados em cada uma das 1.000 simulações.

O bootstrap reamostra cooperativas com reposição. Componentes são
correspondidos por máxima similaridade absoluta dos loadings e seus sinais são
alinhados. Isso é necessário porque o sinal de um autovetor é indeterminado:
\(v\) e \(-v\) representam o mesmo eixo. Congruência baixa ou troca frequente
de componente indica interpretação instável.

## Interpretação financeira e sensibilidade

Loadings absolutos a partir de 0,50 são tratados como fortes, de 0,30 a 0,50
como moderados e abaixo de 0,30 como fracos para nomeação. Os rótulos permanecem
provisórios. StandardScaler, RobustScaler, matriz winsorizada e exclusões de
depósitos ou patrimônio/ativo permitem avaliar sensibilidade a outliers e à
especificação. Observações influentes são preservadas para revisão.

Uma associação entre porte, estrutura, crescimento, crédito ou provisão não
estabelece causalidade. Um score alto apenas posiciona a cooperativa no sentido
positivo do eixo conforme a convenção de sinal adotada; não significa “melhor”.
