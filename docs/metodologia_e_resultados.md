# Ordem das execuções, resultados e justificativa do método (07/12/2026)

Documento para sustentar a seção de metodologia: cada execução tem um motivo, e a ordem conta como o desenho foi sendo corrigido. Os detalhes de cada decisão estão em `anotacoes.md` (numeração dos itens entre parênteses). Os nomes das pastas usam UTC (3 h à frente do horário local).

## 1. Ordem cronológica das execuções e por que cada uma foi feita

| # | Pasta (results/) | O que foi | Por que |
|---|---|---|---|
| 1 | `smoke_20261128_134230` | Teste rápido da carga e do runner | Validar que o runner roda e que a integridade detecta lost update (RC) e write skew (RC e RR), e não no SER. |
| 2 | `pilot_cpu_20261128_135200` e `pilot_128_*` (28 e 30/11) | Pilotos de gargalo do gerador | Rodando o gerador no host, o TPS ficava preso em 4.000 a 7.500 sem saturar CPU. Dentro da rede do Docker o mesmo piloto chegou a cerca de 26.000 TPS. Decisão: gerador dentro do Docker (item 10). |
| 3 | `pilot_ceiling_*` (30/11 e 01/12) | Teto de TPS do banco | Saber se o PostgreSQL (4 CPUs) satura antes do gerador (3 CPUs). |
| 4 | `exp1a_..._20261201_021147` | 1a, primeira passagem (v1) | Primeira rodada de isolamento x hot rows x escrita. Teve deriva: a repetição 1 ficou cerca de 7% mais lenta e coincidiu com a ordem fixa dos pontos (itens 12 e 13). Guardada só como histórico, com ressalva. |
| 5 | `check_theta_*`, `peak_check_*` (01/12) | Checagens do amostrador Zipf e do pico | Confirmar que o Zipf próprio cobre theta de 0,1 a 1,3. |
| 6 | `smoke_1b_*`, `smoke_1c_*` (01/12) | Testes rápidos de 1b e 1c | Conferir a configuração e a ordem embaralhada antes das rodadas longas (item 14). |
| 7 | `exp1a_..._20261201_223734` | 1a, segunda passagem (v2) | Repetição com ordem embaralhada e uma execução descartada por nível de isolamento. Serve também de replicação independente da v1. |
| 8 | `exp1c_clients_20261202_001411` | 1c: isolamento x clientes (8, 32, 128) x escrita | Escalonamento com o número de clientes (10 hot rows). |
| 9 | `exp1b_zipf_20261202_021123` | 1b: isolamento x escrita x Zipf (0,1 a 1,3) | Comparar o formato das curvas com o TxnSails (mesma faixa de Zipf; 100 hot rows). |
| 10 | `diag_ser_sem_sessao_20261202_015210` | Diagnóstico: SER sem a transação de sessão | O SER saiu muito abaixo do RR no experimento 1, contra a literatura. Testar se a transação de sessão era a causa (item 15). Refutado. |
| 11 | `smoke_exp2_*` (02/12) | Teste rápido da rajada | Validar o modo de rajada e as métricas de drenagem; ajustar `burst_size` para [100, 500, 1000] (item 17). |
| 12 | `exp2_burst_ingest_20261206_180229` | Experimento 2: rajada só de ingestões | A lacuna da literatura: rajada após reconexão e poucas linhas disputadas (`devices` de 10, 100, 10.000). |
| 13 | `exp3_locking_20261206_194109` | Experimento 3: DEFAULT x FOR_UPDATE x ATOMIC | Testar a hipótese de que o contador atômico aproxima o SER do RR (item 20). Refutada. |
| 14 | `smoke_exp2b_*` e `exp2b_single_burst_20261206_215332` | Experimento 2b: rajada única | O experimento 2 tem censura (rajadas que não terminam na janela). A rajada única mede a drenagem completa sem acúmulo (item 21). |
| 15 | `diag_pred_locks_20261207_005529` e `..._010310` | Diagnóstico: locks de predicado | Hipótese de promoção de locks de tupla para página. Padrão contra elevado, mesma carga. Refutada (item 22). |
| 16 | `exp4_retry_policy_20261208_020339` | Política de retry: max_tries x espera exponencial | Testar se o retry imediato explica o SER lento. Refutado como causa principal (item 23). |
| 17 | `exp5_readonly_20261208_030849` | Leituras como READ ONLY | Hipótese 2 do item 24: o gerador não marcava as leituras como somente leitura, o que o PostgreSQL recomenda para o SSI. Refutada (item 25). |

Por que um experimento por vez: o banco é o mesmo, o runner recria as tabelas a cada ponto e a CPU do PostgreSQL já satura; rodar em paralelo contaminaria as medições.

## 2. Método comum a todas as rodadas (para justificar no texto)
- Gerador Java 21 com JDBC puro, dentro da rede do Docker; PostgreSQL 15.8 fixo, 4 CPUs e 6 GB. Controle explícito de isolamento e retry, sem camada de framework.
- Cada ponto: reset do esquema, carga inicial, VACUUM ANALYZE e CHECKPOINT; 5 s de aquecimento e 60 s de medição (rajada única: sem aquecimento); 3 repetições (5 na rajada única).
- Ordem dos pontos embaralhada dentro de cada repetição (semente fixa) e uma execução descartada por nível de isolamento: evitam que a deriva do sistema se confunda com o efeito do nível (itens 12 a 14).
- Integridade em toda execução: soma dos contadores contra commits (lost update), `readings` contra ingestões, invariante da sessão auditado a cada 200 ms (write skew).
- Retry próprio em 40001 e 40P01, 10 tentativas sem espera nos experimentos principais (item 9).
- Valores absolutos não são comparáveis aos artigos; compara-se o formato das curvas e quem vence por regime.

## 3. Resultados principais (dados de 01 a 07/12)
1. A ordem entre níveis depende do regime. RC lidera em TPS (pela média) em 7 dos 9 regimes do 1a (RR vence com 100 hot rows e 10% de escrita e empata com 1 hot row e 90%), mas é o único com lost update (todas as execuções com DEFAULT) e, junto com o RR, com write skew. A ordem foi igual entre v1 e v2 em 7 de 9 regimes (mediana da razão v2/v1 de 0,92).
2. O SER fica bem abaixo do RR: SER/RR de 0,13 a 0,62 com 10 e 100 hot rows, e 0,89 a 0,97 com 1 hot row (onde o RR também aborta muito). Contraria o TxnSails (SER vence com disputa alta e pouca escrita) e os menos de 7% de Ports e Grittner.
3. A causa do SER lento não foi encontrada. Já descartadas, cada uma por teste: a transação de sessão (item 15), o contador DEFAULT (item 20) e a promoção de locks de predicado para página (item 22). Com 10.000 dispositivos (experimentos 2 e 2b) o SER fica próximo do RC, então não é custo fixo do SSI.
4. Rajada (lacuna da literatura): com poucos dispositivos o SER leva de 4 a 16 vezes mais que o RC para drenar uma rajada; desistências do SER de 19% (10 dispositivos) e 7% (100) na rajada contínua, 0% com 10.000.
5. Zipf: RC fica de 1,2 a 1,9 vezes acima do RR com 50% e 90% de escrita em todos os thetas; SER de 3 a 9 vezes abaixo do RR. O formato do RC contra o RR concorda com o TxnSails.
6. Clientes: RC e RR sobem de 8 para 32 e caem em 128 (PostgreSQL com 4 CPUs satura); o SER é quase plano.
7. Locking: FOR_UPDATE e ATOMIC corrigem o lost update do RC com custo dentro do ruído; no SER, FOR_UPDATE reduz as desistências (10,4% para 6,0% no ponto de 10 hot rows e 90% de escrita).

Limites do que se pode afirmar: CV (desvio amostral) de até 131% e acima de 25% em 4 a 15 pontos por experimento, com 3 repetições (só diferenças grandes valem); a ordem RC contra RR em disputa baixa não é confiável; uma máquina, Docker sobre WSL2, PostgreSQL com 4 CPUs; deriva pequena de causa desconhecida entre repetições.

## 4. Política de retry (ameaça principal à validade): testada em 08/12, item 23
Motivo: o SER mostra `raw_tps` alto e `effective_tps` baixo, ou seja, muito trabalho em tentativas abortadas, e as 10 tentativas imediatas (sem espera) podem agravar isso. Kalay (2025) aponta a repetição de transações abortadas como o que muda o ranking. Se o SER melhorar muito com espera, a conclusão passa de "o SER é lento" para "o SER é lento com esta política de retry"; se não melhorar, a política deixa de ser explicação e a pergunta fica mais forte. Em qualquer caso, a causa real do SER lento fica aberta como trabalho futuro (por exemplo, locks de predicado do índice btree, sem parâmetro de ajuste, e rodar o TxnSails).

Desenho (`experiments/exp4_retry_policy.yaml`): mistura completa, 10 hot rows, 50% de escrita, 32 clientes (mesmo ponto do 1a, então o ponto `max_tries=10` sem espera replica o 1a), isolamento RR e SER, `max_tries` em {1, 3, 10}, espera exponencial com salto completo (`retry_backoff_ms` 0 ou 1 ms de base, teto de 100 ms).

Resultado (item 23): o ponto de 10 tentativas sem espera replicou o 1a (SER 2.451 contra 2.468 TPS). Com espera de 1 ms o SER foi a 2.743 (+12%) e a desistência caiu de 5,9% para 3,6%, mas continua cerca de 3,6 vezes abaixo do RR. De 1 para 10 tentativas o TPS efetivo do SER cai de 7.429 para 2.451, em troca de desistência de 18,9% para 5,9%. Conclusão: a política de retry amplifica o problema, mas não o explica; a causa do SER lento segue em aberto. Em 08/12 também foi testado marcar as leituras como `READ ONLY` (item 25), sem efeito no SER.

## 5. Trabalhos futuros declarados
Latência de rede emulada (`tc netem`), rodar o TxnSails, mais repetições e mais de uma máquina, e a causa do SER lento.
