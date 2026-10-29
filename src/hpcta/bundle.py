"""Raw binary problem bundle for the standalone GPU engines (CUDA, OpenACC).

The GPU toolchains on SciTech live outside the EESSI stack (nvcc inside an Apptainer image, NVHPC
natively), so the GPU binaries do not link HDF5. Python prepares the problem with the same definitions
as the CPU engines (ENGINE.md §5) and writes plain little-endian arrays plus a JSON header; the GPU
binary writes its outputs the same way, and `import_results` turns them into a standard results file.

Bundle directory:
    header.json                 T, A, V, S, offset, blen, cost, borrow, periods_per_year, ...
    close.f64  x.f64            [T, A] time-major (prices, execution returns)
    mask.u8                     [T, A]
    first.i64  last.i64         [A]
    family.i32 mode.i32         [V]
    params.f64                  [V, 4]
    denom.f64                   [T]
Outputs (written by the GPU engine into <out>/):
    portfolio.f64 [V, T] (undivided sums over assets), bsum.f64 / bsq.f64 [V, A, S], run.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import io
from .backtest import alive_counts, block_edges, execution_returns


def export(data: str | Path, variants: str | Path, out: str | Path, *, exec_mode: str = "next_open",
           cost_bps: float = 5.0, borrow_bps_annual: float = 25.0, n_blocks: int = 16) -> dict:
    p = io.load_dataset(data)
    vt = io.load_variants(variants)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    T, A, V, S = p.T, p.A, len(vt), n_blocks
    edges = block_edges(T, S)
    x = execution_returns(p, exec_mode)
    U = p.mask.sum(axis=1).astype(np.float64)
    denom = np.ones(T)
    denom[2:] = np.maximum(1.0, U[:-2])
    arrays = dict(close=np.nan_to_num(p.close, nan=0.0).astype("<f8"), x=x.astype("<f8"),
                  mask=p.mask.astype(np.uint8), first=p.first.astype("<i8"), last=p.last.astype("<i8"),
                  family=vt.family.astype("<i4"), mode=vt.mode.astype("<i4"), params=vt.params.astype("<f8"),
                  denom=denom.astype("<f8"))
    ext = {"close": "f64", "x": "f64", "mask": "u8", "first": "i64", "last": "i64", "family": "i32",
           "mode": "i32", "params": "f64", "denom": "f64"}
    for k, a in arrays.items():
        np.ascontiguousarray(a).tofile(out / f"{k}.{ext[k]}")
    header = dict(T=T, A=A, V=V, S=S, offset=int(edges[0]), blen=int(edges[1] - edges[0]),
                  cost=cost_bps * 1e-4, borrow=borrow_bps_annual * 1e-4 / p.periods_per_year,
                  periods_per_year=p.periods_per_year, exec=exec_mode, cost_bps=cost_bps,
                  borrow_bps_annual=borrow_bps_annual, data=str(data), variants=str(variants))
    (out / "header.json").write_text(json.dumps(header, indent=1))
    return header


def import_results(bundle: str | Path, run_dir: str | Path, variants: str | Path, data: str | Path,
                   out: str | Path) -> io.Results:
    bundle, run_dir = Path(bundle), Path(run_dir)
    h = json.loads((bundle / "header.json").read_text())
    T, A, V, S = h["T"], h["A"], h["V"], h["S"]
    denom = np.fromfile(bundle / "denom.f64", dtype="<f8")
    port = np.fromfile(run_dir / "portfolio.f64", dtype="<f8").reshape(V, T) / denom[None, :]
    bsum = np.fromfile(run_dir / "bsum.f64", dtype="<f8").reshape(V, A, S)
    bsq = np.fromfile(run_dir / "bsq.f64", dtype="<f8").reshape(V, A, S)
    p = io.load_dataset(data)
    edges = block_edges(T, S)
    meta = json.loads((run_dir / "run.json").read_text()) if (run_dir / "run.json").exists() else {}
    meta.setdefault("periods_per_year", h["periods_per_year"])
    res = io.Results(portfolio_returns=port, block_sum=bsum, block_sumsq=bsq, block_count=alive_counts(p, edges),
                     block_edges=edges, variants=io.load_variants(variants), metadata=meta)
    io.save_results(out, res)
    return res
