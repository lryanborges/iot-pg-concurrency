package br.ppgcc.iotpg;

import java.sql.Connection;
import java.util.List;
import java.util.Map;

/** Parametros de um ponto experimental (uma combinacao de fatores). */
public record Params(
        String isolation,      // READ_COMMITTED | REPEATABLE_READ | SERIALIZABLE
        String locking,        // DEFAULT | FOR_UPDATE | ATOMIC
        int hotRows,           // linhas de rate_counter e grupos de sessao
        int clients,           // conexoes concorrentes
        double writeRatio,     // fracao de transacoes de escrita
        String arrival,        // CONSTANT | BURST | SINGLE_BURST (uma unica rajada, mede a drenagem)
        double zipfTheta,      // 0 = uniforme; maior = mais enviesado para as primeiras hot rows
        int warmupS,
        int durationS,
        int maxTries,          // tentativas por transacao logica (como --max-tries do pgbench)
        int devices,
        int sessionsPerGroup,
        int groupLimit,        // limite da soma de slots por grupo (invariante)
        int burstSize,         // transacoes por cliente em cada rajada
        int burstPeriodMs,     // intervalo entre rajadas (reconexoes sincronizadas)
        String txMix,          // FULL | NO_SESSION (diagnostico) | INGEST_ONLY (so INGEST, ignora write_ratio)
        int retryBackoffMs,    // 0 = retry imediato; >0 = base da espera exponencial com salto completo (teto 100 ms)
        boolean readOnlyReads, // true = transacoes READ_COUNTER e READ_SESSION rodam como READ ONLY
        long seed) {

    private static final List<String> ISOLATIONS = List.of("READ_COMMITTED", "REPEATABLE_READ", "SERIALIZABLE");
    private static final List<String> LOCKINGS = List.of("DEFAULT", "FOR_UPDATE", "ATOMIC");
    private static final List<String> ARRIVALS = List.of("CONSTANT", "BURST", "SINGLE_BURST");

    public static Params from(Map<String, Object> m, long seed) {
        Params p = new Params(
                str(m, "isolation", "READ_COMMITTED"),
                str(m, "locking", "DEFAULT"),
                num(m, "hot_rows", 10).intValue(),
                num(m, "clients", 32).intValue(),
                num(m, "write_ratio", 0.5).doubleValue(),
                str(m, "arrival", "CONSTANT"),
                num(m, "zipf_theta", 0.0).doubleValue(),
                num(m, "warmup_s", 5).intValue(),
                num(m, "duration_s", 60).intValue(),
                num(m, "max_tries", 10).intValue(),
                num(m, "devices", 10000).intValue(),
                num(m, "sessions_per_group", 10).intValue(),
                num(m, "group_limit", 5).intValue(),
                num(m, "burst_size", 200).intValue(),
                num(m, "burst_period_ms", 2000).intValue(),
                str(m, "tx_mix", "FULL"),
                num(m, "retry_backoff_ms", 0).intValue(),
                Boolean.parseBoolean(str(m, "read_only_reads", "false")),
                seed);
        p.validate();
        return p;
    }

    private void validate() {
        require(ISOLATIONS.contains(isolation), "isolation invalido: " + isolation);
        require(LOCKINGS.contains(locking), "locking invalido: " + locking);
        require(ARRIVALS.contains(arrival), "arrival invalido: " + arrival);
        require(hotRows >= 1 && clients >= 1 && maxTries >= 1, "hot_rows, clients e max_tries devem ser >= 1");
        require(writeRatio >= 0 && writeRatio <= 1, "write_ratio deve estar em [0,1]");
        require(txMix.equals("FULL") || txMix.equals("NO_SESSION") || txMix.equals("INGEST_ONLY"), "tx_mix invalido: " + txMix);
        require(zipfTheta >= 0, "zipf_theta deve ser >= 0");
    }

    private static void require(boolean ok, String msg) {
        if (!ok) throw new IllegalArgumentException(msg);
    }

    public int isolationLevel() {
        return switch (isolation) {
            case "READ_COMMITTED" -> Connection.TRANSACTION_READ_COMMITTED;
            case "REPEATABLE_READ" -> Connection.TRANSACTION_REPEATABLE_READ;
            default -> Connection.TRANSACTION_SERIALIZABLE;
        };
    }

    private static String str(Map<String, Object> m, String k, String d) {
        Object v = m.get(k);
        return v == null ? d : v.toString();
    }

    private static Number num(Map<String, Object> m, String k, Number d) {
        Object v = m.get(k);
        return v == null ? d : (Number) v;
    }
}
