/* charts.js: small, accessible charts for the site, drawn with HTML and CSS (bars, dots, intervals)
   or SVG (timelines), so text stays at reading size on every screen.

   Every chart is a <figure>: a title that says what to see, the chart, a legend when there are two
   or more series, a note on the source, and "Show the numbers", a plain table of the same data.
   Colors come from classes (.c-1, .c-2, .c-3, .c-hi, .c-muted) defined in style.css with light and
   dark steps, checked for color-blind separation; identity is never color alone (legends, labels).
   Hover or tap any mark for its tooltip (the site's data-tip). Uses el() and svg() from app.js. */

const CHART_FMT = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

function chartFigure({ title, sub, legend, body, table, note, cls }) {
  return el("figure", { class: `chart${cls ? ` ${cls}` : ""}` },
    el("figcaption", {}, el("b", { class: "chart-title" }, title), sub ? el("span", { class: "chart-sub" }, sub) : null),
    legend && legend.length > 1 ? el("ul", { class: "chart-legend", "aria-label": "Legend" },
      legend.map((l) => el("li", {}, el("span", { class: `swatch ${l.cls}`, "aria-hidden": "true" }), l.name))) : null,
    body,
    note ? el("p", { class: "chart-note" }, note) : null,
    table ? el("details", { class: "chart-table" }, el("summary", {}, "Show the numbers"),
      el("div", { class: "table-wrap" }, el("table", {},
        el("thead", {}, el("tr", {}, table.head.map((h) => el("th", {}, h)))),
        el("tbody", {}, table.rows.map((r) => el("tr", {}, r.map((c) => el("td", {}, c)))))))) : null);
}

/* Horizontal bars. rows: [{label, value, cls, tip, href, group}]; groups: [{id, name}] puts a
   heading above each group's rows. Bars share one scale from zero. */
function barChart({ title, sub, rows, groups, legend, note, unit = "", max, table }) {
  const top = max ?? Math.max(1, ...rows.map((r) => r.value));
  const row = (r) => {
    const label = r.href ? el("a", { href: r.href, class: "bar-label" }, r.label) : el("span", { class: "bar-label" }, r.label);
    return el("div", { class: "bar-row", title: r.tip || `${r.label}: ${CHART_FMT(r.value)}${unit}` },
      label,
      el("span", { class: "bar-track", "aria-hidden": "true" },
        r.value > 0 ? el("span", { class: `bar ${r.cls || "c-1"}`, style: `width:${Math.max(0.6, (100 * r.value) / top)}%` }) : null),
      el("span", { class: `bar-val${r.value === 0 ? " is-zero" : ""}` }, `${CHART_FMT(r.value)}${unit}`));
  };
  const body = el("div", { class: "bars", role: "list" },
    groups ? groups.map((g) => {
      const rs = rows.filter((r) => r.group === g.id);
      return rs.length ? [el("p", { class: "bar-group" }, g.name), rs.map(row)] : null;
    }) : rows.map(row));
  return chartFigure({ title, sub, legend, body, note,
    table: table || { head: ["", "Value"], rows: rows.map((r) => [r.label, `${CHART_FMT(r.value)}${unit}`]) } });
}

/* Columns over time, stacked by series. cols: [{label, parts: {seriesId: n}, tip}];
   series: [{id, name, cls}]. A 2px surface gap separates the stacked segments. */
function columnChart({ title, sub, cols, series, note }) {
  const top = Math.max(1, ...cols.map((c) => series.reduce((a, s) => a + (c.parts[s.id] || 0), 0)));
  const body = el("div", { class: "cols-chart" },
    el("div", { class: "cols-plot" }, cols.map((c) => {
      const total = series.reduce((a, s) => a + (c.parts[s.id] || 0), 0);
      return el("div", { class: "col", title: c.tip || `${c.label}: ${total}` },
        el("span", { class: "col-total" }, total ? String(total) : ""),
        el("div", { class: "col-stack", style: `height:${(100 * total) / top}%` },
          series.slice().reverse().map((s) => (c.parts[s.id] ? el("span", { class: `seg ${s.cls}`, style: `flex-grow:${c.parts[s.id]}` }) : null))),
        el("span", { class: "col-label" }, c.label));
    })));
  return chartFigure({ title, sub, legend: series.map((s) => ({ cls: s.cls, name: s.name })), body, note,
    table: { head: ["", ...series.map((s) => s.name), "Total"],
      rows: cols.map((c) => [c.label, ...series.map((s) => String(c.parts[s.id] || 0)), String(series.reduce((a, s) => a + (c.parts[s.id] || 0), 0))]) } });
}

/* One row per item, one panel per measure, each on its own scale: a dot where the item scores.
   panels: [{id, name, max, fmt}]; rows: [{label, href, values: {panelId: {v, text}}}] */
function dotPanels({ title, sub, panels, rows, note }) {
  const body = el("div", { class: "dotp", style: `--panels:${panels.length}` },
    el("span", { class: "dotp-h" }), panels.map((p) => el("span", { class: "dotp-h", title: p.tip || p.name }, p.name)),
    rows.map((r) => [
      r.href ? el("a", { href: r.href, class: "dotp-label" }, r.label) : el("span", { class: "dotp-label" }, r.label),
      panels.map((p) => {
        const x = r.values[p.id];
        return el("span", { class: "dotp-cell", title: x ? `${r.label}, ${p.name}: ${x.text}` : `${r.label}: not rated by ${p.name}` },
          el("span", { class: "dotp-track", "aria-hidden": "true" }),
          x ? el("span", { class: "dotp-dot c-1", style: `left:${(100 * x.v) / p.max}%` }) : el("span", { class: "dotp-none" }, "–"),
          x ? el("span", { class: "dotp-val", style: `left:${(100 * x.v) / p.max}%` }, x.text) : null);
      })]));
  return chartFigure({ title, sub, body, note,
    table: { head: ["", ...panels.map((p) => p.name)], rows: rows.map((r) => [r.label, ...panels.map((p) => (r.values[p.id] ? r.values[p.id].text : "–"))]) } });
}

/* A unit chart: one dot per item, stacked in columns by period. items: [{period, tip, href, cls}];
   periods: [{id, label}] in order. */
function unitColumns({ title, sub, periods, items, legend, note, onPick }) {
  const by = Object.fromEntries(periods.map((p) => [p.id, []]));
  for (const it of items) if (by[it.period]) by[it.period].push(it);
  const most = Math.max(1, ...periods.map((p) => by[p.id].length));
  /* empty periods shrink to a thin gap, so the busy ones keep their room */
  const body = el("div", { class: "units", style: `--uw:${Math.ceil(most / 10)}` }, periods.map((p) => el("div", {
    class: `unit-col${by[p.id].length ? "" : " is-empty"}`, title: by[p.id].length ? null : `${p.label}: none` },
    by[p.id].length ? null : el("span", { class: "unit-gap", "aria-hidden": "true" }),
    el("div", { class: "unit-stack" }, by[p.id].map((it) => el(it.href || onPick ? "button" : "span", {
      type: it.href || onPick ? "button" : null, class: `unit ${it.cls || "c-1"}`, title: it.tip, "aria-label": it.tip,
      onclick: onPick ? () => onPick(it) : null }))),
    el("span", { class: "unit-label" }, p.label))));
  return chartFigure({ title, sub, legend, body, note,
    table: { head: ["Period", "Entries"], rows: periods.map((p) => [p.label, String(by[p.id].length)]) } });
}

/* Ratings with their uncertainty: a dot at the rating and a bar over about ±2 standard errors,
   on one Elo scale, with the 1500 start marked. rows: [{label, rating, se, n, href}] */
function ratingChart({ title, sub, rows, note }) {
  const lo = Math.min(1500, ...rows.map((r) => r.rating - 2 * r.se)), hi = Math.max(1500, ...rows.map((r) => r.rating + 2 * r.se));
  const pad = (hi - lo) * 0.05 || 50, a = lo - pad, b = hi + pad;
  const x = (v) => (100 * (v - a)) / (b - a);
  const body = el("div", { class: "rate" }, rows.map((r) => el("div", { class: "rate-row",
    title: `${r.label}: ${Math.round(r.rating)}, likely between ${Math.round(r.rating - 2 * r.se)} and ${Math.round(r.rating + 2 * r.se)}; ${r.n} verdict${r.n === 1 ? "" : "s"}` },
    r.href ? el("a", { href: r.href, class: "rate-label" }, r.label) : el("span", { class: "rate-label" }, r.label),
    el("span", { class: "rate-track", "aria-hidden": "true" },
      el("span", { class: "rate-ref", style: `left:${x(1500)}%` }),
      el("span", { class: "rate-ci", style: `left:${x(r.rating - 2 * r.se)}%;width:${x(r.rating + 2 * r.se) - x(r.rating - 2 * r.se)}%` }),
      el("span", { class: "rate-dot c-1", style: `left:${x(r.rating)}%` })),
    el("span", { class: "rate-val" }, String(Math.round(r.rating))))));
  return chartFigure({ title, sub, body, note: note || "The dot is the rating; the bar spans about two standard errors either side. The thin line marks 1500, where everything starts.",
    table: { head: ["", "Rating", "Likely range", "Verdicts"], rows: rows.map((r) => [r.label, String(Math.round(r.rating)), `${Math.round(r.rating - 2 * r.se)} to ${Math.round(r.rating + 2 * r.se)}`, String(r.n)]) } });
}

/* A dated path as a strip: years along the bottom, one dot per milestone, colored by the axis it
   serves, stacked when several fall in one year. Drawn at the container's real width.
   points: [{year, cls, tip, href, pick}] (pick: called on click or Enter); from, to: years. */
function pathStrip({ points, from, to, width, label }) {
  const W = Math.max(300, Math.min(width || 720, 1100)), H = 74, L = 14, R = 14, base = 50;
  const x = (y) => L + ((W - L - R) * (y - from)) / Math.max(1, to - from);
  const stack = {};
  const marks = points.map((p) => {
    const k = (stack[p.year] = (stack[p.year] || 0) + 1);
    const cy = base - 10 - (k - 1) * 13;
    const dot = svg("circle", { cx: x(p.year), cy, r: 5.5, class: `strip-dot ${p.cls}`, "data-tip": p.tip, tabindex: "0", role: "img", "aria-label": p.tip });
    if (p.pick) {
      dot.addEventListener("click", p.pick);
      dot.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); p.pick(); } });
    }
    return p.href ? svg("a", { href: p.href }, dot) : dot;
  });
  const span = to - from, step = span > 40 ? 10 : span > 16 ? 5 : span > 8 ? 2 : 1;
  const ticks = [];
  for (let y = Math.ceil(from / step) * step; y <= to; y += step) {
    ticks.push(svg("line", { x1: x(y), x2: x(y), y1: base, y2: base + 5, class: "strip-tick" }),
      svg("text", { x: x(y), y: base + 18, class: "strip-year", "text-anchor": "middle" }, String(y)));
  }
  return svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "strip", role: "group", "aria-label": label || "Milestones by year" },
    svg("line", { x1: L, x2: W - R, y1: base, y2: base, class: "strip-axis" }), ticks, marks);
}

/* Two ratings against each other: one dot per item. rows: [{label, x, y, href, n}] */
function scatterChart({ title, sub, rows, xName, yName, note, width }) {
  const W = Math.max(300, Math.min(width || 560, 640)), H = Math.round(W * 0.62), L = 44, B = 34, T = 10, R = 12;
  const xs = rows.map((r) => r.x), ys = rows.map((r) => r.y);
  const ext = (v) => { const lo = Math.min(1500, ...v), hi = Math.max(1500, ...v), p = (hi - lo) * 0.12 || 60; return [lo - p, hi + p]; };
  const [x0, x1] = ext(xs), [y0, y1] = ext(ys);
  const X = (v) => L + ((W - L - R) * (v - x0)) / (x1 - x0), Y = (v) => T + ((H - T - B) * (y1 - v)) / (y1 - y0);
  const plot = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "scatter", role: "group", "aria-label": title },
    svg("line", { x1: X(1500), x2: X(1500), y1: T, y2: H - B, class: "sc-ref" }),
    svg("line", { x1: L, x2: W - R, y1: Y(1500), y2: Y(1500), class: "sc-ref" }),
    svg("line", { x1: L, x2: W - R, y1: H - B, y2: H - B, class: "sc-axis" }),
    svg("line", { x1: L, x2: L, y1: T, y2: H - B, class: "sc-axis" }),
    svg("text", { x: (L + W - R) / 2, y: H - 8, class: "sc-name", "text-anchor": "middle" }, `${xName} →`),
    svg("text", { x: 12, y: (T + H - B) / 2, class: "sc-name", "text-anchor": "middle", transform: `rotate(-90 12 ${(T + H - B) / 2})` }, `${yName} →`),
    rows.map((r) => {
      const dot = svg("circle", { cx: X(r.x), cy: Y(r.y), r: 6, class: "sc-dot c-1", tabindex: "0", role: "img",
        "data-tip": `${r.label}: ${xName.toLowerCase()} ${Math.round(r.x)}, ${yName.toLowerCase()} ${Math.round(r.y)}`, "aria-label": r.label });
      return r.href ? svg("a", { href: r.href }, dot) : dot;
    }));
  return chartFigure({ title, sub, body: el("div", { class: "scatter-wrap" }, plot), note,
    table: { head: ["", xName, yName], rows: rows.map((r) => [r.label, String(Math.round(r.x)), String(Math.round(r.y))]) } });
}

/* Values over days on one axis from zero: one 2px line per series, an optional dashed reference
   (a starting point), the last value labeled at the end of each line, and a crosshair with every
   series' value for the day under the pointer. series: [{name, cls, points: [[day, value]]}],
   refs: [{name, value}], fmt: value -> text. Days are "YYYY-MM-DD". */
function lineChart({ title, sub, series, refs = [], fmt, note, width, label }) {
  const W = Math.max(300, Math.min(width || 640, 720)), H = 190, L = 44, R = 118, T = 12, B = 26;
  const days = [...new Set(series.flatMap((s) => s.points.map((p) => p[0])))].sort();
  const t = (d) => Date.parse(`${d}T00:00:00Z`);
  const t0 = t(days[0]), t1 = Math.max(t(days[days.length - 1]), t0 + 86400000);
  const top = Math.max(...series.flatMap((s) => s.points.map((p) => p[1])), ...refs.map((r) => r.value)) * 1.2 || 1;
  const X = (d) => L + ((W - L - R) * (t(d) - t0)) / (t1 - t0), Y = (v) => T + (H - T - B) * (1 - v / top);
  const nice = [0.5, 1, 2, 2.5, 5, 10].map((m) => m * 10 ** Math.floor(Math.log10(top / 4))).find((s) => top / s <= 4.5) || top / 4;
  const grid = [];
  for (let v = 0; v <= top + 1e-12; v += nice) {
    grid.push(svg("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: v ? "lc-grid" : "lc-axis" }),
      svg("text", { x: L - 6, y: Y(v) + 4, class: "lc-tick", "text-anchor": "end" }, fmt(v)));
  }
  const short = (d) => { const [y, m, dd] = d.split("-"); return `${Number(dd)} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(m) - 1]}${days.length > 300 ? ` ${y}` : ""}`; };
  const xlabels = [days[0], days.length > 1 ? days[days.length - 1] : null].filter(Boolean).map((d, i) =>
    svg("text", { x: X(d), y: H - 8, class: "lc-tick", "text-anchor": i ? "end" : "start" }, short(d)));
  const refMarks = refs.map((r) => svg("line", { x1: L, x2: W - R, y1: Y(r.value), y2: Y(r.value), class: "lc-ref" }));
  /* labels at the right edge (each line's last value, then each reference), nudged apart so they never overlap */
  const labels = [...series.filter((s) => s.points.length).map((s) => ({ y: Y(s.points[s.points.length - 1][1]), cls: "lc-endlabel",
    text: `${s.name} ${fmt(s.points[s.points.length - 1][1])}` })),
  ...refs.map((r) => ({ y: Y(r.value), cls: "lc-reflabel", text: `${r.name} ${fmt(r.value)}` }))].sort((a, b) => a.y - b.y);
  for (let i = 1; i < labels.length; i++) if (labels[i].y - labels[i - 1].y < 13) labels[i].y = labels[i - 1].y + 13;
  const lines = series.map((s) => {
    const pts = s.points.map((p) => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(" ");
    const last = s.points[s.points.length - 1];
    return [s.points.length > 1 ? svg("polyline", { points: pts, class: `lc-line ${s.cls}` }) : null,
      last ? svg("circle", { cx: X(last[0]), cy: Y(last[1]), r: 4, class: `lc-end ${s.cls}` }) : null];
  });
  const endLabels = labels.map((l) => svg("text", { x: W - R + 8, y: l.y + 4, class: l.cls }, l.text));
  /* one hit column per day: the crosshair and a tooltip with every value that day */
  const colW = days.length > 1 ? (W - L - R) / (days.length - 1) : 24;
  const hover = days.map((d) => {
    const vals = series.map((s) => { const p = s.points.find((q) => q[0] === d); return p ? `${s.name} ${fmt(p[1])}` : null; }).filter(Boolean);
    return svg("g", { class: "lc-hit", "data-tip": `${short(d)} ${d.slice(0, 4)}: ${vals.join(" · ")}`, tabindex: "0", role: "img", "aria-label": `${d}: ${vals.join(", ")}` },
      svg("rect", { x: Math.max(L - colW / 2, X(d) - colW / 2), y: T, width: colW, height: H - T - B, class: "lc-col" }),
      svg("line", { x1: X(d), x2: X(d), y1: T, y2: H - B, class: "lc-cross" }));
  });
  const plot = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "linechart", role: "group", "aria-label": label || title },
    grid, refMarks, lines, endLabels, xlabels, hover);
  const head = ["Day", ...series.map((s) => s.name)];
  const rows = days.slice().reverse().map((d) => [d, ...series.map((s) => { const p = s.points.find((q) => q[0] === d); return p ? fmt(p[1]) : "–"; })]);
  return chartFigure({ title, sub, legend: series.map((s) => ({ cls: s.cls, name: s.name })), body: el("div", { class: "lc-wrap" }, plot), note,
    table: { head, rows } });
}

/* When people say something will happen: one row per person on one axis of years. A dot is a single
   date in their latest words, a bar the range their words allow (fading out where they leave the far
   end open), hollow dots their earlier statements, joined by a thin line to show how far they moved.
   A dashed line marks today; refs are dotted reference lines with a label. Dates past `to` sit in a
   "later" band at the right edge with their year written beside them.
   rows: [{label, href, tag, tip, muted, cur: {from, to, at, open, kind, key, tip}, earlier: [{key, tip}]}]
   refs: [{year, name, tip}]; today, from, to: decimal years. */
function whenChart({ title, sub, rows, refs = [], today, from, to, note, table, legend }) {
  const band = 8;   /* percent of the track kept for dates past `to` */
  const X = (y) => (y > to ? 100 - band / 2 : ((100 - band) * (Math.max(from, y) - from)) / (to - from));
  const pct = (v) => `${v.toFixed(2)}%`;
  const ticks = [];
  for (let y = Math.ceil(from / 5) * 5; y <= to; y += 5) ticks.push(y);
  const overlay = (axis) => [
    today >= from && today <= to ? el("span", { class: "when-today", style: `left:${pct(X(today))}` }, axis ? el("span", { class: "when-today-k" }, "Today") : null) : null,
    refs.map((r) => el("span", { class: "when-ref", style: `left:${pct(X(r.year))}` }, axis ? el("span", { class: "when-ref-k" }, r.name) : null)),
    el("span", { class: "when-later" })];
  const mark = (cls, left, tip, extra = {}) => el("span", Object.assign({ class: cls, style: `left:${pct(left)}`, title: tip, tabindex: "0", role: "img", "aria-label": tip }, extra));
  const row = (r) => {
    const c = r.cur;
    const keys = [...r.earlier.map((e) => e.key), c.key].filter((k) => k !== undefined && k !== null);
    const lo = Math.min(...keys), hi = Math.max(...keys);
    const a = c.from !== undefined && c.from !== null ? X(c.from) : null;
    const b = c.to !== undefined && c.to !== null ? X(c.to) : null;
    const past = (y) => (y > to ? el("span", { class: "when-far", style: `left:${pct(X(y))}` }, c.kind === "never" ? "not foreseeable" : String(Math.floor(y))) : null);
    return el("div", { class: `when-row${r.muted ? " is-muted" : ""}`, title: r.tip },
      el("span", { class: "when-label" }, r.href ? el("a", { href: r.href }, r.label) : r.label, r.tag ? el("span", { class: "when-tag" }, r.tag) : null),
      el("span", { class: "when-track" },
        overlay(false),
        keys.length > 1 && hi > lo ? el("span", { class: "when-path", style: `left:${pct(X(lo))};width:${pct(X(hi) - X(lo))}` }) : null,
        a !== null && b !== null && b > a ? el("span", { class: "when-range", style: `left:${pct(a)};width:${pct(b - a)}` }) : null,
        c.open ? el("span", { class: "when-fade", style: `left:${pct(b ?? a ?? X(c.key))}` }) : null,
        r.earlier.map((e) => mark("when-old", X(e.key), e.tip)),
        c.at !== undefined && c.at !== null ? mark("when-dot c-1", X(c.at), c.tip)
          : c.kind === "never" ? mark("when-dot when-never", X(to + 1), c.tip)
          : mark("when-hit", X(c.key), c.tip),
        past(c.kind === "never" ? to + 1 : c.at ?? c.to ?? c.from ?? 0)));
  };
  const body = el("div", { class: "when" },
    el("div", { class: "when-row when-axis", "aria-hidden": "true" },
      el("span", { class: "when-label" }),
      el("span", { class: "when-track" }, overlay(true),
        ticks.map((y) => el("span", { class: "when-tick", style: `left:${pct(X(y))}` }, String(y))),
        el("span", { class: "when-tick when-tick-later", style: `left:${pct(100 - band / 2)}` }, "Later"))),
    rows.map(row));
  return chartFigure({ title, sub, legend, body, note, table, cls: "when-chart" });
}

/* Calls on a scale people can picture: what $1,000 of computing does each second over time (log scale),
   with reference lines for a mouse brain and a human brain, as in Ray Kurzweil's charts. Each person's face
   sits under the date they made their call, with a thin line up to where computing stood then and an arc to
   the date they say AI will match top human experts, drawn on the human-brain line. Hover, focus or tap a
   face to follow its arc and to show that person's earlier calls, each drawn to its due date on the curve
   and coloured by how it turned out.
   series: [[iso date, log10 value, label]]; refs: [{id, name, log10, tip}]; target: the ref id arcs land on;
   calls: [{id, person, initials, img, said, target, never, tip}]; extras: [{person, said, due, outcome, label, tip}]
   (outcome: right | wrong | graded | open); show: labels of series points to name on the chart. */
const decYear = (iso) => { const [y, m, d] = String(iso).split("-").map(Number); return y + ((m || 1) - 1) / 12 + ((d || 1) - 1) / 365; };
const SUP = { "-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹" };
const pow10 = (n) => `10${String(n).split("").map((c) => SUP[c] || c).join("")}`;
function callChart({ title, sub, series, refs, target, calls, extras = [], show = [], today, from, to, unit, note, table, legend, width, breakAt, breakFrac = 0.2 }) {
  const W = Math.max(660, Math.min(width || 920, 1100)), L = 50, R = 120, r = 14;
  const plotT = 26, plotB = 330, headY = 378, H = 440, row2 = 32;
  const pw = W - L - R, cut = breakAt && breakAt > from && breakAt < to ? breakAt : null;
  const X = (y0) => {
    const y = Math.min(to, Math.max(from, y0));
    if (!cut) return L + (pw * (y - from)) / (to - from);
    return y < cut ? L + (pw * breakFrac * (y - from)) / (cut - from) : L + pw * (breakFrac + ((1 - breakFrac) * (y - cut)) / (to - cut));
  };
  const pts = series.map(([d, v, m]) => [decYear(d), v, m]).filter(([t]) => t >= from - 1 && t <= to);
  const vals = [...pts.map((x) => x[1]), ...refs.map((x) => x.log10)];
  const lo = Math.floor(Math.min(...vals) / 2) * 2, hi = Math.ceil((Math.max(...vals) + 2.5) / 2) * 2;
  const Y = (v) => plotB - ((plotB - plotT) * (Math.min(hi, Math.max(lo, v)) - lo)) / (hi - lo);
  /* the curve between data points, interpolated in log space; flat before the first and after the last */
  const at = (yr) => {
    if (!pts.length) return lo;
    if (yr <= pts[0][0]) return pts[0][1];
    for (let k = 1; k < pts.length; k++) if (yr <= pts[k][0]) { const [t0, v0] = pts[k - 1], [t1, v1] = pts[k]; return v0 + ((v1 - v0) * (yr - t0)) / Math.max(1e-6, t1 - t0); }
    return pts[pts.length - 1][1];
  };
  const goal = refs.find((x) => x.id === target) || refs[0];
  const grid = [];
  for (let v = lo; v <= hi; v += 2) grid.push(svg("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), class: "cc-grid" }),
    svg("text", { x: L - 6, y: Y(v) + 4, class: "cc-tick", "text-anchor": "end" }, pow10(v)));
  const years = [];
  if (cut) { for (let y = Math.ceil(from / 20) * 20; y < cut - 4; y += 20) years.push(y); for (let y = cut; y <= to; y += 5) years.push(y); }
  else { const step = to - from > 40 ? 10 : 5; for (let y = Math.ceil(from / step) * step; y <= to; y += step) years.push(y); }
  for (const y of years) grid.push(svg("text", { x: X(y), y: plotB + 16, class: "cc-tick", "text-anchor": "middle" }, String(y)));
  if (cut) grid.push(svg("rect", { x: L, y: plotT, width: X(cut) - L, height: plotB - plotT, class: "cc-squeezed" }),
    svg("text", { x: L + 6, y: plotT + 28, class: "cc-tick" }, `${from}–${cut} squeezed`),
    svg("path", { d: `M${X(cut) - 4},${plotB + 4} l4,-8 M${X(cut)},${plotB + 4} l4,-8`, class: "cc-break" }));
  const refLines = refs.map((x) => svg("g", { class: `cc-ref cc-ref-${x.id}`, "data-tip": x.tip },
    svg("line", { x1: L, x2: W - R, y1: Y(x.log10), y2: Y(x.log10) }),
    svg("text", { x: W - R + 6, y: Y(x.log10) + 4, class: "cc-ref-name" }, x.name)));
  const line = pts.map(([t, v], k) => `${k ? "L" : "M"}${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(" ");
  const dots = pts.map(([t, v, m]) => svg("circle", { cx: X(t), cy: Y(v), r: 3.2, class: "cc-rec", "data-tip": `${m}, ${Math.floor(t)}: ${pow10(Math.round(v))} ${unit}` }));
  const names = pts.filter(([, , m]) => show.includes(m)).map(([t, v, m]) => svg("text", { x: X(t) + 6, y: Y(v) + 13, class: "cc-label" }, m));
  /* where each arc lands on the goal line, stacked where they collide */
  const rows = [];
  const land = calls.map((c) => {
    const tx = c.never ? W - R - 4 : X(c.target);
    let k = 0;
    while ((rows[k] || []).some((x) => Math.abs(x - tx) < 10)) k++;
    (rows[k] = rows[k] || []).push(tx);
    return { tx, ty: Y(goal.log10) - k * 9 };
  });
  /* faces along the bottom in order of when they spoke, spread so they never overlap */
  const order = calls.map((c, i) => ({ i, x: X(c.said) })).sort((a, b) => a.x - b.x);
  const gap = r + 5;   /* faces alternate between two rows, so neighbours in a row sit 2r + 10 apart */
  const blocks = order.map((o) => ({ items: [o], c: o.x }));
  for (let changed = true; changed;) {
    changed = false;
    for (let b = 0; b < blocks.length - 1; b++) {
      const A = blocks[b], B = blocks[b + 1];
      if (B.c - ((B.items.length - 1) * gap) / 2 - (A.c + ((A.items.length - 1) * gap) / 2) < gap) {
        const items = [...A.items, ...B.items];
        blocks.splice(b, 2, { items, c: items.reduce((sum, o) => sum + o.x, 0) / items.length });
        changed = true;
        break;
      }
    }
  }
  const hx = [], hy = [];
  for (const b of blocks) {
    const start = Math.max(L + r, Math.min(b.c - ((b.items.length - 1) * gap) / 2, W - R - r - (b.items.length - 1) * gap));
    b.items.forEach((o, j) => { hx[o.i] = start + j * gap; });
  }
  order.forEach((o, k) => { hy[o.i] = headY + (k % 2) * row2; });
  const faceOf = Object.fromEntries(calls.map((c, i) => [c.person || c.id, i]));
  const extraG = extras.map((e) => {
    const sx = X(e.said), sy = Y(at(e.said)), ex = X(e.due), ey = Y(at(e.due)), fi = faceOf[e.person];
    return svg("g", { class: `call-extra is-${e.outcome}`, "data-person": e.person, "data-tip": e.tip },
      fi !== undefined ? svg("line", { x1: hx[fi], y1: hy[fi] - r, x2: sx, y2: sy, class: "call-leader" }) : null,
      svg("path", { d: `M${sx.toFixed(1)},${sy.toFixed(1)} Q${((sx + ex) / 2).toFixed(1)},${(Math.min(sy, ey) - 46).toFixed(1)} ${ex.toFixed(1)},${ey.toFixed(1)}`, class: "call-arc" }),
      svg("circle", { cx: sx, cy: sy, r: 3, class: "call-from" }),
      svg("circle", { cx: ex, cy: ey, r: 5, class: "call-to" }),
      svg("text", { x: ex + 7, y: ey - 7, class: "cc-label call-extra-label" }, e.label));
  });
  const activate = (g, person, on) => {
    g.closest("svg").querySelectorAll(`.call-extra[data-person="${person}"]`).forEach((x) => x.classList.toggle("is-shown", on));
  };
  const callG = calls.map((c, i) => {
    const sx = X(c.said), sy = Y(at(c.said)), { tx, ty } = land[i], x = hx[i], headY = hy[i];
    const lift = Math.min(70, Math.max(18, (sy - ty) * 0.6));
    const g = svg("g", { class: "call", tabindex: "0", role: "img", "aria-label": c.tip, "data-tip": c.tip },
      svg("line", { x1: x, y1: headY - r, x2: sx, y2: sy, class: "call-leader" }),
      svg("path", { d: `M${sx.toFixed(1)},${sy.toFixed(1)} C${sx.toFixed(1)},${(sy - lift).toFixed(1)} ${(tx - Math.min(60, (tx - sx) * 0.5)).toFixed(1)},${(ty + 4).toFixed(1)} ${tx.toFixed(1)},${ty.toFixed(1)}`, class: "call-arc" }),
      svg("circle", { cx: sx, cy: sy, r: 3, class: "call-from" }),
      svg("circle", { cx: tx, cy: ty, r: 4.5, class: "call-to" }),
      c.img ? [svg("clipPath", { id: `cc-clip-${c.id}` }, svg("circle", { cx: x, cy: headY, r: r - 1 })),
        svg("image", { href: c.img, x: x - r, y: headY - r, width: 2 * r, height: 2 * r, "clip-path": `url(#cc-clip-${c.id})`, preserveAspectRatio: "xMidYMid slice" })]
        : [svg("circle", { cx: x, cy: headY, r: r - 1, class: "call-face" }), svg("text", { x, y: headY + 3.5, class: "call-initials", "text-anchor": "middle" }, c.initials)],
      svg("circle", { cx: x, cy: headY, r, class: "call-ring" }),
      extras.some((e) => e.person === (c.person || c.id)) ? svg("circle", { cx: x + r - 3, cy: headY - r + 3, r: 4.5, class: "call-more" }) : null);
    const p = c.person || c.id;
    g.addEventListener("mouseenter", () => activate(g, p, true));
    g.addEventListener("mouseleave", () => { if (!g.classList.contains("is-pinned")) activate(g, p, false); });
    g.addEventListener("focus", () => activate(g, p, true));
    g.addEventListener("blur", () => { g.classList.remove("is-pinned"); activate(g, p, false); });
    g.addEventListener("click", () => { const on = !g.classList.contains("is-pinned"); g.classList.toggle("is-pinned", on); activate(g, p, on); });
    return g;
  });
  const plot = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "callchart", role: "group", "aria-label": title },
    grid,
    svg("text", { x: L + 6, y: plotT + 12, class: "cc-name" }, unit),
    today >= from && today <= to ? [svg("line", { x1: X(today), x2: X(today), y1: plotT, y2: plotB, class: "cc-today" }),
      svg("text", { x: X(today) + 4, y: plotB - 6, class: "cc-tick" }, "Today")] : null,
    refLines,
    svg("path", { d: line, class: "cc-curve" }), dots, names,
    svg("g", { class: "extras" }, extraG),
    svg("g", { class: "calls" }, callG));
  return chartFigure({ title, sub, legend, body: el("div", { class: "cc-wrap" }, plot), note, table, cls: "call-figure" });
}
