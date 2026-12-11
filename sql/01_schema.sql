-- Esquema inspirado no estado compartilhado de um firewall IoT.
-- Idempotente: o runner reaplica este arquivo antes de cada ponto experimental.

DROP TABLE IF EXISTS readings, session, rate_counter, device_state CASCADE;

-- Ultimo contato por dispositivo (atualizado a cada ingestao).
CREATE TABLE device_state (
    device_id    int         PRIMARY KEY,
    last_contact timestamptz NOT NULL DEFAULT now(),
    last_seq     bigint      NOT NULL DEFAULT 0
);

-- Contadores de taxa: as hot rows. O numero de linhas e o fator hot_rows.
CREATE TABLE rate_counter (
    counter_id int    PRIMARY KEY,
    hits       bigint NOT NULL DEFAULT 0
);

-- Sessoes agrupadas. Restricao entre linhas: a soma de slots de um grupo nao
-- pode passar de group_limit. Sob Snapshot Isolation, duas transacoes podem ler
-- soma abaixo do limite e incrementar linhas diferentes (write skew).
CREATE TABLE session (
    session_id int PRIMARY KEY,
    group_id   int NOT NULL,
    slots      int NOT NULL DEFAULT 0 CHECK (slots >= 0)
);
CREATE INDEX session_group_idx ON session (group_id);

-- Leituras: somente insercao.
CREATE TABLE readings (
    reading_id  bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id   int         NOT NULL,
    ts          timestamptz NOT NULL DEFAULT now(),
    temperature real        NOT NULL,
    humidity    real        NOT NULL
);
