"""Point-in-time universe: the top-N assets by trailing median dollar volume, rebalanced monthly.

At the last bar of each calendar month m we rank the assets using data up to and including that bar
only, and the members hold for every bar of month m+1. The ranking uses as-traded close × volume
(no split adjustment, so no look-ahead from later splits). Eligibility at the ranking date:
* the asset traded on that bar,
* at least `min_obs` valid bars in the trailing `lookback` window,
* as-traded close ≥ `min_price` (penny-stock filter; 0 disables it).
Ties are broken by the column order, so the result is deterministic.
"""

from __future__ import annotations

import warnings
from datetime import datetime, timezone

import numpy as np


def month_ends(time: np.ndarray) -> np.ndarray:
    """Indices of the last bar of each calendar month (UTC)."""
    ym = np.array([(d.year, d.month) for d in (datetime.fromtimestamp(int(t), timezone.utc) for t in time)])
    key = ym[:, 0] * 12 + ym[:, 1]
    return np.flatnonzero(np.append(key[1:] != key[:-1], True))


def top_n_membership(raw_close: np.ndarray, volume: np.ndarray, time: np.ndarray, n: int, lookback: int = 60,
                     min_obs: int = 40, min_price: float = 5.0) -> tuple[np.ndarray, list[dict]]:
    """raw_close, volume: [T, A] as traded, NaN where the asset did not trade.
    Returns member [T, A] (bool) and one log record per rebalance."""
    T, A = raw_close.shape
    dv = raw_close * volume
    member = np.zeros((T, A), dtype=bool)
    log = []
    ends = month_ends(time)
    for k, te in enumerate(ends):
        if te + 1 >= T:
            break
        lo = max(0, te - lookback + 1)
        win = dv[lo:te + 1]
        obs = np.count_nonzero(np.isfinite(win), axis=0)
        with warnings.catch_warnings():  # assets with no trades in the window give all-NaN columns
            warnings.simplefilter("ignore", RuntimeWarning)
            score = np.nanmedian(np.where(np.isfinite(win), win, np.nan), axis=0)
        eligible = (obs >= min_obs) & np.isfinite(raw_close[te]) & np.isfinite(score)
        if min_price > 0:
            eligible &= raw_close[te] >= min_price
        cand = np.flatnonzero(eligible)
        chosen = cand[np.lexsort((cand, -score[cand]))][:n]
        nxt = ends[k + 1] if k + 1 < len(ends) else T - 1
        member[te + 1:nxt + 1, chosen] = True
        log.append(dict(rank_bar=int(te), time=int(time[te]), eligible=int(len(cand)), members=int(len(chosen)),
                        cutoff_dollar_volume=float(score[chosen[-1]]) if len(chosen) else None))
    return member, log
