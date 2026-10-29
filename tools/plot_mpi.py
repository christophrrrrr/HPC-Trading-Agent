"""Figures for the MPI experiments (Phase 3).

    python tools/plot_mpi.py --hybrid results/scaling/mpi_1node/julia_* results/scaling/mpi_1node/haskell_* \
        --twonode results/scaling/mpi_2node/* --batch results/scaling/mpi_cscv_batch/* --out docs/figures

Every figure is backed by the scaling.csv that `python -m hpcta scaling-summary` writes per job.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from hpcta.scaling import aggregate_mpi, load_mpi_runs  # noqa: E402

SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "lines.linewidth": 2, "lines.markersize": 5,
    "savefig.bbox": "tight", "figure.dpi": 150, "axes.axisbelow": True,
})


def save(fig, out: Path, name: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}")
    plt.close(fig)
    print("wrote", out / f"{name}.pdf")


def host(d: Path) -> str:
    return d.name.split("_")[0]


def bars(ax, groups, labels, values, errs, colors, fmt="{:.1f}", annotate=True):
    """Grouped horizontal-free vertical bars with a 2px gap; values labelled on top."""
    n = len(labels)
    width = 0.8 / n
    x = np.arange(len(groups))
    for i, (lab, val, err) in enumerate(zip(labels, values, errs)):
        pos = x - 0.4 + width * (i + 0.5)
        ax.bar(pos, val, width=width * 0.92, color=colors[i], label=lab, yerr=err,
               error_kw=dict(ecolor=INK2, lw=1, capsize=2))
        for p, v in zip(pos, val):
            if annotate and np.isfinite(v):
                ax.text(p, v, fmt.format(v), ha="center", va="bottom", fontsize=6.5, color=INK)
    ax.set_xticks(x, groups)
    ax.grid(axis="x", visible=False)


def hybrid(dirs: list[Path], out: Path) -> None:
    """Ranks x threads at 32 cores on one node: sweep time per node type, and CSCV time with and
    without the strategy rebalance (jobs run both settings, interleaved)."""
    fig, axes = plt.subplots(1, 2, figsize=(8.8, 3.1), gridspec_kw=dict(width_ratios=[1.2, 1.5]))
    cfgs = {host(d): [c for c in aggregate_mpi(load_mpi_runs(d)) if c.cores == 32 and c.key[2] == 1] for d in dirs}
    hosts = list(cfgs)
    shapes = sorted({(c.key[0], c.key[1]) for cs in cfgs.values() for c in cs})
    groups = [f"{R}×{T}" for R, T in shapes]

    def pick(h, R, T, rb):
        m = [c for c in cfgs[h] if (c.key[0], c.key[1], c.key[6]) == (R, T, rb)]
        return m[0] if m else None

    vals = [[pick(h, R, T, True).sweep_med for R, T in shapes] for h in hosts]
    bars(axes[0], groups, hosts, vals, [None] * len(hosts), SERIES)
    axes[0].set_title("backtest sweep", color=INK, loc="left")
    axes[0].set_ylabel("time [s] (median of 3 reps)")

    labels, vals, colors = [], [], []
    for i, h in enumerate(hosts):
        for rb in (False, True):
            labels.append(f"{h}, {'rebalanced' if rb else 'as swept'}")
            vals.append([pick(h, R, T, rb).cscv_med for R, T in shapes])
            colors.append(SERIES[i] if rb else SERIES[i] + "70")
    bars(axes[1], groups, labels, vals, [None] * len(labels), colors, annotate=False)
    axes[1].set_title("CSCV / PBO, 918k strategies × 12,870 splits", color=INK, loc="left")
    for ax in axes:
        ax.set_xlabel("MPI ranks × OpenMP threads (32 cores, 1 node)")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), fontsize=7, ncol=2)
    save(fig, out, "mpi_hybrid_matrix")


def twonode(dirs: list[Path], out: Path) -> None:
    """2 nodes (16 + 16 cores): sweep and CSCV time per work distribution and network transport."""
    cfgs = [c for d in dirs for c in aggregate_mpi(load_mpi_runs(d)) if c.key[2] == 2]
    shapes = sorted({(c.key[0], c.key[1]) for c in cfgs})
    combos = [(dist, tr) for tr in ("tcp20", "ucx") for dist in ("block", "cyclic", "dynamic")
              if any(c.key[3] == dist and c.key[5] == tr for c in cfgs)]
    fig, axes = plt.subplots(1, 2, figsize=(8.0, 3.2), sharey=True)
    for ax, what, title in ((axes[0], "sweep", "backtest sweep"), (axes[1], "cscv", "CSCV incl. rebalance")):
        vals = []
        for dist, tr in combos:
            row = []
            for R, T in shapes:
                m = [c for c in cfgs if (c.key[0], c.key[1], c.key[3], c.key[5]) == (R, T, dist, tr)]
                row.append((m[0].sweep_med if what == "sweep" else m[0].cscv_med) if m else np.nan)
            vals.append(row)
        colors = [SERIES[["block", "cyclic", "dynamic"].index(d)] + ("" if t == "tcp20" else "70") for d, t in combos]
        labels = [f"{d}, {'TCP 10.205.20' if t == 'tcp20' else 'UCX default'}" for d, t in combos]
        bars(ax, [f"{R}×{T}" for R, T in shapes], labels, vals, [None] * len(combos), colors, annotate=False)
        ax.set_title(f"{title}", color=INK, loc="left")
    axes[0].set_ylabel("time [s] (median of reps)")
    for ax in axes:
        ax.set_xlabel("MPI ranks × OpenMP threads (16 + 16 cores)")
    handles, labs = axes[0].get_legend_handles_labels()
    fig.legend(handles, labs, ncol=3, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, 0.0))
    save(fig, out, "mpi_two_node")


def batch(dirs: list[Path], out: Path) -> None:
    """CSCV communication time vs splits per collective (batch size)."""
    fig, ax = plt.subplots(figsize=(4.6, 3.0))
    i = 0
    for d in dirs:
        cfgs = aggregate_mpi(load_mpi_runs(d))
        for tr in ("tcp20", "ucx"):
            cs = sorted((c for c in cfgs if c.key[5] == tr), key=lambda c: c.key[4])
            if not cs:
                continue
            nodes = cs[0].key[2]
            label = f"{nodes} node{'s' if nodes > 1 else ''}, " + ("TCP 10.205.20" if tr == "tcp20" else "UCX default")
            ax.plot([c.key[4] for c in cs], [c.cscv_comm_med for c in cs], marker="o", color=SERIES[i], label=label)
            i += 1
    ax.set_xscale("log", base=2)
    ax.set_yscale("log")
    ticks = [1, 4, 16, 64, 256, 1024]
    ax.set_xticks(ticks, [str(t) for t in ticks])
    ax.set_xlabel("CSCV splits per collective (batch size B)")
    ax.set_ylabel("time in collectives [s] (max over ranks)")
    ax.set_title("CSCV communication: 2·⌈12,870 / B⌉ allreduces", color=INK, loc="left")
    ax.legend(fontsize=7)
    save(fig, out, "mpi_cscv_batch")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hybrid", nargs="*", type=Path, default=[])
    ap.add_argument("--twonode", nargs="*", type=Path, default=[])
    ap.add_argument("--batch", nargs="*", type=Path, default=[])
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    if a.hybrid:
        hybrid(a.hybrid, a.out)
    if a.twonode:
        twonode(a.twonode, a.out)
    if a.batch:
        batch(a.batch, a.out)


if __name__ == "__main__":
    main()
