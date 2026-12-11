package br.ppgcc.iotpg;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.Random;

/**
 * Transacoes curtas do firewall IoT. Os parametros aleatorios sao sorteados uma
 * vez (next) e reaproveitados nas novas tentativas (execute), como o pgbench
 * faz ao repetir um script apos falha de serializacao.
 */
public final class Workload {

    public enum Kind { INGEST, COUNTER, SESSION, READ_COUNTER, READ_SESSION }

    /** Transacao logica com seus parametros ja sorteados. */
    public record Tx(Kind kind, int counterId, int groupId, int sessionId, int deviceId,
                     boolean acquire, double temperature, double humidity) {}

    private final Params p;
    private final Zipf zipf;

    public Workload(Params p) {
        this.p = p;
        this.zipf = new Zipf(p.hotRows(), p.zipfTheta());
    }

    public Tx next(Random r) {
        Kind kind;
        if (p.txMix().equals("INGEST_ONLY")) {
            r.nextDouble();
            kind = Kind.INGEST;
        } else if (r.nextDouble() < p.writeRatio()) {
            kind = switch (r.nextInt(3)) {
                case 0 -> Kind.INGEST;
                case 1 -> Kind.COUNTER;
                default -> Kind.SESSION;
            };
            if (kind == Kind.SESSION && p.txMix().equals("NO_SESSION")) {
                kind = r.nextBoolean() ? Kind.INGEST : Kind.COUNTER;
            }
        } else {
            kind = r.nextBoolean() || p.txMix().equals("NO_SESSION") ? Kind.READ_COUNTER : Kind.READ_SESSION;
        }
        int counterId = 1 + zipf.sample(r);
        int groupId = 1 + zipf.sample(r);
        int sessionId = (groupId - 1) * p.sessionsPerGroup() + 1 + r.nextInt(p.sessionsPerGroup());
        int deviceId = 1 + r.nextInt(p.devices());
        return new Tx(kind, counterId, groupId, sessionId, deviceId, r.nextBoolean(),
                ClimateGenerator.temperature(r), ClimateGenerator.humidity(r));
    }

    /** Executa o corpo da transacao. O commit e responsabilidade do chamador. */
    public void execute(Tx tx, Connection c) throws SQLException {
        switch (tx.kind()) {
            case INGEST -> ingest(tx, c);
            case COUNTER -> counter(tx, c);
            case SESSION -> session(tx, c);
            case READ_COUNTER -> readLong(c, "SELECT hits FROM rate_counter WHERE counter_id = ?", tx.counterId());
            case READ_SESSION -> readLong(c, "SELECT coalesce(sum(slots), 0) FROM session WHERE group_id = ?", tx.groupId());
        }
    }

    /** Insert em readings e update do ultimo contato (sempre atomico; so o lock explicito varia). */
    private void ingest(Tx tx, Connection c) throws SQLException {
        if (p.locking().equals("FOR_UPDATE")) {
            readLong(c, "SELECT last_seq FROM device_state WHERE device_id = ? FOR UPDATE", tx.deviceId());
        }
        try (PreparedStatement ps = c.prepareStatement(
                "INSERT INTO readings (device_id, temperature, humidity) VALUES (?, ?, ?)")) {
            ps.setInt(1, tx.deviceId());
            ps.setDouble(2, tx.temperature());
            ps.setDouble(3, tx.humidity());
            ps.executeUpdate();
        }
        try (PreparedStatement ps = c.prepareStatement(
                "UPDATE device_state SET last_contact = now(), last_seq = last_seq + 1 WHERE device_id = ?")) {
            ps.setInt(1, tx.deviceId());
            ps.executeUpdate();
        }
    }

    /** Contador de taxa: aqui as tres estrategias de locking se diferenciam. */
    private void counter(Tx tx, Connection c) throws SQLException {
        switch (p.locking()) {
            case "ATOMIC" -> {
                try (PreparedStatement ps = c.prepareStatement(
                        "UPDATE rate_counter SET hits = hits + 1 WHERE counter_id = ?")) {
                    ps.setInt(1, tx.counterId());
                    ps.executeUpdate();
                }
            }
            default -> {
                // ler-modificar-escrever na aplicacao: sob READ COMMITTED sem lock perde atualizacoes
                String sel = "SELECT hits FROM rate_counter WHERE counter_id = ?"
                        + (p.locking().equals("FOR_UPDATE") ? " FOR UPDATE" : "");
                long v = readLong(c, sel, tx.counterId());
                try (PreparedStatement ps = c.prepareStatement(
                        "UPDATE rate_counter SET hits = ? WHERE counter_id = ?")) {
                    ps.setLong(1, v + 1);
                    ps.setInt(2, tx.counterId());
                    ps.executeUpdate();
                }
            }
        }
    }

    /**
     * Sessao com limite entre linhas. Aquisicao (50%): so incrementa se a soma do
     * grupo estiver abaixo do limite. Liberacao: decrementa uma sessao com slots > 0.
     */
    private void session(Tx tx, Connection c) throws SQLException {
        if (!tx.acquire()) {
            try (PreparedStatement ps = c.prepareStatement(
                    "UPDATE session SET slots = slots - 1 WHERE session_id = ? AND slots > 0")) {
                ps.setInt(1, tx.sessionId());
                ps.executeUpdate();
            }
            return;
        }
        if (p.locking().equals("ATOMIC")) {
            // checagem e escrita em um unico comando
            try (PreparedStatement ps = c.prepareStatement(
                    "UPDATE session SET slots = slots + 1 WHERE session_id = ? "
                            + "AND (SELECT coalesce(sum(slots), 0) FROM session WHERE group_id = ?) < ?")) {
                ps.setInt(1, tx.sessionId());
                ps.setInt(2, tx.groupId());
                ps.setInt(3, p.groupLimit());
                ps.executeUpdate();
            }
            return;
        }
        String sel = "SELECT slots FROM session WHERE group_id = ? ORDER BY session_id"
                + (p.locking().equals("FOR_UPDATE") ? " FOR UPDATE" : "");
        long sum = 0;
        try (PreparedStatement ps = c.prepareStatement(sel)) {
            ps.setInt(1, tx.groupId());
            try (ResultSet rs = ps.executeQuery()) {
                while (rs.next()) sum += rs.getInt(1);
            }
        }
        if (sum < p.groupLimit()) {
            try (PreparedStatement ps = c.prepareStatement(
                    "UPDATE session SET slots = slots + 1 WHERE session_id = ?")) {
                ps.setInt(1, tx.sessionId());
                ps.executeUpdate();
            }
        }
    }

    private static long readLong(Connection c, String sql, int id) throws SQLException {
        try (PreparedStatement ps = c.prepareStatement(sql)) {
            ps.setInt(1, id);
            try (ResultSet rs = ps.executeQuery()) {
                return rs.next() ? rs.getLong(1) : 0;
            }
        }
    }
}
