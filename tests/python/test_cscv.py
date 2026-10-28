"""CSCV/PBO: sufficient-statistics path vs brute force, and known-answer behaviour (ENGINE.md §7)."""

import math

import numpy as np

from hpcta.cscv import (asset_level_stats, cscv_bruteforce, cscv_from_stats, cscv_series,
                        sharpe_from_stats)
from hpcta.metrics import deflated_sharpe, expected_max_sharpe, sharpe


def test_sharpe_from_stats_matches_direct():
    rng = np.random.default_rng(0)
    r = rng.normal(0.001, 0.01, (5, 300))
    sr = sharpe_from_stats(np.full(5, 300.0), r.sum(1), (r ** 2).sum(1))
    np.testing.assert_allclose(sr, sharpe(r), rtol=1e-10)


def test_stats_path_equals_bruteforce():
    rng = np.random.default_rng(1)
    M = rng.normal(0.0, 0.01, (40, 323)) + rng.normal(0, 0.0005, (40, 1))
    a, b = cscv_series(M, 8), cscv_bruteforce(M, 8)
    assert a.n_splits == math.comb(8, 4) == b.n_splits
    assert np.array_equal(a.best, b.best)
    np.testing.assert_allclose(a.lambdas, b.lambdas, rtol=1e-9)
    np.testing.assert_allclose(a.sr_oos, b.sr_oos, rtol=1e-9)
    assert a.pbo == b.pbo


def test_pbo_pure_noise_is_about_half():
    rng = np.random.default_rng(2)
    res = cscv_series(rng.normal(0, 0.01, (200, 2000)), 16)
    assert res.n_splits == 12870
    assert 0.3 < res.pbo < 0.7


def test_pbo_real_edge_is_low():
    rng = np.random.default_rng(3)
    M = rng.normal(0, 0.01, (50, 2000))
    M[17] += 0.004  # one genuinely good strategy
    res = cscv_series(M, 10)
    assert res.pbo < 0.05 and np.all(res.best == 17)


def test_ties_resolve_to_lowest_index():
    M = np.tile(np.random.default_rng(4).normal(0, 0.01, 200), (3, 1))
    assert np.all(cscv_series(M, 4).best == 0)


def test_asset_level_flatten_order():
    V, A, S = 3, 4, 6
    rng = np.random.default_rng(5)
    s1, s2 = rng.normal(size=(V, A, S)), rng.random((V, A, S))
    cnt = rng.integers(10, 20, (A, S))
    n, f1, f2 = asset_level_stats(cnt, s1, s2)
    assert n.shape == (V * A, S)
    assert np.array_equal(f1[1 * A + 2], s1[1, 2]) and np.array_equal(n[1 * A + 2], cnt[2])
    assert cscv_from_stats(n, f1, f2).n_strategies == V * A


def test_dsr_penalises_many_trials():
    r = np.random.default_rng(6).normal(0.0008, 0.01, 2500)
    one = deflated_sharpe(r, n_trials=1, var_sr=0.0)
    many = deflated_sharpe(r, n_trials=10000, var_sr=0.03 ** 2)
    assert one["dsr"] > many["dsr"]
    assert expected_max_sharpe(1000, 1.0) > expected_max_sharpe(10, 1.0) > 0
