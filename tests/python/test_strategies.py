"""Hand-computed cases for every strategy family (ENGINE.md §4)."""

import numpy as np
import pytest

from hpcta.strategies import DONCHIAN, MA_CROSS, RSI_MR, TSMOM, ZSCORE_MR, target_states


def run(family, params, prices, first=0):
    c = np.array(prices, dtype=float)[:, None]
    T = len(c)
    c[:first] = np.nan
    p = list(params) + [0.0] * (4 - len(params))
    return target_states(family, np.array(p), c, np.array([first]), np.array([T - 1]))[:, 0].tolist()


def test_tsmom():
    assert run(TSMOM, [1], [1, 2, 3, 2, 1]) == [0, 1, 1, -1, -1]


def test_tsmom_respects_listing_and_warmup():
    assert run(TSMOM, [1], [9, 9, 1, 2, 1], first=2) == [0, 0, 0, 1, -1]


def test_ma_cross():
    assert run(MA_CROSS, [1, 2], [1, 2, 3, 2, 1]) == [0, 1, 1, -1, -1]


def test_donchian_holds_state_inside_channel():
    assert run(DONCHIAN, [2], [1, 2, 3, 2, 1, 4]) == [0, 0, 1, 1, -1, 1]


def test_zscore_mr_state_machine():
    assert run(ZSCORE_MR, [2, 0.5, 0.0], [10, 10, 12, 12, 8, 10]) == [0, 0, -1, 0, 1, -1]


def test_rsi_mr_state_machine():
    assert run(RSI_MR, [2, 30, 70], [10, 11, 12, 11, 10, 11]) == [0, 0, -1, 0, 1, 0]


@pytest.mark.parametrize("family,params", [(TSMOM, [3]), (MA_CROSS, [2, 4]), (DONCHIAN, [3]),
                                           (ZSCORE_MR, [4, 1.0, 0.0]), (RSI_MR, [3, 30, 70])])
def test_states_zero_after_delisting(family, params):
    rng = np.random.default_rng(0)
    c = np.exp(np.cumsum(rng.normal(0, 0.05, 40)))[:, None]
    last = 25
    c[last + 1:] = np.nan
    p = np.array(list(params) + [0.0] * (4 - len(params)))
    q = target_states(family, p, c, np.array([0]), np.array([last]))
    assert np.all(q[last + 1:] == 0)
