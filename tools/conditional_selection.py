"""Conditional rule selection, the cheap first pass behind item (e) of the EuroHPC plan.

Question: is there a *kind* of asset on which a *kind* of rule works, as opposed to a best (asset, rule)
pair (which the asset-level CSCV shows is a coin flip)?

    python tools/conditional_selection.py --dataset us_eodhd_pit_top500 --threads 8
    python tools/conditional_selection.py --dataset crypto_top10_pit_binance_1h --threads 8

Method (one split instead of the 184,756 of a CSCV; no bootstrapped map; one bucket scheme per feature):
  1. Rule groups: the 5 families x {long/short, long-only} = 10 groups; a group's return on an asset is
     the equal-weight average of its variants' returns on that asset (NumPy reference engine, 5 bp costs,
     25 bp/yr borrow, next-open execution, the oracle the C++ engines are tested against).
  2. Asset types, point in time: at the start of every month each member of the universe is ranked
     among that month's members on a feature computed from data up to the previous bar: trailing
     volatility, trailing dollar volume (liquidity) or trailing return (trend). Terciles: low/mid/high.
  3. Map: on the first half of the months, the Sharpe ratio of every (bucket, group) cell; the map picks
     the best group per bucket. Test: on the second half every bucketed asset trades the group the map
     assigns to its bucket; the portfolio is equal weight across those assets.
  4. Baselines on the same assets and months: equal weight over all 10 groups (no selection), the single
     best group of the first half applied to everything (unconditional selection) and buy-and-hold.
     Paired circular block bootstrap (6-month blocks) for the Sharpe differences; Spearman correlation of
     the cell Sharpes between the halves as a stability measure.
Outputs: results/conditional/<dataset>/conditional.{json,txt} and docs/figures/conditional_<dataset>.{pdf,png}.
"""
from __future__ import annotations

import argparse
import json
import warnings
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hpcta import io  # noqa: E402
from hpcta.backtest import execution_returns, held_positions, strategy_returns  # noqa: E402
from hpcta.grid import load_grid  # noqa: E402
from hpcta.metrics import sharpe, sharpe_diff_bootstrap  # noqa: E402
from hpcta.strategies import FAMILY_NAMES, LONG_ONLY, target_states  # noqa: E402

COST, BORROW = 5e-4, 25e-4
GROUPS = [(f, m) for f in range(5) for m in (0, 1)]
GROUP_NAMES = [f"{FAMILY_NAMES[f]} {'LO' if m == LONG_ONLY else 'LS'}" for f, m in GROUPS]
FEATURES = ["volatility", "liquidity", "trend"]
BUCKETS = ["low", "mid", "high"]
MIN_ASSETS = 5  # per bucket; --min-assets 3 for the 10-coin crypto universe

_P = _VT = _X = _STARTS = None


def month_starts(time: np.ndarray) -> np.ndarray:
    months = time.astype("datetime64[s]").astype("datetime64[M]")
    return np.flatnonzero(np.r_[True, months[1:] != months[:-1]])


def _init(name: str, grid: str) -> None:
    global _P, _VT, _X, _STARTS
    _P = io.load_dataset(ROOT / "data/processed" / f"{name}.h5")
    _VT = load_grid(ROOT / grid)
    _X = execution_returns(_P, "next_open")
    _STARTS = month_starts(_P.time)


def _chunk(vs):
    S = np.zeros((len(GROUPS), len(_STARTS), _P.A))
    cnt = np.zeros(len(GROUPS))
    for v in vs:
        q = target_states(int(_VT.family[v]), _VT.params[v], _P.close, _P.first, _P.last)
        w = held_positions(q, int(_VT.mode[v]), _P.mask, _P.last)
        r = strategy_returns(w, _X, COST, BORROW / _P.periods_per_year)
        g = GROUPS.index((int(_VT.family[v]), int(_VT.mode[v])))
        S[g] += np.add.reduceat(r, _STARTS, axis=0)
        cnt[g] += 1
    return S, cnt


def group_monthly_returns(name: str, grid: str, threads: int) -> np.ndarray:
    """[G, M, A] monthly return of each rule group on each asset (sum of the bar returns of the month)."""
    cache = ROOT / "data/processed" / f"{name}_group_monthly_{Path(grid).stem}.npz"
    if cache.exists():
        return np.load(cache)["R"]
    _init(name, grid)
    V = len(_VT)
    chunks = [list(range(i, V, threads * 4)) for i in range(threads * 4)]
    S = np.zeros((len(GROUPS), len(_STARTS), _P.A))
    cnt = np.zeros(len(GROUPS))
    with Pool(threads, initializer=_init, initargs=(name, grid)) as pool:
        for k, (s, c) in enumerate(pool.imap_unordered(_chunk, chunks)):
            S += s
            cnt += c
            print(f"  {name}: chunk {k + 1}/{len(chunks)}", flush=True)
    R = S / cnt[:, None, None]
    np.savez_compressed(cache, R=R)
    return R


def buy_and_hold_monthly(P, starts) -> np.ndarray:
    x = execution_returns(P, "next_open")
    w = held_positions(np.ones(P.close.shape, dtype=np.int8), LONG_ONLY, P.mask, P.last)
    r = strategy_returns(w, x, COST, 0.0)
    return np.add.reduceat(r, starts, axis=0)


def features(P, starts, ppy: float) -> dict[str, np.ndarray]:
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    """[M, A] point-in-time features at each month start (data up to the previous bar), NaN if unavailable."""
    daily = ppy <= 400
    L1 = 63 if daily else 720  # ~3 months of days / 30 days of hours
    L2 = 252 if daily else 4320  # 1 year of days / 180 days of hours
    T, A = P.close.shape
    t = np.arange(T)[:, None]
    alive = (t > P.first[None, :]) & (t <= P.last[None, :])
    with np.errstate(invalid="ignore", divide="ignore"):
        lr = np.where(alive, np.log(P.close / np.vstack([P.close[:1], P.close[:-1]])), np.nan)
        dv = np.where(alive, P.close * P.volume, np.nan)
    out = {k: np.full((len(starts), A), np.nan) for k in FEATURES}
    for m, s in enumerate(starts):
        if s < L1 + 1:
            continue
        win = slice(s - L1, s)
        n = np.sum(np.isfinite(lr[win]), axis=0)
        ok = n >= 0.8 * L1
        with np.errstate(invalid="ignore"):
            out["volatility"][m] = np.where(ok, np.nanstd(lr[win], axis=0), np.nan)
            out["liquidity"][m] = np.where(ok, np.nanmean(dv[win], axis=0), np.nan)
        if s > L2:
            ok2 = ok & (P.first < s - 1 - L2) & (s - 1 <= P.last)
            with np.errstate(invalid="ignore", divide="ignore"):
                out["trend"][m] = np.where(ok2, P.close[s - 1] / P.close[s - 1 - L2] - 1.0, np.nan)
    return out


def terciles(f: np.ndarray, member: np.ndarray) -> np.ndarray:
    """[M, A] bucket 0/1/2 among the month's members with a finite feature, -1 otherwise."""
    b = np.full(f.shape, -1, dtype=np.int8)
    for m in range(f.shape[0]):
        ok = member[m] & np.isfinite(f[m])
        idx = np.flatnonzero(ok)
        if len(idx) < 3 * MIN_ASSETS:
            continue
        order = idx[np.argsort(f[m, idx], kind="stable")]
        for k in range(3):
            b[m, order[k * len(order) // 3:(k + 1) * len(order) // 3]] = k
    return b


def cell_series(R: np.ndarray, sel: np.ndarray) -> np.ndarray:
    """[G, M] equal-weight return across the selected assets per month (NaN if fewer than MIN_ASSETS)."""
    n = sel.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        s = np.einsum("gma,ma->gm", R, sel.astype(float)) / n[None, :]
    s[:, n < MIN_ASSETS] = np.nan
    return s


def nan_sharpe(x: np.ndarray, ppy: float) -> float:
    x = x[np.isfinite(x)]
    return float(sharpe(x, ppy)) if len(x) > 2 else float("nan")


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3:
        return float("nan")
    ra, rb = np.argsort(np.argsort(a[ok])), np.argsort(np.argsort(b[ok]))
    return float(np.corrcoef(ra, rb)[0, 1])


def analyse(name: str, grid: str, threads: int, n_boot: int, seed: int, min_assets: int) -> dict:
    global MIN_ASSETS
    MIN_ASSETS = min_assets
    P = io.load_dataset(ROOT / "data/processed" / f"{name}.h5")
    starts = month_starts(P.time)
    M = len(starts)
    R = group_monthly_returns(name, grid, threads)  # [G, M, A]
    BH = buy_and_hold_monthly(P, starts)  # [M, A]
    member = P.mask[starts].astype(bool)  # member at the month start
    F = features(P, starts, P.periods_per_year)
    half = M // 2
    train, test = np.arange(M) < half, np.arange(M) >= half
    ppy = 12.0
    out = dict(dataset=name, months=int(M), train_months=int(half), test_months=int(M - half),
               groups=GROUP_NAMES, buckets=BUCKETS, min_assets=MIN_ASSETS, n_boot=n_boot, seed=seed,
               assets=int(P.A), schemes={})
    for feat in FEATURES:
        b = terciles(F[feat], member)
        bucketed = b >= 0
        cells_train = np.full((3, len(GROUPS)), np.nan)
        cells_test = np.full((3, len(GROUPS)), np.nan)
        for k in range(3):
            s = cell_series(R, b == k)  # [G, M]
            for g in range(len(GROUPS)):
                cells_train[k, g] = nan_sharpe(s[g, train], ppy)
                cells_test[k, g] = nan_sharpe(s[g, test], ppy)
        if not np.all(np.any(np.isfinite(cells_train), axis=1)):
            print(f"  {feat}: a bucket has no cell with enough assets; skipped")
            continue
        best = np.nanargmax(cells_train, axis=1)  # [3] group per bucket (the map)
        # all-asset series over the bucketed assets
        all_s = cell_series(R, bucketed)  # [G, M]
        unc = int(np.nanargmax([nan_sharpe(all_s[g, train], ppy) for g in range(len(GROUPS))]))
        # map portfolio: every bucketed asset trades the group of its bucket
        sel_map = np.zeros((M, P.A))
        for k in range(3):
            sel_map += np.where(b == k, R[best[k]], 0.0)
        n = bucketed.sum(1).astype(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            map_s = sel_map.sum(1) / n
            eq_s = np.einsum("gma,ma->m", R, bucketed.astype(float)) / (n * len(GROUPS))
            bh_s = (BH * bucketed).sum(1) / n
        unc_s = all_s[unc]
        okm = test & (n >= 3 * MIN_ASSETS) & np.isfinite(map_s) & np.isfinite(unc_s)
        X = np.vstack([map_s[okm], unc_s[okm], eq_s[okm], bh_s[okm]])
        names = ["map", "unconditional_best", "equal_weight", "buy_and_hold"]
        srs = {nm: float(sharpe(X[i], ppy)) for i, nm in enumerate(names)}
        pairs = [(0, 2), (0, 1), (0, 3), (1, 2)]
        bt = sharpe_diff_bootstrap(X, pairs, block=6, n_boot=n_boot, seed=seed)
        tests = {}
        for (i, j), r in zip(pairs, bt):
            tests[f"{names[i]}_minus_{names[j]}"] = dict(
                diff=r["diff"] * math.sqrt(ppy), ci_lo=r["ci_lo"] * math.sqrt(ppy), ci_hi=r["ci_hi"] * math.sqrt(ppy), p=r["p"])
        in_top3 = int(sum(cells_test[k, best[k]] >= np.sort(cells_test[k][np.isfinite(cells_test[k])])[-3]
                          for k in range(3) if np.isfinite(cells_test[k, best[k]])))
        out["schemes"][feat] = dict(
            cells_train=cells_train.tolist(), cells_test=cells_test.tolist(),
            map={BUCKETS[k]: GROUP_NAMES[best[k]] for k in range(3)},
            unconditional_best=GROUP_NAMES[unc],
            test_months_used=int(okm.sum()), assets_per_month=float(n[okm].mean()),
            sharpe_test=srs, tests=tests,
            stability_spearman=spearman(cells_train.ravel(), cells_test.ravel()),
            map_choices_in_test_top3=in_top3,
            trials="10 groups per bucket x 3 buckets per scheme; 3 schemes",
        )
    return out


def report(res: dict) -> str:
    L = [f"Conditional rule selection, {res['dataset']}: {res['months']} months, first {res['train_months']} = map, "
         f"last {res['test_months']} = test; {res['assets']} assets; monthly returns, Sharpe annualised.", ""]
    for feat, s in res["schemes"].items():
        L.append(f"== {feat} terciles  (test months used {s['test_months_used']}, "
                 f"{s['assets_per_month']:.0f} assets/month; cell Sharpe train -> test)")
        hdr = f"{'group':14s}" + "".join(f"{b:>14s}" for b in BUCKETS)
        L.append(hdr)
        ct, cs = np.array(s["cells_train"]), np.array(s["cells_test"])
        for g, gn in enumerate(res["groups"]):
            L.append(f"{gn:14s}" + "".join(f"{ct[k, g]:6.2f} ->{cs[k, g]:5.2f} " for k in range(3)))
        L.append("map: " + ", ".join(f"{b}: {g}" for b, g in s["map"].items())
                 + f" | unconditional best: {s['unconditional_best']}")
        sr = s["sharpe_test"]
        L.append("test Sharpe: " + ", ".join(f"{k} {v:.2f}" for k, v in sr.items()))
        for k, t in s["tests"].items():
            L.append(f"  {k:40s} {t['diff']:+.2f} [{t['ci_lo']:+.2f}, {t['ci_hi']:+.2f}]  p = {t['p']:.3f}")
        L.append(f"  stability (Spearman of the 30 cell Sharpes, map half vs test half): {s['stability_spearman']:.2f}; "
                 f"map choices still in the test top 3: {s['map_choices_in_test_top3']}/3")
        L.append("")
    return "\n".join(L)


def figure(res: dict, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

    plt.rcParams.update({"font.size": 8, "axes.edgecolor": "#52514e", "axes.labelcolor": "#0b0b0b",
                         "xtick.color": "#52514e", "ytick.color": "#52514e", "figure.dpi": 150, "savefig.bbox": "tight"})
    cmap = LinearSegmentedColormap.from_list("div", ["#c8372d", "#f0efec", "#2a78d6"])
    schemes = list(res["schemes"].items())
    fig, axes = plt.subplots(2, len(schemes), figsize=(2.6 * len(schemes) + 0.6, 5.2), sharey=True)
    vmax = max(np.nanmax(np.abs(np.array(s[k]))) for _, s in schemes for k in ("cells_train", "cells_test"))
    vmax = min(float(vmax), 2.0)
    norm = TwoSlopeNorm(vmin=-vmax, vcenter=0.0, vmax=vmax)
    for j, (feat, s) in enumerate(schemes):
        for i, key in enumerate(("cells_train", "cells_test")):
            ax = axes[i, j]
            C = np.array(s[key]).T  # [G, 3]
            ax.imshow(C, cmap=cmap, norm=norm, aspect="auto")
            for g in range(C.shape[0]):
                for k in range(3):
                    if np.isfinite(C[g, k]):
                        ink = "#fcfcfb" if abs(C[g, k]) > 0.6 * vmax else "#0b0b0b"
                        ax.text(k, g, f"{C[g, k]:.2f}", ha="center", va="center", fontsize=6.5, color=ink)
            for k, b in enumerate(BUCKETS):
                g = res["groups"].index(s["map"][b])
                ax.add_patch(plt.Rectangle((k - 0.5, g - 0.5), 1, 1, fill=False, lw=1.4, ec="#0b0b0b"))
            ax.set_xticks(range(3), BUCKETS)
            ax.set_yticks(range(len(res["groups"])), res["groups"])
            ax.set_title(f"{feat} terciles: {'first half (map)' if i == 0 else 'second half (test)'}", fontsize=8)
            ax.grid(False)
    label = {"us_eodhd_pit_top500": "US stocks (daily, 2000-2026)", "crypto_top10_pit_binance_1h": "crypto (hourly, 2018-2026)"}.get(res["dataset"], res["dataset"])
    fig.suptitle(f"Sharpe of each rule group on each asset type, {label}; boxed: the map's choice per bucket", fontsize=9)
    fig.tight_layout()
    for ext in ("pdf", "png"):
        fig.savefig(out / f"conditional_{res['dataset']}.{ext}")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--grid", default="configs/grids/scaling.toml")
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--n-boot", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--min-assets", type=int, default=5)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--figures", type=Path, default=ROOT / "docs/figures")
    a = ap.parse_args()
    out = a.out or ROOT / "results/conditional" / a.dataset
    out.mkdir(parents=True, exist_ok=True)
    res = analyse(a.dataset, a.grid, a.threads, a.n_boot, a.seed, a.min_assets)
    (out / "conditional.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    txt = report(res)
    (out / "conditional.txt").write_text(txt, encoding="utf-8")
    print(txt)
    a.figures.mkdir(parents=True, exist_ok=True)
    figure(res, a.figures)
    print("wrote", out, "and", a.figures / f"conditional_{a.dataset}.pdf")


if __name__ == "__main__":
    main()
