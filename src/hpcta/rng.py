"""Counter-based random numbers (ENGINE.md §11).

Every value depends only on its coordinates (seed, stream, asset, t), never on generation order.
So any MPI rank, thread or GPU block can generate exactly the slice it needs, and the C++ port
(`src/engine/include/hpcta/rng.hpp`) produces the same bits.

    k = mix(seed + G*(stream+1));  k = mix(k + G*(asset+1));  k = mix(k + G*(t+1))

where `mix` is the SplitMix64 finaliser and G is the golden-ratio constant. All arithmetic wraps
modulo 2**64.
"""

from __future__ import annotations

import numpy as np

_G = np.uint64(0x9E3779B97F4A7C15)
_M1 = np.uint64(0xBF58476D1CE4E5B9)
_M2 = np.uint64(0x94D049BB133111EB)
_TWO_M53 = 2.0**-53

# Normal streams map onto uniform streams NORMAL_BASE + 2*stream (+1), keeping them disjoint
# from the plain uniform stream ids used directly (< NORMAL_BASE).
NORMAL_BASE = 1000


def _u64(x) -> np.ndarray:
    return np.atleast_1d(np.asarray(x)).astype(np.uint64)


def _mix(z: np.ndarray) -> np.ndarray:
    z = (z ^ (z >> np.uint64(30))) * _M1
    z = (z ^ (z >> np.uint64(27))) * _M2
    return z ^ (z >> np.uint64(31))


def hash4(seed, stream, asset, t) -> np.ndarray:
    """64-bit hash of the coordinates; inputs broadcast against each other."""
    with np.errstate(over="ignore"):
        k = _mix(_u64(seed) + _G * (_u64(stream) + np.uint64(1)))
        k = _mix(k + _G * (_u64(asset) + np.uint64(1)))
        k = _mix(k + _G * (_u64(t) + np.uint64(1)))
    return k


def uniform(seed, stream, asset, t) -> np.ndarray:
    """Uniform in [0, 1) with 53 random bits."""
    return (hash4(seed, stream, asset, t) >> np.uint64(11)).astype(np.float64) * _TWO_M53


def uniform_open0(seed, stream, asset, t) -> np.ndarray:
    """Uniform in (0, 1], safe for log()."""
    k = hash4(seed, stream, asset, t) >> np.uint64(11)
    return (k.astype(np.float64) + 1.0) * _TWO_M53


def normal(seed, stream, asset, t) -> np.ndarray:
    """Standard normal via Box-Muller (cosine branch)."""
    u1 = uniform_open0(seed, NORMAL_BASE + 2 * stream, asset, t)
    u2 = uniform(seed, NORMAL_BASE + 2 * stream + 1, asset, t)
    return np.sqrt(-2.0 * np.log(u1)) * np.cos(2.0 * np.pi * u2)
