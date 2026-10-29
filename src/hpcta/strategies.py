"""Reference strategy kernels (ENGINE.md §4).

Deliberately naive: every bar recomputes its window from scratch (O(L) per bar), looping over time
and vectorising across assets. This is both the correctness oracle and the "NumPy baseline" of
experiment E1. Optimised engines must reproduce these states exactly.
"""

from __future__ import annotations

import numpy as np

TSMOM, MA_CROSS, DONCHIAN, ZSCORE_MR, RSI_MR = 0, 1, 2, 3, 4

# Relative tie tolerance (ENGINE.md §5): an MA difference or a z-score standard deviation within
# TIE_EPS of the price level is rounding noise (flat or tick-quantised prices), not a signal.
TIE_EPS = 1e-10
FAMILY_NAMES = {TSMOM: "tsmom", MA_CROSS: "ma_cross", DONCHIAN: "donchian",
                ZSCORE_MR: "zscore_mr", RSI_MR: "rsi_mr"}
FAMILY_IDS = {v: k for k, v in FAMILY_NAMES.items()}
PARAM_NAMES = {TSMOM: ["L"], MA_CROSS: ["F", "S"], DONCHIAN: ["N"],
               ZSCORE_MR: ["L", "k_in", "k_out"], RSI_MR: ["N", "lo", "hi"]}

LONG_SHORT, LONG_ONLY = 0, 1
MODE_NAMES = {LONG_SHORT: "long_short", LONG_ONLY: "long_only"}
MODE_IDS = {v: k for k, v in MODE_NAMES.items()}


def warmup(family: int, p) -> int:
    if family == TSMOM:
        return int(p[0])
    if family == MA_CROSS:
        return int(p[1]) - 1
    if family == DONCHIAN:
        return int(p[0])
    if family == ZSCORE_MR:
        return int(p[0]) - 1
    if family == RSI_MR:
        return int(p[0])
    raise ValueError(f"unknown family {family}")


def describe(family: int, p, mode: int) -> str:
    names = PARAM_NAMES[family]
    args = ",".join(f"{n}={p[i]:g}" for i, n in enumerate(names))
    return f"{FAMILY_NAMES[family]}({args})/{MODE_NAMES[mode]}"


def target_states(family: int, p, close: np.ndarray, first: np.ndarray, last: np.ndarray) -> np.ndarray:
    """Target state q[t, a] ∈ {-1, 0, +1} for one variant over all assets."""
    T, A = close.shape
    q = np.zeros((T, A), dtype=np.int8)
    wu = warmup(family, p)
    state = np.zeros(A, dtype=np.int8)

    with np.errstate(invalid="ignore", divide="ignore"):
        for t in range(max(wu, 0), T):
            valid = ((t - first) >= wu) & (t <= last)
            c = close[t]

            if family == TSMOM:
                new = np.sign(c - close[t - int(p[0])])

            elif family == MA_CROSS:
                F, S = int(p[0]), int(p[1])
                fast = close[t - F + 1:t + 1].sum(axis=0) / F
                slow = close[t - S + 1:t + 1].sum(axis=0) / S
                d = fast - slow
                new = np.where(np.abs(d) <= TIE_EPS * np.abs(slow), 0, np.sign(d))

            elif family == DONCHIAN:
                N = int(p[0])
                window = close[t - N:t]
                hi, lo = window.max(axis=0), window.min(axis=0)
                new = np.where(c > hi, 1, np.where(c < lo, -1, state))

            elif family == ZSCORE_MR:
                L, k_in, k_out = int(p[0]), p[1], p[2]
                window = close[t - L + 1:t + 1]
                m = window.sum(axis=0) / L
                sd = np.sqrt(((window - m) ** 2).sum(axis=0) / L)
                z = np.where(sd > TIE_EPS * np.abs(m), (c - m) / sd, 0.0)
                from_flat = np.where(z > k_in, -1, np.where(z < -k_in, 1, 0))
                from_long = np.where(z > k_in, -1, np.where(z >= -k_out, 0, 1))
                from_short = np.where(z < -k_in, 1, np.where(z <= k_out, 0, -1))
                new = np.where(state == 0, from_flat, np.where(state == 1, from_long, from_short))

            elif family == RSI_MR:
                N, lo, hi = int(p[0]), p[1], p[2]
                d = np.diff(close[t - N:t + 1], axis=0)
                gain = np.maximum(d, 0.0).sum(axis=0) / N
                loss = np.maximum(-d, 0.0).sum(axis=0) / N
                den = gain + loss
                rsi = np.where(den > 0, 100.0 * gain / den, 50.0)
                from_flat = np.where(rsi < lo, 1, np.where(rsi > hi, -1, 0))
                from_long = np.where(rsi >= 50.0, 0, 1)
                from_short = np.where(rsi <= 50.0, 0, -1)
                new = np.where(state == 0, from_flat, np.where(state == 1, from_long, from_short))

            else:
                raise ValueError(f"unknown family {family}")

            state = np.where(valid, np.nan_to_num(new), 0).astype(np.int8)
            q[t] = state
    return q
