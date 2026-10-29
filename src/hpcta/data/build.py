"""Raw bars -> canonical Panel (ENGINE.md §2).

* Prices in the panel are **total-return adjusted** (raw × adj), so backtest returns include splits and
  dividends. Volume stays as traded.
* The time grid is the union of all bar times ≥ `start`. For equities, bars where fewer than 5% of the
  symbols traded (holiday artefacts in single feeds) are dropped.
* Assets: every symbol that was ever a universe member. Each asset keeps its full price history inside
  the panel window (strategies need look-back before an asset joins the universe); `mask` restricts
  *holding* to member bars on which the asset actually traded.
* Internal gaps inside [first, last] are forward-filled (zero return) and counted.
* Known limitation: when a stock delists, the engine exits at its last traded bar; the delisting return
  (last trade -> final value) is not in the data.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import numpy as np

from ..io import Panel
from . import qc
from .raw import RawStore
from .universe import top_n_membership


def _iso(t) -> str:
    return datetime.fromtimestamp(int(t), timezone.utc).strftime("%Y-%m-%d")


def _ts(day: str) -> int:
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def clip_to_windows(s, windows: list[tuple[int, int]], before_days: int = 365, after_days: int = 31):
    """Keep only bars within [start - before, end + after] of any window (ticker-reuse guard)."""
    keep = np.zeros(len(s), dtype=bool)
    for a, b in windows:
        keep |= (s.time >= a - before_days * 86400) & (s.time <= b + after_days * 86400)
    return s.subset(keep)


def load_checked(store: RawStore, symbols: list[str] | None = None, windows: dict | None = None,
                 max_extreme: int = 2, log=print):
    """Read + QC every symbol. A symbol with more than `max_extreme` non-split moves of > 75% in one bar
    is excluded as unreliable (on Yahoo these are reused tickers carrying another company's data)."""
    series, reports = {}, []
    clipped = 0
    excluded = []
    for sym in symbols or store.symbols():
        raw = store.read(sym)
        if windows is not None:
            n0 = len(raw)
            raw = clip_to_windows(raw, windows.get(sym, []))
            clipped += n0 - len(raw)
        s, rep = qc.check(raw)
        d = rep.as_dict()
        if len(rep.extreme_moves) > max_extreme:
            excluded.append(sym)
            d["excluded"] = f"{len(rep.extreme_moves)} extreme moves > {max_extreme}"
        elif len(s):
            series[sym] = s
        if not rep.clean:
            reports.append(d)
    n_split = sum(len(r["split_repairs"]) for r in reports)
    n_ext = sum(len(r["extreme_moves"]) for r in reports)
    if windows is not None:
        log(f"clip: {clipped} bars outside the S&P 500 membership windows removed (ticker-reuse guard)")
    log(f"qc: {len(series)} symbols loaded; {n_split} split repairs, {n_ext} extreme moves flagged, "
        f"{sum(r['dropped_rows'] for r in reports)} bad rows dropped, {len(excluded)} symbols excluded "
        f"({', '.join(excluded[:12])}{'...' if len(excluded) > 12 else ''})")
    return series, reports


def split_at_gaps(series: dict, grid: np.ndarray, max_gap: int) -> dict:
    """A series with a hole of more than `max_gap` grid bars becomes separate instruments ("SYM",
    "SYM~2", ...) instead of being forward-filled across the hole (e.g. two separate index
    memberships, or a trading suspension)."""
    out = {}
    for sym, x in series.items():
        idx = np.searchsorted(grid, x.time)
        cut = np.flatnonzero(np.diff(idx) > max_gap + 1) + 1
        for k, seg in enumerate(np.split(np.arange(len(x)), cut)):
            if len(seg):
                out[sym if k == 0 else f"{sym}~{k + 1}"] = x.subset(seg)
    return out


def build_panel(series: dict, *, start: str, end: str | None = None, top: int | None = None, lookback: int = 60,
                min_obs: int = 40, min_price: float = 5.0, periods_per_year: float = 252.0, name: str = "",
                source: str = "", equity_calendar: bool = True, max_gap: int = 10, extra_attrs: dict | None = None,
                log=print) -> tuple[Panel, dict]:
    t0, t1 = _ts(start), (_ts(end) if end else np.iinfo(np.int64).max)
    allt = np.concatenate([x.time for x in series.values()])
    grid, counts = np.unique(allt[(allt >= t0) & (allt < t1)], return_counts=True)
    if equity_calendar:
        keep = counts >= max(1, 0.05 * len(series))
        grid = grid[keep]
    series = split_at_gaps({k: v.subset((v.time >= t0) & (v.time < t1)) for k, v in series.items()}, grid, max_gap)
    syms = sorted(series)
    T, C = len(grid), len(syms)

    raw_close = np.full((T, C), np.nan)
    volume = np.full((T, C), np.nan)
    adj_close = np.full((T, C), np.nan)
    adj_open = np.full((T, C), np.nan)
    for j, s in enumerate(syms):
        x = series[s]
        idx = np.searchsorted(grid, x.time)
        ok = (idx < T) & (grid[np.minimum(idx, T - 1)] == x.time)
        raw_close[idx[ok], j] = x.close[ok]
        volume[idx[ok], j] = x.volume[ok]
        adj_close[idx[ok], j] = x.adj_close[ok]
        adj_open[idx[ok], j] = x.adj_open[ok]
    observed = np.isfinite(adj_close) & np.isfinite(adj_open)

    if top:
        member, rebal = top_n_membership(raw_close, volume, grid, top, lookback, min_obs, min_price)
    else:
        member, rebal = observed.copy(), []
    keep = np.flatnonzero(member.any(axis=0) & observed.any(axis=0))
    A = len(keep)
    close = np.full((T, A), np.nan)
    opn = np.full((T, A), np.nan)
    vol = np.zeros((T, A))
    first = np.zeros(A, dtype=np.int64)
    last = np.zeros(A, dtype=np.int64)
    fills = 0
    for k, j in enumerate(keep):
        rows = np.flatnonzero(observed[:, j])
        f, l = rows[0], rows[-1]
        first[k], last[k] = f, l
        seg_c, seg_o = adj_close[f:l + 1, j].copy(), adj_open[f:l + 1, j].copy()
        miss = ~observed[f:l + 1, j]
        fills += int(miss.sum())
        if miss.any():  # forward-fill: the gap bar repeats the last close as open and close (zero return)
            idx = np.where(~miss, np.arange(len(seg_c)), 0)
            np.maximum.accumulate(idx, out=idx)
            seg_c[miss] = seg_c[idx[miss]]
            seg_o[miss] = seg_c[idx[miss]]
        close[f:l + 1, k], opn[f:l + 1, k] = seg_c, seg_o
        vol[:, k] = np.nan_to_num(volume[:, j])
    mask = (member[:, keep] & observed[:, keep]).astype(np.uint8)

    attrs = dict(name=name, source=source, periods_per_year=float(periods_per_year), created=_iso(datetime.now().timestamp()),
                 generator=json.dumps(dict(builder="hpcta.data.build", start=start, end=end, top=top, lookback=lookback,
                                           min_obs=min_obs, min_price=min_price, equity_calendar=equity_calendar,
                                           max_gap=max_gap)),
                 forward_filled_bars=fills, candidate_symbols=C, **(extra_attrs or {}))
    panel = Panel(close=close, open=opn, volume=vol, mask=mask, first=first, last=last,
                  symbols=[syms[j] for j in keep], time=grid, attrs=attrs)
    members = mask.sum(axis=1)
    info = dict(T=T, A=A, candidates=C, first=_iso(grid[0]), last=_iso(grid[-1]), forward_filled_bars=fills,
                members_min=int(members[members > 0].min()) if members.any() else 0, members_max=int(members.max()),
                rebalances=rebal)
    log(f"panel {name}: T={T} A={A} (of {C} candidates) {info['first']} -> {info['last']}, members per bar "
        f"{info['members_min']}–{info['members_max']}, {fills} forward-filled bars")
    return panel, info
