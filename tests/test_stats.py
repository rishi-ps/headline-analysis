"""Checks for the statistical core. Run: python tests/test_stats.py (or pytest)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import features as F  # noqa: E402
from analysis import stats as S  # noqa: E402


def synthetic_arms(n_tests=1500, k=4, n=20000, tau=0.15, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    test_id = np.repeat(np.arange(n_tests), k).astype(str)
    base = np.repeat(rng.normal(-4.0, 0.3, n_tests), k)
    theta = rng.normal(0, tau, n_tests * k)
    p = 1 / (1 + np.exp(-(base + theta + rng.normal(0, noise, n_tests * k))))
    imps = np.full(n_tests * k, n)
    clicks = rng.binomial(imps, p)
    df = pd.DataFrame({"test_id": test_id, "arm_id": np.arange(n_tests * k), "impressions": imps,
                       "clicks": clicks, "ctr": clicks / imps, "true_theta": theta})
    return S.add_log_odds(df)


def test_log_odds_zero_clicks_is_finite():
    y, v = S.log_odds([0, 5], [100, 100])
    assert np.all(np.isfinite(y)) and np.all(v > 0)


def test_power_at_mde_is_80_percent():
    n, p = np.array([3000.0, 50000.0]), np.array([0.015, 0.02])
    mde = S.mde_two_arms(n, p)
    pw = S.power_two_arms(n, p, mde)
    assert np.allclose(pw, 0.8, atol=0.03), pw


def test_reml_recovers_tau():
    arms = synthetic_arms(tau=0.15)
    assert abs(S.estimate_tau(arms) - 0.15) < 0.015


def test_reml_recovers_tau_with_platform_noise():
    arms = synthetic_arms(tau=0.15, noise=0.10, seed=3)
    total = S.estimate_tau(arms)  # sees sqrt(tau^2 + noise^2)
    assert abs(total - np.hypot(0.15, 0.10)) < 0.02
    assert abs(S.estimate_tau(arms, extra_var=0.10**2) - 0.15) < 0.02


def test_posterior_limits():
    y = np.array([-4.0, -3.8, -4.3])
    s2 = np.array([0.01, 0.02, 0.01])
    no_shrink, _ = S.posterior_effects(y, s2, tau=100.0)
    # with a flat-ish prior, differences between arms are left unchanged
    assert np.allclose(np.diff(no_shrink), np.diff(y), atol=1e-3)
    full_shrink, _ = S.posterior_effects(y, s2, tau=1e-4)
    assert np.allclose(full_shrink, 0, atol=1e-3)


def test_eb_corrects_winners_curse():
    arms = synthetic_arms(n_tests=800, n=3000, tau=0.15, seed=5)
    tau = S.estimate_tau(arms)
    eb = S.empirical_bayes(arms, tau=tau, n_draws=1000)
    truth = S.true_winner_lift(arms)
    m = eb.tests.merge(truth, on="test_id")
    assert m["observed_lift"].mean() > 1.5 * m["true_lift"].mean()  # naive estimate inflated
    assert abs(m["eb_lift"].mean() - m["true_lift"].mean()) < 0.03  # corrected is close
    assert abs(m["p_winner_is_best"].mean() - m["truly_best"].mean()) < 0.05  # calibrated


def test_text_features():
    h = pd.Series(["You Won't Believe What This Dad Did!", "7 Facts About Bees", "Is This The End?"])
    f = F.text_features(h)
    assert f["second_person"].tolist() == [1, 0, 0]
    assert f["starts_with_number"].tolist() == [0, 1, 0]
    assert f["is_question"].tolist() == [0, 0, 1]
    assert f["exclamation"].tolist() == [1, 0, 0]
    assert f["forward_reference"].tolist() == [1, 0, 1]


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print(f"ok  {t.__name__}")
    print(f"{len(tests)} passed")
