"""Performance metrics (ENGINE.md §8) and the Deflated Sharpe Ratio."""

from __future__ import annotations

import math

import numpy as np

EULER_GAMMA = 0.5772156649015329


def sharpe(r: np.ndarray, periods_per_year: float = 1.0, axis: int = -1) -> np.ndarray:
    sd = r.std(axis=axis, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sd > 0, r.mean(axis=axis) / sd, 0.0) * math.sqrt(periods_per_year)


def total_return(r: np.ndarray, axis: int = -1) -> np.ndarray:
    return np.prod(1.0 + r, axis=axis) - 1.0


def max_drawdown(r: np.ndarray) -> np.ndarray:
    """Max drawdown of the compounded equity along the last axis (positive number)."""
    eq = np.cumprod(1.0 + r, axis=-1)
    peak = np.maximum.accumulate(eq, axis=-1)
    return np.max(1.0 - eq / peak, axis=-1)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Inverse normal CDF (Acklam's rational approximation refined by one Newton step)."""
    if not 0.0 < p < 1.0:
        raise ValueError("p must be in (0, 1)")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02,
         -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01,
         -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00,
         4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    lo = 0.02425
    if p < lo:
        q = math.sqrt(-2 * math.log(p))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    elif p <= 1 - lo:
        q = p - 0.5
        rr = q * q
        x = (((((a[0] * rr + a[1]) * rr + a[2]) * rr + a[3]) * rr + a[4]) * rr + a[5]) * q / \
            (((((b[0] * rr + b[1]) * rr + b[2]) * rr + b[3]) * rr + b[4]) * rr + 1)
    else:
        q = math.sqrt(-2 * math.log(1 - p))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    e = _norm_cdf(x) - p
    return x - e * math.sqrt(2 * math.pi) * math.exp(x * x / 2)


def expected_max_sharpe(n_trials: float, var_sr: float) -> float:
    """SR0: expected maximum of n_trials per-period Sharpes under the null (Bailey & López de Prado 2014)."""
    if n_trials < 2:
        return 0.0
    g = EULER_GAMMA
    return math.sqrt(var_sr) * ((1 - g) * _norm_ppf(1 - 1 / n_trials) + g * _norm_ppf(1 - 1 / (n_trials * math.e)))


def deflated_sharpe(r: np.ndarray, n_trials: float, var_sr: float) -> dict:
    """DSR of a per-period return series, given the number of independent trials and the
    variance of the trials' per-period Sharpe ratios."""
    r = np.asarray(r, dtype=np.float64)
    T = len(r)
    sd = r.std(ddof=1)
    sr = float(r.mean() / sd) if sd > 0 else 0.0
    z = (r - r.mean()) / (r.std(ddof=0) or 1.0)
    skew = float(np.mean(z**3))
    kurt = float(np.mean(z**4))  # non-excess
    sr0 = expected_max_sharpe(n_trials, var_sr)
    den = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr
    dsr = _norm_cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(den)) if den > 0 else float("nan")
    return dict(sr=sr, sr0=sr0, skew=skew, kurtosis=kurt, T=T, n_trials=n_trials, dsr=dsr)


def sharpe_diff_bootstrap(X: np.ndarray, pairs: list[tuple[int, int]], block: int, n_boot: int = 2000,
                          seed: int = 0) -> list[dict]:
    """Paired circular block bootstrap of Sharpe ratio differences (per bar; annualise outside).

    X is [m, n] (m return series on the same n bars). For every pair (i, j) it returns the observed
    difference d = SR_i - SR_j, a 95% percentile interval and a two-sided p-value for d = 0 from the
    centred bootstrap distribution, P(|d* - d| >= |d|). All series are resampled with the same block
    starts, which keeps their cross-correlation; blocks of `block` bars keep autocorrelation and
    volatility clustering (Politis and Romano 1992; Ledoit and Wolf 2008 use the same idea).
    Block sums come from circular prefix sums, so a resample costs O(m * n / block)."""
    X = np.asarray(X, dtype=np.float64)
    m, n = X.shape
    L = max(1, min(block, n))
    k = -(-n // L)  # blocks per resample (k * L >= n bars)
    Xe = np.concatenate([X, X[:, :L - 1]], axis=1)
    c1 = np.concatenate([np.zeros((m, 1)), np.cumsum(Xe, axis=1)], axis=1)
    c2 = np.concatenate([np.zeros((m, 1)), np.cumsum(Xe * Xe, axis=1)], axis=1)
    s1 = c1[:, L:L + n] - c1[:, :n]  # [m, n]: sum of the block starting at every bar
    s2 = c2[:, L:L + n] - c2[:, :n]
    starts = np.random.default_rng(seed).integers(0, n, size=(n_boot, k))
    N = k * L
    mu = s1[:, starts].sum(axis=2) / N  # [m, n_boot]
    var = (s2[:, starts].sum(axis=2) / N - mu * mu) * N / (N - 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        sr_b = np.where(var > 0, mu / np.sqrt(np.maximum(var, 0.0)), 0.0)
    sr = sharpe(X)
    out = []
    for i, j in pairs:
        d = float(sr[i] - sr[j])
        db = sr_b[i] - sr_b[j]
        lo, hi = np.quantile(db, [0.025, 0.975])
        p = float(np.mean(np.abs(db - d) >= abs(d))) if d != 0 else 1.0
        out.append(dict(diff=d, ci_lo=float(lo), ci_hi=float(hi), p=p))
    return out
