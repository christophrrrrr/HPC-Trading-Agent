"""Figure for the selection agents (report section "Scientific result").

    python tools/plot_agents.py --stocks results/real/us_eodhd_pit_top500/julia_25819/agents.json \
        --crypto results/real/crypto_top10_pit_binance_1h/julia_25776/agents.json --out docs/figures

Per data set: OOS Sharpe of every agent configuration with the in-sample Sharpe of what it picked
(the degradation), and the OOS equity curves of the main agents.
"""

from __future__ import annotations

import argparse
import json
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
MAIN = ["best", "top20", "equal", "hedge0.003"]
LABEL = {"best": "best backtest (L0)", "top20": "top-20 (L1)", "equal": "equal weight", "hedge0.003": "Hedge η=0.003 (L2)"}


def panel(ax_bar, ax_eq, res: dict, title: str) -> None:
    rows = res["agents"]
    names = [r["agent"] for r in rows]
    oos = [r["oos_sharpe"] for r in rows]
    is_ = [r["chosen_is_sharpe"] for r in rows]
    y = np.arange(len(rows))
    ax_bar.barh(y, oos, height=0.6, color=[SERIES[2] if n.startswith("hedge") else SERIES[0] if n != "equal"
                                           else INK2 for n in names])
    has = [i for i, v in enumerate(is_) if v == v]
    ax_bar.scatter([is_[i] for i in has], [y[i] for i in has], marker="|", s=120, color=SERIES[1], zorder=3,
                   label="in-sample Sharpe of the pick")
    for i in has:
        ax_bar.plot([oos[i], is_[i]], [y[i], y[i]], color=SERIES[1], lw=0.8, alpha=0.6)
    if "benchmark" in res:  # buy-and-hold of the universe: a reference line, not an agent
        bh = res["benchmark"]["oos_sharpe"]
        ax_bar.axvline(bh, color=INK, lw=1.0, ls="--", label=f"buy & hold {bh:.2f}")
    ax_bar.set_yticks(y, names)
    ax_bar.invert_yaxis()
    ax_bar.axvline(0, color=INK2, lw=0.8)
    ax_bar.grid(axis="y", visible=False)
    ax_bar.set_xlabel("annualised Sharpe")
    ax_bar.set_title(f"{title}\nOOS Sharpe (PBO across agents {res['pbo_across_agents']:.2f})", color=INK, loc="left",
                     fontsize=9)
    ax_bar.legend(loc="lower right", fontsize=7)

    eq = res["equity_log_sampled"]
    step = res["walk_forward"]["step"]
    ppy = res["periods_per_year"]
    for i, n in enumerate(MAIN):
        if n not in eq:
            continue
        e = np.array(eq[n])
        x = np.arange(len(e)) * step / ppy
        ax_eq.plot(x, np.exp(e), color=[SERIES[1], SERIES[0], INK2, SERIES[2]][i], lw=1.6, label=LABEL[n])
    if "buy_hold" in eq:
        e = np.array(eq["buy_hold"])
        ax_eq.plot(np.arange(len(e)) * step / ppy, np.exp(e), color=INK, lw=1.2, ls="--", label="buy & hold (universe)")
    ax_eq.set_yscale("log")
    ax_eq.set_xlabel("years since the first out-of-sample bar")
    ax_eq.set_ylabel("growth of 1 (log)")
    ax_eq.set_title(f"{title}\nout-of-sample equity", color=INK, loc="left", fontsize=9)
    ax_eq.legend(fontsize=7)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stocks", type=Path, required=True)
    ap.add_argument("--crypto", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    fig, axes = plt.subplots(2, 2, figsize=(8.4, 6.4), gridspec_kw=dict(width_ratios=[1, 1.25]))
    panel(axes[0, 0], axes[0, 1], json.loads(a.stocks.read_text()), "US stocks (daily)")
    panel(axes[1, 0], axes[1, 1], json.loads(a.crypto.read_text()), "Crypto (hourly)")
    fig.tight_layout()
    a.out.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(a.out / f"agents.{ext}")
    print("wrote", a.out / "agents.pdf")


if __name__ == "__main__":
    main()
