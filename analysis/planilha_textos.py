"""Abas textuais da planilha: cronologia, ressalvas, analise, estudos e hipoteses.

Os numeros vem de docs/anotacoes.md, docs/tabela_hipoteses.md e docs/metodologia_e_resultados.md.
Usado por gerar_planilha.py.
"""
import pandas as pd

CRONOLOGIA = [
    ("1", "smoke_20261128_134230", "28/11", "Teste rapido da carga e do runner", "Validar o runner e a deteccao de lost update (RC) e write skew (RC e RR), e nenhum no SER.", "Funcionou como esperado.", "Teste curto, nao entra nas conclusoes."),
    ("2", "pilot_cpu, pilot_128 (28 e 30/11)", "28 e 30/11", "Pilotos de gargalo do gerador", "No host o TPS ficava preso em 4.000 a 7.500 sem saturar CPU; dentro da rede do Docker chegou a cerca de 26.000.", "Decisao: gerador dentro do Docker (item 10).", "Cada condicao do primeiro piloto foi medida uma vez; a causa da rota lenta pelo host e inferencia, nao foi isolada."),
    ("3", "pilot_ceiling (30/11 e 01/12)", "30/11 e 01/12", "Teto de TPS do banco", "Saber se o PostgreSQL (4 CPUs) satura antes do gerador (3 CPUs).", "O banco satura primeiro; o gerador fica perto do limite em leitura pesada.", "Conferir docker stats nos pontos de maior TPS."),
    ("4", "exp1a_..._20261201_021147 (v1)", "01/12", "1a, primeira passagem", "Primeira rodada de isolamento x hot rows x escrita.", "Repeticao 1 cerca de 7% mais lenta, confundida com a ordem fixa dos pontos.", "Guardada so como historico (item 13)."),
    ("5", "check_theta, peak_check", "01/12", "Checagens do amostrador Zipf e do pico", "Confirmar que o Zipf proprio cobre theta de 0,1 a 1,3.", "Confirmado.", ""),
    ("6", "smoke_1b, smoke_1c", "01/12", "Testes rapidos de 1b e 1c", "Conferir configuracao e ordem embaralhada.", "Ok.", ""),
    ("7", "exp1a_..._20261201_223734 (v2)", "01 a 02/12", "1a, segunda passagem", "Ordem embaralhada e uma execucao descartada por nivel; replica a v1.", "RC lidera 7 de 9 regimes; SER/RR de 0,13 a 0,62 com 10 e 100 hot rows. Razao mediana v2/v1 de 0,92.", "CV acima de 25% em 5 de 27 pontos; repeticao 3 do RR 14% acima da 1 e a do SER 6% abaixo, causa nao investigada."),
    ("8", "exp1c_clients_20261202_001411", "02/12", "1c: isolamento x clientes x escrita", "Escalonamento com 8, 32 e 128 clientes (10 hot rows).", "RC e RR sobem de 8 para 32 e caem com 128; SER quase plano.", "CV acima de 25% em 10 de 27 pontos."),
    ("9", "exp1b_zipf_20261202_021123", "02/12", "1b: isolamento x escrita x Zipf", "Comparar o formato das curvas com o TxnSails (100 hot rows).", "RC de 1,2 a 1,9 vez acima do RR com 50% e 90% de escrita; SER de 2,3 a 9,2 vezes abaixo do RR.", "CV acima de 25% em 7 de 45 pontos."),
    ("10", "diag_ser_sem_sessao_20261202_015210", "02/12", "Diagnostico: SER sem a transacao de sessao", "Testar se a transacao de sessao explicava o SER lento.", "Refutado.", "Uma das cinco explicacoes descartadas."),
    ("11", "smoke_exp2", "02/12", "Teste rapido da rajada", "Validar o modo de rajada e as metricas; burst_size em [100, 500, 1000].", "Ok.", ""),
    ("12", "exp2_burst_ingest_20261206_180229", "06/12", "2: rajada continua so de ingestoes", "A lacuna da literatura: rajada e poucas linhas disputadas (10, 100 e 10.000 dispositivos).", "Com 10 dispositivos: RC 5.459, RR 1.546, SER 622 TPS efetivo (rajada de 1000); com 10.000 os tres ficam proximos.", "Vies de censura: so conta rajadas que terminam na janela (SER com 10 dispositivos e rajada de 1000 teve 0 de 0 completas)."),
    ("13", "exp3_locking_20261206_194109", "06/12", "3: DEFAULT x FOR_UPDATE x ATOMIC", "Testar se o contador atomico aproxima o SER do RR.", "Refutado. FOR_UPDATE e ATOMIC corrigem o lost update do RC com custo no ruido; no SER, FOR_UPDATE reduz desistencias (10,4% para 6,0%).", "CV acima de 25% em 13 de 36 pontos; repeticao 3 do RC mais alta (18.738 contra 15.512 e 16.109)."),
    ("14", "exp2b_single_burst_20261206_215332", "06/12", "2b: rajada unica", "Medir a drenagem completa, sem acumulo e sem censura.", "SER leva de 4,4 a 15,8 vezes mais que o RC com 10 e 100 dispositivos; de 0,9 a 1,7 vez com 10.000.", "5 repeticoes; sincronizacao perfeita simplifica uma reconexao real."),
    ("15", "diag_pred_locks_20261207_005529 e 010310", "07/12", "Diagnostico: locks de predicado", "Hipotese de promocao de locks de tupla para pagina.", "Refutada.", "Segunda das cinco explicacoes descartadas."),
    ("16", "exp4_retry_policy_20261208_020339", "08/12", "4: max_tries x espera exponencial", "Testar se o retry imediato explica o SER lento.", "Ponto de 10 tentativas sem espera replicou o 1a (2.451 contra 2.468). Espera de 1 ms: +12%, ainda cerca de 3,6 vezes abaixo do RR. De 1 para 10 tentativas o TPS efetivo do SER cai de 7.429 para 2.451.", "O retry amplifica o problema, mas nao o explica sozinho."),
    ("17", "exp5_readonly_20261208_030849", "08/12", "5: leituras como READ ONLY", "Hipotese 2 do item 24: o gerador nao marcava as leituras como somente leitura.", "Refutada; sem efeito no SER.", "Quinta explicacao descartada; a causa do SER lento segue em aberto."),
]

RESSALVAS = [
    ("Geral", "Ambiente", "Uma unica maquina (i5-11300H, 24 GB), Docker sobre WSL2, PostgreSQL 15.8 com 4 CPUs e 6 GB.", "Valores absolutos nao se generalizam nem comparam com os artigos; compara-se o formato das curvas e quem vence.", "anotacoes 10"),
    ("Geral", "Repeticoes", "3 repeticoes por ponto (5 na rajada unica). CV (desvio amostral) chegou a 131% e ficou acima de 25% em 4 a 15 pontos por experimento.", "So diferencas grandes sustentam afirmacoes; a ordem RC contra RR com disputa baixa nao e confiavel.", "anotacoes 12, 16, 20, 30"),
    ("Geral", "Deriva do sistema", "Deriva pequena e de causa desconhecida entre repeticoes (por exemplo repeticao 3 do RR no 1a 14% acima da 1).", "Mitigada por ordem embaralhada e execucao descartada por nivel, nao eliminada.", "anotacoes 12 a 14, 16"),
    ("Geral", "Causa do SER lento", "O SER fica de 1,6 a 7,7 vezes abaixo do RR em regimes de disputa (1a), e a causa nao foi identificada.", "Cinco explicacoes testadas e descartadas: sessao, contador DEFAULT, promocao de locks de predicado, retry imediato e falta de READ ONLY. Declarado como pergunta aberta.", "anotacoes 15, 20, 22, 23, 24, 25"),
    ("Geral", "Rede", "Gerador e banco na mesma rede do Docker, sem latencia de rede emulada.", "Trabalho futuro: tc netem e mais de uma maquina.", "anotacoes 10, 11"),
    ("Geral", "Carga sintetica", "Leituras climaticas simuladas; sem dados de dispositivos vestiveis reais; tabelas imitam um firewall IoT.", "Vestiveis aparecem so como cenario motivador.", "texto, Ameacas"),
    ("Pilotos", "Gerador no host", "Cada condicao do primeiro piloto foi medida uma vez; a causa da lentidao pela rota do host e inferencia.", "Confirmado com 3 repeticoes (faixas sem sobreposicao); mesmo assim a causa nao foi isolada.", "anotacoes 10"),
    ("1a v1", "Ordem fixa", "Repeticao 1 cerca de 7% mais lenta, confundida com o nivel de isolamento (RC, depois RR, depois SER).", "Dados guardados so como historico; a v2 usa ordem embaralhada.", "anotacoes 12, 13"),
    ("1a v2", "Variacao e reprodutibilidade", "CV acima de 25% em 5 de 27 pontos; razao mediana v2/v1 de 0,92; a ordem entre niveis foi igual em 7 de 9 regimes.", "Efeitos grandes (RC contra SER de 3 vezes ou mais) sao muito maiores que a deriva.", "anotacoes 16"),
    ("1b", "Variacao", "CV acima de 25% em 7 de 45 pontos.", "Mostrar faixa min-max; IC 95% com n=3 ficaria abaixo de zero em escala log.", "anotacoes 16"),
    ("1c", "Variacao", "CV acima de 25% em 10 de 27 pontos; com 90% de escrita o aborto do RR chega a 59% com 128 clientes.", "Interpretar com cautela os pontos com 128 clientes, em que o PostgreSQL com 4 CPUs satura.", "anotacoes 16"),
    ("2", "Vies de censura", "So se contam rajadas que terminam dentro da janela; sob sobrecarga o tempo fica enviesado para as rapidas (SER com 10 dispositivos e rajada de 1000: 0 de 0 completas).", "O tempo de rajada so e confiavel sem sobrecarga; nos demais valem TPS efetivo, desistencia e fracao de rajadas que estouraram o periodo. Motivou o experimento 2b.", "anotacoes 18"),
    ("2b", "Sincronizacao perfeita", "A rajada unica sincronizada simplifica uma reconexao real.", "5 repeticoes; dados mostram a drenagem completa, sem censura.", "anotacoes 21"),
    ("3", "Ruido entre estrategias", "13 de 36 pontos com CV acima de 25%; repeticao 3 do RC mais alta (18.738 contra 15.512 e 16.109).", "Diferencas pequenas entre estrategias em RC e RR estao dentro do ruido; a conclusao pratica e que FOR_UPDATE e ATOMIC corrigem o lost update.", "anotacoes 20"),
    ("3", "Efeito no SER", "FOR_UPDATE reduz desistencias no SER (10,4% para 6,0%), mas ATOMIC piorou em alguns pontos (13,4% e 13,5% de desistencia com 90% de escrita).", "Nao generalizar: o efeito depende do ponto.", "anotacoes 20"),
    ("4", "Retry", "O valor de 10 tentativas e decisao do projeto, nao vem de artigo; o Kalay nao testou espera entre tentativas.", "A espera exponencial e hipotese nossa, testada no experimento 4: melhora o SER em 12%, mas nao o explica.", "anotacoes 7, 9, 23"),
    ("5", "READ ONLY", "O gerador nao marcava as leituras como somente leitura (recomendado para SSI).", "Marcar nao alterou o SER; hipotese refutada.", "anotacoes 24, 25"),
    ("Diag.", "Hipoteses ainda abertas", "Varredura sequencial com lock de relacao inteira, aborto tardio, locks de indice btree por pagina, retencao de locks SIREAD, contencao de LWLocks, ambiente e padrao de carga.", "Trabalhos futuros; nenhuma foi testada.", "anotacoes 24"),
    ("Literatura", "Kalay 2025", "Credibilidade menor: revista turca, autor unico; synchronous_commit, wal_level e autovacuum fora de producao; mede leituras erradas (cerca de 2%), que nao medimos.", "Usar como complemento, sem ancora principal.", "CLAUDE.md, tabela_hipoteses"),
    ("Literatura", "Al-Qerem 2025", "Tem Expression of Concern da revista.", "Citar com cautela, so como motivacao do cenario.", "CLAUDE.md"),
    ("Literatura", "Zendaoui e Hidouci 2015", "A conclusao dos autores e otimista em relacao aos resultados.", "Citar os resultados, nao a conclusao.", "CLAUDE.md"),
    ("Literatura", "Fonte direta de vestiveis", "A afirmacao de que vestiveis operam em rajadas se apoia em Tsai e Al-Qerem, que tratam de sincronizacao intermitente em geral.", "Conferir se ha fonte mais direta sobre vestiveis, se o professor exigir.", "anotacoes 28"),
]

ANALISE = [
    ("Q1", "Como a vazao efetiva e a latencia variam entre RC, RR e SER quando crescem a disputa e a proporcao de escrita?",
     "RC lidera 7 dos 9 regimes do 1a (RR vence com 100 hot rows e 10% de escrita e empata com 1 hot row e 90%). SER/RR de 0,13 a 0,62 com 10 e 100 hot rows e de 0,89 a 0,97 com 1 hot row. No 1b, RC de 1,2 a 1,9 vez acima do RR com 50% e 90% de escrita; SER de 2,3 a 9,2 vezes abaixo do RR. No 1c, RC e RR sobem de 8 para 32 clientes e caem com 128; SER quase plano.",
     "1a, 1b, 1c", "Quem vence depende do regime; o custo do SER nao cresce monotonamente com a disputa."),
    ("Q2", "Que anomalias ocorrem em cada nivel, e o locking explicito as evita?",
     "Lost update so no RC com locking DEFAULT (todas as execucoes). Write skew de sessao em RC e RR (todas), nunca no SER. FOR_UPDATE e ATOMIC corrigem o lost update do RC com custo no ruido. FOR_UPDATE (aplicado tambem a leitura do grupo na sessao) elimina o write skew no RC e no RR (0 violacoes); ATOMIC nao.",
     "1a, 1b, 1c, 3", "O ganho de TPS do RC e pago com integridade com o locking padrao; FOR_UPDATE resolve o contador e o write skew a custo no ruido; so o SER evita as duas anomalias sem locking explicito."),
    ("Q3", "Como uma rajada apos reconexao afeta o tempo para absorver os dados e as falhas, conforme o numero de dispositivos?",
     "Com 10.000 dispositivos os tres niveis ficam proximos (SER de 0,9 a 1,7 vez o RC). Com 10 e 100 dispositivos o SER leva de 4,4 a 15,8 vezes mais que o RC para drenar uma rajada unica. Na rajada continua com 10 dispositivos o SER desiste de 19% das ingestoes apos 10 tentativas, contra 0% do RC.",
     "2, 2b", "Lacuna da literatura preenchida: o nivel que vence na rajada depende de quantos dispositivos disputam as mesmas linhas."),
    ("Q4", "A politica de repeticao explica as diferencas entre os niveis?",
     "Com espera exponencial de 1 ms o SER foi de 2.451 para 2.743 TPS (+12%) e continuou cerca de 3,6 vezes abaixo do RR. De 1 para 10 tentativas o TPS efetivo do SER cai de 7.429 para 2.451 e a desistencia cai de 18,9% para 5,9%.",
     "4", "A repeticao amplifica o problema, mas nao o explica; a causa do SER lento fica aberta."),
    ("Q5", "Os resultados confirmam ou contrariam a literatura?",
     "Confirmam: RC vence com muita escrita, so o SER evita write skew, SSI bem abaixo do SI com 50% de escrita. Contrariam: custo do SSI abaixo de 7%, SER vencendo com disputa alta e pouca escrita, SSI de 3 a 5% frente ao RC. Ver aba Hipoteses.",
     "Todos", "Confronto por formato de curva e por quem vence, nao por valor absoluto."),
]

ESTUDOS = [
    ("Zhuang et al. (TxnSails)", "PVLDB 18(11), 2025", "PostgreSQL 15.2, BenchBase, 128 terminais, Zipf de 0,1 a 1,3",
     "SI vence com disputa baixa; SER com disputa alta e pouca escrita; RC com muita escrita.", "Alta (ancora principal)",
     "Faixa de Zipf (1b), niveis comparados, comparacao do formato das curvas.", "PostgreSQL 15.8, gerador Java proprio, 4 CPUs, niveis fixos, sem o escalonador adaptativo (nao executado).",
     "Confirma RC com muita escrita; confirma em parte o SI com disputa baixa; contraria o SER com disputa alta.", "Introducao, Trabalhos Relacionados, Tabela 1, Tabela de hipoteses, Discussao, Procedimentos"),
    ("Ports e Grittner", "VLDB 2012", "PostgreSQL 9.1, DBT-2++, SIBENCH, RUBiS",
     "SSI custa menos de 7% frente ao SI; falhas de serializacao raras (0,004% a 0,76%).", "Alta",
     "Comparacao SER contra RR (SI).", "Carga de estado de firewall IoT com poucas linhas disputadas e rajada; outra versao do PostgreSQL.",
     "Confirma so sem conflito (10.000 dispositivos); contraria com disputa (SER de 13% a 62% do RR; desistencia de 5,9% a 19%).", "Introducao, Trabalhos Relacionados, Tabela 1, Tabela de hipoteses, Discussao, Procedimentos"),
    ("Zendaoui e Hidouci", "2015", "PostgreSQL 9.2.4, 50% a 100% de escrita, ate em 20 linhas",
     "Com 50% e 75% de escrita o SSI fica bem abaixo do SI; com 100% de escrita em poucas linhas os dois degradam e os abortos sobem.", "Media (citar os resultados, nao a conclusao)",
     "Muita escrita sobre poucas linhas (1, 10 e 100 hot rows).", "Outra versao do PostgreSQL e outro tipo de carga.",
     "Confirma (SER bem abaixo do RR; RR e SER caem com 100% de escrita e 10 dispositivos).", "Introducao, Trabalhos Relacionados, Tabela 1, Tabela de hipoteses, Discussao, Procedimentos"),
    ("Kalay", "2025", "PostgreSQL 15.4, pgbench, 8 clientes",
     "Sob muita atualizacao o RC supera SI e SSI porque as abortadas sao repetidas; SSI custa de 3 a 5% com leitura enviesada; RC erra cerca de 2% das leituras; so o SSI evita contas negativas.", "Menor (revista turca, autor unico, configuracao fora de producao); complemento",
     "Verificacao de integridade e repeticao de transacoes abortadas.", "Clientes de 8, 32 e 128; espera exponencial entre tentativas e hipotese nossa (exp. 4).",
     "Confirma RC com muita escrita e a integridade pelo SSI; confirma em parte o papel do retry; contraria os 3 a 5% do SSI; nao medimos leituras erradas.", "Introducao, Trabalhos Relacionados, Tabela 1, Tabela de hipoteses (duas linhas), Discussao, Procedimentos"),
    ("Tsai", "2022", "Sem banco relacional",
     "Sincronizacao intermitente de dispositivos.", "A completar na ficha",
     "Motivacao do cenario de rajada apos reconexao.", "Nao ha execucao a replicar; nossos experimentos 2 e 2b sao novos.",
     "Nao se aplica (lacuna).", "Introducao, Trabalhos Relacionados, Tabela 1, Procedimentos"),
    ("Al-Qerem et al.", "2025", "Sem banco relacional",
     "Sincronizacao intermitente de dispositivos.", "Expression of Concern da revista; citar com cautela",
     "Motivacao do cenario de rajada apos reconexao.", "Nao ha execucao a replicar.",
     "Nao se aplica (lacuna).", "Introducao, Trabalhos Relacionados, Tabela 1, Procedimentos"),
    ("Documentacao do PostgreSQL 15", "cap. 13, Concurrency Control", "PostgreSQL 15",
     "Niveis de isolamento, locks explicitos e a regra de repetir transacoes com erro de serializacao ou deadlock.", "Fonte tecnica",
     "Define os niveis e a politica de retry (40001 e 40P01).", "-",
     "Nao se aplica (base tecnica).", "Introducao (duas vezes), Procedimentos"),
]

CRUZAMENTO = [
    ("TxnSails (T1 a T4)", "1a, 1b, 1c", "Faixa de Zipf e regime por nivel", "T1 em parte, T2 contraria, T3 e T4 confirmam"),
    ("Ports e Grittner (P1, P2)", "1a, 2, 2b, 4", "Custo do SSI e falhas de serializacao", "P1 so sem conflito; P2 contraria. P3 e P4 nao se aplicam"),
    ("Zendaoui e Hidouci (Z1, Z2)", "1a, 1b, 2, 2b", "Muita escrita em poucas linhas", "Z1 e Z2 confirmam"),
    ("Kalay (K1 a K5)", "1a, 1b, 1c, 3, 4", "Retry, integridade e custo frente ao RC", "K1 e K5 confirmam; K2 em parte; K3 RR confirma e SER contraria; K4 na direcao"),
    ("Tsai e Al-Qerem (Q1)", "2, 2b", "Rajada apos reconexao", "Lacuna preenchida"),
    ("Hipoteses do trabalho (H1 a H3)", "1a", "Disputa baixa, SER proximo do RR, RC com muita escrita", "H1 em parte, H2 contraria, H3 confirma"),
]

HIPOTESES = [
    ("T1", "TxnSails", "SI vence com disputa baixa (Zipf abaixo de 0,9)", "1b, 10% de escrita, Zipf de 0,1 a 0,9: RC e RR empatados (RC/RR de 0,97 a 1,03). 1a, 100 hot rows e 10% de escrita: RR 40.024 contra RC 35.628. Com 50% e 90% de escrita o RC passa a frente.", "Confirma em parte"),
    ("T2", "TxnSails", "SER vence com disputa alta e pouca escrita", "SER nunca venceu. Com 10% de escrita RR/SER de 2,5 a 4,0 (1b); SER/RR de 0,13 a 0,62 com 10 e 100 hot rows (1a); com 1 hot row 0,89 a 0,97.", "Contraria"),
    ("T3", "TxnSails", "RC vence com muita escrita", "RC/RR de 1,2 a 1,9 com 50% e 90% de escrita (1b); RC lidera 7 dos 9 regimes do 1a. Custo: lost update e write skew.", "Confirma"),
    ("T4", "TxnSails", "O nivel ideal muda com o regime", "A ordem mudou com escrita, hot rows, clientes e dispositivos (RC contra RR inverte entre 10% e 50% de escrita).", "Confirma"),
    ("P1", "Ports e Grittner", "SSI custa menos de 7% frente ao SI", "Sem conflito (10.000 dispositivos) SER no nivel de RR e RC (12.719 contra 10.091 RR e 13.020 RC). Com disputa SER faz de 13% a 62% do TPS do RR.", "Confirma so sem conflito; contraria com disputa"),
    ("P2", "Ports e Grittner", "Falhas de serializacao raras (0,004% a 0,76%)", "Desistencia apos 10 tentativas de 5,9% (1a) a 19% no SER (rajada continua, 10 dispositivos); 0% com 10.000.", "Contraria nos regimes disputados"),
    ("P3", "Ports e Grittner", "S2PL e muito pior que SI e SSI", "Nao implementamos S2PL.", "Nao se aplica"),
    ("P4", "Ports e Grittner", "Replicas por log shipping nao sao serializaveis", "Uma instancia so, sem replicas.", "Nao se aplica"),
    ("Z1", "Zendaoui e Hidouci", "Com 75% e 50% de escrita o SSI fica bem abaixo do SI", "SER/RR de 0,13 a 0,62 com 50% de escrita e 10 e 100 hot rows (1a); SER bem abaixo do RR em todos os Zipf (1b).", "Confirma"),
    ("Z2", "Zendaoui e Hidouci", "Com 100% de escrita em poucas linhas os dois degradam e os abortos sobem", "Rajada so de ingestoes com 10 dispositivos: RR 1.546, SER 622 TPS efetivo contra 10.091 e 12.719 com 10.000 dispositivos; desistencia do SER de 14% a 24% (continua) e cerca de 38% (unica).", "Confirma"),
    ("K1", "Kalay", "Sob muita atualizacao o RC supera SI e SSI", "RC acima de RR e SER com 50% e 90% de escrita (1a, 1b, 1c).", "Confirma"),
    ("K2", "Kalay", "O motivo e a repeticao das abortadas", "Exp. 4: no SER, de 1 para 10 tentativas o TPS efetivo cai de 7.429 para 2.451 e o p95 sobe de 11 para 36 ms. Espera de 1 ms melhora o SER em 12%, que segue cerca de 3,6 vezes abaixo do RR.", "Confirma em parte: o retry amplifica, mas nao explica sozinho"),
    ("K3", "Kalay", "Com leitura enviesada SI custa 3% e SSI de 3 a 5% frente ao RC", "Com 10% de escrita e 100 hot rows o RR ficou no nivel do RC; o SER fez cerca de 31% do RC (11.074 contra 35.628).", "RR confirma; SER contraria"),
    ("K4", "Kalay", "RC erra cerca de 2% das leituras", "Medimos lost update no contador (RC com DEFAULT falhou em todas as execucoes); com FOR_UPDATE ou ATOMIC o RC fecha o contador. Nao medimos leituras erradas.", "Confirma na direcao; nao mede a mesma coisa"),
    ("K5", "Kalay", "Na escrita enviesada RC e SI deixam contas negativas, o SSI nenhuma", "Write skew do invariante da sessao: com o locking padrao RC e RR violam em todos os regimes; SER teve 0 violacoes. Com FOR_UPDATE (exp. 3) RC e RR tambem tiveram 0.", "Confirma com o locking padrao; com FOR_UPDATE RC e RR tambem evitam"),
    ("Q1", "Tsai e Al-Qerem (lacuna)", "Nao ha avaliacao do PostgreSQL sob rajadas apos reconexao e hot rows", "Exp. 2 e 2b: com poucos dispositivos o SER leva de 4,4 a 15,8 vezes mais que o RC; com 10.000, de 0,9 a 1,7. Desistencia do SER de 19% (10 dispositivos) e 7% (100) na rajada continua, 0% com 10.000.", "Lacuna preenchida"),
    ("H1", "Hipotese do trabalho", "Com disputa baixa (100 hot rows), RR vence ou empata", "RR 40.024 contra RC 35.628 com 10% de escrita; com 50% e 90% o RC vence.", "Confirma em parte"),
    ("H2", "Hipotese do trabalho", "Com disputa alta e pouca escrita, SER fica perto do RR", "SER/RR de 0,38 (10 hot rows) a 0,28 (100 hot rows) com 10% de escrita; so com 1 hot row chega a 0,97.", "Contraria"),
    ("H3", "Hipotese do trabalho", "Com muita escrita e disputa alta, RC supera RR e SER", "RC 12.967, RR 5.278, SER 1.343 (10 hot rows, 90% de escrita).", "Confirma, com a ressalva da integridade"),
]


def _df(rows, cols):
    return pd.DataFrame(rows, columns=cols)


def cronologia():
    return _df(CRONOLOGIA, ["#", "Pasta (results/)", "Data", "O que foi", "Por que foi feita", "Resultado", "Ressalva"])


def ressalvas():
    return _df(RESSALVAS, ["Escopo", "Tema", "Ressalva", "Como foi tratada", "Fonte (docs/anotacoes.md)"])


def analise():
    return _df(ANALISE, ["Questao", "Pergunta", "Resultado medido", "Experimentos", "Conclusao"])


def estudos():
    return _df(ESTUDOS, ["Estudo", "Veiculo e ano", "SGBD e carga", "O que afirma", "Credibilidade",
                         "O que tomamos como ponto de partida", "O que fizemos diferente",
                         "Confronto com o medido", "Onde aparece no artigo"])


def cruzamento():
    return _df(CRUZAMENTO, ["Estudo e afirmacoes", "Experimentos que testam", "Ponto comparado", "Veredito"])


def hipoteses():
    return _df(HIPOTESES, ["#", "Fonte", "Afirmacao da literatura", "O que medimos", "Veredito"])
