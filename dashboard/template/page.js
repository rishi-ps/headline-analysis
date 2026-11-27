/* Page logic for the headline testing dashboard. All numbers come from DATA (built by scripts/build_dashboard.py). */
(() => {
  const { h, fmt } = K;
  const $ = (id) => document.getElementById(id);
  const S = DATA.summary;
  K.initTheme($("theme"));

  const kpi = (cls, label, value, note) => h("div", { class: "kpi " + cls }, h("p", { class: "label", text: label }), h("p", { class: "value", text: value }), note ? h("p", { class: "note", text: note }) : null);
  const ebs = S.empirical_bayes;
  $("h1-measured").textContent = fmt.pct(ebs.mean_observed_winner_lift_pct, 1);
  $("h1-real").textContent = fmt.pct(ebs.mean_corrected_winner_lift_pct, 1);
  $("kpis").append(
    kpi("hero-kpi", "How much winners were overstated", Math.round(ebs.mean_observed_winner_lift_pct / ebs.mean_corrected_winner_lift_pct) + "×", `Looked ${fmt.pct(ebs.mean_observed_winner_lift_pct, 0)} better on average; really about ${fmt.pct(ebs.mean_corrected_winner_lift_pct, 0)}`),
    kpi("", "Tests big enough to trust", `${fmt.num(Math.round((100 - S.power.underpowered_typical_gap_pct) / 100 * S.power.tests))} of ${fmt.num(S.power.tests)}`, `A typical test had an ${fmt.pct(S.power.median_power_typical_gap_pct, 0)} chance of spotting a real difference (80% needed)`),
    kpi("", "Chance the winner was really the best", fmt.pct(ebs.median_p_winner_is_best_pct, 0), "In a typical test: about a coin flip"),
  );

  /* ---------- 1. Game ---------- */
  const G = DATA.game; let gi = 0, played = 0, matched = 0;
  const game = $("game");
  function renderGame() {
    const t = G[gi]; game.classList.remove("revealed"); game.replaceChildren();
    const head = h("div", { class: "game-head" }, h("strong", { text: `Test ${gi + 1} of ${G.length}` }), h("span", { class: "muted", text: played ? `You picked the measured winner in ${matched} of ${played} rounds` : "Pick a headline to reveal the results" }));
    const maxCtr = Math.max(...t.arms.map((a) => a.ctr)), win = t.arms.findIndex((a) => a.ctr === maxCtr);
    const btns = t.arms.map((a, i) => {
      const b = h("button", { type: "button", class: "arm" + (i === win ? " win" : ""), "aria-label": `Headline ${i + 1}: ${a.headline}` },
        h("span", { class: "hl", text: a.headline }),
        h("span", { class: "res" },
          i === win ? h("span", { class: "badge", text: "Measured winner" }) : null,
          h("span", { text: `${a.ctr.toFixed(2)}% clicked (${fmt.num(a.clicks)} of ${fmt.num(a.impressions)} readers). Chance it was truly best: ` }),
          h("strong", { text: a.p_best + "%" }),
          h("span", { class: "meter", "aria-hidden": "true" }, h("span", { style: { width: (a.ctr / maxCtr) * 100 + "%" } }))));
      b.addEventListener("click", () => reveal(i));
      return b;
    });
    function reveal(i) {
      played++; if (i === win) matched++;
      btns.forEach((b, k) => { b.disabled = true; if (k === i) b.classList.add("picked"); });
      game.classList.add("revealed");
      head.lastChild.textContent = `You picked the measured winner in ${matched} of ${played} rounds`;
      const v = $("verdict"); v.replaceChildren(
        h("strong", { text: i === win ? "You picked the measured winner. " : "Not the measured winner. " }),
        `But was it really better? It beat the other headlines by ${t.observed_lift}% as measured. After correcting for luck, the expected real lift is about ${t.corrected_lift}%, and there's a ${t.p_winner}% chance it was truly the best headline.`);
      next.focus();
    }
    const next = h("button", { type: "button", class: "btn primary", text: gi < G.length - 1 ? "Next test" : "Start over", on: { click: () => { gi = (gi + 1) % G.length; if (gi === 0) { played = 0; matched = 0; } renderGame(); game.querySelector(".arm").focus(); } } });
    game.append(head, ...btns, h("p", { class: "takeaway verdict", id: "verdict" }), h("div", { class: "game-actions" }, next));
  }
  renderGame();

  /* ---------- 2. Luck: three views of the same correction ---------- */
  const STEP = 5, MAX = 200;
  function hist(arr) {
    const n = MAX / STEP + 1, c = new Array(n).fill(0);
    for (const x of arr) { const b = Math.min(n - 1, Math.max(0, Math.floor(x / STEP))); c[b]++; }
    return c.map((k, i) => [i * STEP + STEP / 2, (k / arr.length) * 100]);
  }
  const ho = hist(DATA.eb.observed), hc = hist(DATA.eb.corrected);
  const over = DATA.eb.observed.filter((x) => x >= MAX).length / DATA.eb.observed.length * 100;
  const pb = new Array(10).fill(0);
  for (const p of DATA.eb.p_best) pb[Math.min(9, Math.floor(p / 10))]++;
  const pbRows = pb.map((k, i) => ({ label: i === 9 ? "90–100%" : `${i * 10}–${i * 10 + 10}%`, share: (k / DATA.eb.p_best.length) * 100, n: k }));
  const sim = S.simulation_check;
  const simRows = [
    { label: "True lift (known in the simulation)", v: sim.mean_true_winner_lift_pct },
    { label: "Raw estimate", v: sim.mean_observed_winner_lift_pct },
    { label: "Corrected estimate", v: sim.mean_corrected_winner_lift_pct },
  ];
  const VIEWS = {
    lift: {
      note: "How much better the winning headline looked than the others, across all tests: as measured, and after removing luck.",
      draw(el, legend, table, take) {
        legend.append(K.legend([{ name: "What the test showed", color: "var(--ref)", kind: "dash" }, { name: "After removing luck", color: "var(--c1)" }]));
        K.lineChart(el, {
          ariaLabel: "Distribution of winning headlines' lifts across 4,571 tests, measured vs corrected.",
          height: 300, zero: true,
          series: [{ name: "Measured", color: "var(--ref)", dash: true, pts: ho }, { name: "Corrected", color: "var(--c1)", pts: hc }],
          markers: [{ x: ebs.mean_corrected_winner_lift_pct, label: `Real average ${fmt.pct(ebs.mean_corrected_winner_lift_pct, 0)}` }, { x: ebs.mean_observed_winner_lift_pct, label: `Shown average ${fmt.pct(ebs.mean_observed_winner_lift_pct, 0)}` }],
          xDomain: [0, MAX + STEP], xFmt: (x) => x >= MAX ? `${MAX}% or more` : `Lift ${x - STEP / 2}–${x + STEP / 2}%`, xTickFmt: (x) => x + "%",
          xTicks: (n) => (n ? [0, 50, 100, 150, 200] : [0, 25, 50, 75, 100, 125, 150, 175, 200]),
          yFmt: (y) => fmt.pct(y, 1) + " of tests", yTickFmt: (y) => y + "%",
        });
        take.append(h("strong", { text: "Expect about a third of the gain a test shows. " }), `The average winner looked ${fmt.pct(ebs.mean_observed_winner_lift_pct, 0)} better; its real edge was about ${fmt.pct(ebs.mean_corrected_winner_lift_pct, 0)}.`);
        table.append(K.dataTable("Share of tests by winner's lift, in 5-point bins", [
          { label: "Lift", get: (r) => r[0] >= MAX ? `${MAX}%+` : `${r[0] - STEP / 2}–${r[0] + STEP / 2}%` },
          { label: "Measured", num: true, get: (r) => fmt.pct(r[1], 1) }, { label: "Corrected", num: true, get: (r) => fmt.pct(r[2], 1) }],
          ho.map((r, i) => [r[0], r[1], hc[i][1]]).filter((r) => r[1] > 0 || r[2] > 0)));
      },
    },
    pbest: {
      note: "For each test: how likely is it that the headline that won was truly the best one?",
      draw(el, legend, table, take) {
        K.bars(el, {
          ariaLabel: "Share of tests by the chance the winning headline was truly best.",
          series: [{ name: "Share of tests", color: "var(--c1)" }],
          cats: pbRows.map((r) => ({ label: `Chance truly best: ${r.label}`, values: [r.share], tip: `${fmt.num(r.n)} tests` })),
          fmt: (x) => fmt.pct(x, 1),
        });
        take.append(h("strong", { text: "Usually a coin flip. " }), `In ${fmt.pct(ebs.winner_p_best_under_50_pct, 0)} of tests the winner was more likely than not to be a fluke. Only ${fmt.pct(ebs.winner_p_best_over_95_pct, 1)} of winners were near-certain.`);
        table.append(K.dataTable("Tests by chance the winner was truly best", [
          { label: "Chance truly best", get: (r) => r.label }, { label: "Tests", num: true, get: (r) => fmt.num(r.n) }, { label: "Share", num: true, get: (r) => fmt.pct(r.share, 1) }], pbRows));
      },
    },
    sim: {
      note: "Does the correction work? I ran it on made-up tests where the right answer is known.",
      draw(el, legend, table, take) {
        K.bars(el, {
          ariaLabel: "Simulation check: true, raw and corrected average winner lift.",
          series: [{ name: "Average winner lift", color: "var(--c3)" }],
          cats: simRows.map((r) => ({ label: r.label, values: [r.v] })),
          fmt: (x) => fmt.pct(x, 1), max: 60,
        });
        take.append(h("strong", { text: "It lands on the truth. " }), `Raw results nearly triple the real gain; the corrected estimate matches it, and its "chance truly best" was right too (${fmt.pct(sim.observed_winner_truly_best_pct, 0)} actual vs ${fmt.pct(sim.mean_predicted_p_best_pct, 0)} predicted).`);
      },
    },
  };
  let view = "lift";
  $("curse-controls").append(K.seg("View", [["lift", "Shown vs real gain"], ["pbest", "Was it really best?"], ["sim", "Does the fix work?"]], view, (v) => { view = v; drawCurse(); }));
  function drawCurse() {
    const legend = $("curse-legend"), table = $("curse-table"), take = $("curse-takeaway"), wrap = $("curse-chart");
    [legend, table, take, wrap].forEach((e) => e.replaceChildren());
    $("curse-note").textContent = VIEWS[view].note;
    const el = h("div", { class: "chart" }); wrap.append(el);
    VIEWS[view].draw(el, legend, table, take);
  }
  drawCurse();

  /* ---------- 4. Power calculator ---------- */
  // Same formula as run_analysis.py: power to detect a log-odds gap between two arms,
  // with binomial variance 1/(n p (1-p)) plus platform noise sigma^2 per arm.
  const P = S.data.overall_ctr_pct / 100, SIG2 = S.noise.sigma_platform_log_odds ** 2, Z = 1.959964, ZP = 0.841621;
  const TAU = S.noise.tau_true_effects_log_odds, TYPICAL = 0.6745 * Math.SQRT2 * TAU;
  function phi(x) { // standard normal CDF (Abramowitz & Stegun 7.1.26)
    const t = 1 / (1 + 0.3275911 * Math.abs(x) / Math.SQRT2), y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-(x * x) / 2);
    return 0.5 * (1 + (x >= 0 ? y : -y));
  }
  const power = (n, gap, noise) => phi(Math.abs(gap) / Math.sqrt(2 * (1 / (n * P * (1 - P)) + (noise ? SIG2 : 0))) - Z);
  const needed = (gap, noise) => { const s2 = gap * gap / (2 * (Z + ZP) ** 2) - (noise ? SIG2 : 0); return s2 > 0 ? 1 / (s2 * P * (1 - P)) : Infinity; };
  const MEDIAN_N = DATA.power.median_arm_impressions;
  const NMIN = 500, NMAX = 1e6, slider = $("imps");
  const toN = (v) => Math.round(NMIN * Math.pow(NMAX / NMIN, v / 1000));
  slider.value = Math.round(1000 * Math.log(MEDIAN_N / NMIN) / Math.log(NMAX / NMIN));
  let gapKey = "typical";
  const GAPS = { small: Math.log(1.10), typical: TYPICAL, big: Math.log(1.5) };
  const GAPLABEL = { small: "a 10% lift", typical: `the typical ${fmt.pct(S.noise.typical_true_gap_between_two_arms_pct, 0)} gap`, big: "a 50% lift" };
  $("power-controls").append(K.seg("Difference to detect", [["small", "10% lift"], ["typical", `Typical gap (${fmt.pct(S.noise.typical_true_gap_between_two_arms_pct, 0)})`], ["big", "50% lift"]], gapKey, (v) => { gapKey = v; drawPower(); }));
  $("power-legend").append(K.legend([{ name: "In theory", color: "var(--ref)", kind: "dash" }, { name: "With Upworthy's extra noise", color: "var(--c2)" }, { name: "80% bar", color: "var(--c1)" }]));
  const ns = []; for (let v = 0; v <= 1000; v += 10) ns.push(toN(v));
  const powerWrap = h("div"); $("power-chart").append(powerWrap);
  let n = MEDIAN_N;
  function drawPower() {
    const gap = GAPS[gapKey];
    $("imps-val").textContent = fmt.num(n) + " readers";
    const pt = power(n, gap, false) * 100, pn = power(n, gap, true) * 100, cap = phi(Math.abs(gap) / Math.sqrt(2 * SIG2) - Z) * 100;
    const needT = needed(gap, false), needN = needed(gap, true);
    $("power-out").replaceChildren(
      kpi("", "Chance of spotting it, in theory", fmt.pct(pt, 0), `For ${GAPLABEL[gapKey]}`),
      kpi("", "Chance with Upworthy's noise", fmt.pct(pn, 0), `Never above ${fmt.pct(cap, 0)}, however many readers`),
      kpi("", "Readers needed to reach 80%", isFinite(needN) ? fmt.compact(needN) : "Not possible", isFinite(needN) ? `In theory: ${fmt.compact(needT)}` : `Theory says ${fmt.compact(needT)}, but the extra noise doesn't shrink`),
    );
    powerWrap.replaceChildren(); const el = h("div", { class: "chart" }); powerWrap.append(el);
    K.lineChart(el, {
      ariaLabel: `Power to detect ${GAPLABEL[gapKey]} by readers per headline, textbook vs with platform noise.`,
      height: 300, xLog: true, yDomain: [0, 100], xDomain: [NMIN, NMAX],
      series: [
        { name: "Textbook", color: "var(--ref)", dash: true, pts: ns.map((x) => [x, power(x, gap, false) * 100]) },
        { name: "With platform noise", color: "var(--c2)", pts: ns.map((x) => [x, power(x, gap, true) * 100]) },
        { name: "80% target", color: "var(--c1)", width: 1.5, pts: [[NMIN, 80], [NMAX, 80]] },
      ],
      dots: [
        { x: MEDIAN_N, y: power(MEDIAN_N, gap, true) * 100, color: "var(--ink)", label: "Typical Upworthy test", r: 5, dy: -12 },
        { x: n, y: pn, color: "var(--c2)", r: 6 },
      ],
      xFmt: (x) => fmt.num(x) + " readers per headline", xTickFmt: fmt.compact,
      xTicks: (nar) => (nar ? [1e3, 1e4, 1e5, 1e6] : [500, 1e3, 3e3, 1e4, 3e4, 1e5, 3e5, 1e6]),
      yFmt: (y) => fmt.pct(y, 0), yTickFmt: (y) => y + "%",
    });
    const t = $("power-takeaway"); t.replaceChildren(h("strong", { text: "More traffic alone won't fix it. " }),
      `A typical test (${fmt.num(MEDIAN_N)} readers per headline) had a ${fmt.pct(power(MEDIAN_N, gap, true) * 100, 0)} chance of spotting ${GAPLABEL[gapKey]}. Fixing how readers are split between headlines would help more.`);
  }
  slider.addEventListener("input", () => { n = toN(+slider.value); drawPower(); });
  drawPower();
  $("aa-line").append(h("strong", { text: "A/A check: " }), `in ${S.noise.aa_tests} tests where every headline was identical, ${fmt.pct(S.noise.aa_false_positive_rate_pct, 1)} were flagged significant, against ${fmt.pct(S.noise.aa_nominal_rate_pct, 0)} expected. That excess is the platform noise (σ = ${S.noise.sigma_platform_log_odds.toFixed(3)} on the log-odds scale).`);

  /* ---------- 5. Feature explorer ---------- */
  let src = "all", show = "sig";
  $("feat-controls").append(
    K.seg("Found by", [["all", "Both"], ["rule", "Text rules"], ["llm", "LLM tags"]], src, (v) => { src = v; drawFeat(); }),
    K.seg("Show", [["sig", "Clear effects only"], ["all", "All 20"]], show, (v) => { show = v; drawFeat(); }),
  );
  $("feat-legend").append(K.legend([{ name: "More clicks", color: "var(--c1)", kind: "dot" }, { name: "Fewer clicks", color: "var(--c2)", kind: "dot" }, { name: "No clear effect", color: "var(--muted-mark)", kind: "dot" }]));
  const featWrap = h("div"); $("feat-chart").append(featWrap);
  function drawFeat() {
    const list = DATA.features.filter((f) => (src === "all" || f.source === src) && (show === "all" || f.p_bh < 0.05)).sort((a, b) => b.est - a.est);
    featWrap.replaceChildren(); const el = h("div", { class: "chart" }); featWrap.append(el);
    K.forest(el, {
      ariaLabel: "Change in click-through rate by headline feature, with 95% confidence intervals.",
      rows: list.map((f) => ({
        label: f.label, sub: `${f.share}% of headlines · ${f.source === "llm" ? "LLM tag" : "text rule"}`, est: f.est, lo: f.lo, hi: f.hi,
        color: f.est >= 0 ? "var(--c1)" : "var(--c2)", muted: f.p_bh >= 0.05,
        tip: (f.example ? `Example: “${f.example}”. ` : "") + (f.p_bh < 0.05 ? "Significant after correction." : "Not significant after correction."),
      })),
      fmt: (x) => fmt.spct(x, 1), tickFmt: (x) => fmt.spct(x, 0), xDomain: [-15, 15],
    });
    $("feat-table").replaceChildren(K.dataTable("Change in click-through rate by headline feature", [
      { label: "Feature", get: (f) => f.label }, { label: "Detected by", get: (f) => (f.source === "llm" ? "LLM tag" : "Text rule") },
      { label: "Change", num: true, get: (f) => fmt.spct(f.est, 1) }, { label: "95% interval", num: true, get: (f) => `${fmt.spct(f.lo, 1)} to ${fmt.spct(f.hi, 1)}` },
      { label: "Adjusted p", num: true, get: (f) => (f.p_bh < 0.001 ? "< 0.001" : f.p_bh.toFixed(3)) }, { label: "Share of headlines", num: true, get: (f) => f.share + "%" },
      { label: "Example", get: (f) => f.example || "" }], list));
  }
  drawFeat();
})();
