"""Figure for the runs under the temporary 256-CPU limit (128 physical cores per user, 11 Dec 2026),
next to the 16 Nov runs under the 128-CPU limit (64 cores).

    python tools/plot_node128.py \
        --strong results/scaling/omp_strong64/julia_30904 results/scaling/omp_strong128/haskell_44904 \
        --one32 results/scaling/mpi_1node_rb/julia_25500 results/scaling/mpi_1node_rb/haskell_25499 \
        --two16 results/scaling/mpi_2node/haskell_25501 \
        --one64 results/scaling/mpi_1node64/julia_30902 results/scaling/mpi_1node64/haskell_30922 \
        --two32 results/scaling/mpi_2node32/haskell_30901 \
        --one128 results/scaling/mpi_1node128/haskell_44903 \
        --two64 results/scaling/mpi_2node64/haskell_44902 --out docs/figures

Left: OpenMP strong scaling from 1 core to all allowed cores (and two SMT threads per core) on each node,
naive kernel, dynamic,1 schedule, against the serial engine of the same job.
Right: sweep and CSCV time with one rank per node and all cores as threads, at 32, 64 and 128 cores:
one node (1xN) vs the same cores split over two nodes (2xN/2). Dynamic work distribution, TCP transport,
CSCV rebalance on, batch 64 everywhere.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from hpcta.scaling import aggregate, load_runs  # noqa: E402

from plot_node64 import GRID, INK, INK2, SERIES, host, pick  # noqa: E402  (same style and selection)


def strong_panel(ax, dirs: list[Path]) -> dict:
    out, top = {}, 1
    ax.axhline(1, color=GRID, lw=0)  # keep the log axis anchored at 1
    for i, d in enumerate(dirs):
        cfgs = sorted((c for c in aggregate(load_runs(d)) if c.engine == "omp"), key=lambda c: c.threads)
        ps = [c.threads for c in cfgs]
        cores = ps[-2]  # the last step is the SMT run (2 threads per core)
        col = SERIES[i]
        ax.plot(ps[:-1], [c.speedup for c in cfgs[:-1]], marker="o", color=col, label=f"{host(d)}, 1-{cores} cores")
        ax.plot(ps[-2:], [c.speedup for c in cfgs[-2:]], marker="o", ls=":", color=col)
        for c in cfgs:
            if c.threads in (cores, 2 * cores):  # last physical-core point and the SMT point
                below = i == 0
                ax.annotate(f"{c.speedup:.0f}×", (c.threads, c.speedup), xytext=(3 if below else -4, -4 if below else 4),
                            textcoords="offset points", va="top" if below else "bottom",
                            ha="left" if below else "right", color=col, fontsize=7.5)
            out[f"{host(d)} p{c.threads}"] = (c.speedup, c.efficiency, c.compute_med, c.imbalance_med)
        top = max(top, max(ps))
    ticks = [2 ** k for k in range(int(np.log2(top)) + 1)]
    ax.plot(ticks, ticks, ls="--", lw=1, color=INK2, label="ideal", zorder=0)
    ax.set_xscale("log", base=2)
    ax.set_yscale("log", base=2)
    ax.set_xticks(ticks, [str(p) for p in ticks], fontsize=7)
    ax.set_yticks(ticks, [str(p) for p in ticks], fontsize=7)
    ax.set_xlim(0.8, top * 1.9)
    ax.set_ylim(0.8, top * 1.1)
    ax.set_xlabel("OpenMP threads (dotted: 2 SMT threads per core)")
    ax.set_ylabel("speedup vs serial engine")
    ax.set_title("strong scaling, one node", color=INK, loc="left")
    ax.legend(loc="lower right", fontsize=7.5)
    return out


def node_panel(ax, groups: list[tuple[int, list[Path], Path]]) -> dict:
    rows, gid = [], []  # (label, config), group index per row
    for g, (n, ones, two) in enumerate(groups):
        for d in ones:
            rows.append((f"1×{n}\n{host(d)}", pick(d, 1, n)))
            gid.append(g)
        rows.append((f"2×{n // 2}\n2 nodes", pick(two, 2, n // 2)))
        gid.append(g)
    x = np.array([i + 0.6 * gi for i, gi in enumerate(gid)])
    w = 0.38
    sweep = [c.sweep_med for _, c in rows]
    cscv = [c.cscv_med for _, c in rows]
    ax.bar(x - w / 2, sweep, width=w * 0.92, color=SERIES[0], label="backtest sweep")
    ax.bar(x + w / 2, cscv, width=w * 0.92, color=SERIES[1], label="CSCV incl. rebalance")
    for xi, s, c in zip(x, sweep, cscv):
        ax.text(xi - w / 2, s, f"{s:.1f}", ha="center", va="bottom", fontsize=6.5, color=INK)
        ax.text(xi + w / 2, c, f"{c:.1f}", ha="center", va="bottom", fontsize=6.5, color=INK)
    ax.set_xticks(x, [lab for lab, _ in rows], fontsize=6.3)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("time [s] (median of 3 reps)")
    ax.set_ylim(0, max(sweep + cscv) * 1.28)
    ymax = ax.get_ylim()[1]
    for g, (n, _, _) in enumerate(groups):
        ax.text(np.mean(x[np.array(gid) == g]), ymax * 0.97, f"{n} cores", ha="center", va="top", color=INK2,
                fontsize=8)
    ax.set_xlabel("ranks × threads (one rank per node)")
    ax.set_title("one node vs the same cores on two nodes", color=INK, loc="left")
    ax.legend(loc="upper right", fontsize=7.5, bbox_to_anchor=(1.0, 0.88))
    return {lab.replace("\n", " "): (c.sweep_med, c.cscv_med, c.cscv_comm_med, c.pbo) for lab, c in rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strong", nargs="+", type=Path, required=True)
    ap.add_argument("--one32", nargs="+", type=Path, required=True)
    ap.add_argument("--two16", type=Path, required=True)
    ap.add_argument("--one64", nargs="+", type=Path, required=True)
    ap.add_argument("--two32", type=Path, required=True)
    ap.add_argument("--one128", nargs="+", type=Path, required=True)
    ap.add_argument("--two64", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    fig, axes = plt.subplots(1, 2, figsize=(8.8, 2.95), gridspec_kw=dict(width_ratios=[1, 1.75], wspace=0.28))
    s = strong_panel(axes[0], a.strong)
    n = node_panel(axes[1], [(32, a.one32, a.two16), (64, a.one64, a.two32), (128, a.one128, a.two64)])
    a.out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(a.out / f"node128.{ext}")
    print("wrote", a.out / "node128.pdf")
    for k, (sp, ef, t, im) in s.items():
        print(f"  strong {k}: {sp:.2f}x, eff {ef * 100:.0f}%, {t:.2f} s, imbalance {im:.3f}")
    for k, (sw, cs, comm, pbo) in n.items():
        print(f"  {k}: sweep {sw:.2f} s, cscv {cs:.2f} s (comm {comm:.2f} s), PBO {pbo:.4f}")


if __name__ == "__main__":
    main()
