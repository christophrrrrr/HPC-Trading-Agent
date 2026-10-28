"""HDF5 schema for datasets, variant tables and sweep results (ENGINE.md §2, §3, §6)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import h5py
import numpy as np

SCHEMA_VERSION = 1


@dataclass
class Panel:
    """A market dataset: time-major [T, A] arrays."""

    close: np.ndarray
    open: np.ndarray
    volume: np.ndarray
    mask: np.ndarray  # uint8 [T, A]
    first: np.ndarray  # int64 [A]
    last: np.ndarray  # int64 [A]
    symbols: list[str]
    time: np.ndarray  # int64 [T]
    attrs: dict = field(default_factory=dict)

    @property
    def T(self) -> int:
        return self.close.shape[0]

    @property
    def A(self) -> int:
        return self.close.shape[1]

    @property
    def periods_per_year(self) -> float:
        return float(self.attrs.get("periods_per_year", 252))


@dataclass
class VariantTable:
    family: np.ndarray  # int32 [V]
    params: np.ndarray  # float64 [V, 4]
    mode: np.ndarray  # int32 [V]

    def __len__(self) -> int:
        return len(self.family)

    def subset(self, idx) -> "VariantTable":
        return VariantTable(self.family[idx], self.params[idx], self.mode[idx])


@dataclass
class Results:
    portfolio_returns: np.ndarray  # [V, T]
    block_sum: np.ndarray  # [V, A, S]
    block_sumsq: np.ndarray  # [V, A, S]
    block_count: np.ndarray  # [A, S]
    block_edges: np.ndarray  # [S + 1]
    variants: VariantTable
    metadata: dict = field(default_factory=dict)
    positions: np.ndarray | None = None  # debug [V, T, A]
    returns: np.ndarray | None = None  # debug [V, T, A]


def validate_dataset(p: Panel) -> None:
    """Raise ValueError if a dataset violates the ENGINE.md §2 invariants."""
    T, A = p.T, p.A
    for name in ("close", "open", "volume", "mask"):
        if getattr(p, name).shape != (T, A):
            raise ValueError(f"{name} has shape {getattr(p, name).shape}, expected {(T, A)}")
    if not (np.all(p.first >= 0) and np.all(p.last < T) and np.all(p.first <= p.last)):
        raise ValueError("first/last out of range")
    t = np.arange(T)[:, None]
    alive = (t >= p.first[None, :]) & (t <= p.last[None, :])
    for name in ("close", "open"):
        x = getattr(p, name)
        if not np.all(np.isfinite(x[alive]) & (x[alive] > 0)):
            raise ValueError(f"{name}: non-finite or non-positive price inside listing interval")
        if not np.all(np.isnan(x[~alive])):
            raise ValueError(f"{name}: price present outside listing interval")
    if np.any(p.mask.astype(bool) & ~alive):
        raise ValueError("mask set outside listing interval")


def save_dataset(path: str | Path, p: Panel) -> None:
    validate_dataset(p)
    with h5py.File(path, "w") as f:
        f.attrs["schema_version"] = SCHEMA_VERSION
        for k, v in p.attrs.items():
            f.attrs[k] = v if not isinstance(v, dict) else json.dumps(v)
        f["prices/close"] = p.close.astype(np.float64)
        f["prices/open"] = p.open.astype(np.float64)
        f["prices/volume"] = p.volume.astype(np.float64)
        f["universe/mask"] = p.mask.astype(np.uint8)
        f["assets/first"] = p.first.astype(np.int64)
        f["assets/last"] = p.last.astype(np.int64)
        f.create_dataset("assets/symbol", data=np.array(p.symbols, dtype=object),
                         dtype=h5py.string_dtype("utf-8"))
        f["time/index"] = p.time.astype(np.int64)


def load_dataset(path: str | Path) -> Panel:
    with h5py.File(path, "r") as f:
        attrs = {k: (v.decode() if isinstance(v, bytes) else v) for k, v in f.attrs.items()}
        return Panel(
            close=f["prices/close"][...],
            open=f["prices/open"][...],
            volume=f["prices/volume"][...],
            mask=f["universe/mask"][...],
            first=f["assets/first"][...],
            last=f["assets/last"][...],
            symbols=[s.decode() if isinstance(s, bytes) else s for s in f["assets/symbol"][...]],
            time=f["time/index"][...],
            attrs=attrs,
        )


def _write_variants(g: h5py.Group, vt: VariantTable) -> None:
    from .strategies import FAMILY_NAMES

    g["family"] = vt.family.astype(np.int32)
    g["params"] = vt.params.astype(np.float64)
    g["mode"] = vt.mode.astype(np.int32)
    g.attrs["family_names"] = json.dumps(FAMILY_NAMES)


def _read_variants(g: h5py.Group) -> VariantTable:
    return VariantTable(g["family"][...], g["params"][...], g["mode"][...])


def save_variants(path: str | Path, vt: VariantTable) -> None:
    with h5py.File(path, "w") as f:
        f.attrs["schema_version"] = SCHEMA_VERSION
        _write_variants(f.create_group("variants"), vt)


def load_variants(path: str | Path) -> VariantTable:
    with h5py.File(path, "r") as f:
        return _read_variants(f["variants"])


def save_results(path: str | Path, r: Results) -> None:
    with h5py.File(path, "w") as f:
        f.attrs["schema_version"] = SCHEMA_VERSION
        f.attrs["run_metadata"] = json.dumps(r.metadata, default=str)
        f["portfolio/returns"] = r.portfolio_returns
        f["blocks/sum"] = r.block_sum
        f["blocks/sumsq"] = r.block_sumsq
        f["blocks/count"] = r.block_count.astype(np.int64)
        f["blocks/edges"] = r.block_edges.astype(np.int64)
        _write_variants(f.create_group("variants"), r.variants)
        if r.positions is not None:
            f["debug/positions"] = r.positions
        if r.returns is not None:
            f["debug/returns"] = r.returns


def load_results(path: str | Path) -> Results:
    with h5py.File(path, "r") as f:
        return Results(
            portfolio_returns=f["portfolio/returns"][...],
            block_sum=f["blocks/sum"][...],
            block_sumsq=f["blocks/sumsq"][...],
            block_count=f["blocks/count"][...],
            block_edges=f["blocks/edges"][...],
            variants=_read_variants(f["variants"]),
            metadata=json.loads(f.attrs.get("run_metadata", "{}")),
            positions=f["debug/positions"][...] if "debug/positions" in f else None,
            returns=f["debug/returns"][...] if "debug/returns" in f else None,
        )
