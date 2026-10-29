"""Data-quality checks on one RawSeries. Repairs are conservative and every event is logged.

1. Drop rows with missing / non-positive prices or a non-positive adjustment factor.
2. **Unadjusted splits** (EODHD documents missing split records for names delisted before 2018):
   an adjusted close-to-close ratio within 1.5% of a split ratio, with the *open* gapping the same
   way (a split moves the open, not just the close), the level persisting for 5 bars (not reverted),
   and the traded volume moving inversely by at least half the split factor (more shares after a
   forward split). Repaired by scaling the adjustment factor of all earlier bars. A crash of ~50% without the
   volume signature is left alone.
3. Extreme moves (|r − 1| > 75% in one bar) that are not splits: flagged only.
4. Stale prices: ≥ 10 identical closes in a row with zero volume: flagged only.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .raw import RawSeries

# Common split / reverse-split ratios only. 3:2 and 5:4 are left out on purpose: ±25–50% daily moves are
# common for volatile stocks, and the AMZN demo data (2001) produced false repairs with them.
SPLIT_RATIOS = np.array([2, 3, 4, 5, 8, 10, 20, 1 / 2, 1 / 3, 1 / 4, 1 / 5, 1 / 8, 1 / 10, 1 / 20])


@dataclass
class QCReport:
    symbol: str
    dropped_rows: int = 0
    split_repairs: list = field(default_factory=list)   # (time, ratio)
    extreme_moves: list = field(default_factory=list)   # (time, ratio)
    stale_runs: list = field(default_factory=list)      # (start time, length)

    @property
    def clean(self) -> bool:
        return not (self.dropped_rows or self.split_repairs or self.extreme_moves or self.stale_runs)

    def as_dict(self) -> dict:
        return dict(symbol=self.symbol, dropped_rows=self.dropped_rows, split_repairs=self.split_repairs,
                    extreme_moves=self.extreme_moves, stale_runs=self.stale_runs)


def _median(x: np.ndarray) -> float:
    x = x[np.isfinite(x)]
    return float(np.median(x)) if len(x) else np.nan


def check(s: RawSeries, tol: float = 0.015, persist: int = 5, vol_window: int = 20) -> tuple[RawSeries, QCReport]:
    rep = QCReport(s.symbol)
    ok = (np.isfinite(s.close) & (s.close > 0) & np.isfinite(s.open) & (s.open > 0) & np.isfinite(s.adj)
          & (s.adj > 0))
    rep.dropped_rows = int(np.count_nonzero(~ok))
    s = s.subset(ok)
    s.adj = s.adj.copy()
    n = len(s)
    if n < 3:
        return s, rep

    c = s.close * s.adj
    for t in range(1, n):
        r = c[t] / c[t - 1]
        k = SPLIT_RATIOS[np.argmin(np.abs(np.log(SPLIT_RATIOS) - np.log(r)))]
        if abs(r / k - 1) <= tol:
            gap = (s.open[t] * s.adj[t]) / c[t - 1]
            later = c[min(n - 1, t + persist)] / c[t - 1]
            v0 = _median(s.volume[max(0, t - vol_window):t])
            v1 = _median(s.volume[t:t + vol_window])
            vol_ratio = v1 / v0 if v0 and v0 > 0 else np.nan
            # Volume must shift inversely by at least half the split factor (log scale).
            if (abs(gap / k - 1) <= 3 * tol and abs(np.log(later / k)) < np.log(1.5)
                    and np.isfinite(vol_ratio) and vol_ratio > 0 and abs(np.log(vol_ratio * k)) < 0.5 * abs(np.log(k))):
                s.adj[:t] *= k  # earlier bars were left in pre-split units
                c[:t] *= k
                rep.split_repairs.append((int(s.time[t]), float(k)))
                continue
        if abs(r - 1) > 0.75:
            rep.extreme_moves.append((int(s.time[t]), float(r)))

    run = 1
    for t in range(1, n + 1):
        if t < n and s.close[t] == s.close[t - 1] and s.volume[t] == 0:
            run += 1
            continue
        if run >= 10:
            rep.stale_runs.append((int(s.time[t - run]), run))
        run = 1
    return s, rep
