package br.ppgcc.iotpg;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Map;

/** Acesso ao banco: conexao, recriacao do esquema e carga inicial. */
public final class Database {

    public record Config(String url, String user, String password) {
        static Config from(Map<String, Object> m) {
            if (m == null) m = Map.of();
            // IOTPG_DB_URL permite apontar o mesmo YAML para outro host (ex.: gerador dentro do Docker)
            String envUrl = System.getenv("IOTPG_DB_URL");
            return new Config(
                    envUrl != null && !envUrl.isBlank() ? envUrl
                            : String.valueOf(m.getOrDefault("url", "jdbc:postgresql://localhost:5433/iot")),
                    String.valueOf(m.getOrDefault("user", "iot")),
                    String.valueOf(m.getOrDefault("password", "iot")));
        }
    }

    private final Config cfg;
    private final Path sqlDir;

    public Database(Config cfg, Path sqlDir) {
        this.cfg = cfg;
        this.sqlDir = sqlDir;
    }

    public Connection connect() throws SQLException {
        return DriverManager.getConnection(cfg.url(), cfg.user(), cfg.password());
    }

    /** Recria as tabelas, aplica a carga do ponto e forca checkpoint para partir de estado limpo. */
    public void reset(Connection admin, Params p) throws SQLException, IOException {
        admin.setAutoCommit(true);
        runScript(admin, Files.readString(sqlDir.resolve("01_schema.sql")));
        String seed = Files.readString(sqlDir.resolve("02_seed.sql"))
                .replace(":devices", Integer.toString(p.devices()))
                .replace(":hot_rows", Integer.toString(p.hotRows()))
                .replace(":sessions_per_group", Integer.toString(p.sessionsPerGroup()));
        runScript(admin, seed);
        try (Statement st = admin.createStatement()) {
            st.execute("VACUUM ANALYZE");
            st.execute("CHECKPOINT");
        }
    }

    private static void runScript(Connection c, String script) throws SQLException {
        StringBuilder sb = new StringBuilder();
        for (String line : script.split("\\R")) {
            if (!line.strip().startsWith("--")) sb.append(line).append('\n');
        }
        try (Statement st = c.createStatement()) {
            for (String stmt : sb.toString().split(";")) {
                if (!stmt.isBlank()) st.execute(stmt);
            }
        }
    }
}
