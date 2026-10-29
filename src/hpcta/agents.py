"""Selection agents, evaluated walk-forward on a sweep's portfolio returns (VISION D7, Phase 5).

The sweep gives every variant's portfolio return series M[V, T]. An agent decides, at rebalance bars
t_k = start + k·step, how to weight the variants for the next `step` bars, using only returns up to
t_k − embargo. Its out-of-sample (OOS) return is the weighted sum over the test bars. Agents:

* ``best``    L0: all weight on the trailing-window best Sharpe (what PBO judges);
* ``topk``    L1: equal weight on the trailing top-k;
* ``equal``   L1 benchmark: 1/V on every variant (no selection at all);
* ``hedge``   L2: Hedge / multiplicative weights over variants, updated every bar with the realised
              returns, w_v ∝ exp(η · Σ r_v) (regret-bounded online learning; η scaled by the typical
              per-bar return size so one value works for daily and hourly data).

Switching costs: each variant's own trading costs are already in M; the agent's re-weighting is charged
`switch_cost` (default 5 bp) per unit of L1 weight change, i.e. as if the switched capital were fully
closed and reopened (conservative). Hedge re-weights every bar and pays every bar. Weights apply to whole
variant portfolios, held at constant proportions between rebalances.

Every configuration (agent × parameter) is a trial, so the comparison itself is checked for overfitting:
the Deflated Sharpe uses the number of configurations, and CSCV/PBO is run across the configurations'
OOS series ("is picking the best agent overfit?").
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .cscv import cscv_series
from .metrics import deflated_sharpe, max_drawdown, sharpe, sharpe_diff_bootstrap


@dataclass
class WalkForward:
    lookback: int = 504   # training window (bars)
    step: int = 63        # test window / rebalance interval (bars)
    embargo: int = 5      # bars dropped between training and decision (leakage guard)
    switch_cost: float = 5e-4  # charged per unit of L1 weight change (fraction of capital)

    def decisions(self, T: int, first: int = 0) -> list[int]:
        start = first + self.lookback + self.embargo
        return list(range(start, T - 1, self.step))


@dataclass
class AgentResult:
    name: str
    oos: np.ndarray                     # [T] OOS returns, NaN before the first test bar
    weights_turnover: float             # mean L1 change of the weights per rebalance
    chosen_is_sharpe: float = np.nan    # mean trailing Sharpe of what was chosen (L0/L1), per bar
    extra: dict = field(default_factory=dict)


def _trailing_sharpe(M: np.ndarray, lo: int, hi: int) -> np.ndarray:
    X = M[:, lo:hi]
    sd = X.std(axis=1, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sd > 0, X.mean(axis=1) / sd, -np.inf)


def _apply(M: np.ndarray, wf: WalkForward, weigh, first: int = 0) -> tuple[np.ndarray, float, float]:
    V, T = M.shape
    oos = np.full(T, np.nan)
    prev = None
    turn, n, is_sr = 0.0, 0, []
    dec = wf.decisions(T, first)
    for k, t in enumerate(dec):
        hi = t - wf.embargo + 1
        lo = max(first, hi - wf.lookback)
        s = _trailing_sharpe(M, lo, hi)
        w = weigh(s)
        end = dec[k + 1] if k + 1 < len(dec) else T - 1
        oos[t + 1:end + 1] = w @ M[:, t + 1:end + 1]
        if prev is not None:
            oos[t + 1] -= wf.switch_cost * float(np.abs(w - prev).sum())
        sel = (w > 0) & np.isfinite(s)  # variants that never trade have no Sharpe
        if sel.any():
            is_sr.append(float(np.average(s[sel], weights=w[sel])))
        if prev is not None:
            turn += float(np.abs(w - prev).sum())
            n += 1
        prev = w
    return oos, turn / max(n, 1), float(np.mean(is_sr)) if is_sr else np.nan


def best(M, wf, first=0) -> AgentResult:
    def weigh(s):
        w = np.zeros(len(s))
        w[int(np.argmax(s))] = 1.0
        return w
    oos, turn, isr = _apply(M, wf, weigh, first)
    return AgentResult("best", oos, turn, isr)


def topk(M, wf, k: int, first=0) -> AgentResult:
    def weigh(s):
        w = np.zeros(len(s))
        idx = np.argsort(-s, kind="stable")[:k]
        w[idx] = 1.0 / len(idx)
        return w
    oos, turn, isr = _apply(M, wf, weigh, first)
    return AgentResult(f"top{k}", oos, turn, isr, dict(k=k))


def equal(M, wf, first=0) -> AgentResult:
    oos, turn, isr = _apply(M, wf, lambda s: np.full(len(s), 1.0 / len(s)), first)
    return AgentResult("equal", oos, turn, isr)


def hedge(M, wf, eta: float, first=0) -> AgentResult:
    """Multiplicative weights, updated every bar after its returns are known (so the weights used at
    bar t depend on returns up to t−1−embargo). eta is in units of 1 / (typical |per-bar return|):
    the textbook rate sqrt(8 ln N / T) for gains scaled to [0, 1] (about 10 typical returns wide)
    is eta ≈ 0.01 for N ≈ 10^3 variants and T ≈ 7·10^3 bars, so the default grid is 1/3×, 1×, 3× that."""
    V, T = M.shape
    dec = wf.decisions(T, first)
    oos = np.full(T, np.nan)
    if not dec:
        return AgentResult(f"hedge{eta:g}", oos, 0.0, extra=dict(eta=eta))
    t0 = dec[0]
    train = M[:, first:max(first, t0 - wf.embargo + 1)]  # the first training window only (no look-ahead)
    nz = np.abs(train[train != 0])
    scale = float(np.median(nz)) if nz.size else 1e-3
    e = eta / scale
    cum = train.sum(axis=1)  # warm-up on the first training window
    turn, prev = 0.0, None
    for t in range(t0 + 1, T):
        lw = e * cum
        w = np.exp(lw - lw.max())
        w /= w.sum()
        oos[t] = w @ M[:, t]
        if prev is not None:
            dw = float(np.abs(w - prev).sum())
            oos[t] -= wf.switch_cost * dw
            turn += dw
        prev = w
        j = t - wf.embargo  # the newest return the agent may use for bar t+1
        if j >= first:
            cum += M[:, j]
    return AgentResult(f"hedge{eta:g}", oos, turn / max(T - t0 - 2, 1) * wf.step, extra=dict(eta=eta))


def evaluate(M: np.ndarray, periods_per_year: float, wf: WalkForward, *, ks=(5, 20, 50), etas=(0.003, 0.01, 0.03),
             blocks: int = 16, first: int = 0, benchmark: np.ndarray | None = None, boot_block: int = 0,
             n_boot: int = 2000) -> dict:
    """Run every agent configuration; score OOS performance, DSR and the PBO across configurations.
    `benchmark` (e.g. buy-and-hold of the universe, [T]) is scored on the same OOS bars but is not a
    trial: it enters neither the DSR's N nor the PBO.

    Every agent's OOS Sharpe is also tested against equal weight ("does selecting help?") and the
    benchmark with a paired block bootstrap (`boot_block` bars, default a month of days or a week of
    hours); differences and intervals are annualised."""
    agents = [best(M, wf, first), equal(M, wf, first)]
    agents += [topk(M, wf, k, first) for k in ks if k < M.shape[0]]
    agents += [hedge(M, wf, eta, first) for eta in etas]
    start = wf.decisions(M.shape[1], first)[0] + 1
    O = np.vstack([a.oos[start:] for a in agents])
    sr_pp = sharpe(O, 1.0)
    var_sr = float(np.var(sr_pp, ddof=1)) if len(agents) > 1 else 0.0
    rows = []
    for a, r, s in zip(agents, O, sr_pp):
        dsr = deflated_sharpe(r, len(agents), var_sr)["dsr"]
        rows.append(dict(agent=a.name, oos_sharpe=float(s * np.sqrt(periods_per_year)),
                         oos_total_return=float(np.prod(1 + r) - 1), oos_max_drawdown=float(max_drawdown(r)),
                         dsr=float(dsr), chosen_is_sharpe=float(a.chosen_is_sharpe * np.sqrt(periods_per_year)),
                         turnover_per_rebalance=a.weights_turnover, **a.extra))
    pbo = cscv_series(O, blocks).pbo if O.shape[1] >= 2 * blocks else float("nan")
    out = dict(walk_forward=dict(lookback=wf.lookback, step=wf.step, embargo=wf.embargo, switch_cost=wf.switch_cost,
                                 first_test_bar=int(start),
                                 test_bars=int(O.shape[1])),
               periods_per_year=periods_per_year, n_variants=int(M.shape[0]), agents=rows,
               pbo_across_agents=pbo, oos=O)
    if benchmark is not None:
        b = np.asarray(benchmark, dtype=np.float64)[start:]
        out["benchmark"] = dict(agent="buy_hold", oos_sharpe=float(sharpe(b[None, :], 1.0)[0] * np.sqrt(periods_per_year)),
                                oos_total_return=float(np.prod(1 + b) - 1), oos_max_drawdown=float(max_drawdown(b)))
        out["benchmark_oos"] = b
    # paired block bootstrap of Sharpe differences: every agent vs equal weight and vs the benchmark
    L = boot_block or (21 if periods_per_year <= 400 else 168)
    X = O if benchmark is None else np.vstack([O, out["benchmark_oos"]])
    names = [a.name for a in agents]
    refs = [("vs_equal", names.index("equal"))] + ([("vs_buy_hold", len(agents))] if benchmark is not None else [])
    ann = float(np.sqrt(periods_per_year))
    for key, j in refs:
        tests = sharpe_diff_bootstrap(X, [(i, j) for i in range(len(agents))], L, n_boot)
        for row, t in zip(rows, tests):
            row[key] = dict(diff=t["diff"] * ann, ci_lo=t["ci_lo"] * ann, ci_hi=t["ci_hi"] * ann, p=t["p"])
    out["bootstrap"] = dict(block=L, n_boot=n_boot, method="paired circular block bootstrap, centred, two-sided")
    return out
