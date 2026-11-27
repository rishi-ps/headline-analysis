# How Often Do A/B Test Winners Hold Up?

**Were Upworthy's 4,873 headline A/B tests reliable, how much of each win was luck, and which headline styles actually get more clicks?**

Built with SQL (DuckDB), Python (NumPy, SciPy, statsmodels) and Claude Haiku 5.5 on Upworthy's public archive of headline tests from 2013–2015 (81 million impressions). Recommendations for product teams are in **[PLAYBOOK.md](PLAYBOOK.md)**.

**[View the dashboard](https://rishi-ps.github.io/dashboards/headline-testing.html)**: an interactive page with a "which headline won?" game built from real tests, a test-size calculator and a headline feature explorer.

## The short version

Upworthy, a viral news site, A/B tested headlines on almost every story it published. In each test, readers were randomly shown one of several headlines for the same story, and the one with the highest **click-through rate (CTR)**, the share of viewers who clicked, was declared the winner. The full archive of these tests is public.

That makes it possible to check how well A/B testing worked in practice. This project asks three questions:

1. **Were the tests big enough to be reliable?** A test with too few viewers mostly picks up random noise.
2. **How much of each winning headline's lift was luck?** Picking the best of several noisy results tends to pick the luckiest one. This is called the **winner's curse**.
3. **Which headline features actually raise clicks?** For example, questions, numbers or a personal story.

**Results:**
- **No test was big enough** to reliably detect a typical difference between two headlines. The median test had an 8% chance of doing so; the usual standard is 80%.
- **The platform was noisier than standard statistics assume.** In tests where every headline was identical, a standard test still found a "significant" difference 25.5% of the time, five times the expected 5%.
- **Reported wins were about three times too big.** Winning headlines beat the others by 52.9% on average as measured, but only about 17.3% after correcting for luck.
- **Some headline styles help on average.** Framing a story around one person (+10.4%) and holding back the key fact (+9.1%) raised clicks most. Question marks lowered them (−10.7%).

![Measured vs. corrected lifts of winning headlines](results/figures/winner_shrinkage.png)

## Background

A few terms used throughout:

- **Arm:** one version of the headline in a test. A test with four headlines has four arms.
- **Lift:** how much more one arm's CTR is than the others', in percent.
- **Power:** the chance that a test detects a real difference of a given size. 80% is the usual minimum. Below that, real differences are often missed, and the "wins" that do show up are mostly luck.
- **A/A test:** a test where every arm is identical. Any difference it finds is pure noise, so it checks whether the testing setup is sound. 302 of Upworthy's tests turned out to be A/A tests, because every arm showed the same visible content.
- **95% confidence interval (CI):** the range the true effect most likely falls in.

## Key findings

| What was measured | Result |
|---|---|
| Tests with 80% power to detect a typical headline difference (an 18% lift) | **0 of 4,571** (median power 8%) |
| A/A tests (identical content) a standard chi-square test called "significant" | **25.5%** (expected 5%) |
| Average lift of winning arms, measured → corrected | **52.9% → 17.3%** (shrinks 67%) |
| Tests where the winner is more than 95% likely to be truly best | **1.3%** |
| Headline framed around one person's story (tagged by Claude) | **+10.4%** CTR (95% CI +7.5% to +13.2%) |
| Curiosity gap: holds back the key fact (tagged by Claude) | **+9.1%** CTR (95% CI +7.1% to +11.1%) |
| Question mark in headline | **−10.7%** CTR (95% CI −12.8% to −8.4%) |

The full table of 20 headline features is in [results/summary.md](results/summary.md). All numbers in this README are generated there by `run_analysis.py`.

## What it means for teams that A/B test

1. **Size tests for realistic effects.** Most headline changes move clicks by tens of percent, not by half. Tests need to be planned for that, or they mostly measure noise.
2. **Discount every winner.** Forecasts built on raw test wins will overpromise. As a rough rule at Upworthy's test sizes, expect about a third of the measured lift.
3. **Run A/A tests.** If identical arms come out "different" far more than 5% of the time, the setup needs fixing before any A/B result can be trusted.
4. **Use headline patterns as starting points, not rules.** They hold on average across many stories, but any single test can go the other way.

## Method

### Data

- **Source:** the exploratory sample of the [Upworthy Research Archive](https://osf.io/jd64p/): 4,873 tests, 22,666 arms and 81,024,151 impressions (January 2013 – April 2015). Overall CTR is 1.52%.
- **Cleaning** (`sql/01_clean.sql`, DuckDB) builds two tables, one row per arm and one per test.
  - Each test is classified by what changed between arms: the headline only, the image only, or something else.
  - Arms are ranked within each test using window functions.
  - Tests where every arm had identical visible content (302) are kept aside as A/A tests.

### Platform noise

In the A/A tests, clicks varied more than random sampling alone can explain. This usually means arms weren't shown to comparable audiences at the same time.

- The size of this extra noise is estimated from the A/A tests: σ = 0.135 on the **log-odds** scale (a standard scale for comparing click rates).
- The estimation uses **REML** (restricted maximum likelihood), a standard way to estimate how much results vary.
- This noise is added to every arm's uncertainty. Ignoring it would make headline effects look bigger and results look more significant than they are.

### Power

For each test, power is computed for detecting the **typical true gap between two headlines**: an 18% lift, estimated from the data. It is computed with and without platform noise. The smallest lift each test could reliably detect is also reported.

### Correcting for the winner's curse

The correction uses **empirical Bayes**: each arm's result is pulled toward its test's average, by an amount based on how noisy the arm is and how much real headlines tend to differ.

- How much real headlines differ (τ) is estimated by REML across all 4,571 tests that aren't A/A tests.
- Each arm then gets an exact estimate of its true effect and the uncertainty around it.
- From these, 4,000 random draws per test give the winner's corrected lift and the probability that the winner is truly the best arm.

### Checking the method works

- **Simulation:** `run_analysis.py` creates fake data with the same test layout and the same noise levels, where the true answer is known, then reruns the whole pipeline.
  - It recovers the noise levels (σ and τ).
  - The corrected lift (16.7%) closely matches the true lift (18.3%). The raw estimate is 49.4%.
  - The predicted chance that the winner is truly best is accurate: 52% predicted vs. 51% actual.
- **Unit tests:** `tests/test_stats.py` checks the estimators on synthetic data.

### Headline features

Feature effects are estimated only from the 1,865 tests where the headline was the only thing that changed.

- **Features come from two sources:**
  - **Text rules** (`analysis/features.py`): question marks, numbers, "you", forward references ("this", "here's"), length and so on.
  - **Claude Haiku 5.5** (`scripts/tag_headlines.py`) for traits that need judgment: curiosity gap, emotional tone and intensity, personal story, surprise, promised reaction, exaggeration, named people and topic.
    - It uses structured outputs (a JSON schema with fixed answer choices), so every tag is valid.
    - It sends 50 headlines per request, in parallel.
    - It saves results to `data/processed/llm_tags.jsonl`, so an interrupted run can resume.
- **The regression** compares headlines only with others in the same test (**test fixed effects**), so story topic and timing cancel out.
  - Arms with more impressions get more weight.
  - Standard errors are clustered by test, since arms in one test aren't independent.
  - p-values are adjusted with **Benjamini–Hochberg**, which limits false positives when testing many features at once.
  - All features are estimated together, so each effect holds the others constant.

## Limitations

- **Platform noise is assumed to be the same for every arm.** It looked flat across test sizes, but Upworthy's tests cover a narrow range (about 2,800–3,800 impressions per arm).
- **Feature effects are associations, not experiments.** They compare headlines within the same test, but nobody randomly added or removed each feature.
- **One publisher, 2013–2015.** Effects may not carry over to other audiences or eras.

## Project structure

```
sql/01_clean.sql          DuckDB cleaning, test classification, window-function ranks
analysis/data.py          download + build tables
analysis/stats.py         power, REML, empirical Bayes estimates, simulation
analysis/features.py      text-rule features, Claude tag loading, within-test regression
scripts/tag_headlines.py  Claude headline tagging (structured outputs, resumable)
run_analysis.py           end-to-end pipeline -> results/
scripts/build_dashboard.py  results -> dashboard/headline_testing_dashboard.html
dashboard/                interactive dashboard (template/ holds its HTML, CSS and JavaScript)
tests/test_stats.py       estimator checks on synthetic data
results/                  summary.json, summary.md, CSVs, figures/
PLAYBOOK.md               recommendations for product teams
```

## Reproduce

Needs Python 3.11+.

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run_analysis.py          # downloads the data (14 MB) on first run; ~20 s
.venv/bin/python tests/test_stats.py
.venv/bin/python scripts/build_dashboard.py   # interactive dashboard
```

**Optional: add Claude headline tags** (8,387 unique headlines, 168 requests). Needs an Anthropic API key.

```bash
export ANTHROPIC_API_KEY=...
.venv/bin/python scripts/tag_headlines.py --dry-run
.venv/bin/python scripts/tag_headlines.py --limit 200     # try a sample first
.venv/bin/python scripts/tag_headlines.py                 # then everything
.venv/bin/python run_analysis.py                          # the features table now includes Claude tags
```

## Data and citation

Matias, J. N., Munger, K., Le Quere, M. A., & Ebersole, C. (2021). The Upworthy Research Archive, a time series of 32,487 experiments in U.S. media. *Scientific Data*, 8, 195. Data: https://osf.io/jd64p/. This project uses the exploratory sample (4,873 tests).
