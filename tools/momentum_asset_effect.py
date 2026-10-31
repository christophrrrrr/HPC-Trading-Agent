"""The asset effect behind Fig. A7, tested directly: survivorship-free cross-sectional momentum.

The conditional-selection pass found that every rule family earns more on past winners than on past
losers. This script asks whether that asset effect is tradable on its own, with the project's execution
semantics (signal at the close, next-open execution, 2-bar lag, 5 bp costs on turnover, 25 bp/yr borrow
on shorts, exit at delisting) on the point-in-time panels:

  * each month, rank that month's universe members by their trailing return (stocks: 12 months skipping
    the last one, Jegadeesh and Titman 1993; crypto: 180 days skipping the last 7);
  * winners = top tercile, losers = bottom tercile, equal weight within the leg, held for the month;
  * long-short = winners minus losers (each leg fully invested);
  * benchmark = buy-and-hold of the universe, the same series as everywhere in the project;
  * vol-matched variants (Barroso and Santa-Clara 2015 style): the leg's weights are scaled every bar by
    buy-and-hold's trailing volatility over the leg's own trailing volatility (both from returns up to the
    previous bar), capped at 1x for the long-only winners (no leverage) and 2x for long-short;
  * cost sensitivity: everything again at 0, 10 and 20 bp.

    python tools/momentum_asset_effect.py --dataset us_eodhd_pit_top500
    python tools/momentum_asset_effect.py --dataset crypto_top10_pit_binance_1h

Writes results/momentum/<dataset>/momentum.{json,txt}; the dashboard reads the JSON. Exploratory,
not part of the report.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hpcta import io  # noqa: E402
from hpcta.backtest import buy_and_hold, execution_returns, strategy_returns  # noqa: E402
from hpcta.metrics import sharpe, sharpe_diff_bootstrap  # noqa: E402

COST, BORROW = 5e-4, 25e-4
LABELS = {"us_eodhd_pit_top500": "US stocks (daily, 2000-2026)", "crypto_top10_pit_binance_1h": "crypto (hourly, 2018-2026)"}


def month_starts(time: np.ndarray) -> np.ndarray:
    months = time.astype("datetime64[s]").astype("datetime64[M]")
    return np.flatnonzero(np.r_[True, months[1:] != months[:-1]])


def leg_weights(P, starts, L: int, K: int, min_names: int):
    """[T, A] weights of the winner and loser legs (1/n within the leg, 0 outside), set at each month start
    from data up to the previous bar, zero once an asset leaves the universe or is delisted."""
    T, A = P.close.shape
    w_win = np.zeros((T, A))
    w_los = np.zeros((T, A))
    t = np.arange(T)[:, None]
    tradable = (P.mask > 0) & (t < P.last[None, :])
    picked = 0
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else T
        if s - 1 - L < 0:
            continue
        member = P.mask[s] > 0
        alive = (P.first < s - 1 - L) & (P.last >= s - 1)
        with np.errstate(invalid="ignore", divide="ignore"):
            mom = np.where(member & alive, P.close[s - 1 - K] / P.close[s - 1 - L] - 1.0, np.nan)
        idx = np.flatnonzero(np.isfinite(mom))
        if len(idx) < 3 * min_names:
            continue
        order = idx[np.argsort(mom[idx], kind="stable")]
        k = len(order) // 3
        los, win = order[:k], order[-k:]
        w_win[s:e, win] = 1.0 / k
        w_los[s:e, los] = 1.0 / k
        picked += 1
    w_win *= tradable
    w_los *= tradable
    return w_win, w_los, picked


def trailing_vol(r: np.ndarray, window: int) -> np.ndarray:
    """vol[t] = std of r[t-window:t] (returns up to the previous bar); NaN before `window` bars."""
    c1 = np.concatenate([[0.0], np.cumsum(r)])
    c2 = np.concatenate([[0.0], np.cumsum(r * r)])
    out = np.full(len(r), np.nan)
    t = np.arange(window, len(r) + 1)
    m = (c1[t] - c1[t - window]) / window
    v = (c2[t] - c2[t - window]) / window - m * m
    out[window - 1:] = np.sqrt(np.maximum(v, 0.0))  # out[t-1] uses r[t-window..t-1]; shift below
    return np.concatenate([[np.nan], out[:-1]])


def vol_match(w: np.ndarray, r_strat: np.ndarray, r_bh: np.ndarray, window: int, cap: float) -> np.ndarray:
    """Scale the weight rows so the strategy's trailing volatility matches buy-and-hold's; 1x until there is
    a window of history, never above `cap`."""
    vs, vb = trailing_vol(r_strat, window), trailing_vol(r_bh, window)
    with np.errstate(invalid="ignore", divide="ignore"):
        scale = np.where(np.isfinite(vs) & np.isfinite(vb) & (vs > 0), np.minimum(vb / vs, cap), 1.0)
    return w * scale[:, None]


def stats(r: np.ndarray, ppy: float) -> dict:
    eq = np.cumprod(1.0 + r)
    years = len(r) / ppy
    dd = 1.0 - eq / np.maximum.accumulate(eq)
    return dict(sharpe=float(sharpe(r, ppy)), total_return=float(eq[-1] - 1.0),
                cagr=float(eq[-1] ** (1.0 / years) - 1.0) if eq[-1] > 0 else -1.0, max_drawdown=float(dd.max()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--n-boot", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    P = io.load_dataset(ROOT / "data/processed" / f"{a.dataset}.h5")
    ppy = P.periods_per_year
    daily = ppy <= 400
    L, K, block, min_names = (252, 21, 21, 5) if daily else (4320, 168, 168, 3)
    starts = month_starts(P.time)
    X = execution_returns(P, "next_open")
    w_win, w_los, picked = leg_weights(P, starts, L, K, min_names)
    bor = BORROW / ppy
    r_win = strategy_returns(w_win, X, COST, bor).sum(1)
    r_los = strategy_returns(w_los, X, COST, bor).sum(1)
    r_ls = strategy_returns(w_win - w_los, X, COST, bor).sum(1)
    r_bh = buy_and_hold(P)
    window = 126 if daily else 720
    r_win_vm = strategy_returns(vol_match(w_win, r_win, r_bh, window, 1.0), X, COST, bor).sum(1)
    r_ls_vm = strategy_returns(vol_match(w_win - w_los, r_ls, r_bh, window, 2.0), X, COST, bor).sum(1)
    # evaluate from the first month with a signal (plus the 2-bar lag)
    t0 = int(np.flatnonzero(w_win.sum(1) > 0)[0]) + 2
    series = {"winners": r_win[t0:], "losers": r_los[t0:], "long_short": r_ls[t0:], "buy_and_hold": r_bh[t0:],
              "winners_vm": r_win_vm[t0:], "long_short_vm": r_ls_vm[t0:]}
    names = list(series)
    ZERO = len(names)
    Xs = np.vstack([series[n] for n in names] + [np.zeros(len(r_bh) - t0)])
    pairs = [(0, 3), (1, 3), (2, ZERO), (0, 1), (4, 3), (5, ZERO), (4, 0)]
    bt = sharpe_diff_bootstrap(Xs, pairs, block=block, n_boot=a.n_boot, seed=a.seed)
    tests = {}
    for (i, j), r in zip(pairs, bt):
        key = f"{names[i]}_minus_{names[j] if j < ZERO else 'zero'}"
        tests[key] = dict(diff=r["diff"] * math.sqrt(ppy), ci_lo=r["ci_lo"] * math.sqrt(ppy),
                          ci_hi=r["ci_hi"] * math.sqrt(ppy), p=r["p"])
    dates = np.array([datetime.fromtimestamp(int(s), tz=timezone.utc) for s in P.time[t0:]])
    years = np.array([d.year for d in dates])
    by_period = {}
    edges = list(range((years.min() // 5) * 5, years.max() + 1, 5))
    for y0 in edges:
        sel = (years >= y0) & (years < y0 + 5)
        if sel.sum() < ppy:
            continue
        by_period[f"{max(y0, years.min())}-{min(y0 + 4, years.max())}"] = {n: round(float(sharpe(series[n][sel], ppy)), 2) for n in names}
    # cost sensitivity: the four basic portfolios at 0 / 5 / 10 / 20 bp
    costs = {}
    for bps in (0, 5, 10, 20):
        c = bps * 1e-4
        rows = {"winners": strategy_returns(w_win, X, c, bor).sum(1)[t0:], "losers": strategy_returns(w_los, X, c, bor).sum(1)[t0:],
                "long_short": strategy_returns(w_win - w_los, X, c, bor).sum(1)[t0:], "buy_and_hold": buy_and_hold(P, cost_bps=bps)[t0:]}
        Xc = np.vstack([rows[n] for n in rows])
        btc = sharpe_diff_bootstrap(Xc, [(0, 3), (1, 3)], block=block, n_boot=max(500, a.n_boot // 5), seed=a.seed)
        costs[str(bps)] = {n: round(float(sharpe(rows[n], ppy)), 3) for n in rows}
        costs[str(bps)]["winners_minus_buy_and_hold_p"] = btc[0]["p"]
        costs[str(bps)]["losers_minus_buy_and_hold_p"] = btc[1]["p"]
    # monthly sampled log growth for the dashboard
    ms = [int(s) - t0 for s in starts if s >= t0]
    growth = {n: [round(float(np.log(np.cumprod(1.0 + series[n])[i])), 4) for i in ms] for n in names}
    out = dict(dataset=a.dataset, label=LABELS.get(a.dataset, a.dataset), lookback_bars=L, skip_bars=K,
               months_with_signal=picked, bars=int(len(r_bh) - t0),
               start=dates[0].strftime("%Y-%m-%d"), end=dates[-1].strftime("%Y-%m-%d"),
               stats={n: stats(series[n], ppy) for n in names}, tests=tests, by_period=by_period, costs=costs,
               vol_window_bars=window, vol_caps=dict(winners_vm=1.0, long_short_vm=2.0),
               growth=dict(dates=[dates[i].strftime("%Y-%m-%d") for i in ms], series=growth),
               cost_bps=5, borrow_bps_per_year=25, n_boot=a.n_boot, block=block)
    od = a.out or ROOT / "results/momentum" / a.dataset
    od.mkdir(parents=True, exist_ok=True)
    (od / "momentum.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    L_ = [f"Cross-sectional momentum, {out['label']}: {out['start']} to {out['end']}, {picked} monthly rebalances, "
          f"terciles of the point-in-time universe; look-back {L} bars skipping {K}; 5 bp costs, 25 bp/yr borrow.", ""]
    L_.append(f"{'portfolio':14s}{'Sharpe':>8s}{'CAGR':>8s}{'total':>9s}{'max DD':>8s}")
    for n in names:
        s = out["stats"][n]
        L_.append(f"{n:14s}{s['sharpe']:8.2f}{100 * s['cagr']:7.1f}%{100 * s['total_return']:8.0f}%{100 * s['max_drawdown']:7.0f}%")
    L_.append("")
    for k, t in tests.items():
        L_.append(f"  {k:30s} {t['diff']:+.2f} [{t['ci_lo']:+.2f}, {t['ci_hi']:+.2f}]  p = {t['p']:.3f}")
    L_.append("")
    L_.append("Sharpe by period: " + "; ".join(f"{k}: " + ", ".join(f"{n[:3]} {v:+.2f}" for n, v in d.items()) for k, d in by_period.items()))
    L_.append("")
    L_.append("Cost sensitivity (Sharpe; p: paired bootstrap vs buy-and-hold at the same cost):")
    for bps, d in costs.items():
        L_.append(f"  {bps:>2s} bp: winners {d['winners']:.2f} (p {d['winners_minus_buy_and_hold_p']:.3f}), losers {d['losers']:.2f} "
                  f"(p {d['losers_minus_buy_and_hold_p']:.3f}), long-short {d['long_short']:.2f}, buy-and-hold {d['buy_and_hold']:.2f}")
    txt = "\n".join(L_)
    (od / "momentum.txt").write_text(txt, encoding="utf-8")
    print(txt)
    print("wrote", od)


if __name__ == "__main__":
    main()
