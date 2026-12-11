package br.ppgcc.iotpg;

import java.nio.file.Path;

public final class Main {
    public static void main(String[] args) throws Exception {
        if (args.length < 2 || !args[0].equals("run")) {
            System.err.println("Uso: java -jar target/iotpg.jar run <experimento.yaml> [pasta_resultados] [pasta_sql]");
            System.exit(2);
        }
        Path yaml = Path.of(args[1]);
        Path results = Path.of(args.length > 2 ? args[2] : "results");
        Path sql = Path.of(args.length > 3 ? args[3] : "sql");
        ExperimentRunner.run(ExperimentConfig.load(yaml), yaml, sql, results);
    }

    private Main() {}
}
