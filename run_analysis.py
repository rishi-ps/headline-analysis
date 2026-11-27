"""Run the full Upworthy A/B test meta-analysis.

    python run_analysis.py

Writes results/summary.json, results/summary.md, CSV tables and figures under results/.
If data/processed/llm_tags.jsonl exists (from scripts/tag_headlines.py), the Claude
headline tags are added to the feature analysis.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from analysis import features as F  # noqa: E402
from analysis import stats as S  # noqa: E402
from analysis.data import build_tables  # noqa: E402

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"

# Chart styling: validated categorical slots 1-2 and muted ink (see README "Figures").
BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK_2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb"
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "xtick.color": INK_2, "ytick.color": INK_2,
    "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "font.size": 10,
    "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.axisbelow": True,
})


def pct(x: float, digits: int = 1) -> float:
    return round(100 * float(x), digits)


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    FIGURES.mkdir(exist_ok=True)
    out: dict = {}

    # ------------------------------------------------------------ data
    arms, tests = build_tables()
    arms = S.add_log_odds(arms)
    out["data"] = {
        "tests": int(len(tests)),
        "arms": int(len(arms)),
        "impressions": int(tests["impressions"].sum()),
        "clicks": int(tests["clicks"].sum()),
        "first_test": str(tests["started_at"].min().date()),
        "last_test": str(tests["started_at"].max().date()),
        "median_arms_per_test": float(tests["n_arms"].median()),
        "median_impressions_per_arm": float(arms["impressions"].median()),
        "overall_ctr_pct": pct(tests["clicks"].sum() / tests["impressions"].sum(), 2),
        "test_types": tests["test_type"].value_counts().to_dict(),
    }

    # ------------------------------------------------------------ platform noise from A/A tests
    pt = S.per_test_tests(arms).merge(tests, on="test_id")
    aa_ids = set(tests.loc[tests["test_type"] == "aa_identical", "test_id"])
    is_aa = arms["test_id"].isin(aa_ids)
    sigma_p = S.estimate_tau(arms[is_aa])
    extra_var = sigma_p**2
    tau = S.estimate_tau(arms[~is_aa], extra_var=extra_var)
    tau_naive = S.estimate_tau(arms[~is_aa])
    aa = pt[pt["test_type"] == "aa_identical"]
    out["noise"] = {
        "aa_tests": int(len(aa)),
        "aa_false_positive_rate_pct": pct((aa["omnibus_p"] < 0.05).mean()),
        "aa_nominal_rate_pct": 5.0,
        "sigma_platform_log_odds": round(sigma_p, 4),
        "tau_true_effects_log_odds": round(tau, 4),
        "tau_if_noise_ignored": round(tau_naive, 4),
        "tau_moments_check_all_tests": round(S.estimate_tau_moments(arms), 4),
        "typical_true_gap_between_two_arms_pct": pct(np.expm1(0.6745 * np.sqrt(2) * tau)),
    }

    # ------------------------------------------------------------ power
    real = tests[~tests["test_id"].isin(aa_ids)].copy()
    p = real["pooled_ctr"].clip(lower=1e-4)
    n = real["median_arm_impressions"]
    s2_binom = 1.0 / (n * p * (1 - p))
    typical_gap = 0.6745 * np.sqrt(2) * tau  # median |theta_a - theta_b|
    real["power_typical_gap"] = S.power_log_odds(typical_gap, s2_binom + extra_var, s2_binom + extra_var)
    real["power_typical_gap_nominal"] = S.power_log_odds(typical_gap, s2_binom, s2_binom)
    real["power_10pct"] = S.power_two_arms(n, p, 0.10)
    real["mde_nominal"] = S.mde_two_arms(n, p)
    # MDE with platform noise, on the odds scale
    real["mde_realistic"] = np.expm1((S.Z_ALPHA + S.Z_POWER) * np.sqrt(2 * (s2_binom + extra_var)))
    real = real.merge(pt[["test_id", "omnibus_p", "top2_p"]], on="test_id")
    out["power"] = {
        "tests": int(len(real)),
        "underpowered_typical_gap_pct": pct((real["power_typical_gap"] < 0.8).mean()),
        "underpowered_typical_gap_if_noise_ignored_pct": pct((real["power_typical_gap_nominal"] < 0.8).mean()),
        "median_power_typical_gap_pct": pct(real["power_typical_gap"].median()),
        "underpowered_10pct_lift_pct": pct((real["power_10pct"] < 0.8).mean()),
        "median_mde_nominal_pct": pct(real["mde_nominal"].median()),
        "median_mde_realistic_pct": pct(real["mde_realistic"].median()),
        "share_top2_significant_nominal_pct": pct((real["top2_p"] < 0.05).mean()),
        "share_omnibus_significant_nominal_pct": pct((real["omnibus_p"] < 0.05).mean()),
    }
    real.to_csv(RESULTS / "tests_power.csv", index=False)

    # ------------------------------------------------------------ empirical Bayes
    eb = S.empirical_bayes(arms[~is_aa], tau=tau, extra_var=extra_var)
    t = eb.tests.merge(tests[["test_id", "test_type", "editor_declared_winner"]], on="test_id")
    ed = eb.arms[eb.arms["editor_winner"]]
    out["empirical_bayes"] = {
        "tests": int(len(t)),
        "mean_observed_winner_lift_pct": pct(t["observed_lift"].mean()),
        "mean_corrected_winner_lift_pct": pct(t["eb_lift"].mean()),
        "mean_lift_shrinkage_pct": pct(1 - t["eb_lift"].mean() / t["observed_lift"].mean()),
        "median_observed_winner_lift_pct": pct(t["observed_lift"].median()),
        "median_corrected_winner_lift_pct": pct(t["eb_lift"].median()),
        "median_lift_shrinkage_pct": pct(1 - t["eb_lift"].median() / t["observed_lift"].median()),
        "median_p_winner_is_best_pct": pct(t["p_winner_is_best"].median()),
        "winner_p_best_over_95_pct": pct((t["p_winner_is_best"] > 0.95).mean()),
        "winner_p_best_under_50_pct": pct((t["p_winner_is_best"] < 0.5).mean()),
        "editor_winners": int(len(ed)),
        "editor_winner_p_best_over_95_pct": pct((ed["p_best"] > 0.95).mean()),
        "editor_winner_p_best_under_50_pct": pct((ed["p_best"] < 0.5).mean()),
        "editor_winner_median_p_best_pct": pct(ed["p_best"].median()),
    }
    t.to_csv(RESULTS / "tests_empirical_bayes.csv", index=False)

    # ------------------------------------------------------------ simulation check of the EB method
    sim = S.simulate_like(arms, tau=tau, noise_sd=sigma_p, null_tests=aa_ids, seed=7)
    sim_aa = sim["test_id"].isin(aa_ids)
    sim_sigma = S.estimate_tau(sim[sim_aa])
    sim_tau = S.estimate_tau(sim[~sim_aa], extra_var=sim_sigma**2)
    sim_eb = S.empirical_bayes(sim[~sim_aa], tau=sim_tau, extra_var=sim_sigma**2, n_draws=2000)
    truth = S.true_winner_lift(sim[~sim_aa])
    st = sim_eb.tests.merge(truth, on="test_id")
    out["simulation_check"] = {
        "true_sigma": round(sigma_p, 4), "recovered_sigma": round(sim_sigma, 4),
        "true_tau": round(tau, 4), "recovered_tau": round(sim_tau, 4),
        "mean_true_winner_lift_pct": pct(st["true_lift"].mean()),
        "mean_observed_winner_lift_pct": pct(st["observed_lift"].mean()),
        "mean_corrected_winner_lift_pct": pct(st["eb_lift"].mean()),
        "observed_winner_truly_best_pct": pct(st["truly_best"].mean()),
        "mean_predicted_p_best_pct": pct(st["p_winner_is_best"].mean()),
    }

    # ------------------------------------------------------------ headline features
    ho_ids = set(tests.loc[tests["test_type"] == "headline_only", "test_id"])
    ho = eb.arms[eb.arms["test_id"].isin(ho_ids)].copy()
    tf = F.text_features(ho["headline"])
    ho = pd.concat([ho, tf], axis=1)
    feats = list(tf.columns)
    llm = F.load_llm_tags()
    llm_coverage = 0.0
    if llm is not None:
        ho = ho.merge(llm, on="headline", how="left")
        llm_coverage = ho["curiosity_gap"].notna().mean()
        if llm_coverage > 0.95:
            ho = ho.dropna(subset=["curiosity_gap"])
            feats += list(F.LLM_BOOL_FEATURES)
        else:
            print(f"LLM tags cover only {llm_coverage:.0%} of headlines; finish tagging to include them.")
    reg = F.within_test_regression(ho, feats, tau=tau, extra_var=extra_var)
    reg.to_csv(RESULTS / "feature_effects.csv", index=False)
    out["features"] = {
        "tests": int(ho["test_id"].nunique()),
        "arms": int(len(ho)),
        "llm_tags_included": bool(llm is not None and llm_coverage > 0.95),
        "effects": [
            {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()}
            for row in reg.to_dict("records")
        ],
    }

    (RESULTS / "summary.json").write_text(json.dumps(out, indent=2, default=str))
    make_figures(real, t, reg)
    write_summary_md(out)
    print(json.dumps({k: v for k, v in out.items() if k != "features"}, indent=2, default=str))
    print(reg[["feature", "ctr_change", "ci_low", "ci_high", "p", "p_bh", "prevalence"]].to_string())


def make_figures(power: pd.DataFrame, eb_tests: pd.DataFrame, reg: pd.DataFrame) -> None:
    # 1. Power to detect the typical true gap between two headlines
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.hist(power["power_typical_gap"] * 100, bins=np.linspace(0, 100, 41), color=BLUE,
            edgecolor=SURFACE, linewidth=1.5)
    ax.axvline(80, color=INK_2, linestyle="--", linewidth=1.2)
    under = (power["power_typical_gap"] < 0.8).mean()
    ax.text(79, ax.get_ylim()[1] * 0.92, f"80% power\n{under:.0%} of tests fall short ←",
            ha="right", va="top", color=INK_2, fontsize=9)
    ax.set_title("No test could reliably detect a typical headline difference" if under == 1
                 else f"{under:.0%} of tests could not reliably detect a typical headline difference")
    ax.set_xlabel("Power to detect the typical true gap between two headlines (%)")
    ax.set_ylabel("Tests")
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(FIGURES / "power.png", dpi=180)
    plt.close(fig)

    # 2. Observed vs corrected winner lift
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    x = eb_tests["observed_lift"] * 100
    y = eb_tests["eb_lift"] * 100
    lim = float(np.quantile(x, 0.99))
    ax.scatter(x, y, s=9, color=BLUE, alpha=0.35, linewidths=0)
    ax.plot([0, lim], [0, lim], color=INK_2, linestyle="--", linewidth=1.2)
    ax.text(lim * 0.97, lim * 0.9, "no correction", ha="right", color=INK_2, fontsize=9, rotation=0)
    ax.set_xlim(0, lim)
    ax.set_ylim(0, lim)
    ax.set_title("Winning lifts shrink after empirical Bayes correction")
    ax.set_xlabel("Observed lift of winning arm vs. other arms (%)")
    ax.set_ylabel("Corrected lift (%)")
    fig.tight_layout()
    fig.savefig(FIGURES / "winner_shrinkage.png", dpi=180)
    plt.close(fig)

    # 3. Feature effects (forest plot)
    r = reg.sort_values("ctr_change")
    fig, ax = plt.subplots(figsize=(7.5, 0.42 * len(r) + 1.4))
    ypos = np.arange(len(r))
    sig = r["p_bh"] < 0.05
    colors = np.where(r["ctr_change"] > 0, BLUE, ORANGE)
    for yi, (lo, hi, c, s) in enumerate(zip(r["ci_low"], r["ci_high"], colors, sig)):
        ax.plot([lo * 100, hi * 100], [yi, yi], color=c, linewidth=2, alpha=1 if s else 0.45,
                solid_capstyle="round")
    ax.scatter(r["ctr_change"] * 100, ypos, s=64, c=colors, zorder=3,
               edgecolors=SURFACE, linewidths=2, alpha=[1 if s else 0.45 for s in sig])
    ax.axvline(0, color=INK_2, linewidth=1)
    ax.set_yticks(ypos, r["description"])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Change in click-through rate (%)")
    fig.suptitle("Which headline features raise click-through", x=0.02, ha="left", fontweight="bold", fontsize=12)
    fig.text(0.02, 0.01, "Bars are 95% CIs. Faded = not significant after false-discovery-rate correction.",
             color=INK_2, fontsize=8, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(FIGURES / "feature_effects.png", dpi=180)
    plt.close(fig)


def write_summary_md(o: dict) -> None:
    d, nz, pw, eb, sim, ft = o["data"], o["noise"], o["power"], o["empirical_bayes"], o["simulation_check"], o["features"]
    lines = [
        "# Results summary (generated by run_analysis.py)",
        "",
        f"Data: {d['tests']:,} tests, {d['arms']:,} arms, {d['impressions']:,} impressions, "
        f"{d['first_test']} to {d['last_test']}. Overall CTR {d['overall_ctr_pct']}%.",
        "",
        "## Platform noise (A/A tests)",
        f"- {nz['aa_tests']} tests had identical visible content in every arm. A standard chi-square test "
        f"called {nz['aa_false_positive_rate_pct']}% of them significant (expected: 5%).",
        f"- Extra platform noise: sigma = {nz['sigma_platform_log_odds']} log-odds.",
        f"- Spread of true arm effects: tau = {nz['tau_true_effects_log_odds']} "
        f"({nz['tau_if_noise_ignored']} if platform noise is ignored). "
        f"Typical true gap between two arms: {nz['typical_true_gap_between_two_arms_pct']}%.",
        "",
        "## Power",
        f"- {pw['underpowered_typical_gap_pct']}% of {pw['tests']:,} tests had under 80% power to detect the typical "
        f"true gap between two arms ({pw['underpowered_typical_gap_if_noise_ignored_pct']}% if platform noise is ignored).",
        f"- {pw['underpowered_10pct_lift_pct']}% had under 80% power to detect a 10% lift (binomial noise only).",
        f"- Median minimum detectable lift: {pw['median_mde_nominal_pct']}% (binomial only), "
        f"{pw['median_mde_realistic_pct']}% (with platform noise).",
        "",
        "## Winner's curse (empirical Bayes)",
        f"- Mean observed lift of the winning arm: {eb['mean_observed_winner_lift_pct']}%; corrected: "
        f"{eb['mean_corrected_winner_lift_pct']}% (shrinks {eb['mean_lift_shrinkage_pct']}%).",
        f"- Median: {eb['median_observed_winner_lift_pct']}% -> {eb['median_corrected_winner_lift_pct']}% "
        f"(shrinks {eb['median_lift_shrinkage_pct']}%).",
        f"- The observed winner is truly best with >95% probability in {eb['winner_p_best_over_95_pct']}% of tests; "
        f"under 50% in {eb['winner_p_best_under_50_pct']}%.",
        f"- Editor-declared winners ({eb['editor_winners']:,}): median P(best) {eb['editor_winner_median_p_best_pct']}%; "
        f"under 50% for {eb['editor_winner_p_best_under_50_pct']}%.",
        "",
        "## Simulation check",
        f"- Simulated data with the real test layout: recovered sigma {sim['recovered_sigma']} (true {sim['true_sigma']}), "
        f"tau {sim['recovered_tau']} (true {sim['true_tau']}).",
        f"- Winner lift: true {sim['mean_true_winner_lift_pct']}%, observed {sim['mean_observed_winner_lift_pct']}%, "
        f"corrected {sim['mean_corrected_winner_lift_pct']}%.",
        f"- Observed winner truly best in {sim['observed_winner_truly_best_pct']}% of simulated tests; "
        f"model predicted {sim['mean_predicted_p_best_pct']}%.",
        "",
        f"## Headline features ({ft['tests']:,} headline-only tests, {ft['arms']:,} arms; "
        f"LLM tags {'included' if ft['llm_tags_included'] else 'not yet included'})",
        "",
        "| Feature | CTR change | 95% CI | BH-adjusted p | Share of headlines |",
        "| --- | ---: | --- | ---: | ---: |",
    ]
    for e in ft["effects"]:
        lines.append(f"| {e['description']} | {e['ctr_change'] * 100:+.1f}% | "
                     f"{e['ci_low'] * 100:+.1f}% to {e['ci_high'] * 100:+.1f}% | {e['p_bh']:.3f} | "
                     f"{e['prevalence'] * 100:.0f}% |")
    (RESULTS / "summary.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
