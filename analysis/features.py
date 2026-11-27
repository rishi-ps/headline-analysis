"""Headline features and their effect on click-through, estimated within tests.

Only headline-only tests are used (image, excerpt and lede identical across arms),
so the comparison is between headlines shown for the same story at the same time.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests

ROOT = Path(__file__).resolve().parents[1]
LLM_TAGS = ROOT / "data" / "processed" / "llm_tags.jsonl"

NUMBER_WORDS = r"(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fifteen|twenty|hundred|thousand|million|billion)"

# name -> (description, function of headline text)
TEXT_FEATURES = {
    "is_question": ("Contains a question mark", lambda h: "?" in h),
    "has_number": ("Contains a digit or number word",
                   lambda h: bool(re.search(rf"\d|\b{NUMBER_WORDS}\b", h, re.I))),
    "starts_with_number": ("Starts with a number (list-style)",
                           lambda h: bool(re.match(rf"\s*(\d|{NUMBER_WORDS}\b)", h, re.I))),
    "second_person": ("Addresses the reader (you / your)",
                      lambda h: bool(re.search(r"\byou(r|'re|'ll|'ve|rself)?\b", h, re.I))),
    "first_person": ("First person (I / me / my / we)",
                     lambda h: bool(re.search(r"\b(i|i'm|i've|me|my|we|our)\b", h, re.I))),
    "exclamation": ("Contains an exclamation mark", lambda h: "!" in h),
    "has_quote": ("Contains a quotation", lambda h: bool(re.search(r"[\"“”]|(^|\s)'[^']+'", h))),
    "caps_word": ("Has a word in ALL CAPS for emphasis",
                  lambda h: bool(re.search(r"\b(?!(?:US|USA|UK|TV|NFL|NBA|CEO|GOP|LGBT|HIV|AIDS|NASA|FBI|CIA|OK|DC|NYC|LA|I)\b)[A-Z]{2,}\b", h))),
    "forward_reference": ("Teases with 'this', 'these', 'here's', 'what happens'",
                          lambda h: bool(re.search(r"\b(this|these|here's|here is|what happens|what happened|why)\b", h, re.I))),
    "mentions_video": ("Mentions watching or a video",
                       lambda h: bool(re.search(r"\b(watch|watching|video|see)\b", h, re.I))),
    "long_headline": ("Longer than 15 words", lambda h: len(h.split()) > 15),
}

# Columns produced by scripts/tag_headlines.py (see analysis/llm_tags.py for definitions)
LLM_BOOL_FEATURES = {
    "curiosity_gap": "Withholds the key fact so the reader must click (LLM)",
    "emotional_high": "Strong emotional intensity (LLM)",
    "tone_negative": "Negative tone, vs. neutral or mixed (LLM)",
    "tone_positive": "Positive tone, vs. neutral or mixed (LLM)",
    "personal_story": "Framed around one person's story (LLM)",
    "surprise": "Promises a surprise, twist or reversal (LLM)",
    "promised_reaction": "Tells the reader how they'll feel (LLM)",
    "hyperbole": "Superlatives or exaggeration (LLM)",
    "names_known_person": "Names a well-known person or brand (LLM)",
}


def text_features(headlines: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({name: headlines.map(fn).astype(float) for name, (_, fn) in TEXT_FEATURES.items()},
                        index=headlines.index)


def load_llm_tags(path: Path = LLM_TAGS) -> pd.DataFrame | None:
    """Read cached Claude tags (one JSON object per headline). None if not run yet."""
    if not path.exists():
        return None
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not rows:
        return None
    df = pd.DataFrame(rows)
    out = pd.DataFrame({"headline": df["headline"]})
    out["curiosity_gap"] = df["curiosity_gap"].astype(float)
    out["emotional_high"] = (df["emotional_intensity"] == "high").astype(float)
    out["tone_negative"] = (df["emotional_tone"] == "negative").astype(float)
    out["tone_positive"] = (df["emotional_tone"] == "positive").astype(float)
    out["personal_story"] = df["personal_story"].astype(float)
    out["surprise"] = df["surprise_or_twist"].astype(float)
    out["promised_reaction"] = df["promised_reaction"].astype(float)
    out["hyperbole"] = df["hyperbole"].astype(float)
    out["names_known_person"] = df["names_known_person"].astype(float)
    out["topic"] = df["topic"]
    return out.drop_duplicates("headline")


def feature_descriptions() -> dict[str, str]:
    d = {k: v[0] for k, v in TEXT_FEATURES.items()}
    d.update(LLM_BOOL_FEATURES)
    return d


def within_test_regression(arms: pd.DataFrame, features: list[str], tau: float, extra_var: float,
                           min_prevalence: float = 0.02) -> pd.DataFrame:
    """Weighted within-test regression of arm log-odds on headline features.

    Test fixed effects are absorbed by subtracting precision-weighted test means
    from y and X; weights are 1 / (sampling var + platform noise + tau^2), and
    standard errors are clustered by test. Coefficients are converted to the
    % change in CTR (odds) from having the feature.
    """
    df = arms.copy()
    keep = [f for f in features if df[f].mean() >= min_prevalence and df[f].mean() <= 1 - min_prevalence]
    w = 1.0 / (df["s2"] + extra_var + tau**2)
    df["_w"] = w
    cols = ["y"] + keep
    wsum = df.groupby("test_id")["_w"].transform("sum")
    demeaned = pd.DataFrame(index=df.index)
    for c in cols:
        wmean = (df[c] * df["_w"]).groupby(df["test_id"]).transform("sum") / wsum
        demeaned[c] = df[c] - wmean
    # drop features with no within-test variation
    keep = [f for f in keep if demeaned[f].abs().sum() > 0]
    model = sm.WLS(demeaned["y"], demeaned[keep], weights=df["_w"])
    groups = pd.factorize(df["test_id"])[0]
    fit = model.fit(cov_type="cluster", cov_kwds={"groups": groups})
    ci = fit.conf_int()
    out = pd.DataFrame({
        "feature": keep,
        "coef": fit.params[keep].values,
        "se": fit.bse[keep].values,
        "p": fit.pvalues[keep].values,
        "ctr_change": np.expm1(fit.params[keep].values),
        "ci_low": np.expm1(ci.loc[keep, 0].values),
        "ci_high": np.expm1(ci.loc[keep, 1].values),
        "prevalence": [df[f].mean() for f in keep],
        "n_tests_varying": [int((df.groupby("test_id")[f].nunique() > 1).sum()) for f in keep],
    })
    out["p_bh"] = multipletests(out["p"], method="fdr_bh")[1]
    desc = feature_descriptions()
    out["description"] = out["feature"].map(desc)
    return out.sort_values("ctr_change", ascending=False).reset_index(drop=True)
