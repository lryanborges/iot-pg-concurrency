package br.ppgcc.iotpg;

import java.util.Random;

/**
 * Gerador de leituras climaticas (conteudo das leituras). Substituto simples do
 * gerador do TCC: valores dentro de faixas de variacao plausiveis de fontes
 * confiaveis. Pode ser trocado pelo gerador original sem afetar o experimento,
 * pois o conteudo nao influencia a concorrencia.
 */
public final class ClimateGenerator {
    public static double temperature(Random r) {
        return clamp(22.0 + 6.0 * r.nextGaussian(), -10.0, 50.0);
    }

    public static double humidity(Random r) {
        return clamp(60.0 + 15.0 * r.nextGaussian(), 5.0, 100.0);
    }

    private static double clamp(double v, double lo, double hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}
