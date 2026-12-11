# Hipóteses da literatura contra o resultado medido (08/12/2026)

Cada linha é uma afirmação de um artigo que ancora o trabalho, o que medimos e o veredito (confirma, confirma em parte, contraria, não se aplica). Compara-se o **formato das curvas e qual nível vence por regime**, não valores absolutos: os servidores dos artigos são diferentes do nosso (Docker sobre WSL2, PostgreSQL 15.8 com 4 CPUs). Os números vêm de `analysis/tables/` e das figuras em `analysis/figures/`. Sigla: RC = Read Committed, RR = Repeatable Read (Snapshot Isolation), SER = Serializable (SSI).

## 1. TxnSails (Zhuang et al., PVLDB 18(11), 2025; PostgreSQL 15.2, BenchBase, Zipf de 0,1 a 1,3)

| # | Afirmação da literatura | O que medimos | Veredito |
|---|---|---|---|
| T1 | SI vence com disputa baixa (Zipf abaixo de 0,9) | Experimento 1b, 10% de escrita, Zipf de 0,1 a 0,9: RC e RR ficam empatados (razão RC/RR de 0,97 a 1,03). Com 100 hot rows e 10% de escrita no 1a, RR (40.024) ficou à frente de RC (35.628). Com 50% e 90% de escrita o RC passa à frente do RR. | Confirma em parte (só com pouca escrita) |
| T2 | SER vence com disputa alta e pouca escrita | SER nunca venceu. Com 10% de escrita, RR/SER vale de 2,5 a 4,0 em todos os Zipf (1b), e SER/RR no 1a vai de 0,13 a 0,62 com 10 e 100 hot rows. Só com 1 hot row os dois ficam próximos (SER/RR de 0,89 a 0,97), porque o RR também aborta muito. | **Contraria** |
| T3 | RC vence com muita escrita | RC/RR de 1,2 a 1,9 com 50% e 90% de escrita em todos os Zipf (1b); RC lidera 7 dos 9 regimes do 1a (RR vence com 100 hot rows e 10% de escrita e empata com 1 hot row e 90%) e quase todos do 1c. Custo: lost update e write skew (ver K4 e K5). | Confirma |
| T4 | O nível ideal muda com o regime (por isso o escalonador adaptativo) | A ordem entre os níveis mudou com escrita, hot rows, clientes e dispositivos (por exemplo, RC contra RR inverte entre 10% e 50% de escrita). | Confirma |

## 2. Ports e Grittner (VLDB 2012; PostgreSQL 9.1)

| # | Afirmação da literatura | O que medimos | Veredito |
|---|---|---|---|
| P1 | O SSI custa menos de 7% frente ao SI (5% no DBT-2++, 10 a 20% de CPU no SIBENCH) | Sem conflito (10.000 dispositivos, rajadas de 500 e 1.000) o SER fica no nível do RR e do RC (12.719 contra 10.091 RR e 13.020 RC). Com disputa (10 e 100 hot rows) o SER faz de 13% a 62% do TPS do RR. | Confirma só sem conflito; **contraria** com disputa |
| P2 | Falhas de serialização raras (0,004% a 0,76% no RUBiS) | Desistência após 10 tentativas de 5,9% (1a, 10 hot rows, 50% de escrita) a 19% no SER na rajada contínua com 10 dispositivos; 0% com 10.000. | **Contraria** nos regimes disputados |
| P3 | S2PL é muito pior que SI e SSI | Não implementamos S2PL. | Não se aplica |
| P4 | Réplicas por log shipping não são serializáveis; sem transações distribuídas | Uma instância só, sem réplicas. | Não se aplica |

Nota: os 7% vêm de cargas com poucos conflitos de leitura e escrita entre transações. A nossa mistura (contador, sessão, ingestão) tem linhas pequenas e muito disputadas. Cinco explicações foram testadas e descartadas (itens 15, 20, 22, 23 e 25 de `anotacoes.md`); a causa continua em aberto.

## 3. Zendaoui e Hidouci (2015; PostgreSQL 9.2.4)

| # | Afirmação da literatura | O que medimos | Veredito |
|---|---|---|---|
| Z1 | Com 75% e 50% de escrita o SSI fica bem abaixo do SI | SER/RR de 0,13 a 0,62 com 50% de escrita e 10 e 100 hot rows (1a); SER bem abaixo do RR em todos os Zipf (1b). | Confirma |
| Z2 | Com 100% de escrita em poucas linhas os dois degradam e os abortos sobem | Rajada só de ingestões (100% de escrita) com 10 dispositivos: RR e SER caem (RR 1.546, SER 622 TPS efetivo, contra 10.091 e 12.719 com 10.000 dispositivos); desistência do SER de 14% a 24% na rajada contínua e cerca de 38% na rajada única. | Confirma |

Obs.: citamos os resultados dos autores, não a conclusão otimista.

## 4. Kalay (2025; PostgreSQL 15.4, pgbench, 8 clientes) (credibilidade menor, usar como complemento)

| # | Afirmação da literatura | O que medimos | Veredito |
|---|---|---|---|
| K1 | Sob muita atualização o RC supera SI e SSI | RC acima de RR e SER com 50% e 90% de escrita (1a, 1b, 1c). | Confirma |
| K2 | O motivo é a repetição das transações abortadas (SI repete cerca de 40%, SSI 18%) | Experimento 4: no SER, de 1 para 10 tentativas o TPS efetivo cai de 7.429 para 2.451 e o p95 sobe de 11 para 36 ms, em troca de desistência de 18,9% para 5,9%. A espera de 1 ms melhora o SER em 12%, mas ele continua cerca de 3,6 vezes abaixo do RR. | Confirma em parte: o retry amplifica, mas não explica sozinho |
| K3 | Com leitura enviesada, SI custa 3% e SSI de 3 a 5% de TPS frente ao RC | Com 10% de escrita e 100 hot rows o RR ficou no nível do RC; o SER fez cerca de 31% do TPS do RC (11.074 contra 35.628). | RR confirma; SER **contraria** |
| K4 | RC erra cerca de 2% das leituras | Medimos lost update no contador: RC com `DEFAULT` falhou em todas as execuções. Com `FOR_UPDATE` ou `ATOMIC` o RC fecha o contador (experimento 3). Não medimos leituras erradas. | Confirma na direção (RC perde integridade); não mede a mesma coisa |
| K5 | Na escrita enviesada RC e SI deixam contas negativas, o SSI nenhuma | Write skew do invariante da sessão: RC e RR violam o limite em todos os regimes, SER teve 0 violações em todas as execuções (1a, 1b, 1c, 2, 3, 4 e 5). | Confirma |

## 5. Lacuna da literatura (Q4: sincronização intermitente; Tsai 2022 e Al-Qerem 2025, sem banco relacional)

| # | Afirmação | O que medimos | Veredito |
|---|---|---|---|
| Q1 | Não há avaliação do PostgreSQL sob rajadas após reconexão e hot rows de IoT vestível | Experimento 2 (rajada contínua) e 2b (rajada única): com poucos dispositivos o SER leva de 4,4 a 15,8 vezes mais que o RC para drenar a rajada; com 10.000 dispositivos fica de 0,9 a 1,7 vezes. Desistência do SER de 19% (10 dispositivos) e 7% (100) na rajada contínua, 0% com 10.000. | Lacuna preenchida: o nível que vence depende de quantos dispositivos disputam as mesmas linhas |

Obs.: o Al-Qerem 2025 tem Expression of Concern da revista, citar com cautela.

## 6. Hipóteses do próprio trabalho (`proximo-passo.md`)

| # | Hipótese | Resultado | Veredito |
|---|---|---|---|
| H1 | Com disputa baixa (100 hot rows), RR vence ou empata | RR 40.024 contra RC 35.628 com 10% de escrita; com 50% e 90% o RC vence. | Confirma em parte |
| H2 | Com disputa alta e pouca escrita, SER fica perto do RR (custo abaixo de 7%) | SER/RR de 0,38 (10 hot rows) a 0,28 (100 hot rows) com 10% de escrita; só com 1 hot row chega a 0,97. | **Contraria** |
| H3 | Com muita escrita e disputa alta, RC supera RR e SER | RC 12.967, RR 5.278, SER 1.343 (10 hot rows, 90% de escrita). | Confirma, com a ressalva da integridade |

## 7. Limites desta comparação
- Valores absolutos não são comparáveis aos artigos (hardware, versão do PostgreSQL e carga diferentes).
- Com 3 repetições (5 na rajada única) e CV (desvio amostral) de até 131% e acima de 25% em 4 a 15 pontos por experimento, só diferenças grandes sustentam um veredito; a ordem entre RC e RR com disputa baixa não é confiável.
- Uma máquina, Docker sobre WSL2.
- A causa do SER lento fica como pergunta aberta (itens 15, 20, 22, 23, 24 e 25 de `anotacoes.md`).
