"""Gera a planilha de resultados (analysis/resultados.xlsx) a partir dos results.csv.

Uso (dentro de iot-pg-concurrency/):  python analysis/gerar_planilha.py
Uma aba por experimento, em formato de tabela comparativa (niveis lado a lado), mais uma aba de
dados brutos. Nao usa o Docker nem o banco.
"""
import glob
import os

import sys

import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planilha_textos as pt  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "analysis", "resultados.xlsx")
ISO = ["READ_COMMITTED", "REPEATABLE_READ", "SERIALIZABLE"]
SHORT = {"READ_COMMITTED": "RC", "REPEATABLE_READ": "RR", "SERIALIZABLE": "SER"}
HEAD_FILL = {"RC": "0072B2", "RR": "009E73", "SER": "D55E00"}


def load(pattern):
    paths = sorted(glob.glob(os.path.join(ROOT, "results", pattern, "results.csv")))
    return pd.read_csv(paths[-1])


def giveup(df, keys):
    return df.groupby(keys).apply(
        lambda d: 100 * d["failed_given_up"].sum() / (d["commits"].sum() + d["failed_given_up"].sum()),
        include_groups=False)


def pivot(df, index, col="effective_tps", columns="isolation", fn="mean", order=None):
    p = df.pivot_table(index=index, columns=columns, values=col, aggfunc=fn)
    if order:
        p = p[[c for c in order if c in p.columns]]
    return p


def cv_table(df, index, col="effective_tps"):
    g = df.groupby(index + ["isolation"])[col].agg(["mean", "std"])
    return (100 * g["std"] / g["mean"]).unstack("isolation")


def rename_iso(p):
    return p.rename(columns=SHORT)


def comparativo(df, index, col="effective_tps"):
    """Medias por nivel, razoes e CV por nivel."""
    m = rename_iso(pivot(df, index, col, order=ISO))
    out = m.copy()
    out["SER/RR"] = m["SER"] / m["RR"]
    out["RC/RR"] = m["RC"] / m["RR"]
    out["melhor"] = m[["RC", "RR", "SER"]].idxmax(axis=1)
    cv = rename_iso(cv_table(df, index, col))
    for k in ("RC", "RR", "SER"):
        out["CV% " + k] = cv[k]
    return out.reset_index()


def write(xw, name, df, widths=None, note=None):
    start = 2 if note else 0
    df.to_excel(xw, sheet_name=name, index=False, startrow=start)
    ws = xw.sheets[name]
    if note:
        ws.cell(row=1, column=1, value=note).font = Font(italic=True, color="555555")
    hdr = start + 1
    for c in range(1, df.shape[1] + 1):
        cell = ws.cell(row=hdr, column=c)
        label = str(cell.value)
        color = HEAD_FILL.get(label, "1F3864")
        cell.fill = PatternFill("solid", fgColor=color)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        col = df.columns[c - 1]
        width = max(len(str(col)) + 2, 11)
        ws.column_dimensions[get_column_letter(c)].width = width
        for r in range(hdr + 1, hdr + 1 + len(df)):
            v = ws.cell(row=r, column=c)
            if isinstance(v.value, (int, float, np.integer, np.floating)):
                if str(col) in ("RC", "RR", "SER") or "tps" in str(col).lower():
                    v.number_format = "#,##0.0" if (df[col].abs().max() < 100) else "#,##0"
                elif "/" in str(col):
                    v.number_format = "0.00"
                elif "CV" in str(col) or "%" in str(col) or "pct" in str(col):
                    v.number_format = "0.0"
                elif isinstance(v.value, (float, np.floating)) and v.value != int(v.value):
                    v.number_format = "0.00"
            v.alignment = Alignment(horizontal="center")
    ws.freeze_panes = ws.cell(row=hdr + 1, column=1)
    ws.row_dimensions[hdr].height = 30


def main():
    a2 = load("exp1a_isolation_hotrows_write_20261201_223734")
    a1 = load("exp1a_isolation_hotrows_write_20261201_021147")
    b = load("exp1b_zipf_*")
    c = load("exp1c_clients_*")
    e2 = load("exp2_burst_ingest_*")
    e2b = load("exp2b_single_burst_*")
    e3 = load("exp3_locking_*")
    e4 = load("exp4_retry_policy_*")
    e5 = load("exp5_readonly_*")
    e2b["drenagem_s"] = e2b["burst_max_ms"] / 1000
    e5["read_only_reads"] = e5["read_only_reads"].astype(str)

    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        # ---- Leia-me ----
        leia = pd.DataFrame({"Planilha de resultados (gerada por analysis/gerar_planilha.py)": [
            "Controle de concorrencia no PostgreSQL 15.8 sob padroes de carga de dispositivos IoT com conectividade intermitente.",
            "RC = Read Committed, RR = Repeatable Read (Snapshot Isolation), SER = Serializable (SSI).",
            "TPS efetivo = transacoes confirmadas por segundo (aborts nao contam). Desistencia = % de transacoes que falharam apos o limite de tentativas.",
            "Cada celula e a media das repeticoes (3; 5 na rajada unica). CV% = desvio-padrao / media; acima de 25% a media e pouco confiavel.",
            "SER/RR e RC/RR sao razoes de TPS efetivo. 'melhor' = nivel de maior media (so diferencas grandes sao confiaveis com 3 repeticoes).",
            "Abas de contexto: Analise (respostas a Q1 a Q5), Estudos (literatura e como se correlaciona), Estudos x Exp (matriz), Hipoteses (afirmacoes contra o medido), Cronologia (ordem e motivo de cada execucao), Ressalvas (limites e cuidados).",
            "Abas de dados: 1a (linhas disputadas), 1b (Zipf), 1c (clientes), 2 (rajada continua), 2b (rajada unica, drenagem), 3 (locking), 4 (retry), 5 (READ ONLY), Integridade, Reprod 1a (v1 contra v2), Dados brutos.",
            "Dados: results/<experimento>/results.csv. Nada aqui e comparavel em valor absoluto com os artigos; compara-se o formato das curvas e qual nivel vence por regime.",
        ]})
        write(xw, "Leia-me", leia)
        xw.sheets["Leia-me"].column_dimensions["A"].width = 150

        # ---- abas textuais (contexto, analise, estudos, ressalvas) ----
        def texto(name, df, widths):
            write(xw, name, df)
            ws = xw.sheets[name]
            for i, w in enumerate(widths, 1):
                ws.column_dimensions[get_column_letter(i)].width = w
            for row in ws.iter_rows(min_row=2):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")

        texto("Analise", pt.analise(), [9, 45, 80, 14, 50])
        texto("Estudos", pt.estudos(), [24, 18, 30, 45, 24, 34, 38, 45, 34])
        texto("Estudos x Exp", pt.cruzamento(), [32, 22, 36, 50])
        texto("Hipoteses", pt.hipoteses(), [6, 22, 45, 80, 28])
        texto("Cronologia", pt.cronologia(), [5, 34, 12, 30, 45, 55, 50])
        texto("Ressalvas", pt.ressalvas(), [12, 24, 60, 60, 24])

        # ---- 1a, 1b, 1c ----
        write(xw, "1a hot rows", comparativo(a2, ["hot_rows", "write_ratio"]),
              note="Experimento 1a: TPS efetivo por nivel (32 clientes, carga constante). Segunda passagem (v2).")
        write(xw, "1b Zipf", comparativo(b, ["write_ratio", "zipf_theta"]),
              note="Experimento 1b: TPS efetivo por nivel, 100 hot rows, 32 clientes.")
        write(xw, "1c clientes", comparativo(c, ["write_ratio", "clients"]),
              note="Experimento 1c: TPS efetivo por nivel, 10 hot rows.")

        # ---- 2 rajada continua ----
        r2 = comparativo(e2, ["devices", "burst_size"])
        gu = rename_iso(giveup(e2, ["devices", "burst_size", "isolation"]).unstack("isolation")[ISO]).reset_index()
        gu = gu.rename(columns={"RC": "desist% RC", "RR": "desist% RR", "SER": "desist% SER"})
        write(xw, "2 rajada continua", r2.merge(gu, on=["devices", "burst_size"]),
              note="Experimento 2: rajada continua so de ingestoes (32 clientes). TPS efetivo e desistencia (%).")

        # ---- 2b drenagem ----
        d2b = comparativo(e2b, ["devices", "burst_size"], "drenagem_s")
        d2b = d2b.rename(columns={"SER/RR": "SER/RR", "melhor": "mais rapido"})
        d2b["mais rapido"] = rename_iso(pivot(e2b, ["devices", "burst_size"], "drenagem_s", order=ISO))[["RC", "RR", "SER"]].idxmin(axis=1).values
        write(xw, "2b drenagem (s)", d2b,
              note="Experimento 2b: segundos para drenar uma rajada unica (32 clientes). Menor e melhor. 'SER/RR' maior que 1 = SER mais lento.")

        # ---- 3 locking ----
        m3 = e3.pivot_table(index=["hot_rows", "write_ratio", "isolation"], columns="locking", values="effective_tps", aggfunc="mean")
        m3 = m3[["DEFAULT", "FOR_UPDATE", "ATOMIC"]]
        m3["FOR_UPDATE/DEFAULT"] = m3["FOR_UPDATE"] / m3["DEFAULT"]
        m3["ATOMIC/DEFAULT"] = m3["ATOMIC"] / m3["DEFAULT"]
        g3 = giveup(e3, ["hot_rows", "write_ratio", "isolation", "locking"]).unstack("locking")[["DEFAULT", "FOR_UPDATE", "ATOMIC"]]
        g3.columns = ["desist% DEFAULT", "desist% FOR_UPDATE", "desist% ATOMIC"]
        t3 = m3.join(g3).reset_index()
        t3["isolation"] = t3["isolation"].map(SHORT)
        write(xw, "3 locking", t3,
              note="Experimento 3: TPS efetivo por estrategia de locking. Razoes acima de 1 = melhor que DEFAULT; DEFAULT perde atualizacoes no RC.")

        # ---- 4 retry ----
        m4 = e4.groupby(["isolation", "max_tries", "retry_backoff_ms"]).agg(
            tps_efetivo=("effective_tps", "mean"), tps_bruto=("raw_tps", "mean"),
            p95_ms=("lat_p95_ms", "mean")).reset_index()
        g4 = giveup(e4, ["isolation", "max_tries", "retry_backoff_ms"]).reset_index(name="desistencia_pct")
        t4 = m4.merge(g4, on=["isolation", "max_tries", "retry_backoff_ms"])
        t4["isolation"] = t4["isolation"].map(SHORT)
        write(xw, "4 retry", t4, note="Experimento 4: politica de retry (10 hot rows, escrita 50%). Espera exponencial de 1 ms quando retry_backoff_ms = 1.")

        # ---- 5 READ ONLY ----
        m5 = e5.groupby(["isolation", "write_ratio", "read_only_reads"]).agg(
            tps_efetivo=("effective_tps", "mean"), p95_ms=("lat_p95_ms", "mean")).reset_index()
        g5 = giveup(e5, ["isolation", "write_ratio", "read_only_reads"]).reset_index(name="desistencia_pct")
        t5 = m5.merge(g5, on=["isolation", "write_ratio", "read_only_reads"])
        t5["isolation"] = t5["isolation"].map(SHORT)
        write(xw, "5 READ ONLY", t5, note="Experimento 5: leituras marcadas como READ ONLY (10 hot rows). 'True' = marcadas.")

        # ---- Integridade ----
        allc = pd.concat([a2.assign(experimento="1a"), b.assign(experimento="1b"), c.assign(experimento="1c")])
        integ = allc.groupby("isolation").apply(
            lambda d: pd.Series({
                "execucoes": len(d),
                "lost update (% das execucoes)": 100 * (~d["counter_ok"]).mean(),
                "write skew (% das execucoes)": 100 * (d["session_violating_samples"] > 0).mean()}),
            include_groups=False).reset_index()
        integ["isolation"] = integ["isolation"].map(SHORT)
        write(xw, "Integridade", integ,
              note="Experimentos 1a, 1b e 1c (locking padrao). Lost update so no RC; write skew so em RC e RR; SER nunca violou.")

        # ---- Reprodutibilidade 1a v1 v2 ----
        k = ["hot_rows", "write_ratio", "isolation"]
        v2 = a2.groupby(k)["effective_tps"].mean().rename("v2 (ordem embaralhada)")
        v1 = a1.groupby(k)["effective_tps"].mean().rename("v1 (primeira passagem)")
        rep = pd.concat([v1, v2], axis=1).reset_index()
        rep["v2/v1"] = rep["v2 (ordem embaralhada)"] / rep["v1 (primeira passagem)"]
        rep["isolation"] = rep["isolation"].map(SHORT)
        write(xw, "Reprod 1a", rep, note="Mesmos 27 pontos do 1a rodados duas vezes. Razao proxima de 1 = reproduzivel.")

        # ---- Dados brutos ----
        frames = []
        for nome, df in [("1a", a2), ("1b", b), ("1c", c), ("2", e2), ("2b", e2b), ("3", e3), ("4", e4), ("5", e5)]:
            frames.append(df.assign(experimento=nome))
        cols = ["experimento", "rep", "exec_order", "isolation", "locking", "hot_rows", "clients", "write_ratio",
                "zipf_theta", "devices", "burst_size", "max_tries", "retry_backoff_ms", "read_only_reads",
                "effective_tps", "raw_tps", "lat_p95_ms", "lat_p99_ms", "retries", "failed_given_up",
                "counter_ok", "session_violating_samples", "burst_max_ms"]
        raw = pd.concat(frames)
        raw = raw[[x for x in cols if x in raw.columns]]
        raw.to_excel(xw, sheet_name="Dados brutos", index=False)
        ws = xw.sheets["Dados brutos"]
        for ci in range(1, raw.shape[1] + 1):
            cell = ws.cell(row=1, column=ci)
            cell.fill = PatternFill("solid", fgColor="1F3864")
            cell.font = Font(bold=True, color="FFFFFF")
            ws.column_dimensions[get_column_letter(ci)].width = 14
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    print("gravado", OUT)


if __name__ == "__main__":
    main()
