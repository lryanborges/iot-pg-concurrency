"""Gera as figuras e as tabelas da analise a partir dos results.csv.

Uso (dentro de iot-pg-concurrency/):  python analysis/plots.py
Saidas: analysis/figures/*.png e analysis/tables/*.csv
Nao precisa do Docker nem do banco; so le os CSVs em results/.
Barras de erro: minimo e maximo entre as repeticoes de cada ponto (com 3 repeticoes o IC de 95% fica largo
demais e chega abaixo de zero). As tabelas trazem tambem media, desvio, IC de 95% e CV.
"""
import glob
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FIG = os.path.join(ROOT, "analysis", "figures")
TAB = os.path.join(ROOT, "analysis", "tables")
os.makedirs(FIG, exist_ok=True)
os.makedirs(TAB, exist_ok=True)

ISO = ["READ_COMMITTED", "REPEATABLE_READ", "SERIALIZABLE"]
SHORT = {"READ_COMMITTED": "RC", "REPEATABLE_READ": "RR", "SERIALIZABLE": "SER"}
COLOR = {"READ_COMMITTED": "#0072B2", "REPEATABLE_READ": "#009E73", "SERIALIZABLE": "#D55E00"}
MARK = {"READ_COMMITTED": "o", "REPEATABLE_READ": "s", "SERIALIZABLE": "^"}

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.25, "figure.dpi": 100})


def load(pattern):
    paths = sorted(glob.glob(os.path.join(ROOT, "results", pattern, "results.csv")))
    if not paths:
        raise SystemExit("sem dados para " + pattern)
    return pd.read_csv(paths[-1])


def agg(df, keys, col="effective_tps"):
    g = df.groupby(keys)[col].agg(["mean", "std", "count", "min", "max"]).reset_index()
    tcrit = g["count"].map(lambda n: stats.t.ppf(0.975, n - 1) if n > 1 else np.nan)
    g["ci"] = tcrit * g["std"] / np.sqrt(g["count"])
    g["cv_pct"] = 100 * g["std"] / g["mean"]
    g["err_lo"] = g["mean"] - g["min"]
    g["err_hi"] = g["max"] - g["mean"]
    return g


def yerr(s):
    return [s["err_lo"].to_numpy(), s["err_hi"].to_numpy()]


def giveup(df, keys):
    g = df.groupby(keys).apply(
        lambda d: 100 * d["failed_given_up"].sum() / (d["commits"].sum() + d["failed_given_up"].sum()),
        include_groups=False).reset_index(name="giveup_pct")
    return g


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, name + ".png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("figura:", name)


def table(g, name):
    g.round(3).to_csv(os.path.join(TAB, name + ".csv"), index=False)


def line_panels(df, xcol, panelcol, name, title, xlabel, panel_fmt, logx=False, logy=True,
                col="effective_tps", ylabel="vazão efetiva (tps)", legend_panel=0, legend_loc="lower left"):
    g = agg(df, ["isolation", xcol, panelcol], col)
    table(g, name)
    panels = sorted(g[panelcol].unique())
    fig, axes = plt.subplots(1, len(panels), figsize=(4.2 * len(panels), 3.8), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, pv in zip(axes, panels):
        for iso in ISO:
            s = g[(g["isolation"] == iso) & (g[panelcol] == pv)].sort_values(xcol)
            ax.errorbar(s[xcol], s["mean"], yerr=yerr(s), color=COLOR[iso], marker=MARK[iso],
                        capsize=3, lw=1.6, label=SHORT[iso])
        label = panel_fmt.format(pv)
        if "dispositivos" in panel_fmt:
            label = f"{int(pv):,}".replace(",", ".") + " dispositivos"
        ax.set_title(label)
        ax.set_xlabel(xlabel)
        if logx:
            ax.set_xscale("log")
        if logy:
            ax.set_yscale("log")
        ax.set_xticks(sorted(g[xcol].unique()))
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    axes[0].set_ylabel(ylabel)
    axes[legend_panel].legend(title="isolamento", frameon=False, loc=legend_loc, fontsize=8)
    save(fig, name)
    return g


def fig_sintese(a2, e2b):
    """Sintese: custo relativo do SER em funcao do nivel de disputa (carga constante e rajada unica)."""
    m = a2.groupby(["hot_rows", "write_ratio", "isolation"])["effective_tps"].mean().unstack("isolation")
    m["razao"] = m["SERIALIZABLE"] / m["REPEATABLE_READ"]
    m = m.reset_index()
    d = e2b.assign(drenagem_s=e2b["burst_max_ms"] / 1000).groupby(["devices", "burst_size", "isolation"])["drenagem_s"].mean().unstack("isolation")
    d["razao"] = d["SERIALIZABLE"] / d["READ_COMMITTED"]
    d = d.reset_index()
    table(m, "tab_sintese_carga_constante")
    table(d, "tab_sintese_rajada")
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    ax = axes[0]
    for w, ls in zip(sorted(m["write_ratio"].unique()), ["-", "--", ":"]):
        s = m[m["write_ratio"] == w].sort_values("hot_rows")
        ax.plot(s["hot_rows"], s["razao"], color=COLOR["SERIALIZABLE"], marker="^", ls=ls, label=f"escrita {w:.0%}")
    ax.axhline(1, color="gray", lw=1)
    ax.set_xscale("log")
    ax.set_xticks([1, 10, 100])
    ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.set_xlabel("linhas disputadas (menos linhas = mais disputa)")
    ax.set_ylabel("vazão do SER / vazão do RR")
    ax.set_ylim(0, 1.15)
    ax.legend(frameon=False, fontsize=8)
    ax = axes[1]
    for b, ls in zip(sorted(d["burst_size"].unique()), [":", "--", "-"]):
        s = d[d["burst_size"] == b].sort_values("devices")
        ax.plot(s["devices"], s["razao"], color=COLOR["SERIALIZABLE"], marker="^", ls=ls, label=f"rajada de {b}")
    ax.axhline(1, color="gray", lw=1)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks([10, 100, 10000])
    ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.set_xlabel("dispositivos (menos dispositivos = mais disputa)")
    ax.set_ylabel("tempo de drenagem do SER / do RC")
    ax.legend(frameon=False, fontsize=8)
    save(fig, "fig_sintese_disputa")


def fig_razoes_zipf(b):
    """Razoes RC/RR e SER/RR em funcao do parametro Zipf, por proporcao de escrita (faixa min-max por repeticao)."""
    key = ["write_ratio", "zipf_theta", "rep"]
    p = b.pivot_table(index=key, columns="isolation", values="effective_tps").reset_index()
    p["RC/RR"] = p["READ_COMMITTED"] / p["REPEATABLE_READ"]
    p["SER/RR"] = p["SERIALIZABLE"] / p["REPEATABLE_READ"]
    g = p.groupby(["write_ratio", "zipf_theta"])[["RC/RR", "SER/RR"]].agg(["mean", "min", "max"])
    table(g.round(3).reset_index(), "fig1b_razoes_zipf")
    ws = sorted(p["write_ratio"].unique())
    fig, axes = plt.subplots(1, len(ws), figsize=(4.2 * len(ws), 3.8), sharey=True)
    for ax, w in zip(axes, ws):
        for col, iso in (("RC/RR", "READ_COMMITTED"), ("SER/RR", "SERIALIZABLE")):
            s = g.loc[w][col].reset_index()
            ax.errorbar(s["zipf_theta"], s["mean"], yerr=[s["mean"] - s["min"], s["max"] - s["mean"]],
                        color=COLOR[iso], marker=MARK[iso], capsize=3, lw=1.6, label=col)
        ax.axhline(1, color="gray", lw=1)
        ax.set_yscale("log")
        ax.set_xlabel("parâmetro Zipf")
        ax.set_title(f"escrita = {w:.0%}")
        ax.set_xticks(sorted(p["zipf_theta"].unique()))
    axes[0].set_ylabel("razão da vazão efetiva")
    axes[0].legend(frameon=False, loc="lower left", fontsize=8)
    save(fig, "fig1b_razoes_zipf")


def main():
    # ---------------- Experimento 1a (v2) e reprodutibilidade contra a v1 ----------------
    a2 = load("exp1a_isolation_hotrows_write_20261201_223734")
    a1 = load("exp1a_isolation_hotrows_write_20261201_021147")
    line_panels(a2, "hot_rows", "write_ratio", "fig1a_isolamento_hotrows",
                "", "linhas disputadas", "escrita = {:.0%}", logx=True)

    m2 = agg(a2, ["isolation", "hot_rows", "write_ratio"])
    m1 = agg(a1, ["isolation", "hot_rows", "write_ratio"])
    mm = m2.merge(m1, on=["isolation", "hot_rows", "write_ratio"], suffixes=("_v2", "_v1"))
    table(mm, "tab1a_reprodutibilidade_v1_v2")
    fig, ax = plt.subplots(figsize=(4.8, 4.4))
    for iso in ISO:
        s = mm[mm["isolation"] == iso]
        ax.scatter(s["mean_v1"], s["mean_v2"], color=COLOR[iso], marker=MARK[iso], label=SHORT[iso], s=40)
    lim = [mm[["mean_v1", "mean_v2"]].min().min() * 0.7, mm[["mean_v1", "mean_v2"]].max().max() * 1.4]
    ax.plot(lim, lim, color="gray", lw=1, ls="--")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_xlabel("vazão efetiva, 1a v1 (primeira passagem, tps)")
    ax.set_ylabel("vazão efetiva, 1a v2 (ordem embaralhada, tps)")
    ax.legend(frameon=False)
    save(fig, "fig1a_reprodutibilidade")

    # razao SER/RR por regime
    p = m2.pivot_table(index=["hot_rows", "write_ratio"], columns="isolation", values="mean")
    p["SER/RR"] = p["SERIALIZABLE"] / p["REPEATABLE_READ"]
    p["RC/RR"] = p["READ_COMMITTED"] / p["REPEATABLE_READ"]
    table(p.reset_index(), "tab1a_razoes")

    # ---------------- Experimento 1b: Zipf ----------------
    b = load("exp1b_zipf_*")
    line_panels(b, "zipf_theta", "write_ratio", "fig1b_zipf",
                "", "parâmetro Zipf", "escrita = {:.0%}")
    fig_razoes_zipf(b)

    # ---------------- Experimento 1c: clientes ----------------
    c = load("exp1c_clients_*")
    line_panels(c, "clients", "write_ratio", "fig1c_clientes",
                "", "clientes", "escrita = {:.0%}", logx=True)

    # ---------------- Integridade (todos os experimentos de carga constante) ----------------
    allc = pd.concat([a2.assign(exp="1a"), b.assign(exp="1b"), c.assign(exp="1c")])
    integ = allc.groupby("isolation").apply(
        lambda d: pd.Series({
            "execucoes": len(d),
            "lost_update_pct": 100 * (~d["counter_ok"]).mean(),
            "write_skew_pct": 100 * (d["session_violating_samples"] > 0).mean(),
            "violacao_mediana_pct_amostras": 100 * (d["session_violating_samples"] / d["session_audit_samples"]).median()}),
        include_groups=False).reset_index()
    table(integ, "tab_integridade_exp1")

    # ---------------- Experimento 3: locking ----------------
    e3 = load("exp3_locking_*")
    g3 = agg(e3, ["hot_rows", "write_ratio", "isolation", "locking"])
    table(g3, "tab3_locking")
    gu3 = giveup(e3, ["hot_rows", "write_ratio", "isolation", "locking"])
    table(gu3, "tab3_locking_desistencia")
    combos = [(h, w) for h in (10, 100) for w in (0.5, 0.9)]
    fig, axes = plt.subplots(1, 4, figsize=(16, 3.8), sharey=True)
    locks = ["DEFAULT", "FOR_UPDATE", "ATOMIC"]
    hatch = {"DEFAULT": "", "FOR_UPDATE": "//", "ATOMIC": ".."}
    for ax, (h, w) in zip(axes, combos):
        for j, iso in enumerate(ISO):
            for k, lk in enumerate(locks):
                s = g3[(g3.hot_rows == h) & (g3.write_ratio == w) & (g3.isolation == iso) & (g3.locking == lk)]
                ax.bar(j + (k - 1) * 0.27, s["mean"].iloc[0], 0.25, yerr=[[s["err_lo"].iloc[0]], [s["err_hi"].iloc[0]]], color=COLOR[iso],
                       hatch=hatch[lk], edgecolor="white", capsize=2, alpha=0.9)
        ax.set_xticks(range(3))
        ax.set_xticklabels([SHORT[i] for i in ISO])
        ax.set_yscale("log")
        ax.set_ylim(500, 6e4)
        ax.set_title(f"{h} linhas disputadas, escrita {w:.0%}")
    axes[0].set_ylabel("vazão efetiva (tps)")
    names = {"DEFAULT": "padrão", "FOR_UPDATE": "SELECT FOR UPDATE", "ATOMIC": "UPDATE atômico"}
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor="#999", hatch=hatch[l], edgecolor="white") for l in locks]
    axes[0].legend(handles, [names[l] for l in locks], title="locking", frameon=False, loc="upper right", fontsize=8)
    save(fig, "fig3_locking")

    # ---------------- Experimento 2: rajada continua ----------------
    e2 = load("exp2_burst_ingest_*")
    line_panels(e2, "burst_size", "devices", "fig2_rajada_continua_tps",
                "", "tamanho da rajada (transações por cliente)", "{:.0f} dispositivos", logx=True)
    gu2 = giveup(e2, ["isolation", "devices", "burst_size"])
    table(gu2, "tab2_desistencia")
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 3.6), sharey=True)
    for ax, dv in zip(axes, sorted(gu2["devices"].unique())):
        for iso in ISO:
            s = gu2[(gu2.isolation == iso) & (gu2.devices == dv)].sort_values("burst_size")
            ax.plot(s["burst_size"], s["giveup_pct"], color=COLOR[iso], marker=MARK[iso], label=SHORT[iso])
        ax.set_xscale("log")
        ax.set_xticks([100, 500, 1000])
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_title(f"{dv} dispositivos")
        ax.set_xlabel("tamanho da rajada (transações por cliente)")
    axes[0].set_ylabel("transações que desistiram (%)")
    axes[-1].legend(title="isolamento", frameon=False)
    save(fig, "fig2_rajada_continua_desistencia")

    # ---------------- Experimento 2b: rajada unica (drenagem) ----------------
    e2b = load("exp2b_single_burst_*")
    e2b = e2b.assign(drenagem_s=e2b["burst_max_ms"] / 1000)
    line_panels(e2b, "burst_size", "devices", "fig2b_drenagem",
                "", "tamanho da rajada (transações por cliente)", "{:.0f} dispositivos", logx=True,
                col="drenagem_s", ylabel="tempo de drenagem (s)", legend_panel=-1, legend_loc="upper left")
    gu2b = giveup(e2b, ["isolation", "devices", "burst_size"])
    table(gu2b, "tab2b_desistencia")

    # ---------------- Experimento 4: politica de retry ----------------
    e4 = load("exp4_retry_policy_*")
    g4 = agg(e4, ["isolation", "max_tries", "retry_backoff_ms"])
    gu4 = giveup(e4, ["isolation", "max_tries", "retry_backoff_ms"])
    g4 = g4.merge(gu4, on=["isolation", "max_tries", "retry_backoff_ms"])
    table(g4, "tab4_retry")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.9))
    labels = [(1, 0), (3, 0), (10, 0), (10, 1)]
    for iso in ["REPEATABLE_READ", "SERIALIZABLE"]:
        s = [g4[(g4.isolation == iso) & (g4.max_tries == t) & (g4.retry_backoff_ms == bk)].iloc[0] for t, bk in labels]
        x = np.arange(len(labels)) + (0.2 if iso == "SERIALIZABLE" else -0.2)
        axes[0].bar(x, [r["mean"] for r in s], 0.38, yerr=[[r["err_lo"] for r in s], [r["err_hi"] for r in s]], color=COLOR[iso], capsize=3, label=SHORT[iso])
        lo, hi = [], []
        for t_, bk_ in labels:
            sel = e4[(e4.isolation == iso) & (e4.max_tries == t_) & (e4.retry_backoff_ms == bk_)]
            per = 100 * sel["failed_given_up"] / (sel["commits"] + sel["failed_given_up"])
            pool = 100 * sel["failed_given_up"].sum() / (sel["commits"].sum() + sel["failed_given_up"].sum())
            lo.append(max(pool - per.min(), 0))
            hi.append(max(per.max() - pool, 0))
        axes[1].bar(x, [r["giveup_pct"] for r in s], 0.38, yerr=[lo, hi], color=COLOR[iso], capsize=3, label=SHORT[iso])
    for ax in axes:
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels([f"{t} tent.\n{'sem espera' if bk == 0 else 'espera 1 ms'}" for t, bk in labels])
    axes[0].set_ylabel("vazão efetiva (tps)")
    axes[1].set_ylabel("transações que desistiram (%)")
    axes[0].legend(frameon=False)
    save(fig, "fig4_retry")

    # ---------------- Experimento 5: leituras READ ONLY ----------------
    e5 = load("exp5_readonly_*")
    e5 = e5.assign(read_only_reads=e5["read_only_reads"].astype(str))
    g5 = agg(e5, ["isolation", "write_ratio", "read_only_reads"])
    table(g5, "tab5_readonly")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8))
    for ax, w in zip(axes, [0.1, 0.5]):
        for j, iso in enumerate(["REPEATABLE_READ", "SERIALIZABLE"]):
            for k, ro in enumerate(["False", "True"]):
                s = g5[(g5.isolation == iso) & (g5.write_ratio == w) & (g5.read_only_reads == ro)].iloc[0]
                ax.bar(j + (k - 0.5) * 0.38, s["mean"], 0.36, yerr=[[s["err_lo"]], [s["err_hi"]]], color=COLOR[iso], hatch="//" if ro == "True" else "",
                       edgecolor="white", capsize=3)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["RR", "SER"])
        ax.set_title(f"escrita {w:.0%}")
        ax.set_yscale("log")
        ax.set_ylim(1000, 6e4)
    axes[0].set_ylabel("vazão efetiva (tps)")
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor="#999", edgecolor="white", hatch=h) for h in ("", "//")]
    axes[-1].legend(handles, ["leituras normais", "leituras READ ONLY"], frameon=False)
    save(fig, "fig5_readonly")

    fig_sintese(a2, e2b)

    # ---------------- Diagnosticos do SER (resumo) ----------------
    print("tabelas em", TAB)


if __name__ == "__main__":
    main()
