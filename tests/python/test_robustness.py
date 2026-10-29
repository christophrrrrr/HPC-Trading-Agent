import numpy as np

from hpcta.robustness import dsr_table, effective_trials, membership_fraction, pbo_bootstrap, reality_check


def test_membership_fraction():
    mask = np.zeros((10, 2), dtype=bool)
    mask[:, 0] = True
    mask[5:, 1] = True
    f = membership_fraction(mask, np.array([0, 5, 10]))
    assert np.allclose(f, [[1, 1], [0, 1]])


def test_reality_check_detects_a_real_edge_and_not_noise():
    rng = np.random.default_rng(0)
    noise = rng.standard_normal((50, 2000)) * 0.01
    rc = reality_check(noise, block=20, n_boot=500)
    assert rc["rc_p"] > 0.1 and rc["spa_c_p"] > 0.1
    good = noise.copy()
    good[3] += 0.002  # t ≈ 9
    rc = reality_check(good, block=20, n_boot=500)
    assert rc["best"] == 3
    assert rc["rc_p"] < 0.01 and rc["spa_c_p"] < 0.01 and rc["spa_l_p"] < 0.01


def test_reality_check_size_under_the_null():
    # 40 independent noise panels: the RC should reject at 10% in roughly 10% of them (loose bounds)
    rej = 0
    for s in range(40):
        D = np.random.default_rng(100 + s).standard_normal((20, 600))
        rej += reality_check(D, block=10, n_boot=300, seed=s)["rc_p"] < 0.10
    assert rej <= 10


def test_pbo_null_is_near_one_half_for_noise():
    M = np.random.default_rng(1).standard_normal((60, 1600)) * 0.01
    r = pbo_bootstrap(M, S=8, block=50, n_boot=8)
    assert 0.25 < r["null"]["mean"] < 0.75
    assert r["bootstrap"]["q05"] <= r["bootstrap"]["q95"]


def test_effective_trials_and_dsr_table():
    rng = np.random.default_rng(2)
    common = rng.standard_normal(3000)
    M = 0.7 * common[None, :] + 0.3 * rng.standard_normal((30, 3000))
    eff = effective_trials(M)
    assert 0.8 < eff["mean_corr"] < 0.9
    assert 1 <= eff["participation_ratio"] < eff["n_hat"] < 30
    t = dsr_table(M * 0.01, 252)
    assert len(t["rows"]) == 6
    assert all(0.0 <= r["dsr"] <= 1.0 for r in t["rows"])
