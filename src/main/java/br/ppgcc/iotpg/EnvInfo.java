package br.ppgcc.iotpg;

import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

/** Registra versao do PostgreSQL, configuracao efetiva, hardware e semente de cada execucao. */
public final class EnvInfo {

    public static void write(Path file, Connection admin, ExperimentConfig cfg, String yamlText)
            throws IOException, SQLException {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("experiment", cfg.name);
        m.put("started_at", Instant.now().toString());
        m.put("base_seed", cfg.seed);
        m.put("repetitions", cfg.repetitions);

        try (Statement st = admin.createStatement(); ResultSet rs = st.executeQuery("SELECT version()")) {
            rs.next();
            m.put("postgres_version", rs.getString(1));
        }
        Map<String, Object> settings = new LinkedHashMap<>();
        try (Statement st = admin.createStatement();
             ResultSet rs = st.executeQuery(
                     "SELECT name, setting, unit FROM pg_settings WHERE name IN ("
                             + "'shared_buffers','work_mem','max_connections','synchronous_commit','fsync',"
                             + "'wal_level','max_wal_size','checkpoint_timeout','autovacuum','deadlock_timeout',"
                             + "'max_pred_locks_per_transaction','default_transaction_isolation') ORDER BY name")) {
            while (rs.next()) {
                String unit = rs.getString(3);
                settings.put(rs.getString(1), rs.getString(2) + (unit == null ? "" : unit));
            }
        }
        m.put("postgres_settings", settings);

        Map<String, Object> client = new LinkedHashMap<>();
        client.put("os", System.getProperty("os.name") + " " + System.getProperty("os.version"));
        client.put("cpu", System.getenv().getOrDefault("PROCESSOR_IDENTIFIER", "desconhecido"));
        client.put("logical_processors", Runtime.getRuntime().availableProcessors());
        client.put("java", System.getProperty("java.vm.name") + " " + System.getProperty("java.version"));
        client.put("jvm_max_heap_mb", Runtime.getRuntime().maxMemory() / (1024 * 1024));
        if (ManagementFactory.getOperatingSystemMXBean() instanceof com.sun.management.OperatingSystemMXBean os) {
            client.put("physical_memory_mb", os.getTotalMemorySize() / (1024 * 1024));
        }
        m.put("load_generator_host", client);
        m.put("note", "Banco em container Docker (limites em docker-compose.yml); gerador de carga na JVM do host.");
        m.put("experiment_yaml", yamlText);

        Files.writeString(file, toJson(m, 0));
    }

    @SuppressWarnings("unchecked")
    private static String toJson(Object o, int indent) {
        String pad = "  ".repeat(indent + 1);
        if (o instanceof Map<?, ?> map) {
            StringBuilder sb = new StringBuilder("{\n");
            int i = 0;
            for (Map.Entry<String, Object> e : ((Map<String, Object>) map).entrySet()) {
                sb.append(pad).append(quote(e.getKey())).append(": ").append(toJson(e.getValue(), indent + 1));
                sb.append(++i < map.size() ? ",\n" : "\n");
            }
            return sb.append("  ".repeat(indent)).append('}').toString();
        }
        if (o instanceof Number || o instanceof Boolean) return o.toString();
        return quote(String.valueOf(o));
    }

    private static String quote(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n").replace("\r", "") + "\"";
    }
}
