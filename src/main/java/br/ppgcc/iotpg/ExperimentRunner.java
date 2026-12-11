package br.ppgcc.iotpg;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.Set;

/** Executa a matriz do experimento: repete, valida integridade e grava o CSV. */
public final class ExperimentRunner {

    private static final String HEADER = String.join(",",
            "experiment", "point", "rep", "exec_order", "seed",
            "isolation", "locking", "hot_rows", "clients", "write_ratio", "arrival", "zipf_theta", "duration_s",
            "devices", "tx_mix", "burst_size", "burst_period_ms", "max_tries", "retry_backoff_ms", "read_only_reads",
            "commits", "attempts", "retries", "failed_given_up", "serialization_failures", "deadlocks", "other_errors",
            "raw_tps", "effective_tps", "lat_mean_ms", "lat_p50_ms", "lat_p95_ms", "lat_p99_ms", "lat_max_ms",
            "counter_expected", "counter_actual", "counter_ok",
            "readings_expected", "readings_actual", "readings_ok",
            "session_audit_samples", "session_violating_samples", "session_max_overshoot", "session_final_violations",
            "bursts_total", "bursts_late", "burst_p50_ms", "burst_p95_ms", "burst_max_ms");

    public static void run(ExperimentConfig cfg, Path yamlFile, Path sqlDir, Path resultsRoot) throws Exception {
        String stamp = LocalDateTime.now().format(DateTimeFormatter.ofPattern("yyyyMMdd_HHmmss"));
        Path out = resultsRoot.resolve(cfg.name + "_" + stamp);
        Files.createDirectories(out);
        Path csv = out.resolve("results.csv");
        Files.writeString(csv, HEADER + "\n");

        Database db = new Database(cfg.db, sqlDir);
        List<Map<String, Object>> points = cfg.points();
        int total = points.size() * cfg.repetitions;
        System.out.printf("Experimento %s: %d pontos x %d repeticoes = %d execucoes%n",
                cfg.name, points.size(), cfg.repetitions, total);
        System.out.println("Saida: " + out.toAbsolutePath());

        try (Connection admin = db.connect()) {
            EnvInfo.write(out.resolve("env.json"), admin, cfg, Files.readString(yamlFile));
            if (cfg.discardInitialRuns) discardInitialRuns(cfg, db, admin, points);
            int done = 0;
            // Repeticao como laco externo. Dentro de cada repeticao a ordem dos pontos e embaralhada
            // (semente fixa), para a deriva do sistema nao ficar alinhada com um nivel de isolamento.
            // O indice do ponto (e portanto a semente de cada execucao) nao depende da ordem.
            for (int rep = 1; rep <= cfg.repetitions; rep++) {
                List<Integer> order = new ArrayList<>();
                for (int i = 0; i < points.size(); i++) order.add(i);
                if (cfg.shuffle) Collections.shuffle(order, new Random(cfg.seed * 7919L + rep));
                for (int idx : order) {
                    long seed = cfg.seed + rep * 1_000_003L + idx;
                    Params p = Params.from(points.get(idx), seed);
                    done++;
                    System.out.printf("[%d/%d] ponto %d rep %d: %s %s hot=%d clients=%d write=%.2f %s%n",
                            done, total, idx, rep, p.isolation(), p.locking(), p.hotRows(), p.clients(),
                            p.writeRatio(), p.arrival());
                    String row = runOne(cfg, db, admin, p, idx, rep, done);
                    Files.writeString(csv, row + "\n", StandardOpenOption.APPEND);
                }
            }
        }
        System.out.println("Concluido. CSV: " + csv.toAbsolutePath());
    }

    /**
     * Uma execucao completa, descartada, para o primeiro ponto de cada nivel de isolamento.
     * Nada e gravado no CSV. Reduz o efeito de partida do sistema (caches, arquivos de WAL,
     * frequencia da CPU) observado na primeira passagem do experimento 1a.
     */
    private static void discardInitialRuns(ExperimentConfig cfg, Database db, Connection admin,
                                           List<Map<String, Object>> points) throws Exception {
        Set<String> seen = new LinkedHashSet<>();
        for (Map<String, Object> pt : points) {
            Params p = Params.from(pt, cfg.seed);
            if (!seen.add(p.isolation())) continue;
            System.out.printf("[descartada] aquecimento do sistema: %s hot=%d clients=%d write=%.2f%n",
                    p.isolation(), p.hotRows(), p.clients(), p.writeRatio());
            db.reset(admin, p);
            LoadRunner.run(p, db);
        }
    }

    private static String runOne(ExperimentConfig cfg, Database db, Connection admin, Params p, int idx, int rep,
                                 int execOrder) throws Exception {
        db.reset(admin, p);
        LoadRunner.Result r = LoadRunner.run(p, db);
        Stats s = r.stats();

        long counterExpected = s.committed(Workload.Kind.COUNTER);
        long counterActual = scalar(admin, "SELECT coalesce(sum(hits), 0) FROM rate_counter");
        long readingsExpected = s.committed(Workload.Kind.INGEST);
        long readingsActual = scalar(admin, "SELECT count(*) FROM readings");
        long seqActual = scalar(admin, "SELECT coalesce(sum(last_seq), 0) FROM device_state");
        long finalViolations = SessionAudit.check(admin, p.groupLimit())[0];

        double secs = r.measuredSeconds();
        var h = s.latencyUs;
        String row = String.join(",",
                cfg.name, Integer.toString(idx), Integer.toString(rep), Integer.toString(execOrder),
                Long.toString(p.seed()),
                p.isolation(), p.locking(), Integer.toString(p.hotRows()), Integer.toString(p.clients()),
                f(p.writeRatio()), p.arrival(), f(p.zipfTheta()), Integer.toString(p.durationS()),
                Integer.toString(p.devices()), p.txMix(), Integer.toString(p.burstSize()), Integer.toString(p.burstPeriodMs()),
                Integer.toString(p.maxTries()), Integer.toString(p.retryBackoffMs()), Boolean.toString(p.readOnlyReads()),
                Long.toString(s.commits), Long.toString(s.attempts), Long.toString(s.retries),
                Long.toString(s.failedGivenUp), Long.toString(s.serializationFailures),
                Long.toString(s.deadlocks), Long.toString(s.otherErrors),
                f(s.attempts / secs), f(s.commits / secs),
                f(h.getMean() / 1000.0), f(h.getValueAtPercentile(50) / 1000.0),
                f(h.getValueAtPercentile(95) / 1000.0), f(h.getValueAtPercentile(99) / 1000.0),
                f(h.getMaxValue() / 1000.0),
                Long.toString(counterExpected), Long.toString(counterActual),
                Boolean.toString(counterExpected == counterActual),
                Long.toString(readingsExpected), Long.toString(readingsActual),
                Boolean.toString(readingsExpected == readingsActual && readingsExpected == seqActual),
                Long.toString(r.auditSamples()), Long.toString(r.auditViolatingSamples()),
                Long.toString(r.auditMaxOvershoot()), Long.toString(finalViolations),
                Long.toString(s.burstsTotal), Long.toString(s.burstsLate),
                f(s.burstUs.getValueAtPercentile(50) / 1000.0), f(s.burstUs.getValueAtPercentile(95) / 1000.0),
                f(s.burstUs.getMaxValue() / 1000.0));

        System.out.printf("    eff_tps=%.0f raw_tps=%.0f p95=%.1fms p99=%.1fms retries=%d gaveup=%d "
                        + "counter %d/%d ok=%b | sessao: %d/%d amostras violando%n",
                s.commits / secs, s.attempts / secs, h.getValueAtPercentile(95) / 1000.0,
                h.getValueAtPercentile(99) / 1000.0, s.retries, s.failedGivenUp,
                counterActual, counterExpected, counterExpected == counterActual,
                r.auditViolatingSamples(), r.auditSamples());
        if (p.arrival().endsWith("BURST")) {
            System.out.printf("    rajadas=%d atrasadas=%d tempo_rajada p50=%.0fms p95=%.0fms max=%.0fms%n",
                    s.burstsTotal, s.burstsLate, s.burstUs.getValueAtPercentile(50) / 1000.0,
                    s.burstUs.getValueAtPercentile(95) / 1000.0, s.burstUs.getMaxValue() / 1000.0);
        }
        return row;
    }

    private static long scalar(Connection c, String sql) throws SQLException {
        try (Statement st = c.createStatement(); ResultSet rs = st.executeQuery(sql)) {
            rs.next();
            return rs.getLong(1);
        }
    }

    private static String f(double v) {
        return String.format(Locale.ROOT, "%.4f", v);
    }

    private ExperimentRunner() {}
}
