# Glossário

Termos usados no experimento e como aparecem no código.

## Carga

**TPS (transações por segundo).** Medida de vazão: quantas transações o banco conclui por segundo.
- `raw_tps`: conta todas as tentativas, inclusive as que abortaram e foram repetidas.
- `effective_tps`: conta só as transações que terminaram em commit.

**Laço fechado (closed loop).** Cada cliente só envia a próxima transação depois que a anterior termina. Se o banco fica lento, os clientes enviam menos. A carga se ajusta ao que o banco aguenta. O oposto é o laço aberto, em que as requisições chegam em ritmo fixo, independente de o banco acompanhar.

**BURST (rajada).** Simula dispositivos IoT que ficaram offline e, ao reconectar, enviam tudo de uma vez. Todos os clientes acordam no mesmo instante a cada `burst_period_ms` e enviam `burst_size` transações o mais rápido possível, depois ficam ociosos até o próximo ciclo. Só o tempo muda; a mistura de transações é a mesma do modo constante (ver anotações, item 8).

**Hot rows.** Poucas linhas que recebem a maior parte das atualizações (no experimento, os contadores de taxa e os grupos de sessão). O fator `hot_rows` define quantas existem (1, 10 ou 100).

**Zipf.** Distribuição em que poucos itens são escolhidos com muito mais frequência que os outros. O parâmetro `zipf_theta` controla o enviesamento: 0 é uniforme e valores maiores concentram mais acessos nas primeiras linhas.

## Tipos de transação

**Transação.** Grupo de comandos SQL tratado pelo banco como uma unidade: ou tudo vale, ou nada vale.

- **INGEST (ingestão).** Um dispositivo envia uma leitura. Insere uma linha em `readings` e atualiza o último contato do dispositivo em `device_state`.
- **COUNTER (contador).** Incrementa um contador de taxa em `rate_counter`. Poucas linhas recebem muitas atualizações.
- **SESSION (sessão).** Adquire ou libera um slot de sessão. A soma de slots de um grupo tem um limite (`group_limit`).
- **READ_COUNTER e READ_SESSION.** Só consultam o valor de um contador e a soma dos slots de um grupo. Servem para variar a proporção de escrita.

**Os três tipos de escrita** são INGEST, COUNTER e SESSION. Quando a transação sorteada é de escrita (probabilidade `write_ratio`), ela é um desses três com a mesma chance. Quando é de leitura, é uma das duas leituras.

## Preparação e medição

**Esquema.** Definição das tabelas, colunas, chaves e índices (`sql/01_schema.sql`). É recriado antes de cada ponto para que toda execução parta de um banco idêntico.

**Aquecimento (warmup).** Primeiros segundos de cada execução, descartados da medição (5 s). No início as caches do banco e do sistema estão vazias e a JVM ainda está otimizando o código.

**Repetições.** Cada ponto é executado 3 vezes. Com isso se calcula média e desvio e se vê se a diferença entre dois níveis é maior que a variação normal.

**VACUUM.** No PostgreSQL, um UPDATE não sobrescreve a linha: cria uma versão nova e deixa a antiga como "morta". O VACUUM limpa essas versões mortas. O `ANALYZE` junto atualiza as estatísticas usadas pelo planejador.

**CHECKPOINT.** Força o banco a gravar em disco as páginas alteradas que estavam só na memória. Executado antes da medição, evita que um checkpoint automático derrube o TPS no meio dos 60 s.

## Concorrência

**Commit.** Comando `COMMIT` do banco de dados (não o do git). Torna permanentes as alterações da transação e as torna visíveis às outras. O oposto é o `ROLLBACK`, que desfaz tudo. No código, `conn.commit()` envia o `COMMIT` ao PostgreSQL; só então a transação conta como efetiva.

**Snapshot.** Visão consistente do banco, que mostra apenas as alterações já confirmadas (commitadas) até determinado instante. Evita ler dados pela metade. Em Read Committed o snapshot é refeito a cada comando; em Repeatable Read e Serializable é fixado no início da transação e não muda até o fim.

**Níveis de isolamento.** Read Committed (RC), Repeatable Read (RR, que no PostgreSQL é Snapshot Isolation, SI) e Serializable (SER, implementado com SSI). Quanto mais forte, mais anomalias evita e mais transações podem abortar.

**SI (Snapshot Isolation).** Cada transação trabalha sobre um snapshot fixado no início e só enxerga o que já estava confirmado nesse instante. Leituras não bloqueiam escritas. Se duas transações concorrentes tentam atualizar a mesma linha, uma delas aborta (erro 40001). Não impede o write skew. No PostgreSQL, o nível Repeatable Read é implementado como SI.

**SSI (Serializable Snapshot Isolation).** Técnica do PostgreSQL (desde a versão 9.1) usada no nível Serializable. Parte do SI e acrescenta o rastreamento das dependências de leitura e escrita entre transações concorrentes. Quando encontra um padrão que poderia gerar um resultado impossível em execução serial, aborta uma das transações (erro 40001). Impede o write skew. Pode abortar transações que não causariam problema (falsos positivos). Descrita por Ports e Grittner (VLDB 2012).

**Lost update (atualização perdida).** Duas transações leem o mesmo valor, ambas o incrementam e a segunda sobrescreve a primeira, perdendo um incremento. Nossa checagem `counter_ok` detecta isso.

**Write skew.** Duas transações leem o mesmo conjunto de linhas, cada uma decide com base no que leu e escreve em linhas diferentes. Cada uma está correta sozinha, mas juntas violam uma regra entre linhas (no experimento, a soma de slots do grupo passa do limite). Não é detectado por Repeatable Read e é evitado por Serializable.

**Deadlock.** Duas transações travadas, cada uma esperando um lock que a outra segura. O PostgreSQL detecta depois de `deadlock_timeout` e aborta uma delas (erro 40P01).

**Erro 40001 (`serialization_failure`).** O banco percebeu que duas transações concorrentes não poderiam coexistir sem violar o isolamento e abortou uma delas. A aplicação deve tentar de novo.

**Retry no cliente.** Repetir a transação lógica, com os mesmos parâmetros, após erro 40001 ou 40P01. Configurado por `max_tries`.
