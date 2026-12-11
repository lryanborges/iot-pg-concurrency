package br.ppgcc.iotpg;

import java.sql.Connection;
import java.sql.SQLException;
import java.util.Random;
import java.util.concurrent.locks.LockSupport;

/** Um dispositivo/cliente: uma conexao, uma thread, laco conforme o padrao de chegada. */
public final class Client implements Runnable {

    /** Marcos de tempo (System.nanoTime) compartilhados por todos os clientes de um ponto. */
    public record Timeline(long startNs, long measureStartNs, long endNs) {}

    private final Params p;
    private final Connection conn;
    private final Workload workload;
    private final Timeline t;
    private final Random rnd;
    public final Stats stats = new Stats();
    public volatile Throwable fatal;

    public Client(int id, Params p, Connection conn, Workload workload, Timeline t) {
        this.p = p;
        this.conn = conn;
        this.workload = workload;
        this.t = t;
        this.rnd = new Random(p.seed() * 1000L + id);
    }

    @Override
    public void run() {
        try {
            conn.setAutoCommit(false);
            conn.setTransactionIsolation(p.isolationLevel());
            switch (p.arrival()) {
                case "BURST" -> burstLoop();
                case "SINGLE_BURST" -> singleBurst();
                default -> constantLoop();
            }
        } catch (Throwable e) {
            fatal = e;
        }
    }

    /** Laco fechado: cada cliente envia assim que a transacao anterior termina. */
    private void constantLoop() throws SQLException {
        while (System.nanoTime() < t.endNs()) runLogicalTx();
    }

    /**
     * Rajada apos reconexao: todos os clientes acordam no mesmo instante a cada
     * periodo e enviam burst_size transacoes acumuladas o mais rapido possivel.
     * Se a rajada atrasar alem do periodo, a proxima comeca logo em seguida
     * (acumulo, como um dispositivo que ficou offline).
     */
    private void burstLoop() throws SQLException {
        long periodNs = p.burstPeriodMs() * 1_000_000L;
        for (long cycleStart = t.startNs(); cycleStart < t.endNs(); cycleStart += periodNs) {
            sleepUntil(cycleStart);
            int sent = 0;
            while (sent < p.burstSize() && System.nanoTime() < t.endNs()) {
                runLogicalTx();
                sent++;
            }
            // so conta rajadas completas, iniciadas dentro da janela de medicao
            if (sent == p.burstSize() && cycleStart >= t.measureStartNs()) {
                long elapsedNs = System.nanoTime() - cycleStart;
                stats.burstUs.recordValue(Math.min(elapsedNs / 1000L, 120_000_000L));
                stats.burstsTotal++;
                if (elapsedNs > periodNs) stats.burstsLate++;
            }
        }
    }

    /**
     * Rajada unica: todos os clientes acordam juntos em startNs, enviam burst_size
     * transacoes e o tempo ate terminar (drenagem) e registrado. endNs funciona como
     * limite de seguranca; se estourar, o cliente nao registra (censura visivel em bursts_total).
     */
    private void singleBurst() throws SQLException {
        sleepUntil(t.startNs());
        long begin = System.nanoTime();
        int sent = 0;
        while (sent < p.burstSize() && System.nanoTime() < t.endNs()) {
            runLogicalTx();
            sent++;
        }
        if (sent == p.burstSize()) {
            stats.burstUs.recordValue(Math.min((System.nanoTime() - begin) / 1000L, 120_000_000L));
            stats.burstsTotal++;
        }
    }

    private void runLogicalTx() throws SQLException {
        Workload.Tx tx = workload.next(rnd);
        setReadOnly(p.readOnlyReads() && (tx.kind() == Workload.Kind.READ_COUNTER || tx.kind() == Workload.Kind.READ_SESSION));
        long begin = System.nanoTime();
        boolean measured = begin >= t.measureStartNs();
        int tries = 0;
        while (true) {
            tries++;
            if (measured) stats.attempts++;
            try {
                workload.execute(tx, conn);
                conn.commit();
                stats.committedByKind[tx.kind().ordinal()]++;
                if (measured) {
                    stats.commits++;
                    stats.latencyUs.recordValue(Math.min((System.nanoTime() - begin) / 1000L, 120_000_000L));
                }
                return;
            } catch (SQLException e) {
                safeRollback();
                String state = e.getSQLState();
                boolean retryable = "40001".equals(state) || "40P01".equals(state);
                if (measured) {
                    if ("40001".equals(state)) stats.serializationFailures++;
                    else if ("40P01".equals(state)) stats.deadlocks++;
                    else stats.otherErrors++;
                }
                if (!retryable) {
                    if (stats.otherErrors <= 3) System.err.println("Erro nao recuperavel: " + e.getMessage());
                    if (measured) stats.failedGivenUp++;
                    return;
                }
                if (tries >= p.maxTries()) {
                    if (measured) stats.failedGivenUp++;
                    return;
                }
                if (measured) stats.retries++;
                backoff(tries);
            }
        }
    }

    /** Espera exponencial com salto completo: sorteia entre 0 e min(100 ms, base * 2^(tentativa-1)). */
    private void backoff(int tries) {
        if (p.retryBackoffMs() <= 0) return;
        double capMs = Math.min(100.0, p.retryBackoffMs() * Math.pow(2, Math.min(tries - 1, 20)));
        long waitNs = (long) (rnd.nextDouble() * capMs * 1_000_000L);
        if (waitNs > 0) LockSupport.parkNanos(waitNs);
    }

    private boolean readOnlyNow;

    /** Muda o modo so quando preciso; chamado entre transacoes (apos commit ou rollback). */
    private void setReadOnly(boolean ro) throws SQLException {
        if (ro != readOnlyNow) {
            conn.setReadOnly(ro);
            readOnlyNow = ro;
        }
    }

    private void safeRollback() {
        try {
            conn.rollback();
        } catch (SQLException ignored) {
            // a conexao sera descartada ao fim do ponto
        }
    }

    private static void sleepUntil(long targetNs) {
        long d;
        while ((d = targetNs - System.nanoTime()) > 0) LockSupport.parkNanos(d);
    }
}
