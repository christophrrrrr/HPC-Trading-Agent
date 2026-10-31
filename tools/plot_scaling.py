"""Figures for the OpenMP experiments (report chapter "Performance results").

    python tools/plot_scaling.py --strong results/scaling/omp_strong/julia_* results/scaling/omp_strong/haskell_* \
        --schedules results/scaling/omp_schedules/julia_* --weak results/scaling/omp_weak/julia_* \
        --out docs/figures

Writes PDF (for LaTeX) and PNG (for slides/README) per figure. Every figure is also backed by the
scaling.csv tables that `python -m hpcta scaling-summary` writes next to the JSONs.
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

from hpcta.scaling import aggregate, load_runs  # noqa: E402

# Categorical slots in fixed order (validated light palette); text and axes stay neutral ink.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
FAMILIES = ["TSMOM", "MA cross", "Donchian", "z-score MR", "RSI MR"]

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


def schedule_label(s: str) -> str:
    return "static (block)" if s in ("static,0", "static") else s


def strong(dirs: list[Path], out: Path) -> None:
    """Speedup and efficiency vs threads: one column per node, one series per schedule."""
    fig, axes = plt.subplots(2, len(dirs), figsize=(3.4 * len(dirs), 5.2), sharex=True, squeeze=False)
    for col, d in enumerate(dirs):
        cfgs = [c for c in aggregate(load_runs(d)) if c.engine == "omp"]
        scheds = sorted({c.schedule for c in cfgs}, key=lambda s: (not s.startswith("static"), s))
        ps = sorted({c.threads for c in cfgs})
        ax_s, ax_e = axes[0, col], axes[1, col]
        ax_s.plot(ps, ps, ls="--", lw=1, color=INK2, label="ideal")
        for i, s in enumerate(scheds):
            cs = sorted((c for c in cfgs if c.schedule == s), key=lambda c: c.threads)
            x = [c.threads for c in cs]
            ax_s.plot(x, [c.speedup for c in cs], marker="o", color=SERIES[i], label=schedule_label(s))
            ax_e.plot(x, [c.efficiency for c in cs], marker="o", color=SERIES[i])
            last = cs[-1]
            ax_s.annotate(f"{last.speedup:.1f}×", (last.threads, last.speedup), xytext=(4, 0),
                          textcoords="offset points", va="center", color=INK, fontsize=8)
        ax_e.axhline(1.0, ls="--", lw=1, color=INK2)
        cores = max(p for p in ps if p <= 32)
        for ax in (ax_s, ax_e):
            ax.set_xscale("log", base=2)
            ax.set_xticks(ps, [str(p) for p in ps])
            ax.axvspan(cores, max(ps) * 1.2, color=GRID, alpha=0.5, lw=0)
        ax_s.set_yscale("log", base=2)
        ax_s.set_yticks(ps, [str(p) for p in ps])
        ax_s.set_title(f"{host(d)} — strong scaling", color=INK, loc="left")
        ax_e.set_ylim(0, 1.1)
        ax_e.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
        if col == 0:
            ax_s.set_ylabel("speedup vs serial engine")
            ax_e.set_ylabel("parallel efficiency")
            ax_s.legend(loc="upper left")
    fig.supxlabel("OpenMP threads (shaded: 2 threads per core, SMT)", color=INK, fontsize=9)
    save(fig, out, "omp_strong_scaling")


def schedules(dirs: list[Path], out: Path) -> None:
    """Median compute time per schedule at fixed threads, min–max whiskers; one panel per node."""
    fig, axes = plt.subplots(1, len(dirs), figsize=(2.6 * len(dirs), 2.25), sharey=True, squeeze=False)  # printed at 0.66 text width
    for col, d in enumerate(dirs):
        order = ["static", "dynamic", "guided"]
        cfgs = sorted(aggregate(load_runs(d)),
                      key=lambda c: (order.index(c.schedule.split(",")[0]), int(c.schedule.split(",")[1])))
        ax = axes[0, col]
        y = np.arange(len(cfgs))
        med = np.array([c.compute_med for c in cfgs])
        err = np.array([[c.compute_med - c.compute_min for c in cfgs], [c.compute_max - c.compute_med for c in cfgs]])
        kinds = [c.schedule.split(",")[0] for c in cfgs]
        colors = [SERIES[order.index(k)] for k in kinds]
        ax.barh(y, med, height=0.6, color=colors, xerr=err, error_kw=dict(ecolor=INK2, lw=1, capsize=2))
        for yi, c in zip(y, cfgs):
            ax.text(c.compute_max, yi, f"  {c.compute_med:.1f}s  (imb. {c.imbalance_med:.2f})", va="center",
                    color=INK, fontsize=7.5)
        ax.set_yticks(y, [schedule_label(c.schedule) for c in cfgs])
        ax.invert_yaxis()
        ax.set_xlim(0, med.max() * 1.6)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("compute time [s]")
        ax.set_title(f"{host(d)} — {cfgs[0].threads} threads, V={cfgs[0].V}", color=INK, loc="left")
    save(fig, out, "omp_schedules")


def thread_busy(d: Path, out: Path, threads: int) -> None:
    """Per-thread busy time for static block vs dynamic,1 at the same thread count (rep 1)."""
    runs = {}
    for f in sorted(d.glob(f"p{threads}_*_rep1.json")):
        m = json.loads(f.read_text())
        runs[m["omp"]["schedule"]] = m
    picks = [s for s in ("static,0", "dynamic,1") if s in runs]
    if len(picks) < 2:
        print(f"skip thread_busy: need static,0 and dynamic,1 at p={threads} in {d}")
        return
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.8), sharey=True)
    for ax, s, color in zip(axes, picks, SERIES):
        pt = runs[s]["omp"]["per_thread"]
        busy = [t["busy_s"] for t in pt]
        ax.bar(range(len(busy)), busy, width=0.8, color=color)
        ax.axhline(statistics.mean(busy), ls="--", lw=1, color=INK2)
        ax.set_title(f"{schedule_label(s)}: max/mean = {runs[s]['omp']['imbalance']:.2f}", color=INK, loc="left")
        ax.set_xlabel("thread id")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("busy time [s]")
    save(fig, out, f"omp_thread_busy_p{threads}")


def variant_costs(csv_path: Path, out: Path) -> None:
    """Cost of each variant (serial run) by family: the source of the load imbalance."""
    with open(csv_path) as f:
        rows = list(csv.DictReader(f))
    fam = np.array([int(r["family"]) for r in rows])
    sec = np.array([float(r["seconds"]) for r in rows])
    fig, ax = plt.subplots(figsize=(4.4, 2.9))  # printed at half the text width
    ax.scatter(np.arange(len(sec)), sec, s=6, c=[SERIES[f] for f in fam], lw=0)
    for i, f in enumerate(np.unique(fam)):
        idx = np.flatnonzero(fam == f)
        ax.text(idx.mean(), sec.max() * (1.04 if i % 2 == 0 else 1.13), FAMILIES[f], ha="center", color=INK,
                fontsize=7)
    ax.set_ylim(0, sec.max() * 1.22)
    ax.set_xlabel("variant index (grid order: family-major)")
    ax.set_ylabel("serial time per variant [s]")
    ax.set_title(f"Variant cost spread: {sec.max() / sec.min():.0f}× (total {sec.sum():.0f} s serial)",
                 color=INK, loc="left")
    save(fig, out, "variant_costs")


def weak(dirs: list[Path], out: Path) -> None:
    fig, ax = plt.subplots(figsize=(3.6, 2.8))
    for i, d in enumerate(dirs):
        cfgs = sorted((c for c in aggregate(load_runs(d)) if c.engine == "omp" and c.efficiency == c.efficiency),
                      key=lambda c: c.threads)
        ax.plot([c.threads for c in cfgs], [c.efficiency for c in cfgs], marker="o", color=SERIES[i], label=host(d))
    ax.axhline(1.0, ls="--", lw=1, color=INK2)
    ax.set_xscale("log", base=2)
    ps = sorted({c.threads for d in dirs for c in aggregate(load_runs(d)) if c.efficiency == c.efficiency})
    ax.set_xticks(ps, [str(p) for p in ps])
    ax.set_ylim(0, 1.1)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("OpenMP threads (variants ∝ threads)")
    ax.set_ylabel("weak-scaling efficiency")
    ax.legend()
    save(fig, out, "omp_weak_scaling")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strong", nargs="*", type=Path, default=[])
    ap.add_argument("--schedules", nargs="*", type=Path, default=[])
    ap.add_argument("--weak", nargs="*", type=Path, default=[])
    ap.add_argument("--busy-threads", type=int, default=32)
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    if a.strong:
        strong(a.strong, a.out)
        thread_busy(a.strong[0], a.out, a.busy_threads)
        if (a.strong[0] / "serial_variants.csv").exists():
            variant_costs(a.strong[0] / "serial_variants.csv", a.out)
    if a.schedules:
        schedules(a.schedules, a.out)
    if a.weak:
        weak(a.weak, a.out)


if __name__ == "__main__":
    main()
