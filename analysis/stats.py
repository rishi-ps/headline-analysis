"""Power analysis and empirical Bayes correction for many small A/B tests.

Model (on the log-odds scale, per test i and arm j):

    y_ij = mu_i + theta_ij + e_ij,   e_ij ~ N(0, s_ij^2 + sigma_p^2),   theta_ij ~ N(0, tau^2)

mu_i is the test's baseline (flat prior), theta_ij is the arm's true effect,
s_ij is the binomial sampling error and sigma_p is extra "platform noise" that the
binomial model misses. sigma_p is estimated from A/A tests (arms with identical
visible content, so theta = 0 there); tau, the spread of true effects between
arms, is then estimated by REML from the remaining tests. Each arm's effect is
shrunk toward its test mean in proportion to how noisy it is.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import optimize, stats

Z_ALPHA = stats.norm.ppf(0.975)  # two-sided alpha = 0.05
Z_POWER = stats.norm.ppf(0.80)


# ---------------------------------------------------------------- basics

def log_odds(clicks, impressions):
    """Log-odds with a 0.5 continuity correction, and its sampling variance."""
    c = np.asarray(clicks, dtype=float) + 0.5
    n = np.asarray(impressions, dtype=float) + 1.0
    y = np.log(c / (n - c))
    var = 1.0 / c + 1.0 / (n - c)
    return y, var


def add_log_odds(arms: pd.DataFrame) -> pd.DataFrame:
    arms = arms.copy()
    arms["y"], arms["s2"] = log_odds(arms["clicks"], arms["impressions"])
    return arms


def _groups(arms: pd.DataFrame):
    """Yield (test_id, index array) in a stable order; much faster than groupby.apply."""
    codes, uniques = pd.factorize(arms["test_id"], sort=False)
    order = np.argsort(codes, kind="stable")
    bounds = np.flatnonzero(np.diff(codes[order])) + 1
    for test_id, idx in zip(uniques, np.split(order, bounds)):
        yield test_id, idx


# ---------------------------------------------------------------- power

def power_two_arms(n_per_arm, p_base, rel_lift):
    """Power of a two-sided two-proportion z-test (alpha 0.05) to detect a relative lift."""
    n = np.asarray(n_per_arm, dtype=float)
    p1 = np.clip(np.asarray(p_base, dtype=float), 1e-4, None)
    p2 = p1 * (1 + rel_lift)
    se = np.sqrt(p1 * (1 - p1) / n + p2 * (1 - p2) / n)
    return stats.norm.cdf(np.abs(p2 - p1) / se - Z_ALPHA)


def mde_two_arms(n_per_arm, p_base):
    """Smallest relative lift detectable with 80% power (alpha 0.05), two equal arms.

    Solved by fixed-point iteration so the treatment arm's own variance is used;
    the usual baseline-variance shortcut understates the MDE when it is large.
    """
    n = np.asarray(n_per_arm, dtype=float)
    p = np.clip(np.asarray(p_base, dtype=float), 1e-4, None)
    d = (Z_ALPHA + Z_POWER) * np.sqrt(2 * p * (1 - p) / n)
    for _ in range(100):
        p2 = np.clip(p + d, None, 1 - 1e-9)
        d = (Z_ALPHA + Z_POWER) * np.sqrt((p * (1 - p) + p2 * (1 - p2)) / n)
    return d / p


def power_log_odds(diff, s2_a, s2_b):
    """Power to detect a true log-odds difference `diff` between two arms."""
    se = np.sqrt(np.asarray(s2_a) + np.asarray(s2_b))
    return stats.norm.cdf(np.abs(diff) / se - Z_ALPHA)


def per_test_tests(arms: pd.DataFrame) -> pd.DataFrame:
    """Per test: omnibus chi-square across arms and winner-vs-runner-up z-test."""
    rows = []
    for test_id, idx in _groups(arms):
        g = arms.iloc[idx].sort_values("ctr", ascending=False)
        c = g["clicks"].to_numpy(float)
        n = g["impressions"].to_numpy(float)
        table = np.vstack([c, n - c])
        if c.sum() == 0:
            chi_p = 1.0
        else:
            chi_p = stats.chi2_contingency(table, correction=False)[1]
        p1, p2 = c[0] / n[0], c[1] / n[1]
        pp = (c[0] + c[1]) / (n[0] + n[1])
        se = np.sqrt(pp * (1 - pp) * (1 / n[0] + 1 / n[1]))
        z = (p1 - p2) / se if se > 0 else 0.0
        rows.append(
            {
                "test_id": test_id,
                "omnibus_p": chi_p,
                "top2_p": 2 * stats.norm.sf(abs(z)),
            }
        )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- empirical Bayes

def _reml_negloglik(log_tau, groups_y, groups_s2):
    tau2 = np.exp(2 * log_tau)
    total = 0.0
    for y, s2 in zip(groups_y, groups_s2):
        v = s2 + tau2
        w = 1.0 / v
        sw = w.sum()
        mu = (w * y).sum() / sw
        total += np.log(v).sum() + np.log(sw) + (w * (y - mu) ** 2).sum()
    return 0.5 * total


def estimate_tau(arms: pd.DataFrame, extra_var: float = 0.0) -> float:
    """REML estimate of tau, the SD of true arm effects (log-odds) within a test.

    `extra_var` (sigma_p^2) is added to every arm's sampling variance first.
    Run on A/A tests with extra_var=0, this estimates the platform noise sigma_p.
    """
    gy, gs = [], []
    y = arms["y"].to_numpy()
    s2 = arms["s2"].to_numpy() + extra_var
    for _, idx in _groups(arms):
        gy.append(y[idx])
        gs.append(s2[idx])
    res = optimize.minimize_scalar(
        _reml_negloglik, bounds=(np.log(1e-4), np.log(2.0)), args=(gy, gs), method="bounded"
    )
    return float(np.exp(res.x))


def estimate_tau_moments(arms: pd.DataFrame) -> float:
    """Method-of-moments estimate of tau (a cross-check on REML).

    With unweighted test means, E[sum_j (y_ij - ybar_i)^2] = (1 - 1/k_i) * sum_j (tau^2 + s_ij^2).
    """
    num, den = 0.0, 0.0
    y = arms["y"].to_numpy()
    s2 = arms["s2"].to_numpy()
    for _, idx in _groups(arms):
        k = len(idx)
        d = y[idx] - y[idx].mean()
        num += (d**2).sum() - (1 - 1 / k) * s2[idx].sum()
        den += (1 - 1 / k) * k
    return float(np.sqrt(max(num / den, 0.0)))


def posterior_effects(y: np.ndarray, s2: np.ndarray, tau: float):
    """Posterior mean and covariance of arm effects theta in one test (mu integrated out)."""
    w = 1.0 / s2
    k = len(y)
    precision = np.eye(k) / tau**2 + np.diag(w) - np.outer(w, w) / w.sum()
    cov = np.linalg.inv(precision)
    mean = cov @ (w * y - w * (w @ y) / w.sum())
    return mean, cov


@dataclass
class EBResult:
    tau: float
    arms: pd.DataFrame  # arms with posterior mean effect `theta_eb` and P(arm is best) `p_best`
    tests: pd.DataFrame  # per-test winner lift (observed vs corrected) and P(winner is best)


def empirical_bayes(
    arms: pd.DataFrame, tau: float, extra_var: float = 0.0, n_draws: int = 4000, seed: int = 0
) -> EBResult:
    """Shrink every arm's effect and recompute each test's winning lift.

    The observed winner is the arm with the highest observed CTR. Its lift is
    measured against the average of the other arms, on the odds scale
    (practically the same as CTR at Upworthy's ~1.5% click rates).
    """
    rng = np.random.default_rng(seed)
    arms = add_log_odds(arms) if "y" not in arms else arms.copy()
    y_all = arms["y"].to_numpy()
    s2_all = arms["s2"].to_numpy() + extra_var
    theta_eb = np.empty(len(arms))
    p_best_arm = np.empty(len(arms))
    rows = []
    for test_id, idx in _groups(arms):
        y, s2 = y_all[idx], s2_all[idx]
        mean, cov = posterior_effects(y, s2, tau)
        theta_eb[idx] = mean
        win = int(np.argmax(y))
        others = np.arange(len(y)) != win
        obs_gap = y[win] - y[others].mean()
        eb_gap = mean[win] - mean[others].mean()
        draws = rng.multivariate_normal(mean, cov, size=n_draws, method="cholesky")
        best_counts = np.bincount(draws.argmax(axis=1), minlength=len(y)) / n_draws
        p_best_arm[idx] = best_counts
        p_best = float(best_counts[win])
        rows.append(
            {
                "test_id": test_id,
                "observed_lift": np.expm1(obs_gap),
                "eb_lift": np.expm1(eb_gap),
                "p_winner_is_best": p_best,
                "eb_winner_same": int(np.argmax(mean)) == win,
            }
        )
    arms["theta_eb"] = theta_eb
    arms["p_best"] = p_best_arm
    return EBResult(tau=tau, arms=arms, tests=pd.DataFrame(rows))


# ---------------------------------------------------------------- simulation check

def simulate_like(arms: pd.DataFrame, tau: float, noise_sd: float = 0.0,
                  null_tests: set | None = None, seed: int = 1) -> pd.DataFrame:
    """Simulate clicks for the real test layout (same tests, arms and impressions).

    True arm effects are drawn from N(0, tau^2), except in `null_tests` (A/A tests)
    where they are 0; every arm also gets platform noise N(0, noise_sd^2).
    Expects `arms` to have log-odds column `y` (for each test's baseline).
    Returns arms with simulated `clicks`, `ctr`, `y`, `s2` and the `true_theta`.
    """
    rng = np.random.default_rng(seed)
    sim = arms[["test_id", "arm_id", "impressions"]].copy()
    base = arms.groupby("test_id")["y"].transform("mean").to_numpy()
    theta = rng.normal(0, tau, len(sim))
    if null_tests:
        theta[sim["test_id"].isin(null_tests).to_numpy()] = 0.0
    noise = rng.normal(0, noise_sd, len(sim))
    p = 1 / (1 + np.exp(-(base + theta + noise)))
    sim["clicks"] = rng.binomial(sim["impressions"].to_numpy(), p)
    sim["ctr"] = sim["clicks"] / sim["impressions"]
    sim["true_theta"] = theta
    return add_log_odds(sim)


def true_winner_lift(sim: pd.DataFrame) -> pd.DataFrame:
    """For simulated data: the true lift of the arm that *looks* best."""
    rows = []
    th_all = sim["true_theta"].to_numpy()
    y_all, _ = log_odds(sim["clicks"], sim["impressions"])
    for test_id, idx in _groups(sim):
        th = th_all[idx]
        win = int(np.argmax(y_all[idx]))  # same winner rule as empirical_bayes()
        others = np.arange(len(th)) != win
        rows.append({"test_id": test_id, "true_lift": np.expm1(th[win] - th[others].mean()),
                     "truly_best": int(np.argmax(th)) == win})
    return pd.DataFrame(rows)
