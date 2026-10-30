"""Additional figures from committed results (no cluster access needed).

    python tools/plot_extra.py --out docs/figures

gpu_comparison       CPU vs GPU time per sweep (both GPUs, both precisions) and the GPU time composition
gpu_sizes            CPU vs CUDA over problem size (10-3,000 assets, plus the long crypto shape)
agents_significance  bootstrap 95% intervals of agents' Sharpe differences vs equal weight and buy-and-hold
cscv_diagnostics     the PBO paper's diagnostics: logit (lambda) distribution and IS vs OOS Sharpe per split
time_breakdown       where an end-to-end run spends its time (load, sweep, CSCV compute/communication, gather)
universe_coverage    point-in-time universe size over time (stocks, crypto)
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "savefig.bbox": "tight", "figure.dpi": 150,
    "axes.axisbelow": True,
})
R = Path("results")
STOCKS, CRYPTO = "us_eodhd_pit_top500", "crypto_top10_pit_binance_1h"


def save(fig, out: Path, name: str) -> None:
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}")
    plt.close(fig)
    print("wrote", out / f"{name}.pdf")


def gpu_reps(path: Path) -> dict:
    d = json.loads(path.read_text())
    reps = (d.get("gpu") or d.get("acc"))["reps"]
    med = {k: statistics.median(r[k] for r in reps) for k in ("kernel_s", "h2d_s", "d2h_s")}
    med["total_s"] = med["kernel_s"] + med["h2d_s"] + med["d2h_s"]
    return med


def gpu_comparison(out: Path) -> None:
    bw, ada = R / "gpu/synthetic/julia_25556", R / "gpu/synthetic/haskell_25537"
    ada_acc = R / "gpu/synthetic/haskell_25557"  # OpenACC on Ada after the loop-mapping fix
    kern = {row["kernel"] + row["engine"]: float(row["compute_med_s"])
            for row in csv.DictReader(open(R / "optimization/kernels/julia_25517/scaling.csv"))}
    rows = [  # label, seconds, colour
        ("CPU naive, 1 core", kern["naiveserial"], INK2),
        ("CPU naive, 32 cores", kern["naiveomp"], INK2),
        ("CPU O(1), 32 cores", kern["fastomp"], INK2),
        ("OpenACC float64, Ada", gpu_reps(ada_acc / "openacc_double_c256.json")["total_s"], SERIES[1]),
        ("OpenACC float64, Blackwell", gpu_reps(bw / "openacc_double_c256.json")["total_s"], SERIES[0]),
        ("CUDA float64, Ada", gpu_reps(ada / "cuda_double_b128.json")["total_s"], SERIES[1]),
        ("CUDA float64, Blackwell", gpu_reps(bw / "cuda_double_b128.json")["total_s"], SERIES[0]),
        ("OpenACC float32, Blackwell", gpu_reps(bw / "openacc_float_c256.json")["total_s"], SERIES[0]),
        ("OpenACC float32, Ada", gpu_reps(ada_acc / "openacc_float_c256.json")["total_s"], SERIES[1]),
        ("CUDA float32, Ada", gpu_reps(ada / "cuda_float_b64.json")["total_s"], SERIES[1]),
        ("CUDA float32, Blackwell", gpu_reps(bw / "cuda_float_b128.json")["total_s"], SERIES[0]),
    ]
    rows[3:] = sorted(rows[3:], key=lambda r: -r[1])
    fig, (a, b) = plt.subplots(1, 2, figsize=(8.6, 3.6), gridspec_kw=dict(width_ratios=[1.35, 1]))
    y = np.arange(len(rows))
    a.barh(y, [r[1] for r in rows], height=0.62, color=[r[2] for r in rows])
    for i, (_, v, _) in enumerate(rows):
        a.text(v * 1.12, i, f"{v:.3g} s" + (f"  ({rows[2][1] / v:.0f}× vs O(1) CPU)" if i >= 3 and v < rows[2][1] else ""),
               va="center", fontsize=7, color=INK)
    a.set_yticks(y, [r[0] for r in rows])
    a.invert_yaxis()
    a.set_xscale("log")
    a.set_xlim(0.03, 3000)
    a.grid(axis="y", visible=False)
    a.set_xlabel("time per sweep incl. host↔device transfers (s, log)")
    a.set_title("918 variants × 1,000 assets × 5,040 bars", loc="left", fontsize=9, color=INK)

    comp = [("CUDA f32, Blackwell", bw / "cuda_float_b128.json"), ("CUDA f32, Ada", ada / "cuda_float_b64.json"),
            ("OpenACC f32, Blackwell", bw / "openacc_float_c256.json"), ("CUDA f64, Blackwell", bw / "cuda_double_b128.json"),
            ("CUDA f64, Ada", ada / "cuda_double_b128.json")]
    yb = np.arange(len(comp))
    left = np.zeros(len(comp))
    for key, lab, c in (("kernel_s", "kernel", SERIES[0]), ("h2d_s", "host→device", SERIES[1]),
                        ("d2h_s", "device→host", SERIES[2])):
        vals = []
        for _, p in comp:
            m = gpu_reps(p)
            vals.append(100 * m[key] / m["total_s"])
        b.barh(yb, vals, left=left, height=0.62, color=c, label=lab, edgecolor="white", linewidth=1)
        left += np.array(vals)
    b.set_yticks(yb, [c[0] for c in comp])
    b.invert_yaxis()
    b.set_xlim(0, 100)
    b.grid(axis="y", visible=False)
    b.set_xlabel("share of GPU time (%)")
    b.set_title("Transfers cost 25–27% in float32", loc="left", fontsize=9, color=INK)
    b.legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=3)
    fig.tight_layout()
    save(fig, out, "gpu_comparison")


def gpu_sizes(out: Path) -> None:
    rows = list(csv.DictReader(open(R / "gpu/profile/julia_25573/sizes.csv")))
    sq = [r for r in rows if r["bars"] == "5040"]
    long = next(r for r in rows if r["bars"] != "5040")
    A = np.array([int(r["assets"]) for r in sq])
    cpu = np.array([float(r["cpu_s"]) for r in sq])
    ker = np.array([float(r["gpu_kernel_s"]) for r in sq])
    tot = np.array([float(r["gpu_total_s"]) for r in sq])
    fig, (a, b) = plt.subplots(1, 2, figsize=(8.6, 3.2))
    a.plot(A, cpu, "o-", color=INK2, label="CPU O(1), 32 cores")
    a.plot(A, tot, "o-", color=SERIES[0], label="CUDA float32, kernel + transfers")
    a.plot(A, ker, "o--", color=SERIES[0], alpha=0.6, label="CUDA float32, kernel only")
    a.set_xscale("log")
    a.set_yscale("log")
    a.set_xlabel("assets (918 variants × 5,040 bars each)")
    a.set_ylabel("time per sweep (s, log)")
    a.set_title("GPU time grows slowly until the grid fills the GPU", loc="left", fontsize=9, color=INK)
    a.legend(fontsize=7, loc="upper left")
    sp = cpu / tot
    labels = [f"{x}" for x in A] + [f"{long['assets']}\n× {int(long['bars']) // 1000}k bars"]
    vals = list(sp) + [float(long["cpu_s"]) / float(long["gpu_total_s"])]
    x = np.arange(len(vals))
    b.bar(x, vals, color=[SERIES[0]] * len(sp) + [SERIES[1]], width=0.62)
    for i, v in enumerate(vals):
        b.text(i, v + 0.6, f"{v:.1f}×", ha="center", fontsize=7, color=INK)
    b.set_xticks(x, labels, fontsize=7)
    b.grid(axis="x", visible=False)
    b.set_xlabel("assets (× 5,040 bars unless noted)")
    b.set_ylabel("GPU speedup over 32 CPU cores")
    b.set_title("Speedup grows with the grid; long thin series gain little", loc="left", fontsize=9, color=INK)
    fig.tight_layout()
    save(fig, out, "gpu_sizes")


def agents_significance(out: Path) -> None:
    sets = [("US stocks (daily)", R / f"real/{STOCKS}/julia_25819/agents.json"),
            ("Crypto (hourly)", R / f"real/{CRYPTO}/julia_25776/agents.json")]
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.4), sharey=True)
    for ax, (title, p) in zip(axes, sets):
        res = json.loads(p.read_text())
        rows = [r for r in res["agents"] if r["agent"] != "equal"]
        y = np.arange(len(rows))
        for k, (key, lab, c, dy) in enumerate((("vs_equal", "vs equal weight", SERIES[0], -0.17),
                                               ("vs_buy_hold", "vs buy-and-hold", SERIES[1], 0.17))):
            d = np.array([r[key]["diff"] for r in rows])
            lo = np.array([r[key]["ci_lo"] for r in rows])
            hi = np.array([r[key]["ci_hi"] for r in rows])
            ax.errorbar(d, y + dy, xerr=[d - lo, hi - d], fmt="o", ms=5, color=c, ecolor=c, elinewidth=1.6,
                        capsize=0, label=lab)
            for i, r in enumerate(rows):
                if r[key]["p"] < 0.05:
                    ax.text(hi[i] + 0.04, y[i] + dy, f"p={r[key]['p']:.2f}", va="center", fontsize=6.5, color=INK)
        ax.axvline(0, color=INK2, lw=0.9)
        ax.set_yticks(y, [r["agent"] for r in rows])
        ax.invert_yaxis()
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("difference in annualised OOS Sharpe (95% CI)")
        ax.set_title(f"{title}: agent minus reference", loc="left", fontsize=9, color=INK)
    h, lab = axes[0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(h, lab, loc="lower center", bbox_to_anchor=(0.5, 0.03), ncol=2, fontsize=8)
    fig.text(0.01, 0.0, f"Paired circular block bootstrap, {res['bootstrap']['n_boot']} resamples; intervals crossing "
             "0 are not significant at 5%; p shown where < 0.05 (none survives a Holm correction over 8 agents).",
             fontsize=7, color=INK2)
    save(fig, out, "agents_significance")


def read_splits(p: Path) -> dict:
    cols = {"sr_is": [], "sr_oos": [], "lambda": []}
    for row in csv.DictReader(open(p)):
        for k in cols:
            cols[k].append(float(row[k]))
    return {k: np.array(v) for k, v in cols.items()}


def cscv_diagnostics(out: Path) -> None:
    sets = [("US stocks", R / f"real/{STOCKS}/julia_25819", 252.0), ("Crypto", R / f"real/{CRYPTO}/julia_25776", None)]
    fig, axes = plt.subplots(2, 2, figsize=(8.6, 5.4))
    for col, (title, d, ppy) in enumerate(sets):
        ppy = ppy or json.loads((d / "agents.json").read_text())["periods_per_year"]
        pbos = {}
        for lvl, c, lab in (("asset", SERIES[1], "best stock×strategy (asset level)"),
                            ("portfolio", SERIES[0], "best strategy portfolio")):
            s = read_splits(d / f"cscv_{lvl}_splits.csv")
            lam = s["lambda"][np.isfinite(s["lambda"])]
            pbo = float(np.mean(s["lambda"] <= 0))
            ax = axes[0, col]
            ax.hist(lam, bins=60, histtype="stepfilled", alpha=0.35, color=c)
            ax.hist(lam, bins=60, histtype="step", color=c, lw=1.4, label=lab if col == 0 else None)
            pbos[lvl] = pbo
            ax2 = axes[1, col]
            k = np.sqrt(ppy)
            ax2.scatter(s["sr_is"] * k, s["sr_oos"] * k, s=3, alpha=0.25, color=c, linewidths=0)
            b1, b0 = np.polyfit(s["sr_is"] * k, s["sr_oos"] * k, 1)
            xs = np.linspace((s["sr_is"] * k).min(), (s["sr_is"] * k).max(), 10)
            ax2.plot(xs, b0 + b1 * xs, color=c, lw=1.8, label=f"{lvl}: OOS = {b0:.2f} {b1:+.2f}·IS")
        ax = axes[0, col]
        ax.axvline(0, color=INK2, lw=0.9)
        ax.axvspan(ax.get_xlim()[0], 0, color=GRID, alpha=0.6, zorder=0)
        ax.set_xlabel("λ = logit of the IS-best's OOS rank (PBO = share left of 0)")
        ax.set_ylabel("splits")
        ax.set_title(f"{title}: PBO {pbos['asset']:.2f} (asset) vs {pbos['portfolio']:.2f} (portfolio)", loc="left",
                     fontsize=9, color=INK)
        ax2 = axes[1, col]
        ax2.axhline(0, color=INK2, lw=0.9)
        ax2.set_xlabel("in-sample Sharpe of the IS-best (annualised)")
        ax2.set_ylabel("its out-of-sample Sharpe")
        ax2.set_title(f"{title}: performance degradation", loc="left", fontsize=9, color=INK)
        ax2.legend(fontsize=7, loc="lower left")
    h, lab = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.legend(h, lab, loc="upper center", bbox_to_anchor=(0.5, 1.0), ncol=2, fontsize=8)
    save(fig, out, "cscv_diagnostics")


def time_breakdown(out: Path) -> None:
    runs = [("synthetic, naive kernel\n918k strategies", R / "scaling/mpi_1node_rb/julia_25500/r4t8_dynamic_b64_tcp20_rb1_rep1.json"),
            ("US stocks, O(1) kernel\n595k strategies", R / f"real/{STOCKS}/julia_25570/run_asset.json"),
            ("crypto, O(1) kernel\n9k strategies", R / f"real/{CRYPTO}/julia_25571/run_asset.json")]
    parts = [("load", INK2), ("sweep", SERIES[0]), ("CSCV compute", SERIES[1]), ("CSCV communication", SERIES[3]),
             ("gather + write", SERIES[2])]
    fig, ax = plt.subplots(figsize=(7.2, 2.4))
    for i, (lab, p) in enumerate(runs):
        d = json.loads(p.read_text())
        t, c = d["timings"], d["cscv"]
        comm = c.get("comm_s_rank0", 0.0)
        vals = [t["load_s"], t["compute_s"], max(t["cscv_s"] - comm, 0.0), comm, t.get("gather_s", 0.0)]
        left = 0.0
        for (name, col), v in zip(parts, vals):
            ax.barh(i, v, left=left, height=0.6, color=col, edgecolor="white", linewidth=1, label=name if i == 0 else None)
            left += v
        ax.text(left + 0.15, i, f"{left:.1f} s (CSCV {100 * t['cscv_s'] / left:.0f}%)", va="center", fontsize=7, color=INK)
    ax.set_yticks(range(len(runs)), [r[0] for r in runs])
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("seconds, 4 ranks × 8 threads on julia (asset-level CSCV, 12,870 splits)")
    ax.set_xlim(0, 18)
    ax.legend(fontsize=7, ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.32))
    ax.set_title("After the kernel optimisations, the CSCV dominates the run", loc="left", fontsize=9, color=INK)
    save(fig, out, "time_breakdown")


def universe_coverage(out: Path) -> None:
    from datetime import datetime, timezone

    from hpcta import io

    need = [Path("data/processed") / f"{n}.h5" for n in (STOCKS, CRYPTO)]
    if not all(p.exists() for p in need):  # the processed datasets are not in git (python -m hpcta data-build)
        print("skip universe_coverage: needs", ", ".join(str(p) for p in need))
        return
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 2.6))
    for ax, (name, title, c) in zip(axes, ((STOCKS, "US stocks: point-in-time universe", SERIES[0]),
                                           (CRYPTO, "Crypto: pairs trading", SERIES[1]))):
        p = io.load_dataset(Path("data/processed") / f"{name}.h5")
        t = [datetime.fromtimestamp(int(x), tz=timezone.utc) for x in p.time]
        n = p.mask.sum(axis=1)
        ax.plot(t, n, color=c, lw=1.2)
        ax.fill_between(t, 0, n, color=c, alpha=0.15, linewidth=0)
        ax.set_ylabel("members per bar")
        ax.set_title(f"{title} ({p.A} series, {p.T:,} bars)", loc="left", fontsize=9, color=INK)
        ax.set_ylim(0, n.max() * 1.15)
        if name == STOCKS:
            ax.axhline(500, color=INK2, lw=0.9, ls="--")
            ax.text(t[len(t) // 50], 470, "target: top 500 by dollar volume", fontsize=7, color=INK2, va="top")
            ax.text(t[len(t) // 50], 150, "the gap = delisted names\nmissing from Yahoo (survivorship)", fontsize=7,
                    color=INK)
    fig.tight_layout()
    save(fig, out, "universe_coverage")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    figs = dict(gpu_comparison=gpu_comparison, gpu_sizes=gpu_sizes, agents_significance=agents_significance,
                cscv_diagnostics=cscv_diagnostics, time_breakdown=time_breakdown, universe_coverage=universe_coverage)
    for name, fn in figs.items():
        if not a.only or name in a.only:
            fn(a.out)


if __name__ == "__main__":
    main()
