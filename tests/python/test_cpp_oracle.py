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
