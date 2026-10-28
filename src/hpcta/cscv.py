"""Combinatorially Symmetric Cross-Validation and PBO (ENGINE.md §7).

Bailey, Borwein, López de Prado & Zhu (2017), "The Probability of Backtest Overfitting",
J. Computational Finance 20(4).

`cscv_from_stats` works on per-block sufficient statistics (n, Σr, Σr²), so each split costs
O(N·S) instead of O(N·T). This is the formulation the C++/MPI engine distributes.
`cscv_bruteforce` recomputes everything from the raw return matrix and serves as an independent check.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np

from .backtest import block_edges


@dataclass
class CSCVResult:
    pbo: float
    lambdas: np.ndarray  # [n_splits]
    best: np.ndarray  # IS-best strategy per split
    sr_is: np.ndarray  # IS Sharpe of the IS-best
    sr_oos: np.ndarray  # OOS Sharpe of the IS-best
    n_strategies: int
    n_blocks: int

    @property
    def n_splits(self) -> int:
        return len(self.lambdas)

    @property
    def prob_oos_loss(self) -> float:
        return float(np.mean(self.sr_oos < 0))

    @property
    def degradation_slope(self) -> float:
        """OLS slope of SR_OOS on SR_IS across splits (negative means overfitting)."""
        if np.ptp(self.sr_is) == 0:
            return float("nan")
        return float(np.polyfit(self.sr_is, self.sr_oos, 1)[0])

    def summary(self) -> dict:
        return dict(pbo=self.pbo, n_splits=self.n_splits, n_strategies=self.n_strategies,
                    n_blocks=self.n_blocks, prob_oos_loss=self.prob_oos_loss,
                    degradation_slope=self.degradation_slope,
                    median_sr_is=float(np.median(self.sr_is)), median_sr_oos=float(np.median(self.sr_oos)),
                    median_lambda=float(np.median(self.lambdas)))


def sharpe_from_stats(n, s1, s2) -> np.ndarray:
    n = np.asarray(n, dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = s1 / n
        var = (s2 - n * mu * mu) / (n - 1.0)
        return np.where((n >= 2) & (var > 0), mu / np.sqrt(var), 0.0)


def _colsum(X: np.ndarray, cols) -> np.ndarray:
    """Σ over the given columns, left to right from 0.0 (ENGINE.md §7 summation order).

    Not ``X[:, cols].sum(1)``: NumPy's reduction order changes between versions (pairwise vs
    sequential), and the C++/MPI engines must be able to match the reference bit for bit.
    """
    acc = np.zeros(X.shape[0])
    for c in cols:
        acc = acc + X[:, c]
    return acc


def splits(S: int):
    return combinations(range(S), S // 2)


def _relative_rank(oos: np.ndarray, best: int) -> float:
    o = oos[best]
    less = np.count_nonzero(oos < o)
    ties = np.count_nonzero(oos == o) - 1
    return (1.0 + less + 0.5 * ties) / (len(oos) + 1.0)


def cscv_from_stats(n: np.ndarray, s1: np.ndarray, s2: np.ndarray) -> CSCVResult:
    """n, s1, s2: [N, S] per-strategy, per-block count / Σr / Σr²."""
    N, S = s1.shape
    n = np.broadcast_to(n, (N, S)).astype(np.float64)
    tot_n, tot_1, tot_2 = (_colsum(X, range(S)) for X in (n, s1, s2))
    lams, bests, sr_is_b, sr_oos_b = [], [], [], []
    for J in splits(S):
        J = list(J)
        n_is, a_is, b_is = _colsum(n, J), _colsum(s1, J), _colsum(s2, J)
        sr_is = sharpe_from_stats(n_is, a_is, b_is)
        sr_oos = sharpe_from_stats(tot_n - n_is, tot_1 - a_is, tot_2 - b_is)
        best = int(np.argmax(sr_is))  # first maximum = lowest index (matches MPI_MAXLOC)
        w = _relative_rank(sr_oos, best)
        lams.append(np.log(w / (1.0 - w)))
        bests.append(best)
        sr_is_b.append(sr_is[best])
        sr_oos_b.append(sr_oos[best])
    lams = np.array(lams)
    return CSCVResult(pbo=float(np.mean(lams <= 0)), lambdas=lams, best=np.array(bests),
                      sr_is=np.array(sr_is_b), sr_oos=np.array(sr_oos_b), n_strategies=N, n_blocks=S)


def block_stats_from_series(M: np.ndarray, S: int):
    """M: [N, T] return series → (n [S], Σr [N,S], Σr² [N,S]) using the ENGINE block convention."""
    edges = block_edges(M.shape[1], S)
    n = np.diff(edges).astype(np.float64)
    sq = M * M
    s1 = np.stack([_colsum(M, range(edges[s], edges[s + 1])) for s in range(S)], axis=1)
    s2 = np.stack([_colsum(sq, range(edges[s], edges[s + 1])) for s in range(S)], axis=1)
    return n, s1, s2


def cscv_series(M: np.ndarray, S: int) -> CSCVResult:
    n, s1, s2 = block_stats_from_series(M, S)
    return cscv_from_stats(n[None, :], s1, s2)


def cscv_bruteforce(M: np.ndarray, S: int) -> CSCVResult:
    """Independent check: Sharpe from concatenated raw returns for each split."""
    N, T = M.shape
    edges = block_edges(T, S)
    blocks = [M[:, edges[s]:edges[s + 1]] for s in range(S)]
    lams, bests, a, b = [], [], [], []

    def sr(X):
        sd = X.std(axis=1, ddof=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(sd > 0, X.mean(axis=1) / sd, 0.0)

    for J in splits(S):
        Jc = [s for s in range(S) if s not in J]
        sr_is = sr(np.concatenate([blocks[s] for s in J], axis=1))
        sr_oos = sr(np.concatenate([blocks[s] for s in Jc], axis=1))
        best = int(np.argmax(sr_is))
        w = _relative_rank(sr_oos, best)
        lams.append(np.log(w / (1.0 - w)))
        bests.append(best)
        a.append(sr_is[best])
        b.append(sr_oos[best])
    lams = np.array(lams)
    return CSCVResult(pbo=float(np.mean(lams <= 0)), lambdas=lams, best=np.array(bests),
                      sr_is=np.array(a), sr_oos=np.array(b), n_strategies=N, n_blocks=S)


def asset_level_stats(block_count: np.ndarray, block_sum: np.ndarray, block_sumsq: np.ndarray):
    """Flatten [V, A, S] backtest stats to N = V·A strategies."""
    V, A, S = block_sum.shape
    n = np.broadcast_to(block_count[None, :, :], (V, A, S)).reshape(V * A, S)
    return n, block_sum.reshape(V * A, S), block_sumsq.reshape(V * A, S)
