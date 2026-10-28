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


def bars(ax, groups, labels, values, errs, colors, fmt="{:.1f}"):
    """Grouped horizontal-free vertical bars with a 2px gap; values labelled on top."""
    n = len(labels)
    width = 0.8 / n
    x = np.arange(len(groups))
    for i, (lab, val, err) in enumerate(zip(labels, values, errs)):
        pos = x - 0.4 + width * (i + 0.5)
        ax.bar(pos, val, width=width * 0.92, color=colors[i], label=lab, yerr=err,
               error_kw=dict(ecolor=INK2, lw=1, capsize=2))
        for p, v in zip(pos, val):
            if np.isfinite(v):
                ax.text(p, v, fmt.format(v), ha="center", va="bottom", fontsize=6.5, color=INK)
    ax.set_xticks(x, groups)
    ax.grid(axis="x", visible=False)


def hybrid(dirs: list[Path], out: Path) -> None:
    """Ranks x threads at 32 cores on one node: sweep and CSCV time, one bar per node type."""
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.0))
    data = {}
    for d in dirs:
        cfgs = [c for c in aggregate_mpi(load_mpi_runs(d)) if c.cores == 32 and c.key[2] == 1]
        data[host(d)] = sorted(cfgs, key=lambda c: c.key[0])
    hosts = list(data)
    groups = [f"{c.key[0]}×{c.key[1]}" for c in data[hosts[0]]]
    for ax, what, title in ((axes[0], "sweep", "backtest sweep"), (axes[1], "cscv", "CSCV / PBO (asset level)")):
        vals, errs = [], []
        for h in hosts:
            cs = data[h]
            if what == "sweep":
                vals.append([c.sweep_med for c in cs])
                errs.append([[c.sweep_med - c.sweep_min for c in cs], [c.sweep_max - c.sweep_med for c in cs]])
            else:
                vals.append([c.cscv_med for c in cs])
                errs.append(None)
        bars(ax, groups, hosts, vals, errs, SERIES)
        ax.set_title(f"{title}, 32 cores", color=INK, loc="left")
        ax.set_xlabel("MPI ranks × OpenMP threads")
    axes[0].set_ylabel("time [s] (median of reps)")
    axes[0].legend(loc="upper left")
    save(fig, out, "mpi_hybrid_matrix")


def twonode(dirs: list[Path], out: Path) -> None:
    """2 nodes (16 + 16 cores): sweep time per distribution and transport, per ranks x threads."""
    cfgs = [c for d in dirs for c in aggregate_mpi(load_mpi_runs(d))]
    shapes = sorted({(c.key[0], c.key[1]) for c in cfgs})
    combos = [(dist, tr) for tr in ("tcp20", "ucx") for dist in ("block", "cyclic", "dynamic")
              if any(c.key[3] == dist and c.key[5] == tr for c in cfgs)]
    fig, ax = plt.subplots(figsize=(7.4, 3.0))
    vals = []
    for dist, tr in combos:
        row = []
        for R, T in shapes:
            m = [c for c in cfgs if (c.key[0], c.key[1], c.key[3], c.key[5]) == (R, T, dist, tr)]
            row.append(m[0].sweep_med if m else np.nan)
        vals.append(row)
    colors = [SERIES[i % 3] if tr == "tcp20" else SERIES[i % 3] + "88" for i, (_, tr) in enumerate(combos)]
    bars(ax, [f"{R}×{T}" for R, T in shapes], [f"{d}, {'TCP 10.205.20' if t == 'tcp20' else 'UCX default'}"
                                               for d, t in combos], vals, [None] * len(combos), colors)
    ax.set_ylabel("sweep time [s]")
    ax.set_xlabel("MPI ranks × OpenMP threads (half the ranks on julia, half on haskell)")
    ax.set_title("2 nodes, 32 cores: work distribution and network transport", color=INK, loc="left")
    ax.legend(ncol=2, fontsize=7, loc="upper left")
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
