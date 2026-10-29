"""The C++ engine must reproduce the NumPy reference (ENGINE.md §9).

Runs only where a C++ build exists: set HPCTA_CPP_BIN to the hpcta_sweep binary, or build into
build/<preset>/. Block statistics are summed in the same order in both engines and must match
to ~1 ulp. Portfolio sums use different summation orders (NumPy is pairwise), so they get a
small tolerance.
"""

import os
import subprocess
from pathlib import Path

import numpy as np
import pytest

from hpcta import io
from hpcta.backtest import run_reference
from hpcta.grid import load_grid
from hpcta.synthetic import generate

ROOT = Path(__file__).resolve().parents[2]


def _find_binary():
    env = os.environ.get("HPCTA_CPP_BIN")
    if env:
        return Path(env)
    for p in sorted(ROOT.glob("build/*/hpcta_sweep")):
        return p
    return None


BIN = _find_binary()
pytestmark = pytest.mark.skipif(BIN is None or not BIN.exists(), reason="C++ engine not built")


@pytest.mark.parametrize("exec_mode,grid", [("next_open", "baseline"), ("next_close", "tiny")])
def test_cpp_matches_reference(tmp_path, exec_mode, grid):
    panel = generate(n_assets=15, n_bars=600, seed=99)
    variants = load_grid(ROOT / f"configs/grids/{grid}.toml")
    d, v, out = tmp_path / "d.h5", tmp_path / "v.h5", tmp_path / "r.h5"
    io.save_dataset(d, panel)
    io.save_variants(v, variants)
    subprocess.run([str(BIN), "--data", str(d), "--variants", str(v), "--out", str(out), "--exec", exec_mode,
                    "--cost-bps", "7", "--borrow-bps", "30", "--blocks", "10"], check=True)
    cpp = io.load_results(out)
    ref = run_reference(panel, variants, exec_mode=exec_mode, cost_bps=7, borrow_bps_annual=30, n_blocks=10)

    assert np.array_equal(cpp.block_edges, ref.block_edges)
    assert np.array_equal(cpp.block_count, ref.block_count)
    np.testing.assert_allclose(cpp.block_sum, ref.block_sum, rtol=1e-13, atol=1e-16)
    np.testing.assert_allclose(cpp.block_sumsq, ref.block_sumsq, rtol=1e-13, atol=1e-18)
    np.testing.assert_allclose(cpp.portfolio_returns, ref.portfolio_returns, rtol=1e-11, atol=1e-15)
    assert cpp.metadata["implementation"].startswith("cpp")
    exact = np.mean(cpp.block_sum == ref.block_sum)
    print(f"{exec_mode}/{grid}: block sums bit-identical for {exact:.4%} of entries")


@pytest.fixture(scope="module")
def small_problem(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("omp")
    d, v = tmp / "d.h5", tmp / "v.h5"
    io.save_dataset(d, generate(n_assets=12, n_bars=500, seed=7))
    io.save_variants(v, load_grid(ROOT / "configs/grids/baseline.toml"))
    return tmp, d, v


def _run(tmp, d, v, name, *extra):
    out = tmp / f"{name}.h5"
    subprocess.run([str(BIN), "--data", str(d), "--variants", str(v), "--out", str(out), *extra], check=True)
    return io.load_results(out)


@pytest.mark.parametrize("threads,schedule", [(1, "static"), (3, "static"), (4, "static,1"),
                                              (4, "dynamic,1"), (5, "dynamic,7"), (4, "guided,2")])
def test_omp_bit_identical_to_serial(small_problem, threads, schedule):
    """Variants own their output rows, so any thread count / schedule gives identical bits."""
    tmp, d, v = small_problem
    ser = _run(tmp, d, v, "serial", "--engine", "serial")
    par = _run(tmp, d, v, f"omp_{threads}_{schedule}", "--engine", "omp", "--threads", str(threads),
               "--schedule", schedule)
    assert par.metadata["implementation"] == "cpp-omp"
    assert par.metadata["omp"]["threads"] == threads
    assert par.metadata["omp"]["schedule"].startswith(schedule.split(",")[0])
    assert sum(t["variants"] for t in par.metadata["omp"]["per_thread"]) == len(ser.variants.family)
    for name in ("portfolio_returns", "block_sum", "block_sumsq", "block_count"):
        assert np.array_equal(getattr(ser, name), getattr(par, name)), name
    assert par.metadata["results_hash"] == ser.metadata["results_hash"]


def test_take_is_strided_subset(small_problem):
    tmp, d, v = small_problem
    full = _run(tmp, d, v, "full", "--threads", "2")
    sub = _run(tmp, d, v, "take", "--threads", "2", "--take", "50")
    V = len(full.variants.family)
    idx = np.arange(50) * V // 50
    assert np.array_equal(sub.variants.family, full.variants.family[idx])
    assert np.array_equal(sub.block_sum, full.block_sum[idx])
    assert np.array_equal(sub.portfolio_returns, full.portfolio_returns[idx])


def test_transposed_kernel_bit_identical(small_problem):
    """Asset-major layout, same arithmetic: identical bits."""
    tmp, d, v = small_problem
    ser = _run(tmp, d, v, "k_naive", "--engine", "serial", "--kernel", "naive")
    tr = _run(tmp, d, v, "k_transposed", "--threads", "3", "--kernel", "transposed")
    for name in ("portfolio_returns", "block_sum", "block_sumsq"):
        assert np.array_equal(getattr(ser, name), getattr(tr, name)), name
    assert tr.metadata["params"]["kernel"] == "transposed"


def test_fast_kernel_agrees_with_naive(small_problem):
    """O(1) windows: not bit-identical, but decisions may only differ at rounding-level ties."""
    tmp, d, v = small_problem
    ser = _run(tmp, d, v, "k_naive2", "--engine", "serial", "--kernel", "naive")
    fast = _run(tmp, d, v, "k_fast", "--threads", "3", "--kernel", "fast")
    a, b = ser.block_sum, fast.block_sum
    rel = np.abs(a - b) / np.maximum(np.abs(a), 1e-12)
    exact = np.mean(a == b)
    off = np.mean(rel > 1e-9)  # a flipped decision changes a block sum by far more than rounding
    print(f"fast vs naive: {exact:.4%} block sums bit-identical, {off:.4%} differ by > 1e-9 relative")
    assert off <= 1e-3
    np.testing.assert_allclose(fast.portfolio_returns, ser.portfolio_returns, rtol=1e-6, atol=1e-9)
