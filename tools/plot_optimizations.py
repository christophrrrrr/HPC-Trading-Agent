"""Figures for the Phase 4 optimizations (report chapter "Bottleneck and optimization").

    python tools/plot_optimizations.py --kernels results/optimization/kernels/julia_25517 --out docs/figures

* optimization_ladder: compute time of naive -> transposed (layout) -> fast (O(1) windows), on 1 core
  and on 32 cores, with the speedup against the naive serial baseline;
* kernel_families: serial time per strategy family for the three kernels (where the gains come from);
* stream_roofline: STREAM bandwidth vs threads, with the bandwidth each kernel would need at 32 cores.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from hpcta.scaling import aggregate, load_runs  # noqa: E402

SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
KERNELS = ["naive", "transposed", "fast"]
LABEL = {"naive": "naive (reference)", "transposed": "+ asset-major layout", "fast": "+ O(1) windows"}
FAMILIES = ["TSMOM", "MA cross", "Donchian", "z-score MR", "RSI MR"]
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "savefig.bbox": "tight", "figure.dpi": 150,
    "axes.axisbelow": True,
})


def save(fig, out: Path, name: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}")
    plt.close(fig)
    print("wrote", out / f"{name}.pdf")


def ladder(d: Path, out: Path) -> dict:
    cfgs = aggregate(load_runs(d))
    t = {(c.kernel, c.threads): c for c in cfgs}
    base = t[("naive", 1)].compute_med
    fig, axes = plt.subplots(1, 2, figsize=(5.2, 2.05))  # printed at 0.64 text width: keep fonts legible
    for ax, p, title in ((axes[0], 1, "1 core (serial engine)"), (axes[1], 32, "32 cores (OpenMP, dynamic,1)")):
        vals = [t[(k, p)].compute_med for k in KERNELS]
        y = np.arange(len(KERNELS))
        ax.barh(y, vals, height=0.6, color=SERIES[:3])
        for yi, v in zip(y, vals):
            lab = f"  {v:.1f} s  ({base / v:.1f}× vs naive serial)" if p == 32 else (f"  {v:.1f} s  ({base / v:.1f}×)" if v < base else f"  {v:.1f} s")
            ax.text(v, yi, lab,
                    va="center", fontsize=7.5, color=INK)
        ax.set_yticks(y, [LABEL[k] for k in KERNELS])
        ax.invert_yaxis()
        ax.set_xlim(0, max(vals) * 1.9)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("compute time [s] (median of 3)")
        ax.set_title(title, color=INK, loc="left")
    axes[1].set_yticklabels([])
    save(fig, out, "optimization_ladder")
    return {f"{k}_p{p}": t[(k, p)].compute_med for k in KERNELS for p in (1, 32)}


def families(d: Path, out: Path) -> None:
    tot = {}
    for k in KERNELS:
        agg = collections.defaultdict(float)
        with open(d / f"{k}_serial_variants.csv") as f:
            for r in csv.DictReader(f):
                agg[int(r["family"])] += float(r["seconds"])
        tot[k] = [agg[i] for i in range(5)]
    fig, ax = plt.subplots(figsize=(7.4, 2.8))
    x = np.arange(5)
    w = 0.26
    for i, k in enumerate(KERNELS):
        ax.bar(x + (i - 1) * w, tot[k], width=w * 0.92, color=SERIES[i], label=LABEL[k])
    for j in range(5):
        ax.text(x[j] + w, tot["fast"][j], f"{tot['naive'][j] / tot['fast'][j]:.1f}×", ha="center", va="bottom",
                fontsize=7.5, color=INK)
    ax.set_xticks(x, FAMILIES)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("serial time, all variants [s]")
    ax.set_title("Where the time goes, per strategy family (labels: naive / fast)", color=INK, loc="left")
    ax.legend(fontsize=7.5)
    save(fig, out, "kernel_families")


def roofline(d: Path, out: Path, times: dict, bar_updates: float) -> None:
    rows = [json.loads(line) for line in (d / "stream.jsonl").read_text().splitlines() if line.strip()]
    p = [r["threads"] for r in rows]
    triad = [r["triad_GBs"] for r in rows]
    fig, ax = plt.subplots(figsize=(3.9, 2.9))  # printed at half the text width
    ax.plot(p, triad, marker="o", color=INK2, lw=2, label="STREAM triad (measured ceiling)")
    # Bandwidth a kernel would need at 32 cores if every input byte (close 8 B, x 8 B, mask 1 B per
    # bar-update) came from DRAM: an upper bound on its memory traffic.
    for i, k in enumerate(KERNELS):
        need = bar_updates * 17 / times[f"{k}_p32"] / 1e9
        ax.scatter([32], [need], s=40, color=SERIES[i], zorder=3, label=f"{LABEL[k]}: ≤ {need:.0f} GB/s needed")
    ax.set_xscale("log", base=2)
    ax.set_xticks(p, [str(x) for x in p])
    ax.set_ylim(0, max(triad) * 1.25)
    ax.set_xlabel("OpenMP threads")
    ax.set_ylabel("memory bandwidth [GB/s]")
    ax.set_title("Bandwidth ceiling vs demand (julia)", color=INK, loc="left")
    ax.legend(fontsize=7, loc="upper left")
    save(fig, out, "stream_roofline")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kernels", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    times = ladder(a.kernels, a.out)
    families(a.kernels, a.out)
    m = json.loads(next(a.kernels.glob("naive_serial_rep1.json")).read_text())
    roofline(a.kernels, a.out, times, float(m["backtests"]) * m["T"])


if __name__ == "__main__":
    main()
