# iot-pg-concurrency

Experimento de controle de concorrência no PostgreSQL 15 sob padrões de carga de
IoT vestível: rajadas após reconexão e disputa por poucas linhas (hot rows).
Gerador de carga em Java 21 puro (JDBC), sem framework, para não interferir nas
medições.

## Requisitos

- Docker (com Compose v2)
- JDK 21 e Maven 3.9+

## Reproduzir

```
docker compose up -d
mvn -q -DskipTests package
docker compose --profile tools build loadgen
docker compose --profile tools run --rm loadgen run experiments/smoke.yaml
```

O gerador roda dentro da rede do Docker (serviço `loadgen`, 3 CPUs), e o banco
tem 4 CPUs. Para rodar no host, use `java -jar target/iotpg.jar run experiments/smoke.yaml`
(mais lento por causa da porta publicada; ver limitações).

Cada execução cria `results/<experimento>_<data>/` com:

- `results.csv`: uma linha por ponto e repetição (métricas e checagens de integridade)
- `env.json`: versão do PostgreSQL, configuração efetiva, hardware, semente e o YAML usado

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `docker-compose.yml` | PostgreSQL 15.8 fixo, limites de CPU e memória |
| `config/postgresql.conf` | Configuração documentada parâmetro a parâmetro |
| `sql/` | Esquema (`01_schema.sql`) e carga inicial (`02_seed.sql`), reaplicados antes de cada ponto |
| `src/main/java/` | Workloads, clientes, runner e checagem de integridade |
| `experiments/` | Um YAML por experimento (valores fixos e matriz de fatores) |
| `results/` | Dados brutos |
| `analysis/`, `docs/` | Tabelas, gráficos e texto |

## Modelo de carga

Quatro tabelas, inspiradas no estado compartilhado de um firewall IoT:
`device_state`, `rate_counter` (hot rows), `session` e `readings` (só inserção).

| Transação | O que faz |
|---|---|
| INGEST | insert em `readings` e update do último contato do dispositivo |
| COUNTER | lê e incrementa um contador de taxa |
| SESSION | adquire (50%) ou libera um slot; soma por grupo limitada a `group_limit` (write skew sob SI) |
| READ_COUNTER, READ_SESSION | leituras, para variar a proporção de escrita |

`hot_rows` define ao mesmo tempo o número de contadores e de grupos de sessão.
A escolha da linha segue Zipf com `zipf_theta` (0 = uniforme). O amostrador é
próprio e aceita qualquer theta, inclusive a faixa 0,1 a 1,3 do TxnSails.

## Fatores (YAML)

| Chave | Valores |
|---|---|
| `isolation` | `READ_COMMITTED`, `REPEATABLE_READ`, `SERIALIZABLE` |
| `locking` | `DEFAULT`, `FOR_UPDATE`, `ATOMIC` (`hits = hits + 1`) |
| `hot_rows` | 1, 10, 100 |
| `clients` | 8, 32, 128 |
| `write_ratio` | 0 a 1 |
| `arrival` | `CONSTANT` (laço fechado) ou `BURST` (`burst_size` transações por cliente a cada `burst_period_ms`, todos sincronizados) |
| `zipf_theta` | 0 ou maior |
| `max_tries` | tentativas por transação lógica (como `--max-tries` do pgbench) |

`factors` gera o produto cartesiano. Repetição é o laço externo. Dentro de cada
repetição a ordem dos pontos é **embaralhada com semente fixa** (`shuffle: true`,
padrão), para a deriva do sistema não ficar alinhada com um nível de isolamento, e
antes da matriz o runner executa e **descarta uma execução por nível de isolamento**
(`discard_initial_runs: true`, padrão). Cada linha do CSV traz `exec_order`, a
posição real da execução, para analisar deriva depois. Ver `docs/anotacoes.md`, itens 12 a 14.

## Métricas e integridade

- `raw_tps` conta tentativas (inclui as que abortaram); `effective_tps` conta só commits.
- Latência (média, p50, p95, p99, máx.) vai do início da primeira tentativa até o commit, incluindo retries.
- `counter_ok`: soma de `rate_counter.hits` igual ao número de COUNTER efetivados (detecta lost update).
- `readings_ok`: linhas em `readings` e soma de `last_seq` iguais ao número de INGEST efetivados.
- `session_violating_samples`: amostras da auditoria (a cada 200 ms) em que algum grupo passou de `group_limit` (write skew). A amostragem existe porque a violação pode ser desfeita depois por liberações.
- `session_final_violations`: violações no fim da execução.

## Experimento 1 (carga constante)

| Arquivo | Fatores | Pontos | Duração estimada (3 rep., 60 s + 5 s de aquecimento + reset) |
|---|---|---|---|
| `exp1a_isolation_hotrows_write.yaml` | isolamento x hot_rows (1, 10, 100) x escrita (0,1; 0,5; 0,9), 32 clientes | 27 | ~1,6 h |
| `exp1b_zipf.yaml` | isolamento x escrita x Zipf (0,1 a 1,3), 100 hot rows | 45 | ~2,6 h |
| `exp1c_clients.yaml` | isolamento x clientes (8, 32, 128) x escrita, 10 hot rows | 27 | ~1,6 h |
| `pilot_128.yaml` | piloto de gargalo do gerador (não entra na análise) | 4 | ~1,5 min |

Rodar um por vez e não usar o computador para outras tarefas pesadas durante a execução.

## Limitações conhecidas

- Rodar o gerador no host, pela porta publicada do Docker Desktop, limita o TPS a cerca de 4.000 a 7.500 mesmo sem saturar CPU. Dentro da rede do Docker o mesmo piloto chegou a cerca de 26.000 TPS (30/11), e o teto passou a ser a CPU do PostgreSQL. Por isso os experimentos devem rodar com o gerador dentro do Docker (ver "Reproduzir"). Detalhes em `docs/anotacoes.md`, item 10.

- O banco roda em container Docker no Windows (WSL2) e o gerador de carga roda no mesmo host. Os valores absolutos não são comparáveis aos dos artigos; o que se compara é o formato das curvas e qual nível vence em cada regime.
- Transações que falham de forma não recuperável (fora 40001 e 40P01) contam em `failed_given_up` e `other_errors`, o que pode afastar a checagem de integridade em caso de commit ambíguo.
