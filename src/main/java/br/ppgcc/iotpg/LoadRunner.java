package br.ppgcc.iotpg;

import java.sql.Connection;
import java.util.ArrayList;
import java.util.List;

/** Executa um ponto experimental: abre as conexoes, dispara os clientes e junta as estatisticas. */
public final class LoadRunner {

    public record Result(Stats stats, double measuredSeconds, long auditSamples,
                         long auditViolatingSamples, long auditMaxOvershoot) {}

    public static Result run(Params p, Database db) throws Exception {
        List<Connection> conns = new ArrayList<>();
        Connection auditConn = null;
        try {
            for (int i = 0; i < p.clients(); i++) conns.add(db.connect());
            auditConn = db.connect();

            long start = System.nanoTime() + 300_000_000L; // folga para as threads subirem
            boolean single = p.arrival().equals("SINGLE_BURST");
            long measureStart = single ? start : start + p.warmupS() * 1_000_000_000L; // rajada unica nao tem aquecimento
            long end = measureStart + p.durationS() * 1_000_000_000L;
            Client.Timeline timeline = new Client.Timeline(start, measureStart, end);

            Workload workload = new Workload(p);
            List<Client> clients = new ArrayList<>();
            List<Thread> threads = new ArrayList<>();
            for (int i = 0; i < p.clients(); i++) {
                Client c = new Client(i, p, conns.get(i), workload, timeline);
                clients.add(c);
                threads.add(new Thread(c, "client-" + i));
            }
            SessionAudit audit = new SessionAudit(auditConn, p.groupLimit(), 200);
            Thread auditThread = new Thread(audit, "audit");

            threads.forEach(Thread::start);
            auditThread.start();
            for (Thread th : threads) th.join();
            audit.stop();
            auditThread.interrupt();
            auditThread.join();

            Stats total = new Stats();
            for (Client c : clients) {
                if (c.fatal != null) throw new IllegalStateException("cliente falhou: " + c.fatal, c.fatal);
                total.merge(c.stats);
            }
            // rajada unica: a "janela" e o tempo de drenagem (a ultima thread a terminar), para o TPS efetivo ser commits / drenagem
            double secs = single && total.burstUs.getMaxValue() > 0 ? total.burstUs.getMaxValue() / 1e6 : p.durationS();
            return new Result(total, secs, audit.samples, audit.violatingSamples, audit.maxOvershoot);
        } finally {
            for (Connection c : conns) closeQuietly(c);
            closeQuietly(auditConn);
        }
    }

    private static void closeQuietly(Connection c) {
        if (c == null) return;
        try {
            c.close();
        } catch (Exception ignored) {
            // nada a fazer
        }
    }
}
