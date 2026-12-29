// COBOL Bench site. Reads data/results.json and data/traces.json (OTLP/JSON),
// both written by `python3 -m cobench run` and copied here by tools/build_site.py.
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) el.append(kid.nodeType ? kid : String(kid));
  return el;
};
const SVGNS = "http://www.w3.org/2000/svg";
const s = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  for (const kid of kids.flat()) if (kid != null) el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return el;
};

const OK = new Set(["exact", "equivalent"]);
const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)", "var(--series-5)", "var(--series-6)", "var(--series-7)"];
const PHASE_SHADES = ["#84b9f3", "#338ced", "#1b64be", "#0f4a96"]; // sequential blue, ordinal
const REF = "gnucobol";

let R, TRACE, C, P, BY, COLOR;

const fmtS = (x) => x == null ? "–" : x >= 10 ? x.toFixed(1) + " s" : x >= 1 ? x.toFixed(2) + " s" : x >= 0.01 ? (x * 1000).toFixed(0) + " ms" : (x * 1000).toFixed(1) + " ms";
const fmtX = (r) => r >= 10 ? r.toFixed(0) + "×" : r >= 1 ? r.toFixed(1) + "×" : r.toFixed(2) + "×";
const med = (r) => r && r.wall ? r.wall.median : null;
const verdictBadge = (v) => {
  const map = {
    exact: ["good", "✓ exact"], equivalent: ["warn", "≈ equivalent"], wrong: ["bad", "✗ wrong"],
    "build-failed": ["na", "no build"], "run-failed": ["bad", "crashed"], timeout: ["bad", "timeout"],
    unavailable: ["na", "n/a"], unchecked: ["na", "unchecked"],
  };
  const [cls, txt] = map[v] || ["na", v];
  return h("span", { class: "badge " + cls }, txt);
};

// ---------------------------------------------------------------- tooltip
const tip = $("#tip");
function showTip(ev, html) {
  tip.innerHTML = html;
  tip.hidden = false;
  const pad = 14, w = tip.offsetWidth, hgt = tip.offsetHeight;
  let x = ev.clientX + pad, y = ev.clientY + pad;
  if (x + w > innerWidth - 8) x = ev.clientX - w - pad;
  if (y + hgt > innerHeight - 8) y = ev.clientY - hgt - pad;
  tip.style.left = x + "px";
  tip.style.top = y + "px";
}
const hideTip = () => (tip.hidden = true);
const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ---------------------------------------------------------------- boot
async function boot() {
  R = await (await fetch("data/results.json")).json();
  try { TRACE = await (await fetch("data/traces.json")).json(); } catch { TRACE = null; }
  C = Object.keys(R.compilers);
  P = Object.keys(R.programs);
  BY = {};
  for (const r of R.results) BY[r.program + "/" + r.compiler] = r;
  COLOR = Object.fromEntries(C.map((c, i) => [c, SERIES[i % SERIES.length]]));
  tiles();
  picker($("#race-picker"), race);
  $("#race-go").addEventListener("click", () => race(currentRace));
  matrix();
  relChart();
  picker($("#phase-picker"), phases);
  traceUI();
  verdicts();
  programs();
  method();
  $("#generated").textContent = `Results generated ${R.generated.replace("T", " ").replace("Z", " UTC")}.`;
}

function picker(el, fn) {
  const btns = P.map((p, i) => h("button", {
    role: "tab", "aria-selected": i === 0 ? "true" : "false", type: "button",
    onclick: () => { btns.forEach((b) => b.setAttribute("aria-selected", "false")); btns[i].setAttribute("aria-selected", "true"); fn(p); },
  }, p.toUpperCase()));
  el.replaceChildren(...btns);
  fn(P[0]);
}

const label = (c) => R.compilers[c].label || c;

// speed-up of compiler c over the reference on program p (only if both correct)
function ratio(p, c) {
  const a = BY[p + "/" + REF], b = BY[p + "/" + c];
  if (!a || !b || !med(a) || !med(b)) return null;
  return med(a) / med(b);
}
function geomean(c) {
  const xs = P.filter((p) => OK.has(BY[p + "/" + c]?.verdict) && OK.has(BY[p + "/" + REF]?.verdict))
    .map((p) => ratio(p, c)).filter((x) => x);
  if (!xs.length) return null;
  return { value: Math.exp(xs.reduce((a, x) => a + Math.log(x), 0) / xs.length), n: xs.length };
}

// ---------------------------------------------------------------- tiles
function tiles() {
  const el = $("#tiles");
  for (const c of C) {
    const g = geomean(c);
    const correct = P.filter((p) => OK.has(BY[p + "/" + c]?.verdict)).length;
    el.append(h("div", { class: "tile" },
      h("div", { class: "swatch", style: `background:${COLOR[c]}` }),
      h("div", { class: "name" }, label(c)),
      h("div", { class: "big" }, c === REF ? "1.0×" : g ? fmtX(g.value) : "–"),
      h("div", { class: "sub" }, c === REF ? "the reference" : "geometric-mean speed vs GnuCOBOL"),
      h("div", { class: "sub" }, `${correct} of ${P.length} programs correct`)));
  }
}

// ---------------------------------------------------------------- race
let currentRace = null, raceTimer = 0;
function race(p) {
  currentRace = p;
  cancelAnimationFrame(raceTimer);
  const track = $("#race-track");
  const lanes = C.map((c) => {
    const r = BY[p + "/" + c] || {};
    const t = med(r);
    const dq = !OK.has(r.verdict);
    const runner = h("div", { class: "runner", style: `background:${COLOR[c]}` }, h("div", { class: "head" }));
    const time = h("div", { class: "time" }, "");
    const lane = h("div", { class: "lane" + (dq ? " dq" : "") },
      h("div", { class: "who" }, h("span", { class: "dot", style: `background:${COLOR[c]}` }), label(c)),
      h("div", { class: "road" }, runner), time);
    return { c, t, dq, runner, time, lane, r };
  });
  track.replaceChildren(...lanes.map((l) => l.lane));
  const times = lanes.filter((l) => l.t).map((l) => l.t);
  const fastestOk = Math.min(...lanes.filter((l) => l.t && !l.dq).map((l) => l.t), Infinity);
  const fastest = isFinite(fastestOk) ? fastestOk : Math.min(...times);
  const slowest = Math.max(...times);
  const scale = Math.min(2000 / fastest, 9000 / slowest); // ms of animation per measured second
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const t0 = performance.now();
  const frame = (now) => {
    let running = false;
    for (const l of lanes) {
      if (!l.t) { l.time.replaceChildren(verdictBadge(l.r.verdict || "unavailable")); continue; }
      const dur = l.t * scale;
      const f = reduce ? 1 : Math.min(1, (now - t0) / dur);
      if (f < 1) running = true;
      l.runner.style.width = `calc(${(f * 100).toFixed(2)}% - ${f * 6}px)`;
      if (f < 1) l.time.textContent = fmtS(l.t * f);
      else if (!l.done) {
        l.done = true;
        l.time.replaceChildren(l.dq ? h("span", {}, verdictBadge(l.r.verdict), " ") : "", fmtS(l.t));
        if (l.dq) l.time.title = "Disqualified: " + l.r.verdict;
      }
    }
    if (running) raceTimer = requestAnimationFrame(frame);
  };
  raceTimer = requestAnimationFrame(frame);
}

// ---------------------------------------------------------------- matrix
function shade(r) {
  if (!r) return "";
  const k = Math.min(1, Math.abs(Math.log10(r)) / 1.5);
  return r >= 1 ? `background: rgba(51,140,237,${(0.1 + 0.55 * k).toFixed(3)})`
                : `background: rgba(235,98,99,${(0.1 + 0.55 * k).toFixed(3)})`;
}
function matrix() {
  const t = $("#matrix");
  t.append(h("tr", {}, h("th", {}, "program"), C.map((c) =>
    h("th", { class: "c" }, h("span", { class: "dot", style: `display:inline-block;margin-right:6px;background:${COLOR[c]}` }), label(c)))));
  for (const p of P) {
    t.append(h("tr", {}, h("td", { class: "p" }, p.toUpperCase()), C.map((c) => {
      const r = BY[p + "/" + c];
      const m = med(r);
      if (!m) return h("td", {}, verdictBadge(r?.verdict || "unavailable"));
      const x = c === REF ? 1 : ratio(p, c);
      const ok = OK.has(r.verdict);
      const td = h("td", { style: ok ? shade(x) : "" },
        h("div", { class: "t" }, fmtS(m)),
        h("div", { class: "x" }, ok ? (c === REF ? "reference" : fmtX(x)) : verdictBadge(r.verdict)));
      td.addEventListener("mousemove", (ev) => showTip(ev, cellTip(p, c)));
      td.addEventListener("mouseleave", hideTip);
      return td;
    })));
  }
  t.append(h("tr", { class: "gm" }, h("td", { class: "p" }, "GEOMEAN"), C.map((c) => {
    const g = c === REF ? { value: 1, n: P.length } : geomean(c);
    return h("td", { style: g ? shade(g.value) : "" }, h("div", { class: "t" }, g ? fmtX(g.value) : "–"),
      h("div", { class: "x" }, g ? `over ${g.n} correct` : ""));
  })));
}
function cellTip(p, c) {
  const r = BY[p + "/" + c];
  const rows = [
    ["median", fmtS(r.wall.median)], ["min / max", `${fmtS(r.wall.min)} / ${fmtS(r.wall.max)}`],
    ["stdev", fmtS(r.wall.stdev)], ["cpu", fmtS(r.cpu?.median)],
    ["peak RSS", r.maxrss_kb ? (r.maxrss_kb / 1024).toFixed(1) + " MiB" : "–"],
    ["build", r.build?.seconds ? fmtS(r.build.seconds) : "–"], ["runs", r.runs], ["output", r.verdict],
  ];
  return `<b>${esc(label(c))} · ${p.toUpperCase()}</b><br>` + rows.map(([k, v]) => `<span class="k">${k}</span> ${esc(v)}`).join("<br>");
}

// ---------------------------------------------------------------- relative chart (dot plot, log x)
function relChart() {
  $("#legend-rel").replaceChildren(...C.map((c) => h("span", {}, h("span", { class: "dot", style: `background:${COLOR[c]}` }), label(c))));
  const pts = [];
  for (const p of P) for (const c of C) { const x = ratio(p, c); if (x) pts.push({ p, c, x, ok: OK.has(BY[p + "/" + c].verdict) }); }
  const lo = Math.min(0.25, ...pts.map((d) => d.x)), hi = Math.max(4, ...pts.map((d) => d.x));
  const L = Math.log10(lo) - 0.05, H = Math.log10(hi) + 0.05;
  const W = 1000, ML = 90, MR = 20, row = 34, MT = 10, MB = 34;
  const Hh = MT + row * P.length + MB;
  const X = (v) => ML + ((Math.log10(v) - L) / (H - L)) * (W - ML - MR);
  const svg = s("svg", { viewBox: `0 0 ${W} ${Hh}`, role: "img", "aria-label": "Speed relative to GnuCOBOL per program" });
  const ticks = [];
  for (let e = Math.floor(L); e <= Math.ceil(H); e++) for (const m of [1, 2, 5]) { const v = m * 10 ** e; if (Math.log10(v) >= L && Math.log10(v) <= H) ticks.push(v); }
  for (const v of ticks) {
    svg.append(s("line", { x1: X(v), x2: X(v), y1: MT, y2: Hh - MB, stroke: v === 1 ? "#777" : "var(--grid)", "stroke-dasharray": v === 1 ? "4 4" : "", "stroke-width": 1 }));
    svg.append(s("text", { x: X(v), y: Hh - MB + 18, "text-anchor": "middle" }, v >= 1 ? v + "×" : v + "×"));
  }
  svg.append(s("text", { x: W - MR, y: Hh - 2, "text-anchor": "end" }, "faster →"));
  svg.append(s("text", { x: ML, y: Hh - 2, "text-anchor": "start" }, "← slower"));
  P.forEach((p, i) => {
    const y = MT + row * i + row / 2;
    svg.append(s("text", { x: ML - 12, y: y + 4, "text-anchor": "end", class: "lbl" }, p.toUpperCase()));
    svg.append(s("line", { x1: ML, x2: W - MR, y1: y, y2: y, stroke: "#242424" }));
    C.forEach((c, j) => {
      const d = pts.find((q) => q.p === p && q.c === c);
      if (!d) return;
      const cy = y + (j - (C.length - 1) / 2) * 3; // a nudge so equal values don't hide each other
      const g = s("g", { tabindex: 0 });
      g.append(s("circle", { cx: X(d.x), cy, r: 16, fill: "transparent" }));
      g.append(s("circle", { cx: X(d.x), cy, r: 6, fill: d.ok ? COLOR[c] : "var(--surface-1)", stroke: d.ok ? "var(--surface-1)" : COLOR[c], "stroke-width": 2 }));
      g.addEventListener("mousemove", (ev) => showTip(ev, cellTip(p, c) + `<br><span class="k">vs GnuCOBOL</span> ${fmtX(d.x)}`));
      g.addEventListener("mouseleave", hideTip);
      svg.append(g);
    });
  });
  $("#rel-chart").replaceChildren(svg);
}

// ---------------------------------------------------------------- phases (stacked bars)
function phases(p) {
  const names = R.programs[p].phases;
  const rows = C.map((c) => ({ c, r: BY[p + "/" + c] })).filter((d) => med(d.r));
  const max = Math.max(...rows.map((d) => med(d.r)));
  const W = 1000, ML = 150, MR = 90, row = 40, MT = 34;
  const Hh = MT + row * rows.length + 10;
  const X = (v) => (v / max) * (W - ML - MR);
  const svg = s("svg", { viewBox: `0 0 ${W} ${Hh}`, role: "img", "aria-label": `Phase durations for ${p}` });
  // legend row
  let lx = ML;
  [...names, "startup + other"].forEach((n, i) => {
    const fill = i < names.length ? PHASE_SHADES[i % PHASE_SHADES.length] : "url(#hatch)";
    svg.append(s("rect", { x: lx, y: 6, width: 12, height: 12, rx: 3, fill }));
    const t = s("text", { x: lx + 18, y: 16 }, n);
    svg.append(t);
    lx += 30 + n.length * 7.6;
  });
  const defs = s("defs");
  const pat = s("pattern", { id: "hatch", width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  pat.append(s("rect", { width: 6, height: 6, fill: "#2c2c2c" }), s("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: "#5a5a5a", "stroke-width": 2 }));
  defs.append(pat);
  svg.prepend(defs);
  rows.forEach(({ c, r }, i) => {
    const y = MT + i * row;
    svg.append(s("circle", { cx: 8, cy: y + 13, r: 5, fill: COLOR[c] }));
    svg.append(s("text", { x: 20, y: y + 17, class: "lbl" }, label(c)));
    let x = ML;
    const segs = names.map((n, k) => ({ n, v: r.phases?.[n] || 0, fill: PHASE_SHADES[k % PHASE_SHADES.length] }));
    const other = Math.max(0, med(r) - segs.reduce((a, q) => a + q.v, 0));
    segs.push({ n: "startup + other", v: other, fill: "url(#hatch)" });
    for (const q of segs) {
      const w = X(q.v);
      if (w <= 0) continue;
      const rect = s("rect", { x, y: y + 2, width: Math.max(1, w - 2), height: 22, rx: 3, fill: q.fill });
      rect.addEventListener("mousemove", (ev) => showTip(ev, `<b>${esc(label(c))}</b> · ${esc(q.n)}<br>${fmtS(q.v)} (${((q.v / med(r)) * 100).toFixed(0)}%)`));
      rect.addEventListener("mouseleave", hideTip);
      svg.append(rect);
      x += w;
    }
    svg.append(s("text", { x: x + 8, y: y + 18, class: "lbl" }, fmtS(med(r)) + (OK.has(r.verdict) ? "" : "  ✗")));
  });
  $("#phase-chart").replaceChildren(svg);
}

// ---------------------------------------------------------------- trace waterfall
function spansFromOtlp() {
  const out = [];
  for (const rs of TRACE?.resourceSpans || []) for (const ss of rs.scopeSpans || []) for (const sp of ss.spans || []) {
    const attrs = {};
    for (const a of sp.attributes || []) attrs[a.key] = Object.values(a.value)[0];
    out.push({ id: sp.spanId, parent: sp.parentSpanId || "", name: sp.name, start: BigInt(sp.startTimeUnixNano), end: BigInt(sp.endTimeUnixNano), attrs, err: sp.status?.code === 2, msg: sp.status?.message || "" });
  }
  return out;
}
function traceUI() {
  if (!TRACE) { $("#waterfall").textContent = "No trace in this build."; return; }
  const spans = spansFromOtlp();
  const kids = {};
  for (const sp of spans) (kids[sp.parent] ||= []).push(sp);
  for (const k in kids) kids[k].sort((a, b) => (a.start < b.start ? -1 : 1));
  const cs = $("#trace-compiler"), ps = $("#trace-program");
  cs.replaceChildren(...C.map((c) => h("option", { value: c }, label(c))));
  ps.replaceChildren(...P.map((p) => h("option", { value: p }, p.toUpperCase())));
  $("#trace-id").textContent = "trace " + (R.otel?.trace_id || "");
  const draw = () => {
    const root = spans.find((sp) => sp.name === "cobench.benchmark" && sp.attrs["cobol.compiler"] === cs.value && sp.attrs["cobol.program"] === ps.value);
    const wf = $("#waterfall");
    if (!root) { wf.textContent = "No spans for this pair."; return; }
    const rows = [];
    const walk = (sp, depth) => { rows.push([sp, depth]); for (const k of kids[sp.id] || []) walk(k, depth + 1); };
    walk(root, 0);
    const t0 = root.start, span = Number(root.end - root.start) || 1;
    wf.replaceChildren(...rows.map(([sp, d]) => {
      const left = (Number(sp.start - t0) / span) * 100, width = (Number(sp.end - sp.start) / span) * 100;
      const dur = Number(sp.end - sp.start) / 1e9;
      const isPhase = !sp.name.startsWith("cobench.");
      const color = sp.name === "cobench.build" ? "#666" : isPhase ? PHASE_SHADES[1] : COLOR[cs.value];
      let nm = sp.name;
      if (sp.name === "cobench.run") nm += sp.attrs["cobench.warmup"] ? " (warm-up)" : ` #${Number(sp.attrs["cobench.rep"]) + 1}`;
      const bar = h("div", { class: "wf-bar" + (sp.err ? " err" : ""), style: `left:${left}%;width:${width}%;background:${color};opacity:${isPhase ? 1 : 0.85}` });
      const area = h("div", { class: "wf-bar-area" }, bar, h("div", { class: "wf-dur", style: left + width > 82 ? `right:${100 - left + 0.5}%` : `left:calc(${left + width}% + 6px)` }, fmtS(dur)));
      const row = h("div", { class: "wf-row" }, h("div", { class: "wf-name", style: `padding-left:${d * 16}px` }, nm), area);
      row.addEventListener("mousemove", (ev) => showTip(ev, `<b>${esc(sp.name)}</b><br><span class="k">duration</span> ${fmtS(dur)}` +
        Object.entries(sp.attrs).slice(0, 12).map(([k, v]) => `<br><span class="k">${esc(k)}</span> ${esc(v)}`).join("") + (sp.msg ? `<br><span class="k">status</span> ${esc(sp.msg)}` : "")));
      row.addEventListener("mouseleave", hideTip);
      return row;
    }));
  };
  cs.addEventListener("change", draw);
  ps.addEventListener("change", draw);
  draw();
}

// ---------------------------------------------------------------- verdicts
function verdicts() {
  const el = $("#verdicts");
  const shown = R.results.filter((r) => r.verdict !== "exact");
  if (!shown.length) { el.append(h("div", { class: "verdict" }, "Every program printed exactly the expected output on every compiler.")); return; }
  const order = { wrong: 0, "run-failed": 1, timeout: 1, "build-failed": 2, equivalent: 3 };
  shown.sort((a, b) => (order[a.verdict] ?? 9) - (order[b.verdict] ?? 9));
  for (const r of shown) {
    const box = h("div", { class: "verdict" }, h("div", { class: "hd" }, verdictBadge(r.verdict),
      h("span", { class: "dot", style: `background:${COLOR[r.compiler]}` }), label(r.compiler), " · ", r.program.toUpperCase()));
    if (r.verdict === "equivalent") box.append(h("p", {}, "Same values, different DISPLAY formatting. Counted as correct."));
    if (r.verdict === "build-failed") box.append(h("p", {}, "Did not compile:"), h("div", { class: "diff" }, (r.build?.error || "").split("\n").slice(0, 6).join("\n")));
    if (r.diff?.length) {
      const d = h("div", { class: "diff" });
      for (const x of r.diff) d.append(h("div", { class: "want" }, `- line ${x.line}: ${x.want}`), h("div", { class: "got" }, `+ line ${x.line}: ${x.got}`));
      box.append(d);
    }
    if (r.error) box.append(h("div", { class: "diff" }, r.error.split("\n").slice(-6).join("\n")));
    el.append(box);
  }
}

// ---------------------------------------------------------------- programs
function programs() {
  const el = $("#program-cards");
  for (const p of P) {
    const info = R.programs[p];
    const card = h("button", { class: "pcard", type: "button", onclick: () => openSource(p) },
      h("div", { class: "nm" }, info.title || p.toUpperCase()),
      h("p", {}, info.about),
      h("div", { class: "meta" }, `${info.lines} lines · phases: ${info.phases.join(", ")}`));
    el.append(card);
  }
  $("#source-close").addEventListener("click", () => $("#source-dlg").close());
  $("#source-dlg").addEventListener("click", (ev) => { if (ev.target.id === "source-dlg") ev.target.close(); });
}
const KW = /\b(IDENTIFICATION|PROGRAM-ID|DATA|DIVISION|WORKING-STORAGE|SECTION|PROCEDURE|PERFORM|UNTIL|END-PERFORM|COMPUTE|ADD|SUBTRACT|FROM|TO|MOVE|IF|ELSE|END-IF|DISPLAY|STOP|RUN|PIC|VALUE|OCCURS|TIMES|USAGE|COMP-3|EVALUATE|WHEN|OTHER|END-EVALUATE|TRUE|STRING|UNSTRING|DELIMITED|BY|INTO|SIZE|SPACE|SPACES|INSPECT|TALLYING|REPLACING|ALL|FOR|NOT|AND|OR)\b/g;
async function openSource(p) {
  const text = await (await fetch(`data/programs/${p}.cbl`)).text();
  const body = $("#source-body");
  body.replaceChildren(...text.replace(/\n$/, "").split("\n").map((ln) => {
    const span = h("span", { class: "ln" });
    if (ln.slice(6, 7) === "*") { span.append(h("span", { class: "cm" }, ln)); return span; }
    // strings first, then keywords in the rest
    const parts = ln.split(/("[^"]*")/);
    for (const part of parts) {
      if (part.startsWith('"')) span.append(h("span", { class: part.startsWith('"OTEL') ? "ot" : "st" }, part));
      else {
        let last = 0;
        for (const m of part.matchAll(KW)) {
          span.append(part.slice(last, m.index), h("span", { class: "kw" }, m[0]));
          last = m.index + m[0].length;
        }
        span.append(part.slice(last));
      }
    }
    return span;
  }));
  $("#source-title").textContent = `programs/${p}.cbl`;
  $("#source-dlg").showModal();
}

// ---------------------------------------------------------------- method
function method() {
  const ct = $("#compiler-table");
  for (const c of C) {
    const info = R.compilers[c];
    const kids = [h("a", { href: info.url }, info.label), h("br"), h("span", { class: "fine" }, info.kind), h("br"), h("code", {}, info.version || "")];
    if (info.ref) kids.push(h("br"), h("span", { class: "fine" }, "at " + info.ref.slice(0, 12)));
    if (info.note) kids.push(h("br"), h("span", { class: "fine" }, info.note));
    ct.append(h("tr", {}, h("td", {}, h("span", { class: "dot", style: `display:inline-block;margin-right:6px;background:${COLOR[c]}` }), c), h("td", {}, kids)));
  }
  const host = R.host || {};
  const rows = [["generated", R.generated], ["runs", `${R.warmup} warm-up + ${R.reps} timed per benchmark`], ["cpu", `${host.cpu} (${host.cores} cores)`], ["os", host.os], ["where", host.runner || "–"], ["trace id", R.otel?.trace_id]];
  for (const [k, v] of rows) $("#env-table").append(h("tr", {}, h("td", {}, k), h("td", {}, v || "–")));
}

boot().catch((e) => { document.querySelector("main").prepend(h("div", { class: "wrap card" }, "Could not load results: " + e)); console.error(e); });
