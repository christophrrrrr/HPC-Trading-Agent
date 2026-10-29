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
