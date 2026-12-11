-- Carga inicial parametrizada. Os tokens :nome sao substituidos pelo runner
-- por inteiros validados (sem entrada externa).

INSERT INTO device_state (device_id)
SELECT g FROM generate_series(1, :devices) g;

INSERT INTO rate_counter (counter_id)
SELECT g FROM generate_series(1, :hot_rows) g;

-- Um grupo de sessoes por hot row: hot_rows controla a disputa nos dois recursos.
INSERT INTO session (session_id, group_id)
SELECT g, ((g - 1) / :sessions_per_group) + 1
FROM generate_series(1, :hot_rows * :sessions_per_group) g;
