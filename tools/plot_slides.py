"""Explanatory figures for the presentation (not used in the report).

    python tools/plot_slides.py --data data/processed/us_eodhd_pit_top500.h5 --out docs/figures

* slides_trading_rule: one real trading rule on one real stock (JPM 2018-2021, 50/200-day moving-average
  cross, long or cash, next-day execution, no costs): the rule's signals on the price, and the backtest's
  growth of $1 against buy-and-hold. An illustration of what a "rule" and a "backtest" are.
* slides_luck: 918 strategies that are pure noise (seeded, zero true edge). The one with the best Sharpe
  ratio in the first half looks excellent there and is ordinary in the second half: selection alone
  manufactures the in-sample winner. An illustration of the luck problem, not a result.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from hpcta import io  # noqa: E402

TEAL, RED, INK, GRAY, GRID, LIGHT = "#1B9AAA", "#D1495B", "#0E1A2B", "#6C7A89", "#E4E3DF", "#C9D1D9"
plt.rcParams.update({
    "font.size": 11, "axes.edgecolor": GRAY, "axes.labelcolor": INK, "xtick.color": GRAY, "ytick.color": GRAY,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "legend.frameon": False, "savefig.bbox": "tight", "figure.dpi": 200,
    "axes.axisbelow": True, "axes.titlesize": 12, "axes.titlelocation": "left",
})


def sharpe(r: np.ndarray, ppy: int = 252) -> float:
    return float(r.mean() / r.std() * np.sqrt(ppy))


def save(fig, out: Path, name: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{name}.png")
    plt.close(fig)
    print("wrote", out / f"{name}.png")


def trading_rule(data: Path, out: Path, symbol: str = "JPM", start: str = "2018-01-01", end: str = "2021-12-31") -> None:
    P = io.load_dataset(str(data))
    c = P.close[:, list(P.symbols).index(symbol)].astype(float)
    t = P.time.astype("datetime64[s]")
    ma = lambda n: np.convolve(c, np.ones(n) / n, mode="full")[: len(c)] * np.where(np.arange(len(c)) >= n - 1, 1, np.nan)
    fast, slow = ma(50), ma(200)
    sel = (t >= np.datetime64(start)) & (t <= np.datetime64(end))
    t, c, fast, slow = t[sel], c[sel], fast[sel], slow[sel]
    long = (fast > slow).astype(float)
    r = np.diff(c) / c[:-1]
    pos = long[:-1]
    pos = np.concatenate([[0.0], pos[:-1]])  # decided at the close, traded the next day
    strat = pos * r
    eq_rule, eq_bh = np.concatenate([[1], np.cumprod(1 + strat)]), np.concatenate([[1], np.cumprod(1 + r)])
    flips = np.flatnonzero(np.diff(long) != 0) + 1

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.7), gridspec_kw=dict(width_ratios=[1.25, 1]))
    a1.plot(t, c, color=GRAY, lw=1.2, label=f"{symbol} price")
    a1.plot(t, fast, color=TEAL, lw=2, label="50-day average")
    a1.plot(t, slow, color=INK, lw=2, ls="--", label="200-day average")
    ymin, ymax = np.nanmin(c) * 0.80, np.nanmax(c) * 1.08
    for i0, i1 in zip(np.r_[0, flips], np.r_[flips, len(t)]):
        if long[i0]:
            a1.axvspan(t[i0], t[min(i1, len(t) - 1)], color=TEAL, alpha=0.08, lw=0)
    for i in flips:
        buy = long[i] == 1
        a1.annotate("buy" if buy else "sell", (t[i], c[i]), xytext=(0, -46 if buy else 30), textcoords="offset points",
                    ha="center", color=TEAL if buy else RED, fontsize=10, fontweight="bold",
                    arrowprops=dict(arrowstyle="-|>", color=TEAL if buy else RED, lw=1.2))
    a1.set_ylim(ymin, ymax)
    a1.set_title("Rule: own it while the 50-day average > 200-day", color=INK)
    a1.set_ylabel("price ($)")
    a1.legend(loc="upper left", fontsize=9, ncol=3)
    a1.xaxis.set_major_locator(mdates.YearLocator())
    a1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    a2.plot(t, eq_bh, color=GRAY, lw=1.6, label=f"buy and hold (Sharpe {sharpe(r):.2f})")
    a2.plot(t, eq_rule, color=TEAL, lw=2.2, label=f"the rule (Sharpe {sharpe(strat):.2f})")
    a2.axhline(1, color=GRAY, lw=0.8)
    a2.set_title("The backtest: growth of $1", color=INK)
    a2.legend(loc="upper left", fontsize=10)
    a2.xaxis.set_major_locator(mdates.YearLocator())
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    fig.subplots_adjust(wspace=0.18)
    save(fig, out, "slides_trading_rule")
    print(f"  {symbol}: rule Sharpe {sharpe(strat):.2f}, buy-and-hold {sharpe(r):.2f}, signals {len(flips)}")


def luck(out: Path, n: int = 918, days: int = 1260, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    R = rng.normal(0.0, 0.01, size=(n, days))  # zero true edge for every strategy
    h = days // 2
    s_in = R[:, :h].mean(1) / R[:, :h].std(1) * np.sqrt(252)
    s_out = R[:, h:].mean(1) / R[:, h:].std(1) * np.sqrt(252)
    best = int(np.argmax(s_in))
    G = np.cumsum(R, axis=1)  # cumulative log-like return
    x = np.arange(days) / 252

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.7), gridspec_kw=dict(width_ratios=[1.6, 1]))
    for i in range(n):
        a1.plot(x, G[i], color=LIGHT, lw=0.5, alpha=0.5, zorder=1)
    a1.plot(x, G[best], color=TEAL, lw=2.4, zorder=3)
    a1.axvline(h / 252, color=INK, lw=1.2, ls="--")
    top = G.max() * 1.05
    a1.text(h / 252 / 2, top, "picked on these years", ha="center", va="bottom", color=INK, fontsize=10)
    a1.text(h / 252 * 1.5, top, "the years after", ha="center", va="bottom", color=INK, fontsize=10)
    a1.annotate(f"best of {n}: Sharpe {s_in[best]:.2f}", (h / 252, G[best, h]), xytext=(-150, 18),
                textcoords="offset points", color=TEAL, fontsize=10, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color=TEAL))
    a1.annotate(f"afterwards: {s_out[best]:.2f}", (x[-1], G[best, -1]), xytext=(-95, 30), textcoords="offset points",
                color=TEAL, fontsize=10, fontweight="bold", arrowprops=dict(arrowstyle="-|>", color=TEAL))
    a1.set_ylim(G.min() * 1.05, top * 1.12)
    a1.set_xlabel("years")
    a1.set_ylabel("cumulative return")
    a1.set_title(f"{n} strategies with no edge at all (random returns)", color=INK)

    bins = np.linspace(-3.2, 3.2, 33)
    a2.hist(s_in, bins=bins, color=LIGHT, edgecolor="white", label="Sharpe, picked-on years")
    a2.axvline(s_in[best], color=TEAL, lw=2.2)
    a2.axvline(s_out[best], color=RED, lw=2.2, ls="--")
    a2.text(s_in[best], a2.get_ylim()[1] * 0.92, " winner,\n before", color=TEAL, fontsize=10, va="top")
    a2.text(s_out[best], a2.get_ylim()[1] * 0.92, "winner,  \nafter  ", color=RED, fontsize=10, va="top", ha="right")
    a2.set_xlabel("Sharpe ratio")
    a2.set_ylabel("strategies")
    a2.set_title("The winner was just the luckiest", color=INK)
    fig.subplots_adjust(wspace=0.25)
    save(fig, out, "slides_luck")
    print(f"  noise: best in-sample Sharpe {s_in[best]:.2f}, same strategy after {s_out[best]:.2f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=Path("data/processed/us_eodhd_pit_top500.h5"))
    ap.add_argument("--out", type=Path, default=Path("docs/figures"))
    a = ap.parse_args()
    trading_rule(a.data, a.out)
    luck(a.out)


if __name__ == "__main__":
    main()
