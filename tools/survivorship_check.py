"""How much does the survivorship bias of the free equity panel inflate buy-and-hold?

    python tools/survivorship_check.py --data data/processed/us_yahoo_sp500hist_top500.h5 \
        --json results/real/us_yahoo_sp500hist_top500/survivorship.json --fig docs/figures/survivorship

Our panel holds the point-in-time top 500 (60-day dollar volume) of historical S&P 500 members, but
Yahoo lacks 35% of those tickers, mostly delisted losers. Its equal-weight buy-and-hold (close to close,
no costs, daily rebalanced, total-return prices) is compared with the investable equal-weight S&P 500,
the Invesco RSP ETF (since 2003-05; total return, net of its 0.20% fee), and with SPY (cap-weighted).
The gap to RSP bounds the bias from above: it also contains the liquidity-based selection and RSP's
quarterly instead of daily rebalancing.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from hpcta import io
from hpcta.backtest import buy_and_hold


def stats(r: np.ndarray, ppy: float = 252.0) -> dict:
    g = float(np.prod(1 + r))
    years = len(r) / ppy
    return dict(cagr=g ** (1 / years) - 1, vol=float(r.std(ddof=1) * np.sqrt(ppy)),
                sharpe=float(r.mean() / r.std(ddof=1) * np.sqrt(ppy)), growth=g, years=years)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--fig")
    a = ap.parse_args()

    import pandas as pd
    import yfinance as yf

    p = io.load_dataset(a.data)
    ours = pd.Series(buy_and_hold(p, exec_mode="next_close", cost_bps=0.0),
                     index=pd.to_datetime(p.time, unit="s").normalize())
    px = yf.download(["RSP", "SPY"], start="2003-01-01", auto_adjust=True, progress=False)["Close"]
    ref = px.pct_change()
    # the strategies' 2-bar lag shifts our series: our r[t] is the return from close t-1 to close t of the
    # positions decided at t-2, i.e. still the close-to-close market return of bar t
    df = pd.concat([ours.rename("ours"), ref], axis=1, join="inner").dropna()
    df = df[df.index >= "2003-05-02"]
    out = {k: stats(df[k].to_numpy()) for k in df.columns}
    out["period"] = [str(df.index[0].date()), str(df.index[-1].date())]
    out["bars"] = len(df)
    out["corr_ours_rsp"] = float(df["ours"].corr(df["RSP"]))
    out["gap_vs_rsp"] = dict(cagr=out["ours"]["cagr"] - out["RSP"]["cagr"], sharpe=out["ours"]["sharpe"] - out["RSP"]["sharpe"])
    Path(a.json).write_text(json.dumps(out, indent=1))
    for k in ("ours", "RSP", "SPY"):
        s = out[k]
        print(f"{k:>5}: CAGR {s['cagr']:6.1%}  vol {s['vol']:5.1%}  Sharpe {s['sharpe']:.2f}  growth {s['growth']:.1f}x")
    print(f"period {out['period'][0]} .. {out['period'][1]} ({out['bars']} days); corr(ours, RSP) {out['corr_ours_rsp']:.3f}; "
          f"gap vs RSP: CAGR {out['gap_vs_rsp']['cagr']:+.1%}/yr, Sharpe {out['gap_vs_rsp']['sharpe']:+.2f}")

    if a.fig:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                             "axes.grid": True, "grid.color": "#e4e3df", "grid.linewidth": 0.6,
                             "legend.frameon": False, "savefig.bbox": "tight", "figure.dpi": 150})
        fig, ax = plt.subplots(figsize=(5.2, 2.8))
        lab = {"ours": f"our panel, equal weight (Sharpe {out['ours']['sharpe']:.2f})",
               "RSP": f"RSP, equal-weight S&P 500 (Sharpe {out['RSP']['sharpe']:.2f})",
               "SPY": f"SPY, cap-weight S&P 500 (Sharpe {out['SPY']['sharpe']:.2f})"}
        for k, c in (("ours", "#eb6834"), ("RSP", "#2a78d6"), ("SPY", "#52514e")):
            ax.plot(df.index, np.cumprod(1 + df[k].to_numpy()), color=c, lw=1.5, label=lab[k])
        ax.set_yscale("log")
        ax.set_ylabel("growth of 1 (log)")
        ax.set_title(f"Survivorship bias: our panel beats the investable index by "
                     f"{out['gap_vs_rsp']['cagr']:.1%}/yr", loc="left", fontsize=9)
        ax.legend(fontsize=7)
        for ext in ("pdf", "png"):
            fig.savefig(f"{a.fig}.{ext}")
        print("wrote", a.fig + ".pdf")


if __name__ == "__main__":
    main()
