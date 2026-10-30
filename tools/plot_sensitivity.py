"""Figure for the sensitivity study (slurm/sensitivity.sbatch, E3).

    python tools/plot_sensitivity.py --dir results/sensitivity --job 25820 25821 --out docs/figures   # stocks crypto

(a) PBO vs transaction costs at the asset and portfolio level; (b) CSCV wall time vs the number of splits
C(S, S/2) with the PBO at each S; (c, d) walk-forward agents' OOS Sharpe vs costs, with buy-and-hold.
"""

from __future__ import annotations

import argparse
import json
from math import comb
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
SETS = [("us_eodhd_pit_top500", "stocks"), ("crypto_top10_pit_binance_1h", "crypto")]
COSTS, BLOCKS = [0, 5, 10, 20], [8, 12, 16, 20]


def cscv(d: Path, cost: int, S: int, level: str) -> dict:
    return json.loads((d / f"cost{cost}_s{S}_{level}.json").read_text())["cscv"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=Path("results/sensitivity"))
    ap.add_argument("--job", nargs="+", required=True, help="one job ID, or one per data set (stocks crypto)")
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    jobs = a.job if len(a.job) == len(SETS) else a.job * len(SETS)
    dirs = {short: next((a.dir / ds).glob(f"*_{job}")) for (ds, short), job in zip(SETS, jobs)}

    fig, ax = plt.subplots(2, 2, figsize=(8.6, 6.0))
    # (a) PBO vs costs
    p = ax[0, 0]
    for (short, d), c in zip(dirs.items(), (SERIES[0], SERIES[1])):
        for level, ls, mk in (("asset", "-", "o"), ("portfolio", "--", "s")):
            y = [cscv(d, k, 16, level)["pbo"] for k in COSTS]
            p.plot(COSTS, y, ls=ls, marker=mk, color=c, lw=1.6, ms=5, label=f"{short}, {level} level")
    p.set_xticks(COSTS)
    p.set_xlabel("transaction costs (bp per unit of turnover)")
    p.set_ylabel("PBO")
    p.set_ylim(0, 1)
    p.set_title("PBO vs costs (S = 16)", loc="left", fontsize=9, color=INK)
    p.legend(fontsize=7, ncol=2, loc="upper right")

    # (b) CSCV cost vs splits
    p = ax[0, 1]
    d = dirs["stocks"]
    splits = [comb(S, S // 2) for S in BLOCKS]
    wall = [cscv(d, 5, S, "asset")["wall_s"] for S in BLOCKS]
    comm = [cscv(d, 5, S, "asset")["comm_s_rank0"] for S in BLOCKS]
    n = cscv(d, 5, 16, "asset")["n_strategies"]
    p.loglog(splits, wall, marker="o", color=SERIES[0], lw=1.6, ms=5, label="CSCV wall time")
    p.loglog(splits, comm, marker="s", color=SERIES[3], lw=1.4, ms=4, label="of which communication")
    rate = n * splits[-1] / wall[-1]
    xs = np.array([splits[0], splits[-1]], dtype=float)
    p.loglog(xs, n * xs / rate, color=INK2, lw=0.9, ls=":", label=f"linear: {rate:.2g} strategy-splits/s")
    for S, x, y in zip(BLOCKS, splits, wall):
        first = S == BLOCKS[0]
        p.annotate(f"S={S}\nPBO {cscv(d, 5, S, 'asset')['pbo']:.2f}", (x, y), textcoords="offset points",
                   xytext=(8, 4) if first else (-12, 8), fontsize=7, color=INK, ha="left" if first else "right")
    p.set_xlabel("CSCV splits C(S, S/2)")
    p.set_ylabel("seconds (32 cores)")
    p.set_title(f"Stocks, asset level: {n:,} strategies", loc="left", fontsize=9, color=INK)
    p.legend(fontsize=7, loc="lower right")

    # (c, d) agents vs costs
    for p, (short, d) in zip(ax[1], dirs.items()):
        rows = {k: json.loads((d / f"cost{k}_agents.json").read_text()) for k in COSTS}
        for name, c, lab in (("best", SERIES[1], "best backtest"), ("equal", INK2, "equal weight"),
                             ("hedge0.003", SERIES[2], "Hedge η=0.003")):
            y = [next(r["oos_sharpe"] for r in rows[k]["agents"] if r["agent"] == name) for k in COSTS]
            p.plot(COSTS, y, marker="o", color=c, lw=1.6, ms=5, label=lab)
        p.plot(COSTS, [rows[k]["benchmark"]["oos_sharpe"] for k in COSTS], color=INK, ls="--", lw=1.1,
               label="buy & hold")
        p.axhline(0, color=INK2, lw=0.8)
        p.set_xticks(COSTS)
        p.set_xlabel("transaction costs (bp per unit of turnover)")
        p.set_ylabel("OOS Sharpe")
        p.set_title(f"{short.capitalize()}: walk-forward agents vs costs", loc="left", fontsize=9, color=INK)
        p.legend(fontsize=7)
    fig.tight_layout()
    a.out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(a.out / f"sensitivity.{ext}")
    print("wrote", a.out / "sensitivity.pdf")


if __name__ == "__main__":
    main()
