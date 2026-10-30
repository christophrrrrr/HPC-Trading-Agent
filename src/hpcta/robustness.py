"""Robustness checks for the overfitting statistics (report §9 and appendix).

- `membership_fraction` / asset-level PBO restricted to well-sampled strategies: an asset that is a
  universe member for only a few bars of a block has a Sharpe estimated from a handful of returns, and
  the in-sample maximum over 595k such estimates picks the noisiest one.
- `pbo_bootstrap`: the sampling spread of the PBO (time-block bootstrap of the strategies' returns,
  the same blocks for all strategies so their correlation is kept) and its value under a no-skill null
  (the same bootstrap of returns demeaned per strategy: every strategy's population mean is zero, but
  sample means still vary, so the IS and OOS halves stay independent).
- `dsr_table`: the Deflated Sharpe Ratio under alternative numbers of trials (all variants, the
  average-correlation estimate N̂ = ρ̄ + (1 − ρ̄)M of Bailey & López de Prado 2014, the participation
  ratio of the correlation spectrum) and alternative trial variances (cross-sectional, null 1/T).
- `reality_check`: White's (2000) Reality Check and Hansen's (2005) SPA test of "the best of M
  strategies beats the benchmark", with a circular block bootstrap.
"""

from __future__ import annotations

import math

import numpy as np

from .backtest import block_edges
from .cscv import cscv_series, splits
from .metrics import deflated_sharpe, expected_max_sharpe, sharpe


def membership_fraction(mask: np.ndarray, edges: np.ndarray) -> np.ndarray:
    """[A, S] share of each block's bars in which the asset is a universe member."""
    S = len(edges) - 1
    cnt = np.stack([mask[edges[s]:edges[s + 1]].sum(axis=0) for s in range(S)], axis=1)
    return cnt / np.diff(edges)[None, :]


def oos_member_share(best: np.ndarray, member_counts: np.ndarray, n_assets: int, S: int) -> np.ndarray:
    """For each split, the OOS member bars of the IS-best (variant·A + asset) strategy's asset."""
    out = np.empty(len(best))
    tot = member_counts.sum(axis=1)
    for i, J in enumerate(splits(S)):
        a = int(best[i]) % n_assets
        out[i] = tot[a] - member_counts[a, list(J)].sum()
    return out


def _circular_block_index(n: int, block: int, rng: np.random.Generator) -> np.ndarray:
    k = -(-n // block)
    starts = rng.integers(0, n, size=k)
    return ((starts[:, None] + np.arange(block)[None, :]) % n).ravel()[:n]


def pbo_bootstrap(M: np.ndarray, S: int, block: int, n_boot: int = 50, seed: int = 0) -> dict:
    """PBO of [N, T] strategy returns under a circular block bootstrap of time, raw and demeaned."""
    rng = np.random.default_rng(seed)
    Md = M - M.mean(axis=1, keepdims=True)
    raw, null = [], []
    for _ in range(n_boot):
        idx = _circular_block_index(M.shape[1], block, rng)
        raw.append(cscv_series(M[:, idx], S).pbo)
        null.append(cscv_series(Md[:, idx], S).pbo)

    def q(x):
        x = np.asarray(x)
        return dict(mean=float(x.mean()), sd=float(x.std(ddof=1)), q05=float(np.quantile(x, 0.05)),
                    q95=float(np.quantile(x, 0.95)))

    return dict(block=block, n_boot=n_boot, observed=cscv_series(M, S).pbo, bootstrap=q(raw), null=q(null))


def effective_trials(M: np.ndarray) -> dict:
    C = np.corrcoef(M)
    C = np.nan_to_num(C)
    m = len(C)
    rho = float((C.sum() - np.trace(C)) / (m * (m - 1)))
    ev = np.clip(np.linalg.eigvalsh(C), 0, None)
    return dict(M=m, mean_corr=rho, n_hat=rho + (1 - rho) * m, participation_ratio=float(ev.sum() ** 2 / (ev ** 2).sum()))


def dsr_table(M: np.ndarray, periods_per_year: float) -> dict:
    """DSR of the best variant (by full-sample Sharpe) for every (trials, trial variance) choice."""
    sr = sharpe(M, 1.0)
    best = int(np.argmax(sr))
    T = M.shape[1]
    eff = effective_trials(M)
    var_emp = float(np.var(sr, ddof=1))
    rows = []
    for n_name, n in (("all variants", eff["M"]), ("N_hat (avg corr)", eff["n_hat"]),
                      ("participation ratio", eff["participation_ratio"])):
        for v_name, v in (("cross-sectional", var_emp), ("null 1/T", 1.0 / T)):
            d = deflated_sharpe(M[best], n, v)
            rows.append(dict(trials=n_name, n_trials=float(n), variance=v_name, var_sr=v,
                             sr0_annual=expected_max_sharpe(n, v) * math.sqrt(periods_per_year),
                             dsr=float(d["dsr"])))
    return dict(best=best, sharpe_annual=float(sr[best] * math.sqrt(periods_per_year)), effective=eff, rows=rows)


def reality_check(D: np.ndarray, block: int, n_boot: int = 2000, seed: int = 0) -> dict:
    """White's Reality Check and Hansen's SPA (consistent and lower p-values) for H0: no strategy beats
    the benchmark, max_k E[d_k] <= 0, where D is [K, n] per-bar performance differences
    (strategy − benchmark). Circular block bootstrap with a common index for all strategies."""
    K, n = D.shape
    dbar = D.mean(axis=1)
    rng = np.random.default_rng(seed)
    P = np.concatenate([np.zeros((K, 1)), np.cumsum(np.concatenate([D, D[:, :block]], axis=1), axis=1)], axis=1)
    nb = -(-n // block)
    boot = np.empty((n_boot, K))
    for b in range(n_boot):
        s = rng.integers(0, n, size=nb)
        tot = (P[:, s + block] - P[:, s]).sum(axis=1)
        # the last block is cut to n bars in total
        extra = nb * block - n
        if extra:
            last = s[-1]
            tot -= P[:, last + block] - P[:, last + block - extra]
        boot[b] = tot / n
    rn = math.sqrt(n)
    # Reality Check: non-studentised, recentred at the sample means
    v_rc = rn * dbar.max()
    rc_boot = (rn * (boot - dbar[None, :])).max(axis=1)
    # SPA: studentised by the bootstrap standard deviation, recentring rule of Hansen (2005)
    omega = rn * boot.std(axis=0, ddof=1)
    omega = np.where(omega > 0, omega, np.inf)
    t = rn * dbar / omega
    v_spa = max(0.0, float(t.max()))
    # bootstrap means recentred at g(d̄): d̄* − g(d̄) = (d̄* − d̄) + (d̄ − g(d̄)), with
    # g_c(x) = x·1{t ≥ −sqrt(2 log log n)} (consistent) and g_l(x) = max(x, 0) (lower)
    thr = -math.sqrt(2 * math.log(math.log(n)))
    shift_c = np.where(t >= thr, 0.0, dbar)
    shift_l = np.minimum(dbar, 0.0)
    z = rn * (boot - dbar[None, :]) / omega[None, :]
    spa_c = np.maximum(0.0, (z + rn * shift_c[None, :] / omega[None, :]).max(axis=1))
    spa_l = np.maximum(0.0, (z + rn * shift_l[None, :] / omega[None, :]).max(axis=1))
    return dict(K=K, n=n, block=block, n_boot=n_boot, best=int(np.argmax(dbar)), best_t=float(t.max()),
                rc_p=float(np.mean(rc_boot >= v_rc)), spa_c_p=float(np.mean(spa_c >= v_spa)),
                spa_l_p=float(np.mean(spa_l >= v_spa)), n_positive=int((dbar > 0).sum()))


def asset_level_filtered(results, mask: np.ndarray, fracs=(0.25, 0.5, 0.9)) -> list[dict]:
    """Asset-level CSCV over all (variant, asset) strategies and over strategies whose asset is a member
    in at least `frac` of every block's bars."""
    from .cscv import cscv_from_stats

    V, A, S = results.block_sum.shape
    edges = np.asarray(results.block_edges)
    frac = membership_fraction(mask, edges)
    mcount = frac * np.diff(edges)[None, :]
    out = []
    for f in (0.0, *fracs):
        keep_a = np.all(frac >= f, axis=1) if f > 0 else np.ones(A, dtype=bool)
        sub_a = np.flatnonzero(keep_a)
        if len(sub_a) < 2:  # e.g. a rotating crypto universe: no asset is a member in every block
            out.append(dict(min_member_frac=f, assets=int(len(sub_a)), strategies=int(V * len(sub_a)), pbo=None))
            continue
        n = np.broadcast_to(results.block_count[sub_a][None, :, :], (V, len(sub_a), S)).reshape(-1, S)
        s1 = results.block_sum[:, sub_a, :].reshape(-1, S)
        s2 = results.block_sumsq[:, sub_a, :].reshape(-1, S)
        r = cscv_from_stats(n, s1, s2)
        oos_bars = oos_member_share(r.best, mcount[sub_a], len(sub_a), S)
        row = dict(min_member_frac=f, assets=int(len(sub_a)), strategies=int(V * len(sub_a)), **r.summary())
        row["share_best_absent_oos"] = float(np.mean(oos_bars < 2))
        present = oos_bars >= 2
        row["pbo_best_present_oos"] = float(np.mean(r.lambdas[present] <= 0)) if present.any() else float("nan")
        out.append(row)
    return out


__all__ = ["membership_fraction", "pbo_bootstrap", "effective_trials", "dsr_table", "reality_check",
           "asset_level_filtered", "block_edges"]
