import numpy as np

from hpcta.agents import WalkForward, best, equal, evaluate, hedge, topk


def _market(V=40, T=1500, good=7, seed=0):
    rng = np.random.default_rng(seed)
    M = rng.standard_normal((V, T)) * 0.01
    M[good] += 0.002  # one genuinely good variant
    return M


def test_walk_forward_uses_only_the_past():
    M = _market()
    wf = WalkForward(lookback=200, step=50, embargo=5)
    a = best(M, wf)
    # Changing returns after a decision must not change the weights chosen at it: perturb the future of
    # the first test window and compare OOS returns before the perturbation.
    t0 = wf.decisions(M.shape[1])[0]
    M2 = M.copy()
    M2[:, t0 + 30:] += np.random.default_rng(1).standard_normal((M.shape[0], M.shape[1] - t0 - 30))
    b = best(M2, wf)
    assert np.allclose(a.oos[t0 + 1:t0 + 30], b.oos[t0 + 1:t0 + 30])
    assert np.isnan(a.oos[:t0 + 1]).all()


def test_agents_find_planted_edge():
    M = _market()
    wf = WalkForward(lookback=300, step=100, embargo=5)
    assert np.nanmean(best(M, wf).oos) > np.nanmean(equal(M, wf).oos)
    assert np.nanmean(topk(M, wf, 3).oos) > np.nanmean(equal(M, wf).oos)
    assert np.nanmean(hedge(M, wf, 0.03).oos) > np.nanmean(equal(M, wf).oos)


def test_evaluate_reports_all_configurations():
    M = _market(V=30, T=1200)
    out = evaluate(M, 252, WalkForward(lookback=200, step=50, embargo=2), ks=(3, 10), etas=(1.0, 4.0), blocks=8)
    names = [r["agent"] for r in out["agents"]]
    assert names == ["best", "equal", "top3", "top10", "hedge1", "hedge4"]
    assert 0 <= out["pbo_across_agents"] <= 1
    assert out["oos"].shape[0] == len(names)
    eq = next(r for r in out["agents"] if r["agent"] == "equal")
    assert eq["turnover_per_rebalance"] == 0.0


def test_switching_costs_are_charged():
    M = _market()
    free = best(M, WalkForward(lookback=200, step=50, embargo=5, switch_cost=0.0))
    paid = best(M, WalkForward(lookback=200, step=50, embargo=5, switch_cost=0.01))
    assert np.nansum(paid.oos) < np.nansum(free.oos)
    eq0 = equal(M, WalkForward(lookback=200, step=50, embargo=5, switch_cost=0.0))
    eq1 = equal(M, WalkForward(lookback=200, step=50, embargo=5, switch_cost=0.01))
    assert np.allclose(eq0.oos, eq1.oos, equal_nan=True)  # constant weights never pay


def test_benchmark_is_scored_but_not_a_trial():
    M = _market(V=30, T=1200)
    wf = WalkForward(lookback=200, step=50, embargo=2)
    a = evaluate(M, 252, wf, ks=(3,), etas=(1.0,), blocks=8)
    b = evaluate(M, 252, wf, ks=(3,), etas=(1.0,), blocks=8, benchmark=M.mean(axis=0))
    assert b["pbo_across_agents"] == a["pbo_across_agents"]
    assert [r["dsr"] for r in b["agents"]] == [r["dsr"] for r in a["agents"]]
    start = b["walk_forward"]["first_test_bar"]
    assert np.array_equal(b["benchmark_oos"], M.mean(axis=0)[start:])
    assert np.isfinite(b["benchmark"]["oos_sharpe"])


def test_buy_and_hold_is_the_lagged_equal_weight_market():
    from hpcta.backtest import buy_and_hold, execution_returns
    from hpcta.synthetic import generate

    p = generate(6, 300, seed=3)
    bh = buy_and_hold(p, cost_bps=0.0)
    x = execution_returns(p, "next_open")
    t = np.arange(p.T)[:, None]
    held = np.zeros_like(x)
    held[2:] = (p.mask[:-2] != 0) & (t[:-2] < p.last[None, :])
    U = p.mask.sum(axis=1).astype(float)
    denom = np.ones(p.T)
    denom[2:] = np.maximum(1.0, U[:-2])
    assert np.allclose(bh, (held * x).sum(axis=1) / denom)


def test_sharpe_difference_bootstrap():
    from hpcta.metrics import sharpe_diff_bootstrap

    rng = np.random.default_rng(5)
    n = 3000
    common = rng.standard_normal(n) * 0.01
    a = common + rng.standard_normal(n) * 0.002 + 0.0015   # clearly better than b
    b = common + rng.standard_normal(n) * 0.002
    X = np.vstack([a, b, a])
    same, diff = sharpe_diff_bootstrap(X, [(0, 2), (0, 1)], block=20, n_boot=500, seed=1)
    assert same == dict(diff=0.0, ci_lo=0.0, ci_hi=0.0, p=1.0)
    assert diff["diff"] > 0 and diff["ci_lo"] > 0 and diff["p"] < 0.01
    # a noisy, tiny difference is not significant
    c = b + rng.standard_normal(n) * 0.004
    (t,) = sharpe_diff_bootstrap(np.vstack([c, b]), [(0, 1)], block=20, n_boot=500)
    assert t["ci_lo"] < 0 < t["ci_hi"] and t["p"] > 0.05
    # same seed, same answer
    assert sharpe_diff_bootstrap(X, [(0, 1)], 20, 300, seed=3) == sharpe_diff_bootstrap(X, [(0, 1)], 20, 300, seed=3)


def test_evaluate_reports_paired_tests():
    M = _market(V=30, T=1200)
    out = evaluate(M, 252, WalkForward(lookback=200, step=50, embargo=2), ks=(3,), etas=(1.0,), blocks=8,
                   benchmark=M.mean(axis=0), n_boot=200)
    rows = {r["agent"]: r for r in out["agents"]}
    assert rows["equal"]["vs_equal"]["p"] == 1.0
    assert all(0 <= r["vs_buy_hold"]["p"] <= 1 for r in out["agents"])
    assert out["bootstrap"]["block"] == 21


def test_hedge_uses_only_the_past():
    """Same check as for best(): rescaling the future (which changed Hedge's learning-rate scale when it
    was the median |return| over the whole sample) must not change earlier OOS returns."""
    M = _market()
    wf = WalkForward(lookback=200, step=50, embargo=5)
    t0 = wf.decisions(M.shape[1])[0]
    a = hedge(M, wf, 0.03)
    M2 = M.copy()
    M2[:, t0 + 30:] *= 5.0
    b = hedge(M2, wf, 0.03)
    assert np.allclose(a.oos[t0 + 1:t0 + 30], b.oos[t0 + 1:t0 + 30])
