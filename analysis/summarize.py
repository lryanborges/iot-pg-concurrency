"""Resumo de um results.csv: media e desvio por ponto experimental (sem dependencias externas).

Uso: python analysis/summarize.py results/<experimento>_<data>/results.csv [--out resumo.csv]
"""
import csv
import statistics as st
import sys
from collections import defaultdict

FACTORS = ["isolation", "locking", "hot_rows", "clients", "write_ratio", "arrival", "zipf_theta"]
SHORT = {"READ_COMMITTED": "RC", "REPEATABLE_READ": "RR", "SERIALIZABLE": "SER"}


def f(row, k):
    return float(row[k])


def mean_sd(xs):
    return (st.mean(xs), st.stdev(xs) if len(xs) > 1 else 0.0)


def summarize(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in FACTORS)].append(r)

    out = []
    for key, rs in groups.items():
        eff_m, eff_sd = mean_sd([f(r, "effective_tps") for r in rs])
        attempts = sum(f(r, "attempts") for r in rs)
        d = dict(zip(FACTORS, key))
        d.update({
            "n": len(rs),
            "eff_tps": eff_m,
            "eff_sd": eff_sd,
            "eff_cv_pct": 100 * eff_sd / eff_m if eff_m else 0.0,
            "raw_tps": st.mean(f(r, "raw_tps") for r in rs),
            "p95_ms": st.mean(f(r, "lat_p95_ms") for r in rs),
            "p99_ms": st.mean(f(r, "lat_p99_ms") for r in rs),
            "abort_pct": 100 * sum(f(r, "retries") + f(r, "failed_given_up") for r in rs) / attempts if attempts else 0.0,
            "gaveup_pct": 100 * sum(f(r, "failed_given_up") for r in rs) / attempts if attempts else 0.0,
            "other_errors": int(sum(f(r, "other_errors") for r in rs)),
            "counter_ok": sum(r["counter_ok"] == "true" for r in rs),
            "readings_ok": sum(r["readings_ok"] == "true" for r in rs),
            "sess_viol_pct": 100 * sum(f(r, "session_violating_samples") for r in rs)
                             / max(1, sum(f(r, "session_audit_samples") for r in rs)),
            "final_viol": int(sum(f(r, "session_final_violations") for r in rs)),
        })
        out.append(d)
    order = {"READ_COMMITTED": 0, "REPEATABLE_READ": 1, "SERIALIZABLE": 2}
    out.sort(key=lambda d: (float(d["write_ratio"]), int(d["hot_rows"]), order.get(d["isolation"], 9)))
    return rows, out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    rows, out = summarize(sys.argv[1])
    print(f"{len(rows)} execucoes, {len(out)} pontos\n")
    hdr = f"{'esc':>4} {'hot':>4} {'iso':>3} {'effTPS':>8} {'sd':>6} {'cv%':>5} {'rawTPS':>8} {'p95ms':>7} {'p99ms':>7} " \
          f"{'abort%':>7} {'giveup%':>8} {'ctr_ok':>6} {'rd_ok':>5} {'sess%':>6} {'fin':>4} {'oth':>4}"
    print(hdr)
    for d in out:
        print(f"{float(d['write_ratio']):>4.1f} {d['hot_rows']:>4} {SHORT.get(d['isolation'], d['isolation']):>3} "
              f"{d['eff_tps']:>8.0f} {d['eff_sd']:>6.0f} {d['eff_cv_pct']:>5.1f} {d['raw_tps']:>8.0f} "
              f"{d['p95_ms']:>7.1f} {d['p99_ms']:>7.1f} {d['abort_pct']:>7.1f} {d['gaveup_pct']:>8.2f} "
              f"{d['counter_ok']:>4}/{d['n']} {d['readings_ok']:>3}/{d['n']} {d['sess_viol_pct']:>6.1f} "
              f"{d['final_viol']:>4} {d['other_errors']:>4}")
    if "--out" in sys.argv:
        dest = sys.argv[sys.argv.index("--out") + 1]
        with open(dest, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
            w.writeheader()
            w.writerows(out)
        print(f"\nResumo gravado em {dest}")


if __name__ == "__main__":
    main()
