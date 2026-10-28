"""Return accounting, no look-ahead, aggregation and block statistics (ENGINE.md §5–6, §9)."""

from pathlib import Path

import numpy as np
import pytest

from hpcta.backtest import (alive_counts, block_edges, execution_returns, held_positions, run_reference,
                            strategy_returns)
from hpcta.grid import load_grid
from hpcta.strategies import LONG_ONLY, LONG_SHORT
from hpcta.synthetic import generate

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def panel():
    return generate(n_assets=12, n_bars=400, seed=7)


@pytest.fixture(scope="module")
def variants():
    return load_grid(ROOT / "configs/grids/tiny.toml")


def test_return_formula_by_hand():
    w = np.array([1, 1, 0, -1, -1, 0, 0], float)[:, None]
    x = np.array([0, .01, .02, -.01, .03, -.02, .01])[:, None]
    r = strategy_returns(w, x, cost=0.001, borrow=0.0)[:, 0]
    np.testing.assert_allclose(r, [0, 0, .019, -.01, -.001, .019, -.01], atol=1e-15)


def test_borrow_charged_only_on_shorts():
    w = np.array([-1, -1, 1, 1, 0, 0], float)[:, None]
    x = np.zeros((6, 1))
    r = strategy_returns(w, x, cost=0.0, borrow=0.01)[:, 0]
    np.testing.assert_allclose(r, [0, 0, -.01, -.01, 0, 0])


def test_long_only_mask_and_delisting():
    q = np.array([[1, -1], [-1, 1], [1, 1], [1, 1]], dtype=np.int8)
    mask = np.array([[1, 1], [1, 0], [1, 1], [1, 1]], dtype=np.uint8)
    w = held_positions(q, LONG_ONLY, mask, last=np.array([3, 2]))
    assert w.tolist() == [[1, 0], [0, 0], [1, 0], [0, 0]]
    w = held_positions(q, LONG_SHORT, mask, last=np.array([3, 3]))
    assert w.tolist() == [[1, -1], [-1, 0], [1, 1], [0, 0]]


def test_execution_returns_zero_outside_listing(panel):
    for mode in ("next_open", "next_close"):
        x = execution_returns(panel, mode)
        t = np.arange(panel.T)[:, None]
        outside = (t <= panel.first[None, :]) | (t > panel.last[None, :])
        assert np.all(x[outside] == 0) and np.all(np.isfinite(x))


def test_no_lookahead(panel, variants):
    """Changing prices after t0 must not change any position or return up to t0."""
    t0 = 250
    base = run_reference(panel, variants, debug=True, n_blocks=8)
    rng = np.random.default_rng(1)
    shock = np.exp(rng.normal(0, 0.1, (panel.T - t0 - 1, panel.A)))
    p2 = generate(n_assets=12, n_bars=400, seed=7)
    p2.close[t0 + 1:] *= shock
    p2.open[t0 + 1:] *= shock
    alt = run_reference(p2, variants, debug=True, n_blocks=8)
    assert np.array_equal(base.positions[:, :t0 + 1], alt.positions[:, :t0 + 1])
    np.testing.assert_array_equal(base.returns[:, :t0 + 1], alt.returns[:, :t0 + 1])
    assert not np.array_equal(base.positions, alt.positions)  # the shock does matter later


def test_masked_universe_gives_zero_returns(panel, variants):
    p2 = generate(n_assets=12, n_bars=400, seed=7)
    p2.mask[:] = 0
    res = run_reference(p2, variants, cost_bps=10, n_blocks=8)
    assert np.all(res.portfolio_returns == 0) and np.all(res.block_sum == 0)


def test_aggregation_and_block_stats_consistent(panel, variants):
    res = run_reference(panel, variants, debug=True, n_blocks=8)
    U = panel.mask.sum(1)
    denom = np.ones(panel.T)
    denom[2:] = np.maximum(1, U[:-2])
    np.testing.assert_allclose(res.portfolio_returns, res.returns.sum(axis=2) / denom, rtol=1e-12)
    e = res.block_edges
    for s in range(8):
        seg = res.returns[:, e[s]:e[s + 1], :]
        np.testing.assert_allclose(res.block_sum[:, :, s], seg.sum(axis=1), rtol=1e-12, atol=1e-15)
        np.testing.assert_allclose(res.block_sumsq[:, :, s], (seg ** 2).sum(axis=1), rtol=1e-12, atol=1e-15)
    # returns can only be non-zero on "alive" bars
    t = np.arange(panel.T)[:, None]
    alive = (t >= panel.first + 1) & (t <= np.minimum(panel.last + 2, panel.T - 1))
    assert np.all(res.returns[:, ~alive] == 0)
    assert res.block_count.shape == (panel.A, 8)


def test_block_edges_convention():
    e = block_edges(103, 10)
    assert e[0] == 3 and e[-1] == 103 and np.all(np.diff(e) == 10)
    with pytest.raises(ValueError):
        block_edges(100, 7)


def test_alive_counts_full_life(panel):
    e = block_edges(panel.T, 4)
    c = alive_counts(panel, e)
    full = np.where((panel.first == 0) & (panel.last == panel.T - 1))[0]
    assert np.all(c[full, 1:] == np.diff(e)[1:])
