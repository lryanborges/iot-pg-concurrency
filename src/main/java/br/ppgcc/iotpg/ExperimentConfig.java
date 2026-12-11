package br.ppgcc.iotpg;

import org.yaml.snakeyaml.Yaml;

import java.io.IOException;
import java.io.Reader;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Um YAML por experimento: valores fixos mais uma matriz de fatores (produto cartesiano). */
public final class ExperimentConfig {
    public final String name;
    public final int repetitions;
    public final long seed;
    public final Database.Config db;
    /** Embaralha a ordem dos pontos dentro de cada repeticao (semente fixa). Padrao: ligado. */
    public final boolean shuffle;
    /** Executa e descarta uma execucao por nivel de isolamento antes da matriz. Padrao: ligado. */
    public final boolean discardInitialRuns;
    private final Map<String, Object> fixed;
    private final Map<String, List<Object>> factors;

    @SuppressWarnings("unchecked")
    public static ExperimentConfig load(Path file) throws IOException {
        try (Reader r = Files.newBufferedReader(file)) {
            Map<String, Object> root = new Yaml().load(r);
            Map<String, Object> fixed = new LinkedHashMap<>();
            Object f = root.get("fixed");
            if (f != null) fixed.putAll((Map<String, Object>) f);
            // aquecimento e duracao podem vir no topo do arquivo
            if (root.containsKey("warmup_s")) fixed.put("warmup_s", root.get("warmup_s"));
            if (root.containsKey("duration_s")) fixed.put("duration_s", root.get("duration_s"));

            Map<String, List<Object>> factors = new LinkedHashMap<>();
            Object fa = root.get("factors");
            if (fa != null) {
                ((Map<String, Object>) fa).forEach((k, v) -> factors.put(k, (List<Object>) v));
            }
            return new ExperimentConfig(
                    String.valueOf(root.getOrDefault("name", file.getFileName().toString().replace(".yaml", ""))),
                    ((Number) root.getOrDefault("repetitions", 3)).intValue(),
                    ((Number) root.getOrDefault("seed", 42)).longValue(),
                    Database.Config.from((Map<String, Object>) root.get("db")),
                    fixed, factors,
                    Boolean.parseBoolean(String.valueOf(root.getOrDefault("shuffle", true))),
                    Boolean.parseBoolean(String.valueOf(root.getOrDefault("discard_initial_runs", true))));
        }
    }

    private ExperimentConfig(String name, int repetitions, long seed, Database.Config db,
                             Map<String, Object> fixed, Map<String, List<Object>> factors,
                             boolean shuffle, boolean discardInitialRuns) {
        this.shuffle = shuffle;
        this.discardInitialRuns = discardInitialRuns;
        this.name = name;
        this.repetitions = repetitions;
        this.seed = seed;
        this.db = db;
        this.fixed = fixed;
        this.factors = factors;
    }

    /** Todas as combinacoes de fatores, mescladas sobre os valores fixos. */
    public List<Map<String, Object>> points() {
        List<Map<String, Object>> out = new ArrayList<>();
        out.add(new LinkedHashMap<>(fixed));
        for (Map.Entry<String, List<Object>> e : factors.entrySet()) {
            List<Map<String, Object>> next = new ArrayList<>();
            for (Map<String, Object> base : out) {
                for (Object v : e.getValue()) {
                    Map<String, Object> m = new LinkedHashMap<>(base);
                    m.put(e.getKey(), v);
                    next.add(m);
                }
            }
            out = next;
        }
        return out;
    }
}
