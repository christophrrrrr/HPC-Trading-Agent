"""Expand TOML parameter grids into a flat VariantTable (ENGINE.md §3).

Grid file format::

    modes = ["long_short", "long_only"]      # default for all families
    [ma_cross]
    F = [5, 10, 20]                          # explicit list
    S = { start = 20, stop = 200, step = 20 } # inclusive range
    [zscore_mr]
    L = { geom = [10, 250, 8], int = true }   # 8 log-spaced values
    modes = ["long_short"]                    # per-family override

Ordering is deterministic: family id → cartesian product of params (in PARAM_NAMES order) → mode.
"""

from __future__ import annotations

import itertools
import tomllib
from pathlib import Path

import numpy as np

from .io import VariantTable
from .strategies import (DONCHIAN, FAMILY_IDS, MA_CROSS, MODE_IDS, PARAM_NAMES, RSI_MR, TSMOM,
                         ZSCORE_MR)


def _values(spec) -> list[float]:
    if isinstance(spec, list):
        return [float(v) for v in spec]
    if isinstance(spec, (int, float)):
        return [float(spec)]
    if isinstance(spec, dict):
        if "geom" in spec:
            lo, hi, n = spec["geom"]
            vals = np.geomspace(lo, hi, int(n))
        elif "start" in spec:
            vals = np.arange(spec["start"], spec["stop"] + 0.5 * spec.get("step", 1), spec.get("step", 1))
        else:
            raise ValueError(f"bad grid spec {spec}")
        if spec.get("int", False):
            vals = np.unique(np.round(vals).astype(int))
        return [float(v) for v in vals]
    raise ValueError(f"bad grid spec {spec}")


def _valid(family: int, p: tuple) -> bool:
    if family in (TSMOM, DONCHIAN):
        return p[0] >= 1
    if family == MA_CROSS:
        return 1 <= p[0] < p[1]
    if family == ZSCORE_MR:
        return p[0] >= 2 and 0 <= p[2] < p[1]
    if family == RSI_MR:
        return p[0] >= 1 and 0 <= p[1] < 50 < p[2] <= 100
    return False


def expand(spec: dict) -> VariantTable:
    default_modes = spec.get("modes", ["long_short"])
    fam, par, mod = [], [], []
    for family in sorted(FAMILY_IDS.values()):
        name = next(k for k, v in FAMILY_IDS.items() if v == family)
        if name not in spec:
            continue
        block = spec[name]
        modes = block.get("modes", default_modes)
        axes = [_values(block[pn]) for pn in PARAM_NAMES[family]]
        for combo in itertools.product(*axes):
            if not _valid(family, combo):
                continue
            for m in modes:
                fam.append(family)
                par.append(list(combo) + [0.0] * (4 - len(combo)))
                mod.append(MODE_IDS[m])
    if not fam:
        raise ValueError("grid produced no variants")
    return VariantTable(np.array(fam, np.int32), np.array(par, np.float64), np.array(mod, np.int32))


def load_grid(path: str | Path) -> VariantTable:
    with open(path, "rb") as f:
        return expand(tomllib.load(f))
