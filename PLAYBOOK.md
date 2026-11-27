# Headline testing playbook

*For product, growth and editorial teams that run A/B tests on headlines, subject lines or other copy.*

This playbook draws on 4,873 real headline A/B tests that Upworthy ran in 2013–2015 (81 million impressions, released publicly as the [Upworthy Research Archive](https://osf.io/jd64p/)). The full analysis and code are in this repository. Numbers below come from `results/summary.json`.

## The short version

1. **Most "winning" headlines aren't reliably better.** The arm that won a typical test had about a coin-flip chance (median 48%) of truly being the best one. Editors' declared winners did no better (median 46%).
2. **Reported gains are about three times too big.** The average winner beat the other arms by 53% as measured. After correcting for luck, the expected real gain is 17%.
3. **Run A/A tests, because your platform may be noisier than your statistics assume.** In 302 Upworthy tests where every arm showed identical content, a standard significance test still declared a difference 26% of the time instead of 5%.
4. **Some headline patterns are reliable on average.** Framing a story around one person (+10%), holding back the key fact (+9%) and telling readers how they'll feel (+8%) raised click-through most. Question marks (−11%) and exclamation marks (−9%) lowered it.

## 1. Size tests for the effects you actually expect

At about 3,100 impressions per arm and a 1.5% click rate, a typical Upworthy test could only detect a lift of 69% or more with 80% power, even under textbook assumptions. The real gap between two headlines for the same story is usually about 18%. **Not one of the 4,571 tests had 80% power to detect a gap that size. The median test had 8%.**

**What to do**

- Before launching, write down the smallest lift worth acting on and compute the sample size for it. If you can't reach that sample size, test fewer arms or bolder variants.
- Every extra arm splits the traffic further. Two arms with twice the traffic each beat four thin arms.
- Treat "no significant difference" from an underpowered test as "we don't know", not "they're the same".

## 2. Discount every winner before you forecast with it

Picking the best of several noisy arms selects for luck as well as quality (the "winner's curse"). Shrinking each arm's result toward its test average (empirical Bayes) corrects this. The correction was checked on simulated tests with the same layout as Upworthy's: the raw method reported 49% when the truth was 18%, and the corrected method reported 17%.

| | As measured | After correction |
| --- | ---: | ---: |
| Average lift of the winning arm | 52.9% | 17.3% |
| Median lift of the winning arm | 41.1% | 14.6% |
| Tests where the winner is >95% likely to be truly best | | 1.3% |

**What to do**

- Report corrected lifts, or at least the probability that the winner is truly best, alongside raw lifts.
- When planning the impact of a roadmap from past test wins, assume about a third of the measured lift unless your tests are far larger than Upworthy's.
- Re-test large wins on fresh traffic before treating them as settled.

## 3. Check your platform with A/A tests

When nothing differs between arms, a sound setup should flag about 5% of tests as significant. Upworthy's flagged 26%. Clicks varied more than random sampling alone explains. That usually means arms weren't served to comparable audiences at the same time (traffic shifting during the day, arms added mid-test, caching). This extra noise didn't shrink in larger tests, so more traffic alone won't fix it.

**What to do**

- Run a few A/A tests a quarter and track the share flagged as significant. If it's well above 5%, fix assignment before trusting any A/B result.
- Randomize per visitor, start all arms at the same moment and don't add arms to a running test.

## 4. Headline patterns worth trying

These effects compare headlines written for the same story and shown at the same time (1,865 tests where only the headline changed). They're average effects across many stories, so a single test can easily go the other way. Simple patterns were detected with text rules. Judgment-based traits (marked †) were labelled by Claude Haiku 5.5 for all 8,387 headlines. All features were estimated together, so each effect holds the others constant.

| Pattern | Change in click-through | Confidence |
| --- | ---: | --- |
| Framed around one person's story † | +10% | Strong |
| Holds back the key fact so the reader has to click (curiosity gap) † | +9% | Strong |
| Tells readers how they'll feel ("will make you smile") † | +8% | Strong |
| Mentions watching or a video | +8% | Strong |
| Includes a concrete number | +6% | Strong |
| Forward reference ("this", "these", "here's", "what happens") | +6% | Strong |
| Promises a surprise or twist † | +5% | Strong |
| Strong emotional intensity † | +5% | Strong |
| Superlatives or exaggeration † | +5% | Strong |
| Longer headline (over 15 words) | +3% | Strong |
| Addresses the reader ("you") | +3% | Weak (borderline) |
| Positive tone, compared with neutral or mixed † | −4% | Strong |
| A word in ALL CAPS | −5% | Moderate |
| Exclamation mark | −9% | Strong |
| Question mark | −11% | Strong |

"Strong" means the effect remains significant after correcting for testing many features at once (Benjamini–Hochberg adjusted p < 0.01). Naming a famous person, negative tone, first person, quotations and list-style openings showed no clear effect.

**What to do**

- Use these as defaults when writing variants: lead with a person, tease a specific payoff without giving it away, and state rather than ask.
- Intensity helps, but sunny positivity on its own doesn't. Strong feeling is what drives clicks, not a happy tone.
- Curiosity gaps and promised reactions are classic clickbait. They raised clicks here but may cost reader trust over time, and clicks were the only thing measured.
- Don't stop testing. These are averages from one publisher's 2013–2015 audience. Re-check them on your own traffic.

## Caveats

- One publisher, one era (social-media traffic in 2013–2015). Today's audiences and platforms may respond differently.
- Feature effects are associations within tests, not randomized experiments on each feature. Headlines that differ in one feature can differ in others too.
- The † labels come from a language model and weren't checked against human labels. A spot check found them sensible: for example, 76% of headlines with "will make you…" or "you'll…" phrasing were tagged as promising a reaction.
- The correction assumes that true differences between arms follow a bell-shaped (normal) distribution. The simulation check supports this setup but can't prove it for real data.
