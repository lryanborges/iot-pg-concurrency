package br.ppgcc.iotpg;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;

/**
 * Auditoria do invariante da sessao (soma de slots por grupo <= limite).
 * Amostra periodicamente durante a carga, porque uma violacao por write skew
 * pode ser desfeita depois por liberacoes e passar despercebida na checagem final.
 * Cada consulta e um unico comando em READ COMMITTED, portanto enxerga um
 * snapshot consistente.
 */
public final class SessionAudit implements Runnable {
    private static final String SQL =
            "SELECT count(*), coalesce(max(s - ?), 0) FROM "
                    + "(SELECT sum(slots) s FROM session GROUP BY group_id HAVING sum(slots) > ?) x";

    private final Connection conn;
    private final int limit;
    private final long intervalMs;
    private volatile boolean stop;

    public long samples, violatingSamples, maxOvershoot;

    public SessionAudit(Connection conn, int limit, long intervalMs) {
        this.conn = conn;
        this.limit = limit;
        this.intervalMs = intervalMs;
    }

    public void stop() {
        stop = true;
    }

    /** Retorna {grupos violando, maior excesso} no momento da chamada. */
    public static long[] check(Connection c, int limit) throws SQLException {
        try (PreparedStatement ps = c.prepareStatement(SQL)) {
            ps.setInt(1, limit);
            ps.setInt(2, limit);
            try (ResultSet rs = ps.executeQuery()) {
                rs.next();
                return new long[] {rs.getLong(1), rs.getLong(2)};
            }
        }
    }

    @Override
    public void run() {
        try {
            conn.setAutoCommit(true);
            while (!stop) {
                long[] r = check(conn, limit);
                samples++;
                if (r[0] > 0) {
                    violatingSamples++;
                    maxOvershoot = Math.max(maxOvershoot, r[1]);
                }
                Thread.sleep(intervalMs);
            }
        } catch (InterruptedException ignored) {
            // encerramento normal
        } catch (SQLException e) {
            System.err.println("Auditoria da sessao falhou: " + e.getMessage());
        }
    }
}
