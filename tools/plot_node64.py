"""Figure for the runs under the temporary 128-CPU limit (64 physical cores per user, 16-17 Nov 2026).

    python tools/plot_node64.py --strong64 results/scaling/omp_strong64/julia_30904 \
        --one32 results/scaling/mpi_1node_rb/julia_25500 results/scaling/mpi_1node_rb/haskell_25499 \
        --two16 results/scaling/mpi_2node/haskell_25501 \
        --one64 results/scaling/mpi_1node64/julia_30902 results/scaling/mpi_1node64/haskell_30903 \
        --two32 results/scaling/mpi_2node32/* --out docs/figures

Left: OpenMP strong scaling on julia from 1 to 64 physical cores (and 128 SMT threads), naive kernel,
dynamic,1 schedule, against the serial engine of the same job.
Right: the node question. Sweep and CSCV time with one rank per node and all cores as threads:
32 cores on one node (1x32) vs 16+16 on two (2x16), and 64 cores on one node (1x64) vs 32+32 on two (2x32).
Dynamic work distribution, TCP transport, CSCV rebalance on, batch 64 everywhere.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from hpcta.scaling import aggregate, aggregate_mpi, load_mpi_runs, load_runs  # noqa: E402

SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "lines.linewidth": 2, "lines.markersize": 5,
    "savefig.bbox": "tight", "figure.dpi": 150, "axes.axisbelow": True,
})


def host(d: Path) -> str:
    return d.name.split("_")[0]


def pick(d: Path, R: int, T: int):
    """The (R ranks x T threads, dynamic, batch 64, tcp20, rebalance on) configuration of one job."""
    for c in aggregate_mpi(load_mpi_runs(d)):
        if c.key[:2] == (R, T) and c.key[3] == "dynamic" and c.key[4] == 64 and c.key[5] == "tcp20" and c.key[6]:
            return c
    raise SystemExit(f"{d}: no {R}x{T} dynamic/b64/tcp20/rb1 configuration")


def strong_panel(ax, d: Path) -> dict:
    cfgs = sorted((c for c in aggregate(load_runs(d)) if c.engine == "omp"), key=lambda c: c.threads)
    ps = [c.threads for c in cfgs]
    sp = [c.speedup for c in cfgs]
    ax.plot(ps, ps, ls="--", lw=1, color=INK2, label="ideal")
    ax.plot(ps, sp, marker="o", color=SERIES[0], label="dynamic,1")
    for c in cfgs:
        if c.threads in (32, 64, 128):
            above = c.threads == 128
            ax.annotate(f"{c.speedup:.1f}× ({c.efficiency * 100:.0f}%)", (c.threads, c.speedup),
                        xytext=(5, 3 if above else -3), textcoords="offset points",
                        va="bottom" if above else "top", ha="left", color=INK, fontsize=8)
    cores = max(p for p in ps if p <= 64)
    ax.axvspan(cores, max(ps) * 2.6, color=GRID, alpha=0.5, lw=0)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(ps, [str(p) for p in ps])
    ax.set_yticks(ps, [str(p) for p in ps])
    ax.set_xlim(0.8, max(ps) * 2.6)
    ax.set_xlabel("OpenMP threads (shaded: SMT, 2 per core)")
    ax.set_ylabel("speedup vs serial engine")
    ax.set_title(f"strong scaling, {host(d)}, 1-64 cores", color=INK, loc="left")
    ax.legend(loc="upper left", fontsize=8)
    return {f"p{c.threads}": (c.speedup, c.efficiency, c.compute_med) for c in cfgs}


def node_panel(ax, one32: list[Path], two16: Path, one64: list[Path], two32: Path) -> dict:
    rows = []  # (label, config)
    for d in one32:
        rows.append((f"1×32\n{host(d)}", pick(d, 1, 32)))
    rows.append(("2×16\n2 nodes", pick(two16, 2, 16)))
    for d in one64:
        rows.append((f"1×64\n{host(d)}", pick(d, 1, 64)))
    rows.append(("2×32\n2 nodes", pick(two32, 2, 32)))
    n32 = len(one32) + 1
    x = np.array([i + (0.6 if i >= n32 else 0.0) for i in range(len(rows))])
    w = 0.38
    sweep = [c.sweep_med for _, c in rows]
    cscv = [c.cscv_med for _, c in rows]
    ax.bar(x - w / 2, sweep, width=w * 0.92, color=SERIES[0], label="backtest sweep")
    ax.bar(x + w / 2, cscv, width=w * 0.92, color=SERIES[1], label="CSCV incl. rebalance")
    for xi, s, c in zip(x, sweep, cscv):
        ax.text(xi - w / 2, s, f"{s:.1f}", ha="center", va="bottom", fontsize=7.5, color=INK)
        ax.text(xi + w / 2, c, f"{c:.1f}", ha="center", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(x, [lab for lab, _ in rows], fontsize=7.5)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("time [s] (median of 3 reps)")
    ax.set_ylim(0, max(sweep + cscv) * 1.25)
    ymax = ax.get_ylim()[1]
    ax.text(np.mean(x[:n32]), ymax * 0.97, "32 cores", ha="center", va="top", color=INK2, fontsize=8)
    ax.text(np.mean(x[n32:]), ymax * 0.97, "64 cores", ha="center", va="top", color=INK2, fontsize=8)
    ax.set_xlabel("ranks × threads (one rank per node)")
    ax.set_title("one node vs two: same cores, and twice the cores", color=INK, loc="left")
    ax.legend(loc="upper right", fontsize=8, bbox_to_anchor=(1.0, 0.9))
    return {lab.replace("\n", " "): (c.sweep_med, c.cscv_med, c.cscv_comm_med) for lab, c in rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strong64", type=Path, required=True)
    ap.add_argument("--one32", nargs="+", type=Path, required=True)
    ap.add_argument("--two16", type=Path, required=True)
    ap.add_argument("--one64", nargs="+", type=Path, required=True)
    ap.add_argument("--two32", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    fig, axes = plt.subplots(1, 2, figsize=(8.2, 2.9), gridspec_kw=dict(width_ratios=[1, 1.35], wspace=0.42))
    s = strong_panel(axes[0], a.strong64)
    n = node_panel(axes[1], a.one32, a.two16, a.one64, a.two32)
    a.out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(a.out / f"node64.{ext}")
    print("wrote", a.out / "node64.pdf")
    for k, (sp, ef, t) in s.items():
        print(f"  strong {k}: {sp:.2f}x, eff {ef * 100:.0f}%, {t:.2f} s")
    for k, (sw, cs, comm) in n.items():
        print(f"  {k}: sweep {sw:.2f} s, cscv {cs:.2f} s (comm {comm:.2f} s)")


if __name__ == "__main__":
    main()
