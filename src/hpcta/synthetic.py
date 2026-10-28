"""Seeded synthetic market generator with known ground truth (ENGINE.md §11).

Each asset belongs to one of three groups, so we know which strategies *should* work:
  * momentum       φ > 0  (trend-following should have a real edge)
  * mean-reverting φ < 0  (mean-reversion should have a real edge)
  * noise          φ = 0  (every apparent edge is overfitting)

    m_t = σ_m·g_t·ξ_t                           common market factor, g_t ∈ {1, κ} shared regime
    u_t = φ_a·u_{t-1} + σ_a·ε_t                 idiosyncratic AR(1) component
    r_t = μ_a + β_a·m_t + u_t                   log-return (t > first_a, else 0)
    log O_t = log C_{t-1} + b·r_t + ν·σ_a·η_t    (open correlated with the coming close)

The market factor makes assets correlated as in real equity markets; without it an equal-weight
portfolio diversifies away almost all risk and every long-only rule looks spectacular.

Some assets list late, some delist, and half of the delisted ones crash first ("bankruptcy").
All randomness comes from the counter-based RNG in `rng.py`, keyed by (seed, stream, asset, t).
The C++ generator must mirror this file exactly.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import numpy as np

from . import rng
from .io import Panel

# Uniform stream ids (< rng.NORMAL_BASE). The t coordinate selects sub-draws for per-asset params.
S_SIGMA, S_GROUP, S_PHI, S_FIRST, S_DELIST, S_BANKRUPT, S_P0, S_REGIME, S_BETA = 1, 2, 3, 4, 5, 6, 7, 8, 9
# Normal stream ids.
N_MU, N_EPS, N_ETA, N_VOL, N_MARKET = 1, 2, 3, 4, 5
# Asset coordinate reserved for market-wide draws.
MARKET_ID = 2**40

GROUP_NOISE, GROUP_MOMENTUM, GROUP_MEANREV = 0, 1, 2


@dataclass
class SyntheticParams:
    sigma_lo: float = 0.008  # idiosyncratic vol per bar
    sigma_hi: float = 0.025
    market_sigma: float = 0.01
    beta_lo: float = 0.5
    beta_hi: float = 1.5
    mu_mean: float = 0.0002
    mu_sd: float = 0.0003
    frac_momentum: float = 0.25
    frac_meanrev: float = 0.25
    phi_lo: float = 0.01
    phi_hi: float = 0.05
    p_enter_high: float = 0.01
    p_exit_high: float = 0.05
    kappa: float = 2.0
    frac_late: float = 0.2
    frac_delist: float = 0.15
    frac_bankrupt: float = 0.5
    min_life: int = 100
    crash_len: int = 60
    crash_drift: float = -0.03
    overnight_beta: float = 0.3
    overnight_noise: float = 0.2
    periods_per_year: float = 252.0
    bar_seconds: int = 86400
    start_time: int = 946857600  # 2000-01-03 00:00 UTC


def asset_parameters(n_assets: int, n_bars: int, seed: int, p: SyntheticParams) -> dict:
    """Per-asset parameters (all derived from t = 0/1 sub-draws of dedicated streams)."""
    a = np.arange(n_assets)
    T = n_bars
    sigma = p.sigma_lo + (p.sigma_hi - p.sigma_lo) * rng.uniform(seed, S_SIGMA, a, 0)
    mu = p.mu_mean + p.mu_sd * rng.normal(seed, N_MU, a, 0)

    g = rng.uniform(seed, S_GROUP, a, 0)
    group = np.where(g < p.frac_momentum, GROUP_MOMENTUM,
                     np.where(g < p.frac_momentum + p.frac_meanrev, GROUP_MEANREV, GROUP_NOISE))
    mag = p.phi_lo + (p.phi_hi - p.phi_lo) * rng.uniform(seed, S_PHI, a, 0)
    phi = np.where(group == GROUP_MOMENTUM, mag, np.where(group == GROUP_MEANREV, -mag, 0.0))

    half = T // 2
    late = rng.uniform(seed, S_FIRST, a, 0) < p.frac_late
    first = np.where(late, 1 + np.floor(rng.uniform(seed, S_FIRST, a, 1) * half), 0).astype(np.int64)
    delist = rng.uniform(seed, S_DELIST, a, 0) < p.frac_delist
    last_d = half + np.floor(rng.uniform(seed, S_DELIST, a, 1) * max(1, T - 1 - half))
    last = np.where(delist, last_d, T - 1).astype(np.int64)
    last = np.minimum(np.maximum(last, first + p.min_life), T - 1)
    bankrupt = delist & (rng.uniform(seed, S_BANKRUPT, a, 0) < p.frac_bankrupt) & (last < T - 1)
    p0 = 100.0 * np.exp(2.0 * rng.uniform(seed, S_P0, a, 0) - 1.0)
    beta = p.beta_lo + (p.beta_hi - p.beta_lo) * rng.uniform(seed, S_BETA, a, 0)
    return dict(sigma=sigma, mu=mu, group=group, phi=phi, first=first, last=last,
                bankrupt=bankrupt, p0=p0, beta=beta)


def generate(n_assets: int, n_bars: int, seed: int, params: SyntheticParams | None = None) -> Panel:
    p = params or SyntheticParams()
    A, T = n_assets, n_bars
    ap = asset_parameters(A, T, seed, p)
    a = np.arange(A)[None, :]
    t_all = np.arange(T)[:, None]

    eps = rng.normal(seed, N_EPS, a, t_all)  # [T, A]
    t_vec = np.arange(T)
    xi = rng.normal(seed, N_MARKET, MARKET_ID, t_vec)  # [T]
    u_regime = rng.uniform(seed, S_REGIME, MARKET_ID, t_vec)
    eta = rng.normal(seed, N_ETA, a, t_all)
    nvol = rng.normal(seed, N_VOL, a, t_all)

    first, last = ap["first"], ap["last"]
    crash_start = last - p.crash_len
    r = np.zeros((T, A))
    u_prev = np.zeros(A)
    high = False
    for t in range(T):
        high = (u_regime[t] >= p.p_exit_high) if high else (u_regime[t] < p.p_enter_high)
        m_t = p.market_sigma * (p.kappa if high else 1.0) * xi[t]
        u_t = ap["phi"] * u_prev + ap["sigma"] * eps[t]
        drift = ap["mu"] + np.where(ap["bankrupt"] & (t > crash_start), p.crash_drift, 0.0)
        listed = t > first
        r[t] = np.where(listed, drift + ap["beta"] * m_t + u_t, 0.0)
        u_prev = np.where(listed, u_t, 0.0)

    log_c = np.log(ap["p0"])[None, :] + np.cumsum(r, axis=0)
    log_c_prev = np.vstack([log_c[:1], log_c[:-1]])
    log_o = log_c_prev + p.overnight_beta * r + p.overnight_noise * ap["sigma"][None, :] * eta
    alive = (t_all >= first[None, :]) & (t_all <= last[None, :])
    close = np.where(alive, np.exp(log_c), np.nan)
    open_ = np.where(alive, np.exp(log_o), np.nan)
    volume = np.where(alive, np.exp(13.0 + 0.5 * nvol) * (1.0 + 5.0 * np.abs(r) / ap["sigma"][None, :]),
                      np.nan)

    generator = dict(model="factor-ar1-regime-v2", seed=seed, n_assets=A, n_bars=T, **asdict(p))
    return Panel(
        close=close, open=open_, volume=volume, mask=alive.astype(np.uint8),
        first=first, last=last, symbols=[f"SYN{i:05d}" for i in range(A)],
        time=p.start_time + np.arange(T, dtype=np.int64) * p.bar_seconds,
        attrs=dict(name=f"synthetic-A{A}-T{T}-s{seed}", source="synthetic",
                   periods_per_year=p.periods_per_year, generator=json.dumps(generator),
                   groups=json.dumps(ap["group"].tolist())),
    )
