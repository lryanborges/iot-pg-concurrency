package br.ppgcc.iotpg;

import java.util.Random;

/**
 * Amostrador Zipf por inversao da CDF (busca binaria). Aceita qualquer theta >= 0,
 * inclusive 1 e valores acima (o random_zipfian do pgbench nao cobre toda a faixa
 * usada pelo TxnSails, de 0,1 a 1,3). theta = 0 equivale a distribuicao uniforme.
 */
public final class Zipf {
    private final double[] cdf;

    public Zipf(int n, double theta) {
        cdf = new double[n];
        double sum = 0;
        for (int i = 1; i <= n; i++) {
            sum += 1.0 / Math.pow(i, theta);
            cdf[i - 1] = sum;
        }
        for (int i = 0; i < n; i++) cdf[i] /= sum;
    }

    /** Retorna um indice em [0, n). */
    public int sample(Random r) {
        double u = r.nextDouble();
        int lo = 0, hi = cdf.length - 1;
        while (lo < hi) {
            int mid = (lo + hi) >>> 1;
            if (cdf[mid] < u) lo = mid + 1; else hi = mid;
        }
        return lo;
    }
}
