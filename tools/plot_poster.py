"""Figures and scaling model for the ISC poster / Oscar's follow-up (Dec 2026).

    PYTHONPATH=src python tools/plot_poster.py --out docs/poster

Writes, each as .pdf and .png:
  fig_breakdown   absolute time per phase (backtests, CSCV compute, CSCV communication) behind the 97x result,
                  measured at 1-128 cores and predicted beyond (hatched); CSCV share on top of each bar
  fig_strong      strong scaling (speedup vs cores), measured and model, each series with its baseline run
  fig_weak        weak scaling, 1-32 threads; the 64-thread point of the variant-cap bug is shown but excluded
and model_predictions.csv (haskell plateau, julia predictions to test).

Baselines (stated on every figure):
  backtests only   job 44904, serial engine, haskell, 1 core: 232.6 s (median of 3) -> the 97x at 128 cores
  full pipeline    job 25492, hpcta_mpi 1 rank x 1 thread, haskell: 366.9 s = 233.3 s backtests + 133.9 s CSCV

Model (per run, p cores, one MPI rank per core, c cores used per node):
  T(p) = W1 * w(c) / p + tau      backtests: total work W1 inflated by w(c) (shared memory/clock when c cores are
                                  busy, measured from per-variant times), plus a load-imbalance tail tau;
                                  never below the largest single work item m * w(c) (one rule on all assets)
       + C1 / p                    CSCV compute (strategies split over ranks; measured 0.92 s vs 1.05 ideal at 128)
       + N * alpha * log2(p)       CSCV communication: N = 404 collectives (12,870 splits in batches of 64),
                                  alpha fitted on the 64- and 128-rank runs (latency per tree stage)
"""

from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import math
import re
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

R = Path("results/scaling")
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
C_SWEEP, C_CSCV, C_COMM = SERIES[0], SERIES[1], SERIES[3]
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "lines.linewidth": 2, "lines.markersize": 5,
    "savefig.bbox": "tight", "figure.dpi": 150, "axes.axisbelow": True,
})


# ------------------------------------------------------------------ data
def mpi_runs(dirs):
    """(nodes, cores, ranks) -> medians of (backtests, cscv compute, cscv comm, total) over repetitions."""
    acc = collections.defaultdict(list)
    for d in dirs:
        for f in glob.glob(str(R / d / "*.json")):
            j = json.load(open(f))
            m, name = j.get("mpi"), Path(f).name
            if not m or "cscv" not in j or "dynamic" not in name or "ucx" in name:
                continue
            if j["cscv"].get("rebalance") is False:
                continue
            t = j["timings"]
            comm = max(r.get("cscv_comm_s", 0.0) for r in m["per_rank"])
            cores = sum(r["threads"] for r in m["per_rank"])
            acc[(m["nodes"], cores, m["ranks"])].append((t["compute_s"], t["cscv_s"] - comm, comm, t["total_s"]))
    return {k: [st.median(x) for x in zip(*v)] for k, v in acc.items()}


def ladder(d):
    """OpenMP ladder: p -> (total work W, largest item m, makespan) from the per-variant timing files."""
    out = {}
    for f in glob.glob(str(R / d / "p*_dynamic-1_variants.csv")):
        p = int(re.search(r"p(\d+)_", Path(f).name).group(1))
        rows = list(csv.DictReader(open(f)))
        busy = collections.defaultdict(float)
        for r in rows:
            busy[r["thread"]] += float(r["seconds"])
        out[p] = (sum(float(r["seconds"]) for r in rows), max(float(r["seconds"]) for r in rows), max(busy.values()))
    return out


def scaling_csv(d):
    rows = list(csv.DictReader(open(R / d / "scaling.csv")))
    serial = next(float(r["compute_med_s"]) for r in rows if r["engine"] == "serial")
    return serial, {int(r["threads"]): float(r["compute_med_s"]) for r in rows if r["engine"] == "omp"}


# ------------------------------------------------------------------ model
N_COLL = 2 * math.ceil(12870 / 64) + 2   # 404 collectives, as recorded in the runs


class Model:
    def __init__(self, W1, C1, m, w, tau, alpha, cores_per_node=128):
        self.W1, self.C1, self.m, self.w, self.tau, self.alpha, self.cpn = W1, C1, m, w, tau, alpha, cores_per_node

    def winf(self, p):
        c = min(p, self.cpn)
        ks = sorted(self.w)
        if c in self.w:
            return self.w[c]
        lo = max(k for k in ks if k <= c)
        hi = min(k for k in ks if k >= c)
        return self.w[lo] + (self.w[hi] - self.w[lo]) * (math.log2(c) - math.log2(lo)) / (math.log2(hi) - math.log2(lo))

    def phases(self, p, alpha=None):
        a = self.alpha if alpha is None else alpha
        w = self.winf(p)
        sweep = self.W1 * w if p == 1 else max(self.W1 * w / p + self.tau, self.m * w)
        return sweep, self.C1 / p, (N_COLL * a * math.log2(p) if p > 1 else 0.0)

    def total(self, p, alpha=None):
        return sum(self.phases(p, alpha))


def build_models():
    lh = ladder("omp_strong128/haskell_44904")
    lj = ladder("omp_strong64/julia_30904")
    W1h, mh = lh[1][0], lh[1][1]
    wh = {p: lh[p][0] / W1h for p in (1, 2, 4, 8, 16, 32, 64, 128)}
    tau = st.median(lh[p][2] - lh[p][0] / p for p in (32, 64, 128))
    H = mpi_runs(["mpi_1node/haskell_25492", "mpi_1node64/haskell_30922", "mpi_1node128/haskell_44903"])
    H2 = mpi_runs(["mpi_2node64/fortran_44928"])
    C1 = H[(1, 1, 1)][1]
    alphas = [H[(1, 64, 64)][2] / (N_COLL * 6), H[(1, 128, 128)][2] / (N_COLL * 7), H2[(2, 128, 128)][2] / (N_COLL * 7)]
    alpha = st.median(alphas)
    mh_model = Model(W1h, C1, mh, wh, tau, alpha)
    # julia: its own ladder (physical cores to 64); w(128) assumed to rise like haskell's from 64 to 128
    W1j, mj = lj[1][0], lj[1][1]
    wj = {p: lj[p][0] / W1j for p in (1, 2, 4, 8, 16, 32, 64)}
    wj[128] = wj[64] * wh[128] / wh[64]
    C1j = C1 * W1j / W1h            # assumption: CSCV per-core speed scales like the backtests
    mj_model = Model(W1j, C1j, mj, wj, tau, alpha)
    return dict(H=H, H2=H2, lh=lh, lj=lj, mh=mh_model, mj=mj_model, alphas=alphas,
                J=mpi_runs(["mpi_1node/julia_25491", "mpi_1node64/julia_30902", "mpi_1node_rb/julia_25500"]))


# ------------------------------------------------------------------ figures
def fig_breakdown(M, out):
    H, H2, mh = M["H"], M["H2"], M["mh"]
    bars = [  # label, (backtests, cscv, comm), measured?, layout note
        ("1", H[(1, 1, 1)][:3], True, "1×1\nbaseline 25492"),
        ("32", H[(1, 32, 2)][:3], True, "2×16"),
        ("64", H[(1, 64, 64)][:3], True, "64×1"),
        ("128", H[(1, 128, 1)][:3], True, "1×128\none process"),
        ("128", H[(1, 128, 128)][:3], True, "128×1"),
        ("128", H2[(2, 128, 8)][:3], True, "8×16\n2 nodes"),
    ] + [(str(p), mh.phases(p), False, f"{p}×1\n{p // 128} nodes") for p in (256, 512, 1024)]
    fig, ax = plt.subplots(figsize=(7.8, 3.9))
    ymax = 14.5
    for i, (lab, (s, c, k), meas, note) in enumerate(bars):
        kw = {} if meas else dict(hatch="////", alpha=0.55, edgecolor="white", linewidth=0)
        tot = s + c + k
        if tot > ymax:  # the 1-core baseline is off scale: draw it clipped, values as text
            ax.bar(i, ymax, color=GRID, width=0.7)
            ax.text(i, ymax * 0.5, f"{tot:.0f} s\n(off scale)\n\n{s:.0f} backtests\n{c:.0f} CSCV", ha="center",
                    va="center", fontsize=7.2, color=INK)
            share = c / tot
        else:
            ax.bar(i, s, color=C_SWEEP, width=0.7, **kw)
            ax.bar(i, c, bottom=s, color=C_CSCV, width=0.7, **kw)
            ax.bar(i, k, bottom=s + c, color=C_COMM, width=0.7, **kw)
            ax.text(i, tot + 0.2, f"{tot:.2f} s", ha="center", fontsize=7.5, color=INK)
            share = (c + k) / tot
        ax.text(i, min(tot, ymax) + (1.0 if tot <= ymax else 0.25), f"CSCV {share:.0%}", ha="center",
                fontsize=7.5, color=C_CSCV, fontweight="bold")
    ax.set_xticks(range(len(bars)), [f"{b[0]}\n{b[3]}" for b in bars], fontsize=7.2)
    ax.set_ylim(0, ymax + 1.6)
    ax.set_ylabel("time per run (s)")
    ax.set_xlabel("cores, with the MPI layout (ranks × threads per rank)")
    ax.axvline(5.5, color=INK2, lw=0.8, ls=":")
    ax.text(5.6, ymax + 1.2, "predicted (model) →", fontsize=7.5, color=INK2)
    ax.legend(handles=[Patch(color=C_SWEEP, label="backtests (computation)"), Patch(color=C_CSCV, label="CSCV compute"),
                       Patch(color=C_COMM, label="CSCV communication")], loc="upper right", fontsize=7.5,
              bbox_to_anchor=(1.0, 0.93))
    ax.set_title("Where the time goes as workers are added (haskell, 2× EPYC 9755; full pipeline; median of 3)",
                 fontsize=9, loc="left")
    ax.grid(axis="x", visible=False)
    for ext in ("pdf", "png"):
        fig.savefig(out / f"fig_breakdown.{ext}")
    plt.close(fig)


def fig_strong(M, out):
    H, H2, mh, mj, J = M["H"], M["H2"], M["mh"], M["mj"], M["J"]
    serial, omp = scaling_csv("omp_strong128/haskell_44904")
    fig, ax = plt.subplots(figsize=(5.4, 3.8))
    ps = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096]
    ax.plot(ps, ps, color=INK2, lw=0.8, ls="--", label="ideal")
    phys = [p for p in sorted(omp) if p <= 128]
    ax.plot(phys, [serial / omp[p] for p in phys], "o-", color=C_SWEEP,
            label=f"backtests only, OpenMP (base: 44904 serial, {serial:.1f} s)")
    ax.plot([256], [serial / omp[256]], "o", mfc="white", color=C_SWEEP)
    ax.annotate("256 SMT threads", (256, serial / omp[256]), xytext=(5, -10), textcoords="offset points",
                fontsize=6.5, color=C_SWEEP)
    ax.annotate(f"{serial / omp[128]:.0f}×", (128, serial / omp[128]), xytext=(-24, 6), textcoords="offset points",
                color=C_SWEEP, fontsize=8, fontweight="bold")
    base = H[(1, 1, 1)][3]
    best = {}
    for (n, p, r), v in list(H.items()) + list(H2.items()):
        if n == 1 and (p not in best or v[3] < best[p]):
            best[p] = v[3]
    pf = sorted(best)
    ax.plot(pf, [base / best[p] for p in pf], "s-", color=C_CSCV,
            label=f"full pipeline, best layout (base: 25492 1×1, {base:.0f} s)")
    two = H2[(2, 128, 8)][3]
    ax.plot([128], [base / two], "D", color=C_CSCV, mfc="white")
    ax.annotate("2 nodes", (128, base / two), xytext=(6, -10), textcoords="offset points", fontsize=7, color=C_CSCV)
    model_p = [p for p in ps if p >= 1]
    ax.plot(model_p, [base / mh.total(p) for p in model_p], ":", color=C_CSCV, lw=1.6, label="model (fitted on haskell)")
    lo = [base / mh.total(p, max(M["alphas"])) for p in model_p]
    hi = [base / mh.total(p, min(M["alphas"])) for p in model_p]
    ax.fill_between(model_p, lo, hi, color=C_CSCV, alpha=0.12, lw=0)
    pk = max(model_p, key=lambda p: base / mh.total(p))
    ax.annotate(f"levels off ≈{base / mh.total(pk):.0f}×\nat {pk // 2}–{pk} cores", (pk, base / mh.total(pk)),
                xytext=(-70, 14), textcoords="offset points", fontsize=7.5, color=C_CSCV,
                arrowprops=dict(arrowstyle="-", color=C_CSCV, lw=0.6))
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(ps, [str(p) for p in ps], fontsize=7)
    ax.set_yticks([1, 4, 16, 64, 256, 1024], ["1", "4", "16", "64", "256", "1024"])
    ax.set_xlabel("cores (haskell: 1 node up to 128; beyond: model, 128 cores per node)")
    ax.set_ylabel("speedup")
    ax.set_title("Strong scaling: fixed problem (918 rules × 1,000 assets × 5,040 days, CSCV S=16)",
                 fontsize=8.5, loc="left")
    ax.legend(fontsize=7, loc="upper left")
    for ext in ("pdf", "png"):
        fig.savefig(out / f"fig_strong.{ext}")
    plt.close(fig)


def fig_weak(out):
    fig, ax = plt.subplots(figsize=(4.2, 3.0))
    for i, d in enumerate(["omp_weak/haskell_25453", "omp_weak/julia_25452"]):
        rows = list(csv.DictReader(open(R / d / "scaling.csv")))
        pts = [(int(r["threads"]), float(r["efficiency"])) for r in rows if r["engine"] == "omp"]
        good = [(p, e) for p, e in pts if p <= 32]
        bad = [(p, e) for p, e in pts if p > 32]
        h = d.split("/")[1].split("_")[0]
        ax.plot([p for p, _ in good], [e * 100 for _, e in good], "o-", color=SERIES[i],
                label=f"{h} (base: serial, 28 variants)")
        for p, e in bad:
            ax.plot([p], [e * 100], "x", color=SERIES[i], ms=7)
    ax.annotate("64 threads: 138% / 116%\nvariant-cap bug, excluded\n(now an error)", (64, 125), xytext=(-118, -6),
                textcoords="offset points", fontsize=7, color=INK2)
    ax.axhline(100, color=INK2, lw=0.8, ls="--")
    ax.set_xscale("log", base=2)
    ax.set_xticks([1, 2, 4, 8, 16, 32, 64], ["1", "2", "4", "8", "16", "32", "64"])
    ax.set_ylim(70, 145)
    ax.set_xlabel("threads (28 variants per thread)")
    ax.set_ylabel("weak-scaling efficiency (%)")
    ax.set_title("Weak scaling (OpenMP, backtests)", fontsize=8.5, loc="left")
    ax.legend(fontsize=7, loc="lower left")
    for ext in ("pdf", "png"):
        fig.savefig(out / f"fig_weak.{ext}")
    plt.close(fig)


def write_predictions(M, out):
    mh, mj, H, J = M["mh"], M["mj"], M["H"], M["J"]
    base = H[(1, 1, 1)][3]
    rows = []
    for p in (32, 64, 128, 256, 512, 1024, 2048, 4096):
        s, c, k = mh.phases(p)
        meas = H.get((1, p, p), [None] * 4)[3] if p <= 128 else None
        rows.append(["haskell", p, p, round(s, 2), round(c, 2), round(k, 2), round(s + c + k, 2),
                     round(base / (s + c + k)), meas and round(meas, 2), round((c + k) / (s + c + k), 2)])
    jl = {32: J.get((1, 32, 32)), 64: J.get((1, 64, 64))}
    for p in (32, 64, 128):
        s, c, k = mj.phases(p)
        meas = jl.get(p)
        rows.append(["julia", p, p, round(s, 2), round(c, 2), round(k, 2), round(s + c + k, 2), "",
                     meas and round(meas[3], 2), round((c + k) / (s + c + k), 2)])
    with open(out / "model_predictions.csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["machine", "cores", "ranks", "backtests_s", "cscv_compute_s", "cscv_comm_s", "total_s",
                     "speedup_vs_25492", "measured_total_s", "cscv_share"])
        wr.writerows(rows)
    lj = M["lj"]
    jsweep = mj.W1 * mj.winf(128) / 128 + mj.tau
    print(f"model: W1={mh.W1:.1f} C1={mh.C1:.1f} m={mh.m:.3f} tau={mh.tau:.3f} alpha={mh.alpha * 1e3:.3f} ms "
          f"(range {min(M['alphas']) * 1e3:.3f}-{max(M['alphas']) * 1e3:.3f}) w128={mh.w[128]:.3f}")
    print(f"julia: W1={mj.W1:.1f} w64={mj.w[64]:.3f} w128(assumed)={mj.w[128]:.3f}; "
          f"backtests-only OpenMP at 128 cores: {jsweep:.2f} s = {lj[1][2] / jsweep:.0f}x vs its serial ladder run")
    for r in rows:
        print(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("docs/poster"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    M = build_models()
    fig_breakdown(M, a.out)
    fig_strong(M, a.out)
    fig_weak(a.out)
    write_predictions(M, a.out)


if __name__ == "__main__":
    main()
