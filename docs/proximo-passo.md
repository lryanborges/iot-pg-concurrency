# Status e próximo passo (atualizado em 02/12/2026)

## Atualizacao 08/12
- Todos os experimentos rodados (1a, 1b, 1c, 2, 2b, 3, 4, 5) e diagnosticos feitos; script `analysis/plots.py` pronto, 10 figuras e tabelas geradas (item 26).
- Falta: tabela de hipoteses da literatura contra o medido, texto em LaTeX, README final, git init, atualizar CLAUDE.md, roteiro e gravacao do video (ate 11/12).

## Onde estamos (06/12)
- Experimento 1 (1a, 1b, 1c): concluido (anotacoes, item 16).
- Diagnostico do SER sem sessao: feito (item 15).
- Experimento 2 (rajada, so ingestoes): concluido, com limitacao de censura (itens 17 e 18).
- Experimento 3 (locking): rodando desde 06/12, container `iotpg-exp3` (item 19).
- Proximo: rajada unica (implementar sem compilar enquanto o 3 roda), script de graficos, tabela de hipoteses contra o medido, texto em LaTeX, README final e roteiro do video.
- Entrega: video ate 11/12.

## Estado anterior (01/12, histórico)
- Experimento 1a: rodado (primeira passagem, v1), preservado com ressalva (anotações, itens 12 e 13).
- Experimentos 1b (Zipf) e 1c (clientes): ainda não rodaram.
- Os experimentos serão executados de novo pelo Luiz mais tarde, com a ordem corrigida.

## Antes de rodar qualquer experimento de novo
1. FEITO em 01/12: ordem dos pontos embaralhada dentro de cada repetição (semente fixa) e execuções iniciais descartadas (uma por nível de isolamento). Testes rápidos do 1b e do 1c passaram (anotações, item 14). Já estão prontos para rodar: `experiments/exp1c_clients.yaml`, `exp1b_zipf.yaml` e `exp1a_isolation_hotrows_write.yaml`.
2. Rodar um experimento por vez, nunca em paralelo (mesmo banco, o runner recria as tabelas a cada ponto, e a CPU do PostgreSQL já satura).
3. Ordem sugerida: 1c (cerca de 1,6 h), 1b (cerca de 2,6 h), depois 1a de novo (cerca de 1,6 h).

## Histórico: preparação do 1a (30/11/2026)

Preparado em 30/11/2026, para iniciar quando o Luiz chegar em casa.

## O que é
Experimento 1a (`experiments/exp1a_isolation_hotrows_write.yaml`): isolamento (RC, RR, SER) x hot rows (1, 10, 100) x proporção de escrita (0,1; 0,5; 0,9), com 32 clientes, carga constante, sem Zipf.

- 27 pontos x 3 repetições = 81 execuções
- Cada execução: 5 s de aquecimento + 60 s de medição + reset do banco (cerca de 70 s)
- Duração estimada: cerca de 1,6 h
- O gerador roda dentro do Docker (decisão do item 10 das anotações)

## Hipóteses que o 1a testa
- H1: com disputa baixa (100 hot rows), RR (SI) vence ou empata com os demais.
- H2: com disputa alta e pouca escrita, SER fica próximo de RR (custo do SSI abaixo de 7%, Ports e Grittner).
- H3: com muita escrita e disputa alta, RC supera RR e SER em TPS efetivo (TxnSails, Kalay). A integridade (`counter_ok` e violações da sessão) mostra o que o RC entrega em troca.

## Antes de começar (checklist)
- [ ] Notebook na tomada e sem suspensão (a execução dura cerca de 1,6 h).
- [ ] Fechar navegadores, Spotify e outros programas pesados.
- [ ] `softmedical-db` parado (já está).
- [ ] Docker Desktop rodando e container `iotpg-postgres` de pé (`docker ps`).
- [ ] Jar atualizado: `mvn -q -DskipTests package` e `docker compose --profile tools build loadgen`.

## Comando
Dentro de `iot-pg-concurrency/`:

```powershell
docker compose --profile tools run --rm loadgen run experiments/exp1a_isolation_hotrows_write.yaml
```

A saída vai para `results/exp1a_isolation_hotrows_write_<data>/` (a data usa o fuso UTC, por rodar dentro do container). O runner grava o CSV a cada execução, então um resultado parcial não se perde se a execução for interrompida. A ordem é repetição como laço externo: se parar na metade, já existem 1 ou 2 repetições completas de todos os pontos.

## Durante a execução
- Em um segundo terminal, conferir de vez em quando a CPU:

```powershell
docker stats --no-stream
```

- O PostgreSQL deve ficar perto de 400% e o gerador abaixo de 300%. Se o gerador chegar perto de 300% em pontos de TPS alto, o gerador virou gargalo e esses pontos precisam ser reavaliados.

## Depois de terminar (conferir antes de seguir)
1. `failed_given_up` e `other_errors`: devem ser baixos ou zero. `other_errors` diferente de zero indica erro que não é de serialização nem deadlock.
2. Variação entre as 3 repetições: calcular o coeficiente de variação por ponto. No piloto, ele ficou entre 11% e 21% no Docker.
3. Integridade: `counter_ok` falso é esperado em RC com a estratégia `DEFAULT` (lost update). Em RR e SER deve ser verdadeiro.
4. Violações da sessão: esperadas em RC e RR, nenhuma em SER.
5. Se tudo estiver coerente, seguir para o 1c e o 1b em 01/12 (cerca de 4,2 h no total).

## Pendências que não bloqueiam o 1a
- `analysis/` (script de médias, desvios e gráficos), que dá para escrever enquanto o 1a roda.
- `git init` e primeiro commit.
- Atualizar o trecho do `CLAUDE.md` que ainda descreve `workloads/` e `runner/` como scripts pgbench.
- Espera exponencial entre tentativas (`retry_backoff`), necessária só para o extra de retries.
- Latência de rede emulada com `tc netem` (item 11 das anotações), para o experimento 2 ou os extras.
