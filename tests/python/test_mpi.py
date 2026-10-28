"""The MPI engine must reproduce the serial engine and the NumPy CSCV (ENGINE.md §7, §9).

Runs only where MPI is available: set HPCTA_MPI_BIN to the hpcta_mpi binary and HPCTA_MPI_LAUNCH to
the launcher prefix, e.g. "srun --mpi=pmix -n 3 -c 2" (slurm/tests.sbatch) or "mpirun -np 3".
"""

import csv
import os
import shlex
import subprocess
from pathlib import Path

import numpy as np
import pytest

from hpcta import io
from hpcta.cscv import asset_level_stats, cscv_from_stats, cscv_series
from hpcta.grid import load_grid
from hpcta.synthetic import generate

ROOT = Path(__file__).resolve().parents[2]
MPI_BIN = os.environ.get("HPCTA_MPI_BIN")
LAUNCH = shlex.split(os.environ.get("HPCTA_MPI_LAUNCH", ""))
SWEEP_BIN = os.environ.get("HPCTA_CPP_BIN")
pytestmark = pytest.mark.skipif(not (MPI_BIN and LAUNCH and SWEEP_BIN), reason="MPI engine/launcher not configured")


@pytest.fixture(scope="module")
def problem(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mpi")
    d, v = tmp / "d.h5", tmp / "v.h5"
    io.save_dataset(d, generate(n_assets=12, n_bars=520, seed=7))
    io.save_variants(v, load_grid(ROOT / "configs/grids/baseline.toml"))
    ser = tmp / "serial.h5"
    subprocess.run([SWEEP_BIN, "--data", str(d), "--variants", str(v), "--out", str(ser), "--engine", "serial"],
                   check=True)
    return tmp, d, v, io.load_results(ser)


def _mpi(tmp, d, v, name, *extra):
    cmd = [*LAUNCH, MPI_BIN, "--data", str(d), "--variants", str(v), "--threads", "2", *extra]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


def _splits(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    return (np.array([int(r["best"]) for r in rows]), np.array([float(r["lambda"]) for r in rows]),
            np.array([float(r["sr_is"]) for r in rows]), np.array([float(r["sr_oos"]) for r in rows]))


def _check_lambdas(lam, ref):
    """lambda = log(w / (1 - w)): NumPy may use SVML's log on AVX-512 nodes, C++ uses glibc's; they can
    differ in the last ulp (ENGINE.md §9). The counts behind w, and hence PBO, must agree exactly."""
    np.testing.assert_allclose(lam, ref.lambdas, rtol=4e-16 * 8, atol=0)
    assert np.mean(lam <= 0) == ref.pbo


@pytest.mark.parametrize("dist", ["block", "cyclic", "dynamic"])
def test_mpi_sweep_bit_identical(problem, dist):
    tmp, d, v, ser = problem
    out = tmp / f"mpi_{dist}.h5"
    _mpi(tmp, d, v, dist, "--dist", dist, "--chunk", "3", "--cscv", "none", "--out", str(out))
    par = io.load_results(out)
    assert par.metadata["mpi"]["ranks"] >= 2
    assert sum(r["variants"] for r in par.metadata["mpi"]["per_rank"]) == len(ser.variants)
    for name in ("portfolio_returns", "block_sum", "block_sumsq", "block_count", "block_edges"):
        assert np.array_equal(getattr(ser, name), getattr(par, name)), name
    assert par.metadata["results_hash"] == ser.metadata["results_hash"]


@pytest.mark.parametrize("batch,rebalance", [(1, "1"), (7, "0"), (7, "1"), (100000, "1")])
def test_mpi_cscv_asset_level_matches_numpy(problem, batch, rebalance):
    tmp, d, v, ser = problem
    out = tmp / f"cscv_asset_{batch}_{rebalance}.csv"
    _mpi(tmp, d, v, "cscv", "--dist", "dynamic", "--cscv", "asset", "--cscv-batch", str(batch),
         "--cscv-rebalance", rebalance, "--cscv-csv", str(out), "--timing-json", str(tmp / f"cscv_{batch}.json"))
    ref = cscv_from_stats(*asset_level_stats(ser.block_count, ser.block_sum, ser.block_sumsq))
    best, lam, sr_is, sr_oos = _splits(out)
    assert np.array_equal(best, ref.best)
    assert np.array_equal(sr_is, ref.sr_is) and np.array_equal(sr_oos, ref.sr_oos)
    _check_lambdas(lam, ref)


def test_mpi_cscv_portfolio_level_matches_numpy(problem):
    tmp, d, v, ser = problem
    out = tmp / "cscv_portfolio.csv"
    _mpi(tmp, d, v, "cscvp", "--dist", "dynamic", "--cscv", "portfolio", "--cscv-csv", str(out))
    ref = cscv_series(ser.portfolio_returns, len(ser.block_edges) - 1)
    best, lam, sr_is, sr_oos = _splits(out)
    assert np.array_equal(best, ref.best)
    assert np.array_equal(sr_is, ref.sr_is) and np.array_equal(sr_oos, ref.sr_oos)
    _check_lambdas(lam, ref)
