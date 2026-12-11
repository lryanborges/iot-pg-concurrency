# Anotações (peculiaridades para lembrar)

Arquivo vivo: cada item tem a fonte. Itens marcados como "decisão minha" não vêm de artigo nem de documentação.

## PostgreSQL

### 1. O PostgreSQL não repete a transação: aborta, devolve o erro, e a aplicação deve tentar de novo
- Em Repeatable Read: "Applications using this level must be prepared to retry transactions due to serialization failures."
- Em Serializable: "like the Repeatable Read level, applications using this level must be prepared to retry transactions due to serialization failures."
- Mensagens típicas:
  - Repeatable Read: `ERROR: could not serialize access due to concurrent update`
  - Serializable: `ERROR: could not serialize access due to read/write dependencies among transactions`
- Fonte: documentação do PostgreSQL 15, capítulo 13.2 (Transaction Isolation), https://www.postgresql.org/docs/15/transaction-iso.html
- Consequência no experimento: o runner implementa o retry no cliente (`Client.java`). Sem ele, mediríamos só quanto cada nível aborta, e não o trabalho útil entregue.

### 2. O deadlock é detectado só depois de `deadlock_timeout`, que é configurável
- Definição da documentação: "the amount of time to wait on a lock before checking to see if there is a deadlock condition. The check for deadlock is relatively expensive, so the server doesn't run it every time it waits for a lock."
- Padrão: 1 s ("probably about the smallest value you would want in practice"). No experimento está explícito em `config/postgresql.conf` como `deadlock_timeout = 1s`.
- Quem pode alterar: superusuários e usuários com o privilégio `SET` apropriado.
- Ao detectar, o PostgreSQL aborta uma das transações com o erro SQLSTATE 40P01.
- Fonte: https://www.postgresql.org/docs/15/runtime-config-locks.html

### 3. Códigos de erro que o runner trata como "tente de novo"
- `40001` (`serialization_failure`): conflito de serialização (Repeatable Read e Serializable).
- `40P01` (`deadlock_detected`): deadlock.
- Qualquer outro erro conta como falha não recuperável (`other_errors`).

### 4. Snapshot depende do nível de isolamento
- Read Committed: cada comando SELECT enxerga o banco como estava no instante em que aquele comando começou.
- Repeatable Read: o snapshot é fixado no início do primeiro comando da transação, e todos os comandos seguintes enxergam o mesmo estado. "never sees either uncommitted data or changes committed during transaction execution by concurrent transactions."
- A documentação não define "snapshot" formalmente nessa página.
- Fonte: https://www.postgresql.org/docs/15/transaction-iso.html

## pgbench

### 5. O que é
- "pgbench is a simple program for running benchmark tests on PostgreSQL." Ferramenta de linha de comando que vem com o PostgreSQL e executa scripts de transações com vários clientes concorrentes, medindo TPS e latência.
- Fonte: https://www.postgresql.org/docs/15/pgbench.html

### 6. CORREÇÃO: o pgbench NÃO repete transações por padrão
- `--max-tries`: o padrão é 1, e "transactions with serialization/deadlock errors are not retried". Para ter retry é preciso passar `--max-tries` maior que 1.
- Quando o retry está ligado, a transação é repetida após o rollback "until they complete successfully or reach the maximum number of tries / the maximum time of retries (`--latency-limit`) / the end of benchmark (`--time`)".
- A documentação dessa página NÃO fala em pausa ou backoff entre as tentativas.
- Erro meu: eu havia dito que "sem espera é o comportamento padrão do pgbench". O que a documentação sustenta é só que o retry existe por opção. Se há ou não pausa entre tentativas, eu não confirmei (precisaria ler o código-fonte do pgbench).
- O `--max-tries` do nosso `max_tries` é uma analogia de nome. A política de 10 tentativas sem espera é decisão minha.

## Decisões de projeto a discutir

### 7. Quantas tentativas (`max_tries`) e com ou sem espera (decidido, ver item 9)
- Valor atual: 10 tentativas, sem espera entre elas. Decisão minha, sem respaldo em artigo.
- Pontos para decidir:
  - Sem espera, a tentativa seguinte volta a competir imediatamente, o que pode inflar abortos em disputa alta.
  - Com 10 tentativas, transações que abortam 10 vezes viram `failed_given_up`; esse número é sensível ao limite escolhido.
  - O Kalay (2025) relata que sob muita atualização as transações abortadas são repetidas e isso derruba o SI e o SSI (cerca de 40% e 18% de repetição). Convém que nossa política de retry seja descrita e que possamos variá-la (extra "impacto dos retries").
- Proposta: manter 10 sem espera nos experimentos principais e, no extra, comparar com `max_tries` em {1, 3, 10} e com espera exponencial.

### 8. A rajada (BURST) usa a mesma mistura aleatória de transações
- No código, cada transação lógica é sorteada em `workload.next(rnd)` (`Client.java`), tanto no modo constante quanto na rajada. O tipo (escrita ou leitura, e qual) e os parâmetros (linha do contador, grupo, dispositivo) são aleatórios.
- Reprodutibilidade: cada cliente usa seu próprio gerador `Random` com semente `seed * 1000 + id_do_cliente`. A mesma semente produz a mesma sequência de transações por cliente.
- O que a rajada muda é só o tempo: todos os clientes começam juntos e enviam `burst_size` transações seguidas, depois ficam ociosos até o próximo período.
- Limitação: um dispositivo real que volta a conectar enviaria leituras acumuladas (ingestões), e não uma mistura com leituras e contadores. Opção a decidir: criar uma rajada composta só por ingestões (mais fiel ao cenário) além da mistura atual.

## Decisões tomadas

### 9. Política de retry (decidida em 30/11/2026)
**Decisão.**
- Experimentos principais (1, 2 e 3): retry no cliente em 40001 e 40P01, até 10 tentativas por transação lógica, sem espera entre elas, com os mesmos parâmetros em cada tentativa.
- Extra "impacto dos retries": comparar `max_tries` em {1, 3, 10}, cada um sem espera e com espera exponencial.
- A latência de uma transação conta do início da primeira tentativa até o commit. Transações que esgotam as tentativas contam em `failed_given_up` e não entram no `effective_tps`.

**Por que (argumentos para defender).**
1. A documentação do PostgreSQL 15 diz que aplicações em Repeatable Read e Serializable devem estar preparadas para repetir transações com falha de serialização (item 1). Medir sem retry avaliaria um uso que a própria documentação desaconselha.
2. Kalay (2025) mostra que, sob muita atualização, o Read Committed supera o SI e o SSI porque as transações abortadas são repetidas (cerca de 40% no SI e 18% no SSI). A comparação entre níveis depende da política de retry, então ela precisa ser explícita e controlada.
3. Reportar `raw_tps` e `effective_tps` separa o trabalho útil do trabalho desperdiçado, e a diferença entre os dois é o custo do conflito.
4. Variar a política no extra separa o custo do isolamento do custo da política de retry. Sem isso, não dá para saber se o SI e o SSI perderam por causa do nível ou da nossa escolha.
5. As integridades medidas (`counter_ok` e violações da sessão) mostram o que o Read Committed entrega em troca do TPS maior. Assim o resultado é TPS contra integridade e não só velocidade.

**O que NÃO afirmar.**
- Não afirmar que o pgbench usa retry sem espera por padrão. O `--max-tries` padrão do pgbench é 1 (sem retry), e a documentação não fala em pausa entre tentativas (item 6).
- Não afirmar que o valor 10 vem de artigo. É decisão do projeto, justificada só como limite contra laço infinito.
- Não afirmar que o Kalay testou espera entre tentativas. Isso é hipótese nossa, testada no extra.

**Ponto fraco a admitir.** Sem espera, a tentativa seguinte volta a competir imediatamente, o que pode inflar os abortos em disputa alta. Por isso os resultados principais valem para essa política e o extra mostra o quanto ela pesa.

**Pendência de código.** O runner ainda não tem espera entre tentativas. Antes do extra, acrescentar `retry_backoff` (nenhuma ou exponencial) em `Params` e `Client`.

### 10. Onde roda o gerador de carga (decidido em 30/11/2026)
**Decisão.** O gerador roda dentro da rede do Docker (serviço `loadgen`), e não no host pela porta publicada.

**Medição (piloto `pilot_128.yaml`, Read Committed, 100 hot rows, uma execução por condição).**

| Clientes | Escrita | Host (porta publicada) | Dentro do Docker |
|---|---|---|---|
| 32 | 0,1 | 4.697 TPS, p95 15,6 ms | 26.568 TPS, p95 4,8 ms |
| 32 | 0,9 | 4.072 TPS, p95 15,0 ms | 12.913 TPS, p95 6,0 ms |
| 128 | 0,1 | 5.804 TPS, p95 45,9 ms | 26.519 TPS, p95 29,9 ms |
| 128 | 0,9 | 4.065 TPS, p95 65,4 ms | 12.198 TPS, p95 30,1 ms |

- No host, o TPS ficou preso em cerca de 4.000 a 7.500 sem saturar CPU (28/11: 7.000 a 7.500, JVM com 0,9 núcleo e container com 160% de 400%). A mesma configuração variou de 7.275 (28/11) para 4.697 (30/11), o que mostra que o caminho pela porta publicada também é instável.
- Dentro do Docker, com 128 clientes e 10% de escrita, o PostgreSQL ficou em cerca de 459% de CPU (limite de 400%) e o gerador em cerca de 234% (limite de 300%). O teto de cerca de 26.000 TPS é a CPU do banco, e isso é o que queremos medir.
- A diferença é de 3 a 6 vezes, muito maior que a variação entre execuções, embora cada condição tenha sido medida uma vez.

**Confirmação com 3 repetições (30/11, noite, com o `softmedical-db` parado; `pilot_ceiling.yaml`).** TPS efetivo, média e desvio:

| Clientes | Escrita | Host | Dentro do Docker |
|---|---|---|---|
| 32 | 0,1 | 4.822 (desvio 359) | 33.740 (desvio 4.145) |
| 32 | 0,9 | 3.116 (desvio 471) | 13.778 (desvio 2.963) |
| 128 | 0,1 | 6.290 (desvio 726) | 22.027 (desvio 2.533) |
| 128 | 0,9 | 4.149 (desvio 675) | 11.462 (desvio 953) |

- Nenhuma faixa se sobrepõe: o máximo do host (7.316) fica abaixo do mínimo do Docker (9.705) em todas as condições.
- No host, 128 clientes rendem mais que 32 em leitura pesada (6.290 contra 4.822), o que indica que o limite está no caminho de rede e não no banco. No Docker acontece o inverso (33.740 com 32 e 22.027 com 128): o banco satura e a disputa pelas 4 CPUs piora com mais clientes, comportamento esperado de um banco limitado pela CPU.
- A variação no Docker é maior em valor absoluto (coeficiente de variação de 11% a 21%). Com 3 repetições as barras de erro serão largas. Outros programas abertos (navegadores, Spotify) estavam rodando; nas execuções oficiais, fechá-los.

**Causa.** Não foi isolada com certeza. O que se mediu é que a rota host para o container, pelo Docker Desktop (Windows, WSL2), limita o TPS e aumenta a latência. A explicação é a latência extra de cada ida e volta nessa rota, mas isso é inferência.

**Como defender.** Banco e gerador no mesmo ambiente (rede do Docker) removem a rede do host como variável. O gerador fica perto de saturar (cerca de 78% dos 300% de CPU em leitura pesada), então é preciso conferir `docker stats` nos experimentos de maior TPS.

### 11. Latência de rede emulada com `tc netem` (testado em 30/11/2026, ainda não usado)
**Por que.** A ideia de rodar dados IoT vindos de outros computadores muda o experimento principalmente pela latência de rede: transações com várias idas e voltas seguram seus locks por mais tempo. Isso pode ser emulado no Docker, sem outras máquinas, e vira um fator controlado. Computadores reais do laboratório ficam como trabalho futuro ou checagem de realismo (decisão de escopo discutida em 30/11).

**Teste de viabilidade.** Container descartável (`alpine` com `iproute2`, permissão `NET_ADMIN`) na rede do compose, ping até o container do PostgreSQL:
- Kernel do Docker Desktop: `6.18.58.1-microsoft-standard-WSL2`.
- Sem atraso: RTT médio de 0,16 ms.
- Com `tc qdisc add dev eth0 root netem delay 20ms`: RTT médio de 20,4 ms.
- Conclusão: o módulo `netem` existe e funciona. O atraso é aplicado só aos pacotes que saem do container, então o RTT é igual ao atraso configurado (20 ms de `delay` dá 20 ms de RTT, e não 40).

**Ainda não testado.** O efeito sobre o TPS do experimento de verdade e a perda de desempenho do próprio `netem` sob 20 mil TPS.

**Como usar quando chegar a hora.** Dar `cap_add: [NET_ADMIN]` ao serviço `loadgen`, instalar `iproute2` no `Dockerfile` e aplicar o `netem` antes de iniciar o gerador. Valores sugeridos: 0, 1, 5 e 20 ms de RTT.

**Limites.** Atraso fixo, sem variação (jitter) nem perda de pacotes, que uma rede real tem. Serve para isolar o efeito da latência, não para representar uma rede específica.

### 12. Experimento 1a: qualidade dos dados e achados preliminares (01/12/2026)
**Execução.** 81 de 81 execuções, saída 0, `other_errors` = 0 em todas. Dados em `results/exp1a_isolation_hotrows_write_20261201_021147/` (`results.csv` bruto e `resumo.csv` gerado por `analysis/summarize.py`).

**Qualidade.**
- Integridade das leituras (`readings_ok`): 81 de 81.
- Contador (`counter_ok`): falso em todas as 27 execuções em Read Committed (lost update, esperado com a estratégia `DEFAULT`) e verdadeiro em todas as 54 em RR e SER.
- Limite da sessão: nenhuma violação em Serializable, em nenhum ponto. Violações em RC e RR.
- Gerador: no ponto de maior TPS (RC, 100 hot rows, 10% de escrita, cerca de 40.000 TPS) o PostgreSQL ficou em 403% de CPU (limite 400%) e o gerador em 224% (limite 300%). O banco satura antes do gerador.
- Deriva: a repetição 1 ficou cerca de 7% abaixo das repetições 2 e 3 (0,954 contra 1,023 e 1,022 do TPS relativo à média do ponto). A causa não foi isolada. Dentro da repetição 1, o TPS relativo foi 0,975 em RC, 0,949 em RR e 0,939 em SER; nas repetições 2 e 3 ficou entre 1,005 e 1,037. Ou seja, a repetição 1 foi mais lenta e mais ainda nos níveis que rodam depois. Como o runner executa todos os pontos de RC, depois todos de RR, depois todos de SER, a deriva ficou **confundida com o nível de isolamento** e penaliza RR e SER em cerca de 5% a mais que o RC. Isso não muda os efeitos grandes do 1a (RC contra SER chega a 3 vezes ou mais), mas exige cautela nas comparações próximas (RR contra SER sob disputa máxima, RC contra RR com 10% de escrita). O aquecimento de 5 s por execução já existia e não cobre esse efeito, que dura a repetição inteira. Correção prevista nos próximos experimentos: embaralhar a ordem dos pontos dentro de cada repetição (com semente fixa) e descartar execuções iniciais (uma por nível de isolamento).
- Variação: coeficiente de variação acima de 25% em 4 de 27 pontos (por exemplo SER com 10 hot rows e 90% de escrita, 49,9%). Com 3 repetições, as barras de erro desses pontos são largas.

**Achados preliminares (TPS efetivo, média de 3 repetições).**
- RC tem o maior TPS efetivo em quase todos os pontos, mas perde atualizações do contador. Esse TPS não é comparável com o dos níveis seguros sem a estratégia `ATOMIC` (experimento 3).
- Com 100 hot rows e 10% de escrita: RC 39.293, RR 37.869 (desvio de 5.560, faixas se sobrepõem), SER 12.005.
- Com 100 hot rows e 90% de escrita: RC 18.248, RR 12.116, SER 1.421.
- Com 1 hot row e 10% de escrita: RC 20.431, RR 16.899, SER 13.717 (SER 19% abaixo de RR, desvio de cerca de 1%).
- Com 1 hot row e 90% de escrita: RR 1.603 (desvio de 255) e SER 1.831 (desvio de 28), então a disputa máxima reduz a diferença entre os dois.
- Abortos: SER aborta de 12% a 14% das tentativas mesmo com 100 hot rows e 10% de escrita. Causa não investigada. Hipótese a testar: a transação de sessão lê todas as linhas do grupo, e o SSI pode estar gerando falsos positivos. Teste possível: rodar sem a transação de sessão.
- `failed_given_up` chega a 5,7% (RR, 1 hot row, 90% de escrita), o que mostra que o limite de 10 tentativas importa nesses pontos.

**Hipóteses da literatura (preliminar, falta o 1b e o 1c).**
- Ports e Grittner (SSI custa menos de 7% frente ao SI): não reproduzido neste workload. SER ficou entre 19% e 88% abaixo de RR, exceto sob disputa máxima.
- Muita escrita favorece RC (TxnSails, Kalay): consistente em TPS bruto, mas RC perde integridade.
- SI vence com disputa baixa (TxnSails): RR empata com RC só com 10% de escrita e fica 14% a 34% abaixo com 50% a 90%.

### 13. Decisão sobre os dados do 1a: manter como "primeira passagem" com ressalva (01/12/2026)
**Decisão.** Os dados de `results/exp1a_isolation_hotrows_write_20261201_021147/` ficam preservados sem alteração, rotulados como primeira passagem (v1). Os experimentos serão executados de novo mais tarde, com a ordem corrigida. A v1 não é descartada.

**Motivos para manter.**
1. A execução foi íntegra: 81 de 81, `other_errors` zero, integridade das leituras em todas, contador e sessão com o comportamento esperado por nível (item 12).
2. Os efeitos grandes (RC contra SER de 3 vezes ou mais, perda de atualizações no RC, ausência de write skew no SER) são muito maiores que a deriva medida (cerca de 5% a 10%) e não dependem dela.
3. Refazer custa cerca de 1,6 h de máquina, e os dados já servem para validar o pipeline (runner, CSV, `summarize.py`).
4. Os dados originais permitem comparar duas passagens depois: se a repetição 1 voltar a ser mais lenta com a ordem embaralhada, a causa é efeito de partida do sistema e não da ordem dos pontos. Se não voltar, a ordem era a causa. Sem a v1 essa pergunta não teria resposta.

**Motivos para a ressalva (o que há de errado na v1).**
1. A repetição 1 ficou cerca de 7% abaixo das repetições 2 e 3 (TPS relativo à média do ponto: 0,954 contra 1,023 e 1,022).
2. A queda durou a repetição inteira (cerca de 30 min) e foi maior nos níveis executados depois: 0,975 em RC, 0,949 em RR, 0,939 em SER.
3. O runner executa todos os pontos de RC, depois RR, depois SER. A deriva ficou então **confundida com o nível de isolamento** e penaliza RR e SER cerca de 5% a mais que o RC.
4. Quatro pontos têm coeficiente de variação acima de 25% (por exemplo SER com 10 hot rows e 90% de escrita, 49,9%), e com 3 repetições as médias deles são pouco confiáveis.
5. A causa da deriva não foi isolada (aquecimento do sistema, térmica e alocação de arquivos de WAL são hipóteses, nenhuma testada).

**Como usar a v1.** Pode ser citada para efeitos grandes, integridade, invariantes e como validação do método. Não usar para comparações próximas (RR contra SER sob disputa máxima, RC contra RR com 10% de escrita) nem para afirmar valores absolutos em tabelas finais. Qualquer número do texto final vem da passagem corrigida.

**Correção para as próximas passagens.** Embaralhar a ordem dos pontos dentro de cada repetição, com semente fixa, e descartar execuções iniciais (uma por nível de isolamento). Implementado em 01/12 (item 14).

### 14. Correção da ordem e testes rápidos do 1b e do 1c (01/12/2026)
**Mudanças no runner.**
- `shuffle` (padrão ligado): a ordem dos pontos é embaralhada dentro de cada repetição, com `Random(seed * 7919 + repeticao)`. A semente de cada execução não depende da ordem (`seed + rep * 1.000.003 + indice_do_ponto`), então o resultado de cada ponto continua reproduzível. Para reproduzir a ordem da v1, usar `shuffle: false`.
- `discard_initial_runs` (padrão ligado): antes da matriz, uma execução completa por nível de isolamento (usando o primeiro ponto de cada nível), sem gravar no CSV. Custa de 1 a 3 execuções extras (cerca de 3,5 min com 3 níveis).
- Nova coluna `exec_order` no CSV: a posição real de cada execução, para analisar deriva por ordem de execução.

**Testes rápidos** (`smoke_1b.yaml` e `smoke_1c.yaml`, 6 s por ponto, sem valor estatístico).
- 1b: os cinco valores de Zipf (0,1 a 1,3) rodaram em RC e SER sem erro. O embaralhamento e as duas execuções descartadas apareceram no log.
- 1c: 8, 32 e 128 clientes rodaram nos três níveis, com 3 execuções descartadas (uma por nível, com 8 clientes).
- Nos 6 s do teste, o RC com Zipf 0,5 deu 5.936 TPS, contra 12.000 a 24.000 nos vizinhos. Repeti esse ponto 3 vezes com 10 s: Zipf 0,1 deu 25.065 a 25.479, Zipf 0,5 deu 22.172 a 24.521 e Zipf 0,9 deu 19.735 a 19.931. O valor baixo **não se reproduziu**: foi um solavanco isolado de causa desconhecida (não investigada). A tendência (TPS cai com Zipf maior) apareceu e foi estável.
- Consequência para a análise: pode haver execuções isoladas muito fora da curva. Conferir valores atípicos por ponto e usar `exec_order` para ver se coincidem no tempo. Considerar reportar a mediana junto da média.

**Ainda não feito.** Nenhum dos três experimentos foi rodado com o método novo.
## 15. Diagnostico do SER lento: sem a transacao de sessao (02/12/2026)

Pergunta: o SER ficou muito abaixo do RR no 1a e no 1c (H2 contrariada, custo bem acima dos 7% de Ports e Grittner). A causa seria a transacao de sessao (leitura da soma do grupo, predicado)?

Teste: `experiments/diag_ser_sem_sessao.yaml` (fator `tx_mix`: FULL x NO_SESSION; 10% de escrita, 10 hot rows, 32 clientes, 30 s, 3 repeticoes, ordem embaralhada). Resultados em `results/diag_ser_sem_sessao_20261202_015210/`. O CSV nao traz a coluna `tx_mix`: pontos 0, 2, 4 sao FULL e 1, 3, 5 sao NO_SESSION (confirmado pelas violacoes de sessao, so presentes em FULL).

| Nivel | FULL (TPS efetivo) | NO_SESSION | retries FULL | retries NO_SESSION |
|---|---|---|---|---|
| RC | 40.602 | 37.139 | 0 | 0 |
| RR | 33.643 | 26.211 | 25.262 | 42.628 |
| SER | 11.351 | 8.221 | 50.903 | 56.056 |

Conclusao: tirar a sessao NAO melhora o SER (cai de 11.351 para 8.221), logo a hipotese esta refutada. A lentidao do SER nao vem da transacao de sessao.

Ressalva: NO_SESSION tambem muda a mistura (a escrita passa a ser 50% INGEST e 50% COUNTER, e a leitura so READ_COUNTER), entao ha mais escritas no contador e mais conflito; por isso ate o RR cai. O teste isola a sessao, mas nao separa SSI de conflito no contador.

Hipotese que sobra: o ler-modificar-escrever do contador com a estrategia DEFAULT em 10 linhas gera muitos conflitos rw, e o SSI aborta mais que o SI. O experimento 3 (DEFAULT x FOR_UPDATE x ATOMIC) deve mostrar se o SER se aproxima do RR quando o contador usa `hits = hits + 1`. Vale incluir SER nesse experimento e citar a diferenca para Ports e Grittner (cujo SIBENCH e DBT-2++ tem outro padrao de conflito).

## 16. Experimento 1 concluido (01 e 02/12/2026): resumo e decisoes

Rodados com ordem embaralhada e uma execucao descartada por nivel (itens 12 a 14). Pastas: `exp1a_isolation_hotrows_write_20261201_223734`, `exp1c_clients_20261202_001411`, `exp1b_zipf_20261202_021123`. A primeira passagem do 1a (`..._20261201_021147`) fica guardada so como historico, com a ressalva do item 13.

Qualidade: 0 erros fora de 40001 e 40P01; sem deriva sistematica entre repeticoes (a repeticao 1 nao ficou mais lenta, o que descartou o efeito de partida); CV acima de 25% em 5 de 27 pontos (1a), 10 de 27 (1c) e 7 de 45 (1b), por isso a analise mostra desvio ou mediana. A repeticao 3 do RR no 1a ficou cerca de 14% acima da repeticao 1 e a do SER 6% abaixo; causa nao investigada, entra como limitacao.

Integridade: lost update so em RC com DEFAULT; RR e SER sempre com `counter_ok`; write skew (sessao) em RC e RR, nunca em SER.

Achados contra a literatura:
- Confirma: com muita escrita e disputa alta o RC vence em TPS efetivo (TxnSails, Kalay), pagando com lost update e write skew. O RR so empata ou ganha do RC com pouca escrita e disputa baixa.
- Contraria: o SER nunca vence e fica 3 a 4 vezes abaixo do RR com pouca escrita (TxnSails diz que ganha com disputa alta e pouca escrita; Ports e Grittner medem custo abaixo de 7%). Ver item 15 para o diagnostico.
- 1c: RC e RR sobem de 8 para 32 clientes e caem em 128 (PostgreSQL com 4 CPUs satura). Com 90% de escrita o aborto do RR chega a 59% com 128 clientes.
- 1b: o SER quase nao varia com o Zipf, porque ja esta limitado por outro conflito.

Decisao: nao mudar o workload antes do 1b. O diagnostico (item 15) mostrou que a lentidao do SER nao vem da transacao de sessao.

## 17. Experimento 2 (rajada so de ingestoes): decisoes de desenho (02/12/2026)

- Decisao do Luiz: a rajada e so de ingestoes (`tx_mix: INGEST_ONLY`), por ser o padrao base de um dispositivo IoT que reenvia leituras guardadas offline e para isolar o efeito da rajada da disputa por contadores e sessoes (que o experimento 1 ja mede).
- A disputa vem do fator `devices` (10, 100, 10.000): poucos dispositivos significam muitos clientes na mesma linha de `device_state`. Sem isso, com 10.000 dispositivos e 32 clientes quase nao ha conflito.
- Novas metricas por execucao: `bursts_total`, `bursts_late` (rajadas que passaram do periodo) e `burst_p50/p95/max_ms` (tempo do inicio nominal da rajada ate o cliente terminar). O CSV tambem passou a registrar `devices`, `tx_mix`, `burst_size` e `burst_period_ms`; os CSVs do experimento 1 nao tem essas colunas.
- Capacidade de ingestao medida no teste rapido: cerca de 15.000 TPS (RC e RR). Com rajada de 2.000 e 32 clientes a carga oferecida (32.000 TPS) era o dobro, entao todas as rajadas atrasavam; por isso `burst_size` ficou em [100, 500, 1000] (1000 x 32 / 2 s = 16.000 TPS, perto do teto).
- Matriz: isolamento x devices x burst_size, 32 clientes, periodo de 2 s: 27 pontos x 3 repeticoes = 81 execucoes (cerca de 1,7 h). Pasta: `exp2_burst_ingest_20261206_180229`.

## 18. Experimento 2: resultado e limitacao da metrica de rajada (06/12/2026)

Qualidade: 81 execucoes, 0 erros fora de serializacao e deadlock, `readings_ok` verdadeiro em todas.

Resultado (TPS efetivo):
- Disputa baixa (10.000 dispositivos): os tres niveis ficam proximos (rajada de 1000: RC 13.020, RR 10.091, SER 12.719). O custo do SSI aqui e pequeno, coerente com Ports e Grittner.
- Disputa alta (10 dispositivos): RC vence com folga (rajada de 1000: RC 5.459, RR 1.546, SER 622) e o SER desiste de 24% das transacoes apos 10 tentativas. Com rajada de 100 o RC drena sem atraso e RR e SER estouram o periodo em quase todas as rajadas.
- Este e o resultado que a literatura nao cobre (lacuna do trabalho): o nivel que vence na rajada com poucas linhas disputadas e o oposto do que o TxnSails preve para disputa alta.

Limitacao (viés de censura): so conto rajadas que terminam dentro da janela. Em sobrecarga poucas terminam, e o tempo medido fica enviesado para as rapidas (ex.: SER com 10 dispositivos e rajada de 1000 deu 0 de 0 rajadas completas). O tempo de rajada so e confiavel nos pontos sem sobrecarga; nos demais valem TPS efetivo, `failed_given_up` e a fracao de rajadas que estouraram o periodo.

Decisoes (06/12):
1. Na analise, mostrar a fracao de rajadas completas (`bursts_total` sobre 30 rajadas x clientes) ao lado do tempo, e marcar como "sobrecarga" os pontos com fracao baixa. Custo zero.
2. Implementar tambem a rajada unica (item 19), que mede a drenagem de forma limpa. Decisao do Luiz, depois de eu avaliar que so a analise cobriria o minimo mas deixaria sem numero justamente os pontos mais interessantes.
3. Ficam como trabalhos futuros: espera exponencial entre tentativas, latencia de rede emulada (`tc netem`) e rodar o TxnSails.

## 19. Experimento 3 (locking) e rajada unica: decisoes (06/12/2026)

- Experimento 3 (`exp3_locking.yaml`): isolamento x locking (DEFAULT, FOR_UPDATE, ATOMIC) x hot_rows (10, 100) x escrita (0,5 e 0,9), 32 clientes, carga constante e mistura completa: 36 pontos x 3 repeticoes = 108 execucoes (cerca de 2,2 h). Iniciado em 06/12 (UTC 19:41), pasta `exp3_locking_20261206_194109`. Pergunta principal: o SER chega perto do RR quando o contador usa ATOMIC (hipotese do item 15)?
- Decisao de ordem: experimento 3 primeiro; a rajada unica e implementada enquanto o 3 roda e compilada e testada so depois, para nao perturbar a medicao (compilar usa CPU do mesmo computador).
- Rajada unica: cada execucao envia uma unica rajada (todos os clientes sincronizados, `burst_size` transacoes cada), espera o banco drenar tudo e mede o tempo total e a latencia por cliente, sem acumulo de rajadas. Fatores: isolamento x devices x burst_size.

## 20. Experimento 3 (locking) concluido: resultado (06/12/2026)

Pasta: `exp3_locking_20261206_194109`. 108 execucoes, 0 erros fora de serializacao e deadlock, 0 violacoes de sessao no SER. `counter_ok` falso apenas em RC com DEFAULT (todas as 12 execucoes), como esperado. Variacao alta: 13 de 36 pontos com CV acima de 25%, e a repeticao 3 do RC ficou mais alta (18.738 contra 15.512 e 16.109), entao diferencas pequenas entre estrategias em RC e RR estao dentro do ruido.

TPS efetivo (desistencia %) por escrita, hot rows e nivel:

| Esc. | Hot | Nivel | DEFAULT | FOR_UPDATE | ATOMIC |
|---|---|---|---|---|---|
| 0,5 | 10 | RC | 21.581 | 19.207 | 19.388 |
| 0,5 | 10 | RR | 11.105 | 10.349 | 9.143 |
| 0,5 | 10 | SER | 2.517 (7,6) | 3.595 (3,7) | 3.100 (6,1) |
| 0,5 | 100 | SER | 3.008 (5,6) | 4.199 (3,0) | 4.161 (4,3) |
| 0,9 | 10 | RC | 12.976 | 12.759 | 13.327 |
| 0,9 | 10 | SER | 1.857 (10,4) | 2.448 (6,0) | 1.651 (13,4) |
| 0,9 | 100 | SER | 2.507 (7,0) | 2.001 (8,9) | 1.668 (13,5) |

Achados:
- Hipotese do item 15 REFUTADA: com ATOMIC o SER NAO se aproxima do RR (SER fica em 1.700 a 4.200 TPS, RR em 6.000 a 21.000). O ler-modificar-escrever do contador tambem nao e a causa principal.
- Ja foram eliminados, cada um sozinho: a transacao de sessao (item 15) e o contador DEFAULT (este item). Nao testamos os dois juntos. No experimento 2 (so ingestoes, 10.000 dispositivos) o SER fica proximo do RC (12.719 contra 13.020), entao a ingestao sozinha tambem nao explica. A causa continua sem diagnostico; fica como limitacao e como pergunta aberta.
- FOR_UPDATE e ATOMIC eliminam o lost update do RC (`counter_ok` verdadeiro) com custo pequeno ou dentro do ruido; essa e a conclusao pratica do experimento.
- No SER, FOR_UPDATE reduz as desistencias (por exemplo 10,4% para 6,0%) porque serializa os conflitos em fila em vez de abortar.

## 21. Rajada unica (experimento 2b) concluida e nova hipotese para o SER (06/12/2026)

Pasta: `exp2b_single_burst_20261206_215332`. 135 execucoes, 0 erros fora de serializacao e deadlock, `readings_ok` verdadeiro em todas, as 32 rajadas completas em todas as execucoes (sem censura). `burst_max_ms` e a drenagem total (tempo ate o ultimo cliente terminar).

Drenagem media em segundos (32 clientes, 5 repeticoes):

| Dispositivos | Rajada | RC | RR | SER (desistencia) |
|---|---|---|---|---|
| 10 | 100 | 0,6 | 1,3 | 4,9 (41%) |
| 10 | 500 | 5,0 | 6,9 | 22,4 (38%) |
| 10 | 1000 | 5,5 | 20,3 | 44,2 (38%) |
| 100 | 100 | 0,3 | 0,5 | 4,6 (36%) |
| 100 | 500 | 2,0 | 3,0 | 20,2 (34%) |
| 100 | 1000 | 6,4 | 4,7 | 30,3 (26%) |
| 10.000 | 100 | 0,3 | 0,3 | 0,3 (0%) |
| 10.000 | 500 | 1,1 | 2,4 | 1,9 (0%) |
| 10.000 | 1000 | 2,1 | 3,9 | 2,8 (0%) |

Ressalva: muitas celulas tem CV alto (ate 97% com desvio amostral), entao so as diferencas grandes valem (SER contra RC e RR com poucos dispositivos). O RC e o RR com muitos dispositivos ficam proximos e a ordem entre eles nao e confiavel.

Achado novo: com 100 dispositivos o SER desiste de 26% a 36% das ingestoes, enquanto o RR desiste de 0%. Com 100 dispositivos e 32 clientes quase nao ha colisao na mesma linha, entao isso nao e disputa real.

Hipotese (NAO verificada): locks de predicado do SSI em granularidade de pagina. No PostgreSQL, o SSI trava tuplas lidas e promove para pagina quando passa de `max_pred_locks_per_page` (padrao 2). Uma tabela pequena (10 a 100 linhas: `rate_counter`, `session`, `device_state` com poucos dispositivos) cabe em uma ou poucas paginas, entao transacoes que tocam linhas diferentes passam a conflitar (falso positivo) e abortam. Isso explicaria o SER lento em todo o experimento 1, a falha do `ATOMIC` em ajudar (item 20) e o SER bom com 10.000 dispositivos (linhas espalhadas em muitas paginas). Nem `config/postgresql.conf` nem o teste mexem nesse parametro.

Teste proposto (curto): repetir a rodada de diagnostico com `max_pred_locks_per_page` e `max_pred_locks_per_relation` altos (parametros de reload, sem reinicio) e ver se o SER se aproxima do RR.

## 22. Diagnostico das travas de predicado: hipotese do item 21 refutada (07/12/2026)

Teste: `experiments/diag_pred_locks.yaml` (mistura completa, 10 hot rows, 50% de escrita, 32 clientes, 30 s, 3 repeticoes), rodado duas vezes no mesmo banco: com `max_pred_locks_per_page = 2` e `max_pred_locks_per_relation = -2` (padroes) e com 1000 e 20000 (aplicados por `ALTER SYSTEM` e `pg_reload_conf()`, depois revertidos com `ALTER SYSTEM RESET`). Pastas `diag_pred_locks_20261207_005529` (padrao) e `diag_pred_locks_20261207_010310` (elevado).

| Nivel | Padrao (TPS, desist.) | Elevado (TPS, desist.) |
|---|---|---|
| RC | 13.643 (sd 6.673) | 22.671 |
| RR | 10.849 (0,3%) | 10.774 (0,2%) |
| SER | 3.049 (5,7%) | 2.877 (6,4%) |

Conclusao: elevar os limites nao muda o SER (3.049 contra 2.877, dentro do ruido). A promocao de locks de tupla para pagina nao e a causa. O RC do primeiro teste teve desvio enorme (13.643 com sd 6.673 contra 22.671), outro exemplo de ruido do RC que justifica mostrar desvio nos graficos.

Sobra, sem teste, o lock de predicado em nivel de pagina do indice btree (nao ha parametro para afinar) e o custo geral do SSI com muitas transacoes pequenas e muitos conflitos rw; os 7% de Ports e Grittner vem de cargas com outro padrao. Decisao: a causa do SER lento fica como pergunta aberta e limitacao no texto. Ja foram eliminados: a transacao de sessao (item 15), o contador DEFAULT (item 20) e a promocao de locks para pagina (este item). Nao vou investigar mais, para preservar o prazo (video ate 11/12).

## 23. Experimento 4 (politica de retry) concluido: resultado (08/12/2026)

Pasta: `exp4_retry_policy_20261208_020339`. 36 execucoes, 0 erros fora de serializacao e deadlock, `counter_ok` verdadeiro, 0 violacoes de sessao no SER. Mesmo ponto do 1a (10 hot rows, 50% de escrita, 32 clientes, mistura completa). Espera: exponencial com salto completo, base de 1 ms, teto de 100 ms.

| Nivel | Tentativas | Espera | TPS efetivo (dp) | TPS bruto | Desistencia | Retries por commit | p95 (ms) |
|---|---|---|---|---|---|---|---|
| RR | 1 | 0 | 12.617 (3.117) | 13.771 | 8,4% | 0,00 | 8,1 |
| RR | 3 | 0 | 11.275 (33) | 13.299 | 2,8% | 0,15 | 8,2 |
| RR | 10 | 0 | 8.142 (1.978) | 10.180 | 0,3% | 0,25 | 15,1 |
| RR | 10 | 1 ms | 9.836 (446) | 11.737 | 0,1% | 0,19 | 9,8 |
| SER | 1 | 0 | 7.429 (313) | 9.162 | 18,9% | 0,00 | 11,3 |
| SER | 3 | 0 | 4.133 (235) | 6.479 | 14,1% | 0,40 | 15,6 |
| SER | 10 | 0 | 2.451 (28) | 5.171 | 5,9% | 1,05 | 35,5 |
| SER | 10 | 1 ms | 2.743 (25) | 4.922 | 3,6% | 0,76 | 14,5 |

Achados:
- Replicacao: SER com 10 tentativas e sem espera deu 2.451 TPS, contra 2.468 no 1a (mesmo ponto). O sistema e reprodutivel.
- A hipotese do retry imediato esta REFUTADA como causa principal: com espera de 1 ms o SER passa de 2.451 para 2.743 (+12%) e a desistencia cai de 5,9% para 3,6%, mas continua cerca de 3,6 vezes abaixo do RR (9.836 com a mesma politica).
- As tentativas cobram caro no SER: de 1 para 10 tentativas o TPS efetivo cai de 7.429 para 2.451 (e o p95 sobe de 11 para 36 ms), em troca de desistencia de 18,9% para 5,9%. Cada retry mantem o cliente na regiao disputada. O TPS efetivo com 1 tentativa e enganoso: transacoes abortadas saem da conta, entao so vale comparado com a desistencia.
- Mesmo sem retry (1 tentativa) o SER fica abaixo do RR (7.429 contra 12.617) e desiste do dobro (18,9% contra 8,4%): ha conflitos de serializacao reais nesta carga, alem da amplificacao por retry.

Conclusao para o texto: a lentidao do SER nao e artefato da politica de retry, embora ela amplifique o efeito. A causa continua em aberto (itens 15, 20, 22 e este); fica como trabalho futuro.

## 24. Suposicoes para o SER de 3 a 9 vezes abaixo do RR (para investigacao futura, 08/12/2026)

Nenhuma das hipoteses abaixo foi verificada. Ja descartadas por teste: transacao de sessao (item 15), contador DEFAULT (item 20), promocao de locks de predicado por pagina (item 22), retry imediato como causa principal (item 23). Ordenadas da mais para a menos provavel, com o teste que as separaria.

1. Varredura sequencial gera lock de predicado de relacao inteira. Em tabelas minusculas (10 a 100 linhas em `rate_counter`, `session`, poucos dispositivos) o planejador tende a escolher seq scan, e no SSI a seq scan trava a tabela inteira (SIREAD de relacao). Qualquer escrita concorrente na tabela vira uma aresta de conflito de leitura e escrita, e dangerous structures aparecem mesmo em linhas diferentes. Explicaria por que o SER fica bom com 10.000 dispositivos (tabela maior, index scan) e ruim com 10 e 100. Teste: `SET enable_seqscan = off` (ou `ALTER ROLE ... SET`) e comparar; ou inflar a tabela com linhas de enchimento; conferir o plano com `EXPLAIN`.
2. As leituras nao estao marcadas como somente leitura. As transacoes READ_COUNTER e READ_SESSION rodam como leitura e escrita; o PostgreSQL recomenda `READ ONLY` (e `DEFERRABLE` quando cabe) para o SSI poder pular o rastreamento e usar snapshots seguros. Pode ser um efeito do nosso gerador, nao do PostgreSQL. Teste: `conn.setReadOnly(true)` nas transacoes de leitura.
3. Aborto tardio: no SER muitos abortos acontecem na tentativa de commit ("on commit attempt"), depois de o trabalho ser feito, enquanto no RR o conflito aparece no UPDATE. O retry refaz mais trabalho por falha. Teste: contar o texto de motivo (`Reason code`) das mensagens 40001 por categoria.
4. Travas de predicado de indice btree em nivel de pagina (sem parametro de ajuste): insercoes em `readings` e atualizacoes concorrentes geram conflitos falsos entre linhas distintas na mesma pagina de indice. Teste: indices menores ou espalhados, ou comparar plano e conflitos por tabela.
5. Retencao de locks SIREAD: os locks de uma transacao concluida ficam ate todas as transacoes concorrentes terminarem; com 32 clientes em laco fechado ha sobreposicao continua, e o PostgreSQL sumariza transacoes antigas, o que aumenta falsos positivos. Teste: variar o numero de clientes e observar `pg_locks` (modo SIReadLock).
6. Contencao no gerenciador de locks de predicado (LWLocks de estrutura compartilhada) com 4 CPUs saturadas. Teste: `pg_stat_activity.wait_event` durante a carga e perfil de CPU.
7. Ambiente: Docker sobre WSL2 com 4 CPUs; os artigos usam servidores maiores, e custos de CPU do SSI aparecem mais quando a CPU e o gargalo. Teste: repetir com mais CPUs ou em outra maquina.
8. Padrao de carga: Ports e Grittner e TxnSails medem cargas com menos conflito de leitura e escrita por transacao; a nossa mistura (contador, sessao, ingestao) tem varias linhas quentes pequenas. Teste: rodar o TxnSails (BenchBase) no mesmo ambiente.

Recomendacao: as hipoteses 1, 2 e 3 sao baratas (menos de uma hora cada, sem codigo novo grande) e seriam as primeiras a testar.

## 25. Experimento 5 (leituras READ ONLY): hipotese 2 do item 24 refutada (08/12/2026)

Pasta: `exp5_readonly_20261208_030849`. 24 execucoes, 0 erros fora de serializacao e deadlock, `counter_ok` verdadeiro, 0 violacoes de sessao no SER. 10 hot rows, 32 clientes, mistura completa. As transacoes READ_COUNTER e READ_SESSION passaram a rodar como `READ ONLY` (`conn.setReadOnly(true)`), como o PostgreSQL recomenda para o SSI poder otimiza-las.

| Nivel | Escrita | Sem READ ONLY (TPS, desist.) | Com READ ONLY (TPS, desist.) |
|---|---|---|---|
| RR | 0,1 | 30.756 (0,0%) | 31.305 (0,0%) |
| RR | 0,5 | 9.827 (0,2%) | 8.443 (0,3%) |
| SER | 0,1 | 10.977 (0,6%) | 8.168 (1,0%) |
| SER | 0,5 | 2.539 (5,9%) | 2.258 (6,7%) |

Conclusao: marcar as leituras como somente leitura nao melhora o SER (fica igual ou ate um pouco pior, dentro do ruido). A lentidao do SER nao e consequencia de o gerador nao ter marcado as leituras. Os pontos sem READ ONLY replicam o 1a (SER 2.539 contra 2.468; RR 9.827 contra 9.979). Em texto: o gerador segue a recomendacao da documentacao e isso nao altera o resultado.

Restam em aberto as hipoteses 1 e 3 a 8 do item 24 (varredura sequencial em tabela pequena, aborto tardio, locks de indice btree, retencao de SIREAD, contencao no gerenciador de locks, ambiente e padrao de carga).

## 26. Script de graficos e tabelas (08/12/2026)

`python analysis/plots.py` (dentro de `iot-pg-concurrency/`) le os `results.csv` e gera `analysis/figures/*.png` (10 figuras: 1a, reprodutibilidade v1 contra v2, 1b, 1c, 2 em TPS e em desistencia, 2b, 3, 4, 5) e `analysis/tables/*.csv` (media, desvio, IC de 95%, CV, minimo e maximo por ponto, mais razoes SER/RR e RC/RR, integridade e desistencias). Nao usa o Docker nem o banco.

Decisao sobre as barras de erro: faixa minimo a maximo entre as repeticoes, nao o IC de 95%. Com 3 repeticoes o IC (t de Student, 2 graus de liberdade) fica muito largo e chega abaixo de zero, o que some na escala logaritmica; a faixa min-max e mais honesta e simples de explicar. O IC fica nas tabelas CSV. No texto, dizer explicitamente que n=3 limita a inferencia estatistica.

## 27. Tabela de hipoteses da literatura contra o medido (08/12/2026)

Escrita em `docs/tabela_hipoteses.md`. Cobre TxnSails, Ports e Grittner, Zendaoui e Hidouci, Kalay, a lacuna Q4 e as hipoteses do proprio trabalho (H1 a H3), com veredito por linha. Resumo: confirmam a ordem por regime (RC vence com muita escrita), a integridade (so o SER evita write skew) e o custo dos retries; contrariam o SER competitivo com disputa (TxnSails T2, Ports e Grittner P1 e P2, Kalay K3 para o SER, H2); e a lacuna da rajada fica preenchida (Q1). Vale revisar com o Luiz as afirmacoes sobre os artigos antes de ir para o texto.

## 28. Texto em LaTeX (08/12/2026) e comentarios do professor

Novo texto em `docs/latex/artigo.tex` (nao compilado aqui: nao ha LaTeX instalado; compilar no Overleaf; figuras em `../../analysis/figures/`). Substitui o plano de revisao bibliografica: o escopo mudou para um estudo experimental e a revisao ja feita virou Trabalhos Relacionados e justificativa.

Comentarios do professor e como foram tratados:
1. Procedimentos Metodologicos precisam caracterizar a pesquisa (abordagem quanti, quali ou mista), o metodo e as tecnicas de analise dos dados, e falar de aspectos eticos, inclusive o uso de IA. Resposta: subsecoes "Caracterizacao da pesquisa" (quantitativa, experimental, fatorial em ambiente simulado), "Tecnicas de analise dos dados" e "Aspectos eticos e uso de inteligencia artificial" (sem seres humanos, dados sinteticos, declaracao do uso do assistente Claude como apoio, com revisao e responsabilidade do autor).
2. Trechos destacados em azul na Introducao (comportamento em rajadas dos vestiveis, banco recebendo transacoes que disputam poucos registros, MVCC amplamente adotado, PostgreSQL com niveis de isolamento e locks explicitos). Interpretacao (nao confirmada com o professor): faltavam referencias. Resposta: citacoes a Tsai 2022 e Al-Qerem 2025 (rajadas), a documentacao do PostgreSQL (MVCC, niveis, repeticao de transacoes), e a Ports e Grittner, Zendaoui e Hidouci, Kalay e Zhuang (comparacoes anteriores). A afirmacao sobre rajadas de vestiveis ainda precisa de uma fonte que a sustente de forma direta; verificar nas fichas.
3. Frase destacada em Questoes de Pesquisa ("cada estudo selecionado sera lido com base nas perguntas abaixo, que compoem a ficha de extracao"). Interpretacao (nao confirmada): trecho de procedimento de revisao, fora de lugar. Resposta: removida; as questoes foram reescritas para o estudo experimental (Q1 a Q5).

Pendencias do texto: completar os dados bibliograficos dos itens marcados TODO (Zendaoui e Hidouci, Kalay, Tsai, Al-Qerem, volume e paginas de Ports e Grittner e Zhuang), conferir os autores e o titulo do trabalho, e decidir como declarar o uso de IA.

Correcao registrada: o RC lidera o 1a em 7 dos 9 regimes (nao 8), pela media; em 100 hot rows e 10% de escrita o RR vence e em 1 hot row e 90% empatam. Corrigido em `metodologia_e_resultados.md`, `tabela_hipoteses.md` e no texto.

## 29. Enquadramento do contexto: IoT com conectividade intermitente (08/12/2026)

Decisao (Luiz, com a analise de Claude): o texto deixa de dizer que avalia "IoT vestivel" e passa a "IoT com conectividade intermitente", mantendo os vestiveis como exemplo motivador na introducao. Motivo: o que o experimento mede (rajada apos reconexao e disputa por poucas linhas) vale para qualquer dispositivo que guarda dados offline; os dados sao leituras climaticas sinteticas do gerador do TCC e nao ha dado de saude nem modelo de dispositivo vestivel. Afirmar "vestivel" seria dizer mais do que os dados sustentam. Aplicado em `docs/latex/artigo.tex` (titulo, resumo, introducao, objetivo, conclusao) e acrescentada a limitacao correspondente. Se o professor exigir "vestiveis" no titulo, manter a ressalva na introducao e nas limitacoes.

## 30. Correcao: coeficiente de variacao com desvio amostral (08/12/2026)

Os CVs que citei antes (ate 87%, 5 de 27 no 1a v1, 7 de 45 no 1b, 10 de 27 no 1c, 13 de 36 no 3) foram calculados com desvio populacional (`pstdev`), que subestima a variacao com 3 ou 5 repeticoes. Com o desvio amostral (n-1), o correto, as tabelas de `analysis/tables/` e a planilha dao: maximo de 130,7% (1b), 110,2% (2), 97,2% (2b), 81,5% (3), 68,6% (1a) e 44,2% (1c); pontos com CV acima de 25%: 4 de 27 (1a), 11 de 45 (1b), 7 de 27 (1c), 12 de 27 (2), 11 de 27 (2b), 15 de 36 (3), 3 de 12 (4) e 1 de 8 (5). A variacao e maior do que eu havia dito; as conclusoes por diferencas grandes (por exemplo SER contra RR) continuam validas, mas ranqueamentos entre RC e RR com disputa baixa ficam ainda menos confiaveis. Corrigido em `artigo.tex`, `metodologia_e_resultados.md` e `tabela_hipoteses.md`.

## 31. Reforco do texto para o artigo (08/12/2026)

Acrescentado a `docs/latex/artigo.tex`: tabela comparativa dos trabalhos relacionados com a lacuna (celulas marcadas n/d onde a ficha de leitura nao informa; conferir), tabela de integridade, tabela de afirmacoes da literatura contra o medido, quadro de implicacoes para sistemas IoT (marcando o que nao foi testado), figura de sintese do custo do SER em funcao da disputa e figura de retry, subsecao de disponibilidade de artefatos (falta o link do repositorio) e secao de ameacas a validade (construto, interna, externa e de conclusao).

Achado novo da figura de sintese (`analysis/figures/fig_sintese_disputa.png`, gerada em `plots.py`): o custo do SER nao cresce de forma monotona com a disputa. Na carga constante a razao SER/RR e minima com 10 a 100 linhas e sobe para cerca de 0,9 com 1 linha (o RR tambem aborta muito); na rajada o SER se aproxima do RC com 10.000 dispositivos. O texto diz isso explicitamente em vez de afirmar "quanto mais disputa, pior".

Pacote para o Overleaf atualizado: `docs/latex/artigo_overleaf.zip` (artigo.tex e 4 figuras em `figures/`).

## 32. Reestruturação dos Resultados e achado do FOR UPDATE na sessão (09/12/2026)

Nova estrutura da Seção 5 (por questão de pesquisa, subseção 5.5 para o SER lento), conforme documento revisado pela dupla. Números conferidos nos CSV em `results/` e nas tabelas de `analysis/tables/`.

Achados novos ou corrigidos:
- **FOR UPDATE elimina o write skew no RC e no RR** (experimento 3: 0 amostras violadas nas 12 execuções de cada combinação, contra 3.318 no RC e 3.130 no RR com DEFAULT). O `FOR UPDATE` do gerador também é aplicado à leitura do grupo na transação de sessão (`Workload.session`). O `ATOMIC` não evita (3.211 e 3.050). Consequência: "só o SER evita write skew" vale só com o locking padrão. Resumo, Discussão, tabela de implicações e Conclusão foram qualificados.
- **RC lidera 7 de 9 regimes pela média; pela regra da faixa**: RC acima do RR com clareza em 4, RR acima em 1 (100 linhas, 10% de escrita) e empate em 4.
- **Rajada com 10.000 dispositivos**: as faixas do SER e do RC não se sobrepõem em 500 e 1.000 (SER de 0,9 a 1,7 vez o RC); o texto passou a dizer "mesma ordem de grandeza" em vez de "dentro da faixa".
- **Desistências na rajada única**: SER 38,5% (10 dispositivos), 29,0% (100), 0,02% (10.000); RR 5,6%, menos de 0,001% e 0%; RC 0%.
- **SER quase plano com clientes** só vale com 50% de escrita (2.549 a 3.316 tps); com 10% cai de 14.349 para 9.881 e com 90% sobe de 1.506 para 2.579.
- **Diagnóstico sem sessão** foi feito com 10% de escrita (não 50%) e `NO_SESSION` muda a mistura; a Tabela 5 compara cada alteração com a linha de base do próprio teste e traz o regime.
- **Ressalva do 2b**: só tem ingestões, então o sumiço da lentidão com 10.000 dispositivos pode vir do tamanho das tabelas ou da ausência de contador e sessão.
- **`enable_seqscan = off` não foi testado**; o parágrafo da varredura sequencial segue como hipótese.
- Gráficos regenerados em português, sem título interno, com barras de erro nas desistências do experimento 4 e figura nova de razões RC/RR e SER/RR por Zipf (`fig1b_razoes_zipf`).
