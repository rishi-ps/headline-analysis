"""Build the interactive dashboard (dashboard/headline_testing_dashboard.html).

Reads results/ (written by run_analysis.py) and data/processed/, so every number on
the page comes from the analysis. For the "Which headline won?" game it recomputes
each arm's chance of being truly best with the same empirical Bayes model and the
same fitted noise levels as run_analysis.py.

    .venv/bin/python scripts/build_dashboard.py
"""

from __future__ import annotations

import csv
import json
import random
import re
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis import features as F  # noqa: E402
from analysis import stats as S  # noqa: E402

RESULTS = ROOT / "results"
PROCESSED = ROOT / "data" / "processed"
TEMPLATE = ROOT / "dashboard" / "template"
TARGET = ROOT / "dashboard" / "headline_testing_dashboard.html"

N_GAME_TESTS = 30
# Keep the game light: skip headlines about violence or abuse.
SKIP_WORDS = re.compile(r"\b(?:rape|raped|suicide|kill|killed|killing|murder|dead|death|die|died|abuse|abused|shot|shooting|gun|guns|assault|torture|porn|sex|sexual|jenner|fuck\w*|shit\w*|ass|hell|damn|nsfw)\b", re.I)


def norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", h.lower()).strip()


def main() -> None:
    summary = json.loads((RESULTS / "summary.json").read_text())
    sigma = summary["noise"]["sigma_platform_log_odds"]
    tau = summary["noise"]["tau_true_effects_log_odds"]
    data: dict = {"summary": summary}

    # Per-test winner lifts (observed vs corrected) and P(winner is best)
    eb = pd.read_csv(RESULTS / "tests_empirical_bayes.csv")
    data["eb"] = {
        "observed": np.round(eb["observed_lift"].to_numpy() * 100, 1).tolist(),
        "corrected": np.round(eb["eb_lift"].to_numpy() * 100, 1).tolist(),
        "p_best": np.round(eb["p_winner_is_best"].to_numpy() * 100, 1).tolist(),
    }
    power = pd.read_csv(RESULTS / "tests_power.csv")
    data["power"] = {"median_arm_impressions": float(power["median_arm_impressions"].median()),
                     "median_power_pct": round(float(power["power_typical_gap"].median()) * 100, 1)}

    # Headline features, with one example headline each
    arms = duckdb.sql(f"select * from '{PROCESSED / 'arms.parquet'}'").df()
    tests = duckdb.sql(f"select * from '{PROCESSED / 'tests.parquet'}'").df()
    ho_ids = set(tests.loc[tests["test_type"] == "headline_only", "test_id"])
    ho = arms[arms["test_id"].isin(ho_ids)].copy()
    ho = pd.concat([ho, F.text_features(ho["headline"])], axis=1)
    llm = F.load_llm_tags()
    if llm is not None:
        ho = ho.merge(llm, on="headline", how="left")
    pool = ho[ho["headline"].str.len().between(45, 95) & ~ho["headline"].str.contains(SKIP_WORDS)
              & ~ho["headline"].str.contains(r"^[A-Z]+:")].drop_duplicates("headline")
    pool = pool.sort_values("impressions", ascending=False)
    feats, used = [], set()
    with (RESULTS / "feature_effects.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            name = row["feature"]
            ex = [x for x in pool.loc[pool[name] == 1, "headline"] if x not in used][:1] if name in pool else []
            used.update(ex)
            desc = row["description"]
            feats.append({
                "feature": name, "label": desc.replace(" (LLM)", ""), "source": "llm" if desc.endswith("(LLM)") else "rule",
                "est": round(float(row["ctr_change"]) * 100, 1), "lo": round(float(row["ci_low"]) * 100, 1),
                "hi": round(float(row["ci_high"]) * 100, 1), "p_bh": float(row["p_bh"]),
                "share": round(float(row["prevalence"]) * 100), "example": ex[0] if ex else None,
            })
    data["features"] = feats

    # "Which headline won?" game: real headline-only tests with 2-3 clearly different headlines
    cand = []
    for test_id, g in ho.groupby("test_id"):
        if not (2 <= len(g) <= 3) or g["impressions"].min() < 1000:
            continue
        heads = g["headline"].tolist()
        if len({norm(x) for x in heads}) < len(heads) or any(len(x) > 110 or len(x) < 25 for x in heads):
            continue
        if any(SKIP_WORDS.search(x) for x in heads):
            continue
        words = [set(norm(x).split()) for x in heads]
        if max(len(a & b) / len(a | b) for i, a in enumerate(words) for b in words[i + 1:]) > 0.5:
            continue  # headlines too similar to make an interesting round
        cand.append(test_id)
    rng = random.Random(11)
    picked = rng.sample(sorted(cand), N_GAME_TESTS)
    sub = arms[arms["test_id"].isin(picked)][["test_id", "arm_id", "headline", "impressions", "clicks", "ctr"]].copy()
    res = S.empirical_bayes(sub, tau=tau, extra_var=sigma**2, n_draws=4000, seed=0)
    game = []
    for test_id in picked:
        g = res.arms[res.arms["test_id"] == test_id]
        t = res.tests[res.tests["test_id"] == test_id].iloc[0]
        a = [{"headline": r.headline, "impressions": int(r.impressions), "clicks": int(r.clicks),
              "ctr": round(r.ctr * 100, 2), "p_best": round(r.p_best * 100)} for r in g.itertuples()]
        rng.shuffle(a)
        game.append({"arms": a, "observed_lift": round(t.observed_lift * 100), "corrected_lift": round(t.eb_lift * 100),
                     "p_winner": round(t.p_winner_is_best * 100)})
    data["game"] = game

    page = (TEMPLATE / "page.html").read_text()
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    for marker, content in (("/*__CSS__*/", (TEMPLATE / "kit.css").read_text()),
                            ("/*__KIT__*/", (TEMPLATE / "kit.js").read_text()),
                            ("/*__DATA__*/", f"const DATA = {blob};"),
                            ("/*__PAGE__*/", (TEMPLATE / "page.js").read_text())):
        assert marker in page, marker
        page = page.replace(marker, content)
    TARGET.write_text(page)
    print(f"Wrote {TARGET.relative_to(ROOT)} ({TARGET.stat().st_size / 1024:.0f} KB), {len(cand)} game candidates")


if __name__ == "__main__":
    main()
