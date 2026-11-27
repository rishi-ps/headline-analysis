/* Shared chart kit: plain SVG, no libraries. Text is always set with textContent. */
const K = (() => {
  const NS = "http://www.w3.org/2000/svg";

  function h(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "text") e.textContent = v;
      else if (k === "on") for (const [ev, fn] of Object.entries(v)) e.addEventListener(ev, fn);
      else if (k === "style" && typeof v === "object") Object.assign(e.style, v);
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (const c of kids.flat()) if (c != null) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
    return e;
  }
  function s(tag, attrs = {}, ...kids) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "text") e.textContent = v;
      else if (k === "on") for (const [ev, fn] of Object.entries(v)) e.addEventListener(ev, fn);
      else e.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null) e.append(c);
    return e;
  }
  const v = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  /* ---------- formatting ---------- */
  const nf = (d = 0) => new Intl.NumberFormat("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const fmt = {
    num: (x, d = 0) => nf(d).format(x),
    pct: (x, d = 0) => nf(d).format(x) + "%",
    spct: (x, d = 0) => (x > 0 ? "+" : x < 0 ? "−" : "") + nf(d).format(Math.abs(x)) + "%",
    spts: (x, d = 2) => (x > 0 ? "+" : x < 0 ? "−" : "") + nf(d).format(Math.abs(x)),
    money: (x) => (Math.abs(x) >= 1e6 ? "$" + nf(2).format(x / 1e6) + "M" : Math.abs(x) >= 1e3 ? "$" + nf(0).format(x / 1e3) + "K" : "$" + nf(0).format(x)),
    compact: (x) => (Math.abs(x) >= 1e6 ? nf(1).format(x / 1e6) + "M" : Math.abs(x) >= 1e4 ? nf(0).format(x / 1e3) + "K" : nf(0).format(x)),
    month: (t) => new Date(t).toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" }),
    monthShort: (t) => { const d = new Date(t); return d.getUTCMonth() === 0 ? String(d.getUTCFullYear()) : d.toLocaleDateString("en-US", { month: "short", timeZone: "UTC" }); },
    day: (t) => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }),
    dayLong: (t) => new Date(t).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric", timeZone: "UTC" }),
  };
  const minus = (str) => String(str).replace(/^-/, "−");

  /* ---------- scales & ticks ---------- */
  function scale(d0, d1, r0, r1, log = false) {
    if (log) { const a = Math.log(d0), b = Math.log(d1); const f = (x) => r0 + ((Math.log(x) - a) / (b - a)) * (r1 - r0); f.inv = (p) => Math.exp(a + ((p - r0) / (r1 - r0)) * (b - a)); return f; }
    const f = (x) => r0 + ((x - d0) / (d1 - d0 || 1)) * (r1 - r0);
    f.inv = (p) => d0 + ((p - r0) / (r1 - r0)) * (d1 - d0);
    return f;
  }
  function ticks(min, max, count = 5) {
    const span = max - min || 1;
    const raw = span / count, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((st) => span / st <= count) || 10 * mag;
    const out = [];
    for (let t = Math.ceil(min / step - 1e-9) * step; t <= max + 1e-9; t += step) out.push(+t.toFixed(10));
    return out;
  }
  function niceDomain(lo, hi, pad = 0.06) {
    const span = hi - lo || Math.abs(hi) || 1;
    const floor0 = lo >= 0, ceil0 = hi <= 0;
    lo -= span * pad; hi += span * pad;
    if (floor0) lo = Math.max(0, lo);
    if (ceil0) hi = Math.min(0, hi);
    const t = ticks(lo, hi, 5); const step = t.length > 1 ? t[1] - t[0] : span;
    return [Math.floor(lo / step) * step, Math.ceil(hi / step) * step];
  }

  /* ---------- tooltip ---------- */
  let tip;
  function tipEl() { if (!tip) { tip = h("div", { class: "tip", "aria-hidden": "true" }); document.body.append(tip); } return tip; }
  function showTip(x, y, { title, rows = [], note }) {
    const t = tipEl(); t.replaceChildren();
    if (title) t.append(h("div", { class: "tt", text: title }));
    for (const r of rows) {
      const row = h("div", { class: "tr" });
      if (r.color) row.append(h("span", { class: "tk", style: { borderTopColor: r.color, borderTopStyle: r.dash ? "dashed" : "solid" } }));
      row.append(h("span", { class: "tv", text: r.value }));
      if (r.label) row.append(h("span", { class: "tl", text: r.label }));
      t.append(row);
    }
    if (note) t.append(h("div", { class: "tn", text: note }));
    t.classList.add("on");
    const pad = 14, w = t.offsetWidth, hh = t.offsetHeight;
    let left = x + pad, top = y + pad;
    if (left + w > innerWidth - 8) left = x - w - pad;
    if (left < 8) left = 8;
    if (top + hh > innerHeight - 8) top = y - hh - pad;
    t.style.left = left + "px"; t.style.top = Math.max(8, top) + "px";
  }
  function hideTip() { if (tip) tip.classList.remove("on"); }
  function tipAtEl(el, content) { const r = el.getBoundingClientRect(); showTip(r.left + r.width / 2, r.top, content); }

  /* ---------- registry: re-render on resize & theme change ---------- */
  const registry = new Set();
  function mount(el, render) {
    const entry = { el, render, w: 0 };
    const run = () => { entry.w = el.clientWidth; el.replaceChildren(); render(el, entry.w); };
    entry.run = run; registry.add(entry); run();
    new ResizeObserver(() => { if (Math.abs(el.clientWidth - entry.w) > 2) run(); }).observe(el);
    return entry;
  }
  function rerenderAll() { for (const e of registry) if (e.el.isConnected) e.run(); }

  /* ---------- legend, segmented control, data table ---------- */
  function legend(items) {
    return h("ul", { class: "legend" }, items.map((it) =>
      h("li", {}, h("span", { class: "key-" + (it.kind || "line"), style: it.kind === "rect" || it.kind === "dot" || it.kind === "band" ? { background: it.color } : { borderTopColor: it.color } }), it.name)));
  }
  function seg(label, options, value, onChange) {
    const wrap = h("div", { class: "ctl" });
    const group = h("div", { class: "seg", role: "group", "aria-label": label });
    const btns = options.map(([val, text]) => h("button", { type: "button", "aria-pressed": String(val === value), text, on: { click: () => { btns.forEach((b) => b.setAttribute("aria-pressed", String(b === btn(val)))); onChange(val); } } }));
    const btn = (val) => btns[options.findIndex((o) => o[0] === val)];
    group.append(...btns);
    wrap.append(h("span", { class: "ctl-label", text: label + " " }), group);
    return wrap;
  }
  function dataTable(caption, cols, rows) {
    const d = h("details", { class: "tv" }, h("summary", { text: "Show the numbers as a table" }));
    const t = h("table", { class: "data" }, h("caption", { class: "small muted", style: { textAlign: "left", paddingBottom: "6px" }, text: caption }));
    t.append(h("thead", {}, h("tr", {}, cols.map((c) => h("th", { class: c.num ? "num" : null, scope: "col", text: c.label })))));
    t.append(h("tbody", {}, rows.map((r) => h("tr", {}, cols.map((c) => h("td", { class: c.num ? "num" : null, text: c.get(r) }))))));
    d.append(h("div", { class: "tablewrap" }, t));
    return d;
  }

  /* ---------- line chart with crosshair ---------- */
  // opts: series [{name, color, pts:[[x,y]], band:[[x,lo,hi]], dash, width, endLabel}],
  //       xType 'time'|'num', xLog, xFmt, xTickFmt, yFmt, yTickFmt, yDomain, zero, markers [{x,label}],
  //       shade [{x0,x1,label}], dots [{x,y,color,label,r}], height, ariaLabel, xTicks, onHover(x)
  function lineChart(el, opts) {
    return mount(el, (root, W) => {
      const H = opts.height || 300;
      const narrow = W < 520;
      const nLab = (opts.markers?.length || 0) + (opts.shade || []).filter((x) => x.label).length;
      const m = { t: !nLab ? 14 : narrow ? 14 + 16 * nLab : 30, r: opts.right ?? (narrow ? 14 : 24), b: 34, l: opts.left ?? 50 };
      let labRow = 0; // on narrow screens each label gets its own line above the plot
      const labY = () => (narrow ? 14 + 16 * labRow++ : m.t - 10);
      const all = opts.series.flatMap((se) => se.pts.concat((se.band || []).flatMap((b) => [[b[0], b[1]], [b[0], b[2]]])));
      const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]).filter((y) => y != null);
      const xd = opts.xDomain || [Math.min(...xs), Math.max(...xs)];
      let yd = opts.yDomain || niceDomain(Math.min(...ys, opts.zero ? 0 : Infinity), Math.max(...ys, opts.zero ? 0 : -Infinity));
      const x = scale(xd[0], xd[1], m.l, W - m.r, opts.xLog);
      const y = scale(yd[0], yd[1], H - m.b, m.t);
      const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": opts.ariaLabel || "" });
      // shading
      for (const sh of opts.shade || []) {
        svg.append(s("rect", { x: x(sh.x0), y: m.t, width: Math.max(0, x(sh.x1) - x(sh.x0)), height: H - m.b - m.t, fill: "var(--shade)" }));
        if (sh.label) { const cx = (x(sh.x0) + x(sh.x1)) / 2; svg.append(s("text", { x: narrow ? Math.min(Math.max(cx, m.l + 40), W - m.r - 40) : cx, y: labY(), "text-anchor": "middle", class: "t-ink", text: sh.label })); }
      }
      // grid + y axis
      const g = s("g", { class: "grid" });
      const yt = opts.yTicks || ticks(yd[0], yd[1], narrow ? 4 : 5);
      for (const t of yt) {
        g.append(s("line", { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t) }));
        svg.append(s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end", style: "font-variant-numeric: tabular-nums", text: (opts.yTickFmt || opts.yFmt || String)(t) }));
      }
      svg.prepend(g);
      if (opts.zero && yd[0] < 0 && yd[1] > 0) svg.append(s("line", { class: "axis", x1: m.l, x2: W - m.r, y1: y(0), y2: y(0) }));
      svg.append(s("line", { class: "axis", x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b }));
      // x ticks
      let xt = opts.xTicks ? opts.xTicks(narrow) : ticks(xd[0], xd[1], narrow ? 4 : 7);
      for (const t of xt) svg.append(s("text", { x: x(t), y: H - m.b + 20, "text-anchor": "middle", text: (opts.xTickFmt || opts.xFmt || String)(t) }));
      // markers
      for (const mk of opts.markers || []) {
        const ly = labY(), px = x(mk.x);
        const anchor = narrow ? (px > W * 0.55 ? "end" : "start") : mk.anchor || "start";
        svg.append(s("line", { x1: px, x2: px, y1: ly + 4, y2: H - m.b, stroke: "var(--ink)", "stroke-width": 1, opacity: 0.55 }));
        svg.append(s("text", { x: px + (anchor === "end" ? -6 : 6), y: ly, "text-anchor": anchor, class: "t-ink", text: mk.label }));
      }
      // bands then lines
      for (const se of opts.series) if (se.band?.length) {
        const top = se.band.map((b) => `${x(b[0])},${y(b[2])}`), bot = se.band.slice().reverse().map((b) => `${x(b[0])},${y(b[1])}`);
        svg.append(s("polygon", { points: top.concat(bot).join(" "), fill: se.color, opacity: 0.14 }));
      }
      for (const se of opts.series) {
        const segs = []; let cur = [];
        for (const p of se.pts) { if (p[1] == null) { if (cur.length) segs.push(cur); cur = []; } else cur.push(p); }
        if (cur.length) segs.push(cur);
        for (const sg of segs) svg.append(s("polyline", { points: sg.map((p) => `${x(p[0])},${y(p[1])}`).join(" "), fill: "none", stroke: se.color, "stroke-width": se.width || 2, "stroke-linejoin": "round", "stroke-linecap": "round", "stroke-dasharray": se.dash ? "5 4" : null }));
        if (se.endLabel && !narrow) {
          const last = se.pts.filter((p) => p[1] != null).at(-1);
          svg.append(s("text", { x: x(last[0]) + 8, y: y(last[1]) + 4 + (se.endDy || 0), class: "t-ink", text: se.endLabel }));
        }
      }
      for (const d of opts.dots || []) {
        svg.append(s("circle", { cx: x(d.x), cy: y(d.y), r: (d.r || 5) + 2, fill: "var(--surface)" }));
        svg.append(s("circle", { cx: x(d.x), cy: y(d.y), r: d.r || 5, fill: d.color }));
        if (d.label) svg.append(s("text", { x: x(d.x) + (d.dx ?? 10), y: y(d.y) + (d.dy ?? -10), "text-anchor": d.anchor || "start", class: "t-strong", text: d.label }));
      }
      // crosshair + keyboard
      const xsAll = [...new Set(opts.series.flatMap((se) => se.pts.map((p) => p[0])))].sort((a, b) => a - b);
      const xh = s("line", { class: "xhair", y1: m.t, y2: H - m.b, visibility: "hidden" });
      const hl = s("g", {});
      svg.append(xh, hl);
      const hit = s("rect", { class: "hit", x: m.l, y: 0, width: W - m.l - m.r, height: H, tabindex: 0, "aria-label": (opts.ariaLabel || "Chart") + ". Use left and right arrow keys to read values." });
      svg.append(hit);
      let idx = -1;
      function at(i, cx, cy) {
        idx = Math.max(0, Math.min(xsAll.length - 1, i));
        const xv = xsAll[idx], px = x(xv);
        xh.setAttribute("x1", px); xh.setAttribute("x2", px); xh.setAttribute("visibility", "visible");
        hl.replaceChildren();
        const rows = [];
        for (const se of opts.series) {
          const p = se.pts.find((q) => q[0] === xv); if (!p || p[1] == null) continue;
          hl.append(s("circle", { cx: px, cy: y(p[1]), r: 6, fill: "var(--surface)" }), s("circle", { cx: px, cy: y(p[1]), r: 4, fill: se.color }));
          const b = (se.band || []).find((q) => q[0] === xv);
          rows.push({ color: se.color, dash: se.dash, value: (opts.yFmt || String)(p[1]), label: se.name + (b ? ` (${(opts.yFmt || String)(b[1])} to ${(opts.yFmt || String)(b[2])})` : "") });
        }
        const r = svg.getBoundingClientRect();
        showTip(cx ?? r.left + (px / W) * r.width, cy ?? r.top + 20, { title: (opts.xFmt || String)(xv), rows, note: opts.tipNote?.(xv) });
        opts.onHover?.(xv);
      }
      function nearest(clientX) {
        const r = svg.getBoundingClientRect(); const px = ((clientX - r.left) / r.width) * W; const xv = x.inv(px);
        let best = 0, bd = Infinity; xsAll.forEach((q, i) => { const d = Math.abs(q - xv); if (d < bd) { bd = d; best = i; } });
        return best;
      }
      hit.addEventListener("pointermove", (e) => at(nearest(e.clientX), e.clientX, e.clientY));
      hit.addEventListener("pointerleave", () => { xh.setAttribute("visibility", "hidden"); hl.replaceChildren(); hideTip(); });
      hit.addEventListener("focus", () => at(idx < 0 ? xsAll.length - 1 : idx));
      hit.addEventListener("blur", () => { xh.setAttribute("visibility", "hidden"); hl.replaceChildren(); hideTip(); });
      hit.addEventListener("keydown", (e) => {
        if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); at(idx + (e.key === "ArrowRight" ? 1 : -1)); }
      });
      root.append(svg);
    });
  }

  /* ---------- forest plot: estimate + confidence interval per row ---------- */
  // opts: rows [{label, sub, est, lo, hi, color, muted, tip}], fmt, unit, xDomain, ariaLabel, zeroLabel
  function forest(el, opts) {
    return mount(el, (root, W) => {
      const narrow = W < 560, rowH = narrow ? 64 : 50, m = { t: 8, r: 18, b: 30, l: 14 };
      const H = m.t + m.b + rowH * opts.rows.length;
      const vals = opts.rows.flatMap((r) => [r.lo ?? r.est, r.hi ?? r.est]).concat(0);
      const xd = opts.xDomain || niceDomain(Math.min(...vals), Math.max(...vals), 0.04);
      const x = scale(xd[0], xd[1], m.l, W - m.r);
      const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": opts.ariaLabel || "" });
      const g = s("g", { class: "grid" });
      for (const t of ticks(xd[0], xd[1], W < 520 ? 4 : 6)) {
        g.append(s("line", { x1: x(t), x2: x(t), y1: m.t, y2: H - m.b }));
        svg.append(s("text", { x: x(t), y: H - m.b + 20, "text-anchor": "middle", style: "font-variant-numeric: tabular-nums", text: (opts.tickFmt || opts.fmt)(t) }));
      }
      svg.append(g);
      svg.append(s("line", { x1: x(0), x2: x(0), y1: m.t, y2: H - m.b, stroke: "var(--ink)", "stroke-width": 1, opacity: 0.6 }));
      opts.rows.forEach((r, i) => {
        const cy = m.t + i * rowH + (narrow ? 48 : 34);
        const col = r.muted ? "var(--muted-mark)" : r.color || "var(--c1)";
        const row = s("g", { class: "row", tabindex: 0, role: "listitem", "aria-label": `${r.label}: ${opts.fmt(r.est)}${r.lo != null ? `, 95% interval ${opts.fmt(r.lo)} to ${opts.fmt(r.hi)}` : ""}` });
        row.append(s("rect", { class: "hit", x: 0, y: cy - (narrow ? 44 : 30), width: W, height: rowH }));
        row.append(s("text", { x: m.l, y: cy - (narrow ? 30 : 14), class: "t-ink", text: r.label }));
        if (r.sub) row.append(s("text", { x: narrow ? m.l : W - m.r, y: cy - 14, "text-anchor": narrow ? "start" : "end", style: narrow ? "font-size: 11.5px" : null, text: r.sub }));
        if (r.lo != null) row.append(s("line", { x1: x(r.lo), x2: x(r.hi), y1: cy, y2: cy, stroke: col, "stroke-width": 2.5, "stroke-linecap": "round" }));
        row.append(s("circle", { class: "ring", cx: x(r.est), cy, r: 8, fill: "var(--surface)", stroke: "transparent", "stroke-width": 1.5 }));
        row.append(s("circle", { cx: x(r.est), cy, r: 5.5, fill: col }));
        const show = (ev) => { row.classList.add("on"); const c = { title: r.label, rows: [{ color: col, value: opts.fmt(r.est), label: r.lo != null ? `95% interval ${opts.fmt(r.lo)} to ${opts.fmt(r.hi)}` : "" }], note: r.tip }; ev && ev.clientX ? showTip(ev.clientX, ev.clientY, c) : tipAtEl(row, c); };
        const hide = () => { row.classList.remove("on"); hideTip(); };
        row.addEventListener("pointermove", show); row.addEventListener("pointerleave", hide);
        row.addEventListener("focus", () => show()); row.addEventListener("blur", hide);
        svg.append(row);
      });
      root.append(svg);
    });
  }

  /* ---------- horizontal bars (grouped) ---------- */
  // opts: cats [{label, values:[...], tip}], series [{name,color}], fmt, ariaLabel, max
  function bars(el, opts) {
    return mount(el, (root, W) => {
      const n = opts.series.length, bh = n > 1 ? 16 : 22, gap = 2, labelH = 22;
      const groupH = labelH + n * bh + (n - 1) * gap + 18;
      const m = { t: 4, r: 12, b: 6, l: 0 };
      const H = m.t + m.b + groupH * opts.cats.length;
      const max = opts.max || Math.max(...opts.cats.flatMap((c) => c.values)) || 1;
      const labelRoom = 76;
      const x = scale(0, max, m.l, W - m.r - labelRoom);
      const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, height: H, role: "img", "aria-label": opts.ariaLabel || "" });
      opts.cats.forEach((c, i) => {
        const top = m.t + i * groupH;
        svg.append(s("text", { x: 0, y: top + 15, class: "t-ink", text: c.label }));
        c.values.forEach((val, j) => {
          const y0 = top + labelH + j * (bh + gap), wv = Math.max(0, x(val) - x(0));
          const r = Math.min(4, wv / 2, bh / 2);
          const path = `M${x(0)},${y0} h${Math.max(0, wv - r)} a${r},${r} 0 0 1 ${r},${r} v${bh - 2 * r} a${r},${r} 0 0 1 ${-r},${r} h${-Math.max(0, wv - r)} z`;
          const se = opts.series[j];
          const grp = s("g", { class: "row", tabindex: 0, "aria-label": `${c.label}, ${se.name}: ${opts.fmt(val)}` });
          grp.append(s("rect", { class: "hit", x: 0, y: y0 - 1, width: W, height: bh + 2 }));
          grp.append(s("path", { d: path, fill: se.color }));
          grp.append(s("text", { x: x(0) + wv + 6, y: y0 + bh / 2 + 4.5, class: j === n - 1 ? "t-strong" : "t-ink", text: opts.fmt(val) }));
          const content = { title: c.label, rows: opts.series.map((ss, k) => ({ color: ss.color, value: opts.fmt(c.values[k]), label: ss.name })), note: c.tip };
          grp.addEventListener("pointermove", (e) => showTip(e.clientX, e.clientY, content));
          grp.addEventListener("pointerleave", hideTip);
          grp.addEventListener("focus", () => tipAtEl(grp, content)); grp.addEventListener("blur", hideTip);
          svg.append(grp);
        });
      });
      root.append(svg);
    });
  }

  /* ---------- theme toggle ---------- */
  function initTheme(btn) {
    const set = (t) => { document.documentElement.setAttribute("data-theme", t); btn.setAttribute("aria-label", t === "dark" ? "Switch to light mode" : "Switch to dark mode"); btn.setAttribute("aria-pressed", String(t === "dark")); rerenderAll(); };
    btn.addEventListener("click", () => set(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"));
    set("light");
  }

  return { h, s, v, fmt, minus, scale, ticks, niceDomain, showTip, hideTip, tipAtEl, mount, rerenderAll, legend, seg, dataTable, lineChart, forest, bars, initTheme };
})();
