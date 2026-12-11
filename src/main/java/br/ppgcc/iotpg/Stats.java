package br.ppgcc.iotpg;

import org.HdrHistogram.Histogram;

/** Contadores de um cliente (sem compartilhamento entre threads); mesclados no fim. */
public final class Stats {
    // Medidos somente na janela de medicao (apos o aquecimento)
    public final Histogram latencyUs = new Histogram(120_000_000L, 3);
    // Rajadas completas na janela de medicao: tempo desde o inicio nominal da rajada ate o cliente terminar
    public final Histogram burstUs = new Histogram(120_000_000L, 3);
    public long burstsTotal, burstsLate;
    public long commits, attempts, retries, failedGivenUp, serializationFailures, deadlocks, otherErrors;

    // Contados em todas as fases, usados na checagem de integridade
    public final long[] committedByKind = new long[Workload.Kind.values().length];

    public void merge(Stats o) {
        latencyUs.add(o.latencyUs);
        burstUs.add(o.burstUs);
        burstsTotal += o.burstsTotal;
        burstsLate += o.burstsLate;
        commits += o.commits;
        attempts += o.attempts;
        retries += o.retries;
        failedGivenUp += o.failedGivenUp;
        serializationFailures += o.serializationFailures;
        deadlocks += o.deadlocks;
        otherErrors += o.otherErrors;
        for (int i = 0; i < committedByKind.length; i++) committedByKind[i] += o.committedByKind[i];
    }

    public long committed(Workload.Kind k) {
        return committedByKind[k.ordinal()];
    }
}
