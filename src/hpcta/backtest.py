"""Reference sweep: positions, returns, portfolio aggregation and block statistics (ENGINE.md §5–6)."""

from __future__ import annotations

import time

import numpy as np

from .io import Panel, Results, VariantTable
from .strategies import LONG_ONLY, target_states

EXEC_MODES = ("next_open", "next_close")


def execution_returns(panel: Panel, exec_mode: str) -> np.ndarray:
    """x[t, a] = P[t]/P[t-1] - 1 for first < t <= last, else 0."""
    if exec_mode not in EXEC_MODES:
        raise ValueError(f"exec must be one of {EXEC_MODES}")
    P = panel.open if exec_mode == "next_open" else panel.close
    x = np.zeros_like(P)
    t = np.arange(1, panel.T)[:, None]
    alive = (t > panel.first[None, :]) & (t <= panel.last[None, :])
    with np.errstate(invalid="ignore"):
        x[1:] = np.where(alive, P[1:] / P[:-1] - 1.0, 0.0)
    return x


def held_positions(q: np.ndarray, mode: int, mask: np.ndarray, last: np.ndarray) -> np.ndarray:
    w = q.astype(np.float64)
    if mode == LONG_ONLY:
        w = np.maximum(w, 0.0)
    t = np.arange(q.shape[0])[:, None]
    w[(mask == 0) | (t >= last[None, :])] = 0.0
    return w


def strategy_returns(w: np.ndarray, x: np.ndarray, cost: float, borrow: float) -> np.ndarray:
    """r[t] = w[t-2]·x[t] - cost·|w[t-2] - w[t-3]| - borrow·max(-w[t-2], 0)."""
    w2 = np.zeros_like(w)
    w3 = np.zeros_like(w)
    w2[2:] = w[:-2]
    w3[3:] = w[:-3]
    return w2 * x - cost * np.abs(w2 - w3) - borrow * np.maximum(-w2, 0.0)


def buy_and_hold(panel: Panel, *, exec_mode: str = "next_open", cost_bps: float = 5.0) -> np.ndarray:
    """The benchmark: long every member of the universe, with the strategies' lag, entry/exit costs and
    portfolio denominator, i.e. the equal-weight market a variant that is always long would earn."""
    x = execution_returns(panel, exec_mode)
    w = held_positions(np.ones(panel.close.shape, dtype=np.int8), LONG_ONLY, panel.mask, panel.last)
    r = strategy_returns(w, x, cost_bps * 1e-4, 0.0)
    U = panel.mask.sum(axis=1).astype(np.float64)
    denom = np.ones(panel.T)
    denom[2:] = np.maximum(1.0, U[:-2])
    return r.sum(axis=1) / denom


def block_edges(T: int, S: int) -> np.ndarray:
    if S < 2 or S % 2:
        raise ValueError("S must be an even number >= 2")
    b = T // S
    if b < 1:
        raise ValueError("fewer bars than blocks")
    offset = T - S * b
    return offset + b * np.arange(S + 1)


def alive_counts(panel: Panel, edges: np.ndarray) -> np.ndarray:
    """Bars per block where an asset can carry returns: first+1 <= t <= min(last+2, T-1)."""
    t = np.arange(panel.T)[:, None]
    alive = (t >= panel.first[None, :] + 1) & (t <= np.minimum(panel.last + 2, panel.T - 1)[None, :])
    S = len(edges) - 1
    return np.stack([alive[edges[s]:edges[s + 1]].sum(axis=0) for s in range(S)], axis=1).astype(np.int64)


def run_reference(panel: Panel, variants: VariantTable, *, exec_mode: str = "next_open",
                  cost_bps: float = 5.0, borrow_bps_annual: float = 25.0, n_blocks: int = 16,
                  debug: bool = False, progress=None) -> Results:
    T, A, V = panel.T, panel.A, len(variants)
    cost = cost_bps * 1e-4
    borrow = borrow_bps_annual * 1e-4 / panel.periods_per_year
    edges = block_edges(T, n_blocks)
    S = n_blocks

    t0 = time.perf_counter()
    x = execution_returns(panel, exec_mode)
    U = panel.mask.sum(axis=1).astype(np.float64)
    denom = np.ones(T)
    denom[2:] = np.maximum(1.0, U[:-2])

    R = np.zeros((V, T))
    bsum = np.zeros((V, A, S))
    bsq = np.zeros((V, A, S))
    pos_dbg = np.zeros((V, T, A), dtype=np.int8) if debug else None
    ret_dbg = np.zeros((V, T, A)) if debug else None
    t_signal = 0.0

    for v in range(V):
        ts = time.perf_counter()
        q = target_states(int(variants.family[v]), variants.params[v], panel.close, panel.first, panel.last)
        t_signal += time.perf_counter() - ts
        w = held_positions(q, int(variants.mode[v]), panel.mask, panel.last)
        r = strategy_returns(w, x, cost, borrow)
        R[v] = r.sum(axis=1) / denom
        for s in range(S):
            rs = r[edges[s]:edges[s + 1]]
            bsum[v, :, s] = rs.sum(axis=0)
            bsq[v, :, s] = (rs * rs).sum(axis=0)
        if debug:
            pos_dbg[v] = w.astype(np.int8)
            ret_dbg[v] = r
        if progress:
            progress(v + 1, V)

    total = time.perf_counter() - t0
    meta = dict(exec=exec_mode, cost_bps=cost_bps, borrow_bps_annual=borrow_bps_annual,
                n_blocks=S, T=T, A=A, V=V, backtests=V * A,
                timings=dict(total_s=total, signals_s=t_signal, other_s=total - t_signal),
                backtests_per_s=V * A / total if total > 0 else None,
                bar_updates_per_s=V * A * T / total if total > 0 else None)
    return Results(portfolio_returns=R, block_sum=bsum, block_sumsq=bsq,
                   block_count=alive_counts(panel, edges), block_edges=edges, variants=variants,
                   metadata=meta, positions=pos_dbg, returns=ret_dbg)
