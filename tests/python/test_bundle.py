"""Bundle round trip without a GPU: export, fake the engine outputs with the reference, import."""

import json

import numpy as np

from hpcta import io
from hpcta.backtest import run_reference
from hpcta.bundle import export, import_results
from hpcta.grid import load_grid
from hpcta.synthetic import generate


def test_bundle_roundtrip(tmp_path):
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    panel = generate(n_assets=8, n_bars=400, seed=3)
    vt = load_grid(root / "configs/grids/tiny.toml")
    d, v = tmp_path / "d.h5", tmp_path / "v.h5"
    io.save_dataset(d, panel)
    io.save_variants(v, vt)
    h = export(d, v, tmp_path / "bundle", cost_bps=7, borrow_bps_annual=30, n_blocks=10)
    assert (h["T"], h["A"], h["V"], h["S"]) == (400, 8, len(vt), 10)
    close = np.fromfile(tmp_path / "bundle" / "close.f64").reshape(400, 8)
    assert np.all(np.isfinite(close))

    ref = run_reference(panel, vt, cost_bps=7, borrow_bps_annual=30, n_blocks=10)
    run = tmp_path / "run"
    run.mkdir()
    denom = np.fromfile(tmp_path / "bundle" / "denom.f64")
    (ref.portfolio_returns * denom[None, :]).tofile(run / "portfolio.f64")  # engines write undivided sums
    ref.block_sum.tofile(run / "bsum.f64")
    ref.block_sumsq.tofile(run / "bsq.f64")
    (run / "run.json").write_text(json.dumps({"engine": "fake"}))
    res = import_results(tmp_path / "bundle", run, v, d, tmp_path / "r.h5")
    np.testing.assert_allclose(res.portfolio_returns, ref.portfolio_returns, rtol=1e-14, atol=1e-18)
    assert np.array_equal(res.block_count, ref.block_count)
    assert np.array_equal(res.block_edges, ref.block_edges)
    assert io.load_results(tmp_path / "r.h5").metadata["engine"] == "fake"
