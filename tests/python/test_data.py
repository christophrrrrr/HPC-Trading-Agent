"""RNG, synthetic generator, HDF5 round-trips, grids and the CLI."""

from pathlib import Path

import numpy as np
import pytest

from hpcta import io, rng
from hpcta.__main__ import main
from hpcta.grid import expand, load_grid
from hpcta.strategies import MA_CROSS
from hpcta.synthetic import GROUP_MEANREV, GROUP_MOMENTUM, asset_parameters, generate, SyntheticParams

ROOT = Path(__file__).resolve().parents[2]


def test_rng_golden_values_are_stable():
    # The values are pinned in tests/python/rng_golden.txt so the C++ port can check bit-equality.
    path = ROOT / "tests/python/rng_golden.txt"
    rows = [l.split() for l in path.read_text().splitlines() if l and not l.startswith("#")]
    for seed, stream, asset, t, h, u, n in rows:
        assert int(rng.hash4(int(seed), int(stream), int(asset), int(t))[0]) == int(h)
        assert float(rng.uniform(int(seed), int(stream), int(asset), int(t))[0]) == float.fromhex(u)
        assert float(rng.normal(int(seed), int(stream), int(asset), int(t))[0]) == pytest.approx(
            float.fromhex(n), rel=1e-14)


def test_rng_distribution_and_slicing():
    t = np.arange(200_000)
    u = rng.uniform(1, 2, 3, t)
    assert 0 <= u.min() and u.max() < 1 and abs(u.mean() - 0.5) < 0.005
    z = rng.normal(1, 2, 3, t)
    assert abs(z.mean()) < 0.01 and abs(z.std() - 1) < 0.01
    assert np.array_equal(rng.uniform(1, 2, 3, t[1000:1010]), u[1000:1010])


def test_synthetic_deterministic_and_asset_sliceable():
    a = generate(20, 300, seed=11)
    b = generate(20, 300, seed=11)
    c = generate(8, 300, seed=11)
    assert np.array_equal(a.close, b.close, equal_nan=True)
    assert np.array_equal(a.close[:, :8], c.close, equal_nan=True)  # any rank can generate any slice
    io.validate_dataset(a)


def test_synthetic_ground_truth_autocorrelation():
    p = generate(60, 5000, seed=3, params=SyntheticParams(frac_delist=0, frac_late=0, p_enter_high=0,
                                                              market_sigma=0.0))
    groups = asset_parameters(60, 5000, 3, SyntheticParams())["group"]
    r = np.diff(np.log(p.close), axis=0)
    ac = np.array([np.corrcoef(r[1:, i], r[:-1, i])[0, 1] for i in range(60)])
    assert ac[groups == GROUP_MOMENTUM].mean() > 0.015
    assert ac[groups == GROUP_MEANREV].mean() < -0.015


def test_dataset_and_results_roundtrip(tmp_path):
    p = generate(5, 120, seed=1)
    io.save_dataset(tmp_path / "d.h5", p)
    q = io.load_dataset(tmp_path / "d.h5")
    assert np.array_equal(p.close, q.close, equal_nan=True) and q.symbols == p.symbols
    assert q.periods_per_year == 252


def test_grid_constraints_and_order():
    vt = expand({"modes": ["long_short"], "ma_cross": {"F": [10, 50], "S": [20, 50]}})
    assert vt.params[:, :2].tolist() == [[10, 20], [10, 50]]  # F >= S dropped
    assert np.all(vt.family == MA_CROSS)
    vt = expand({"tsmom": {"L": {"geom": [5, 250, 6], "int": True}}})
    assert vt.params[:, 0].tolist() == [5, 11, 24, 52, 114, 250]
    assert len(load_grid(ROOT / "configs/grids/tiny.toml")) == 20


def test_cli_end_to_end(tmp_path, capsys):
    d, v, r = tmp_path / "d.h5", tmp_path / "v.h5", tmp_path / "r.h5"
    main(["gen-synthetic", "--assets", "6", "--bars", "300", "--seed", "5", "--out", str(d)])
    main(["make-grid", "--grid", str(ROOT / "configs/grids/tiny.toml"), "--out", str(v)])
    main(["sweep-ref", "--data", str(d), "--variants", str(v), "--out", str(r), "--blocks", "6", "--quiet"])
    main(["cscv", "--results", str(r), "--level", "asset"])
    main(["summary", "--results", str(r), "--top", "3"])
    res = io.load_results(r)
    assert res.portfolio_returns.shape == (20, 300)
    assert res.metadata["implementation"] == "python-reference"
    assert '"pbo"' in capsys.readouterr().out
