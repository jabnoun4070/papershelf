/* Paper: draws a rebuilt page or an exercise sheet. The editor and the PDF use the same drawing, so both look alike. */
"use strict";
(() => {
const NS = "http://www.w3.org/2000/svg";
const s = (t, a, ...k) => { const e = document.createElementNS(NS, t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) e.setAttribute(n, v); e.append(...k.flat().filter(x => x != null && x !== false)); return e; };
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n === "style" ? Object.assign(e.style, v) : e.setAttribute(n, v); e.append(...k.flat(3).filter(x => x != null && x !== false)); return e; };
const FAMILY = {"newsreader": "Newsreader", "newsreader-display": "Newsreader Display", "tinos": "Tinos", "caladea": "Caladea", "eb-garamond": "EB Garamond", "gelasio": "Gelasio", "playfair-display": "Playfair Display", "source-sans-3": "Source Sans 3", "arimo": "Arimo", "carlito": "Carlito", "montserrat": "Montserrat", "caveat": "Caveat", "noto-naskh-arabic": "Noto Naskh Arabic"};
const CTX = document.createElement("canvas").getContext("2d");
const wide = (font, r, t) => { CTX.font = `${r.i ? "italic " : ""}${r.b ? "700 " : "400 "}100px '${FAMILY[font] || font}', 'Tinos', serif`; return CTX.measureText(t).width / 100; };

/* ---------- a rebuilt page ---------- */
const round = i => { const [a, b, c, d] = (i.r || [0, 0, 0, 0]).map(v => Math.min(v, i.w / 2, i.h / 2)), {x, y, w, h: t} = i; return `M${x + a} ${y}H${x + w - b}${b ? `A${b} ${b} 0 0 1 ${x + w} ${y + b}` : ""}V${y + t - c}${c ? `A${c} ${c} 0 0 1 ${x + w - c} ${y + t}` : ""}H${x + d}${d ? `A${d} ${d} 0 0 1 ${x} ${y + t - d}` : ""}V${y + a}${a ? `A${a} ${a} 0 0 1 ${x + a} ${y}` : ""}Z`; };
const look = r => ({"font-weight": r.b ? 700 : null, "font-style": r.i ? "italic" : null, "text-decoration": r.u ? "underline" : null});
const words = l => l.runs.flatMap(r => r.f != null ? [["", r]] : r.t.split(/\s+/).filter(Boolean).map(w => [w, r]));
/* A formula is measured once, in units of its own size. Large signs or small ones: as the paper had it. */
const EM = new Map(), KATEX = ["20px KaTeX_Main", "bold 20px KaTeX_Main", "italic 20px KaTeX_Main", "italic 20px KaTeX_Math", "20px KaTeX_AMS", "20px KaTeX_Size1", "20px KaTeX_Size2", "20px KaTeX_Size3", "20px KaTeX_Size4", "20px KaTeX_Caligraphic", "20px KaTeX_Fraktur", "20px KaTeX_Script"];
/* The fonts of the words too, before anything is measured with them: an unloaded bold is measured as something else. */
const letters = pages => Promise.all([...new Set((pages || []).flatMap(m => m.items.flatMap(i => i.lines ? [i.font] : i.say ? ["noto-naskh-arabic"] : [])))].filter(f => FAMILY[f]).flatMap(f => ["", "700 ", "italic ", "italic 700 "].map(k => document.fonts.load(`${k}20px '${FAMILY[f]}'`).catch(() => {}))));
const fonts = () => Promise.all(KATEX.map(f => document.fonts.load(f).catch(() => {})));
const big = t => /\\(lim|sum|int|frac|prod|begin)(?![a-z])/.test(t);
function katex(tex) { const e = h("div", {class: "fset"}); try { window.katex.render(tex, e, {throwOnError: true, trust: false, strict: "ignore"}); } catch { e.textContent = tex; e.className = "fset wrong"; } return e; }
function em(tex) {
  if (EM.has(tex)) return EM.get(tex); const e = katex(tex), dot = h("i", {style: {display: "inline-block", width: 0, height: 0}}), host = h("div", {style: {position: "absolute", left: "-9999px", top: 0, visibility: "hidden", fontSize: "100px"}}, e); e.append(dot); document.body.append(host);
  const a = e.getBoundingClientRect(), b = dot.getBoundingClientRect(), z = host.offsetWidth ? a.width / host.offsetWidth || 1 : 1, r = {w: a.width / z / 100, up: (b.bottom - a.top) / z / 100, down: (a.bottom - b.bottom) / z / 100, bad: e.classList.contains("wrong")}; host.remove(); if (r.w) EM.set(tex, r); return r;
}
/* How a formula stands on the page: {tex, size, w}. The printed width gives its size, when that is near the size of the text. */
function fitted(r, size) {
  const want = r.w && r.h ? r.w / (r.h[0] + r.h[1]) : 0, ways = big(r.f) ? [r.f, "\\displaystyle " + r.f] : [r.f]; let tex = ways[ways.length - 1], m = em(tex);
  if (r.m === "t") { tex = ways[0]; m = em(tex); } else if (!r.m && want && ways.length > 1) { const s = em(ways[0]), tall = q => q.w / Math.max(.2, q.up + q.down); if (Math.abs(Math.log(tall(s) / want)) < Math.abs(Math.log(tall(m) / want)) - .05) { tex = ways[0]; m = s; } }
  const own = r.w && m.w ? r.w / m.w : size, short = m.w < 1.3, z = Math.max(size * (short ? .9 : .78), Math.min(size * (short ? 1.03 : 1.12), own)); return {tex, m, size: z, w: m.w * z, off: r.w ? own / size : 1};
}
/* Once it is edited, a formula keeps the large or small signs that it had. */
const hold = r => { if (r.w && !r.m) r.m = fitted(r, 12).tex === r.f ? "t" : "d"; };
function formula(r, size, colour, x, y) {
  if (r.as === "print" && r.d) return s("path", {d: r.d, fill: colour || "#161616", "fill-rule": "evenodd", transform: `translate(${x} ${(y - r.h[0]).toFixed(2)})`});
  const f = fitted(r, size), {m} = f, e = katex(f.tex); if (r.c && r.h) y += (r.h[1] - r.h[0] + (m.up - m.down) * f.size) / 2; Object.assign(e.style, {display: "block", fontSize: f.size.toFixed(3) + "px", color: colour || "#161616"}); e.setAttribute("data-tex", r.f);
  return s("foreignObject", {x: x.toFixed(2), y: (y - m.up * f.size).toFixed(2), width: (f.w + 2).toFixed(2), height: ((m.up + m.down) * f.size + 1).toFixed(2), style: "overflow:visible"}, e);
}
const long = (i, r, t) => r.f != null ? (r.as === "print" && r.w ? r.w : fitted(r, i.size).w) : wide(i.font, r, t) * i.size * (i.stretch || 1);
/* A line with formulas: each piece at its place, or, once it was edited, one after the other. */
function mixed(i, l) {
  const k = i.stretch || 1, w = words(l), put = l.at && l.at.length === w.length, gap = wide(i.font, {}, " ") * i.size * k, each = w.map(([t, r]) => long(i, r, t)), out = [];
  const close = w.map(([t, r], n) => n && r.f == null && /^[.,;:)?!]/.test(t) && w[n - 1][1].f != null), own = each.reduce((a, b) => a + b, 0) + close.slice(1).filter(c => !c).length * gap, rest = !put && l.w && w.length > 1 ? (l.w - own) / (w.length - 1) : 0, more = rest > -.3 * gap && rest < 1.5 * gap ? rest : 0; let x = l.x, free = -1e9;
  w.forEach(([t, r], n) => {
    if (n && !put) x += each[n - 1] + more + (close[n] ? 0 : gap); let a = put ? l.at[n][0] : x;
    if (put && n && (r.f != null || w[n - 1][1].f != null)) a = Math.max(a, free + (close[n] ? 0 : .2 * i.size)); else if (put && n) a = Math.max(a, free + .22 * i.size);
    free = a + each[n] + (put && r.f == null ? (l.at[n][1] || 0) * k * (t.length - 1) : 0);      /* where the word really ends, its letters set apart or closer */
    if (r.f != null) { const side = put && r.w ? Math.max(0, (r.w - each[n]) / 2) : 0; free += side; out.push(formula(r, i.size, i.colour, a + side, l.y)); return; }
    out.push(s("text", {transform: `translate(${a.toFixed(2)} ${l.y}) scale(${k} 1)`, "font-family": `'${FAMILY[i.font] || i.font}', 'Tinos', serif`, "font-size": i.size, fill: i.colour || "#161616", ...look(r), "letter-spacing": put && Math.abs(l.at[n][1]) > .004 * i.size ? l.at[n][1] : null, "xml:space": "preserve"}, t + " "));
  });
  return out;
}
function text(i) {
  const k = i.stretch || 1, out = [];
  if (i.dir === "rtl") {                       /* letters that join: a line is one piece, and starts at its right end */
    for (const l of i.lines) { const own = l.runs.reduce((a, r) => a + wide(i.font, r, r.t), 0) * i.size, gaps = (l.runs.map(r => r.t).join("").trim().match(/ /g) || []).length, rest = l.w && gaps ? (l.w - own) / gaps : 0; out.push(s("text", {x: (l.x + l.w).toFixed(2), y: l.y, direction: "rtl", "text-anchor": "start", "font-family": `'${FAMILY[i.font] || i.font}', 'Tinos', serif`, "font-size": i.size, fill: i.colour || "#161616", "xml:space": "preserve", "word-spacing": gaps && rest > -.12 * i.size && rest < .9 * i.size ? rest.toFixed(3) : null}, l.runs.map(r => s("tspan", look(r), r.t)))); }
    return out;
  }
  for (const l of i.lines) {
    if (l.runs.some(r => r.f != null)) { out.push(...mixed(i, l)); continue; }
    const w = words(l), head = {transform: `translate(${l.x} ${l.y}) scale(${k} 1)`, "font-family": `'${FAMILY[i.font] || i.font}', 'Tinos', serif`, "font-size": i.size, fill: i.colour || "#161616", "xml:space": "preserve"};
    if (l.at && l.at.length === w.length) { out.push(s("text", head, w.map(([t, r], n) => s("tspan", {x: ((l.at[n][0] - l.x) / k).toFixed(2), ...look(r), "letter-spacing": Math.abs(l.at[n][1]) > .004 * i.size ? l.at[n][1] : null}, t + (n < w.length - 1 ? " " : ""))))); continue; }
    const own = l.runs.reduce((a, r) => a + wide(i.font, r, r.t), 0) * i.size, gaps = (l.runs.map(r => r.t).join("").match(/ /g) || []).length, rest = l.w && gaps ? (l.w / k - own) / gaps : 0;
    out.push(s("text", {...head, "word-spacing": gaps && rest > -.09 * i.size && rest < .9 * i.size ? rest.toFixed(3) : null}, l.runs.map(r => s("tspan", look(r), r.t))));
  }
  return out;
}
function draw(i) {
  if (i.type === "text") return text(i);
  if (i.type === "image" && i.say?.length) return [...i.say.map(l => { const [a, b, c, d] = l.b, w = c * i.w, z = Math.min(d * i.h * .8, w / Math.max(.1, wide("noto-naskh-arabic", {}, l.t))); return s("text", {x: (i.x + (a + c) * i.w).toFixed(2), y: (i.y + (b + .75 * d) * i.h).toFixed(2), direction: "rtl", "text-anchor": "start", "font-family": "'Noto Naskh Arabic', 'Tinos', serif", "font-size": z.toFixed(2), fill: "#ffffff", "aria-hidden": "true"}, l.t); }), draw({...i, say: null})].flat();      /* the words lie under their picture: they can be found and copied */
  if (i.type === "image") return s("image", {x: i.x, y: i.y, width: i.w, height: i.h, preserveAspectRatio: "none", href: i.src});
  if (i.type === "table") return i.cells.map(([a, b, c, d], n) => s("rect", {x: i.x + i.xs[b], y: i.y + i.ys[a], width: i.xs[d] - i.xs[b], height: i.ys[c] - i.ys[a], fill: i.tints?.[n] || i.fill || "none", stroke: i.stroke, "stroke-width": i.sw}));
  if (i.type === "line") return s("line", {x1: i.x0, y1: i.y0, x2: i.x1, y2: i.y1, stroke: i.stroke, "stroke-width": i.sw, "stroke-dasharray": i.dots ? `0 ${+(i.sw * 2.1).toFixed(2)}` : null, "stroke-linecap": i.dots ? "round" : null});
  if (i.type === "path") return s("path", {d: i.d, fill: i.fill, "fill-rule": "evenodd", transform: i.dx || i.dy || i.k ? `translate(${i.dx || 0} ${i.dy || 0})` : null});
  return s("path", {d: round(i), fill: i.fill || "none", stroke: i.stroke || null, "stroke-width": i.stroke ? i.sw || 1 : null});
}
/* What a reader added by hand can be kept or left out, each kind by itself. */
const by = i => i.layer !== "notes" ? "" : i.by || (i.type === "mark" ? "mark" : i.t ? "hand" : "line");
const seen = (i, keep) => { const k = by(i); return !k || (keep === true || keep == null ? true : keep === false ? false : keep[k] !== false); };
function page(m, keep = true) {
  const first = new Map(order(m).map((i, n) => [i, n])), items = [...m.items].sort((a, b) => (a.type === "text") - (b.type === "text") || (a.type === "text" ? (first.get(a) ?? 1e6) - (first.get(b) ?? 1e6) : 0));
  return s("svg", {viewBox: `0 0 ${m.w} ${m.h}`, width: `${m.w}pt`, height: `${m.h}pt`, class: "rpage"}, s("rect", {width: "100%", height: "100%", fill: m.paper || "#ffffff"}), items.filter(i => seen(i, keep)).map(i => s("g", {"data-id": i.id}, draw(i))));
}
/* The order a person reads in: the page is cut into bands, and each band into columns. */
function order(m) {
  const T = m.items.filter(i => i.type === "text" && i.cell == null && i.kind !== "figure_letter" && i.layer !== "notes" || i.type === "image" || i.type === "table" || i.kind === "figure").map(i => ({i, b: box(i)})), out = [];
  const cuts = (l, a, z, least) => { const r = [...l].sort((p, q) => p.b[a] - q.b[a]), g = [[r[0]]]; let end = r[0].b[z]; for (const e of r.slice(1)) { if (e.b[a] > end + least) g.push([]); g[g.length - 1].push(e); end = Math.max(end, e.b[z]); } return g; };
  const walk = l => { if (l.length < 2) return out.push(...l.map(e => e.i)); const rows = cuts(l, 1, 3, -2); if (rows.length > 1) return rows.forEach(walk); const cols = cuts(l, 0, 2, 0); if (cols.length > 1) return cols.forEach(walk); l.sort((p, q) => Math.abs(p.b[1] - q.b[1]) < 6 ? p.b[0] - q.b[0] : p.b[1] - q.b[1]).forEach(e => out.push(e.i)); };
  if (T.length) walk(T); return out;
}
/* A clean version: the same words in one column, whole paragraphs, without the lines and columns of the paper. */
function clean(pages, keep = true) {
  if (window.Rewrite && pages.some(m => m.sheet)) return window.Rewrite.make(pages, keep);
  const art = h("article", {class: "cleanp"}), notes = [], small = []; let last = null;
  for (const m of pages) {
    const frames = m.items.filter(i => !i.layer && i.type === "rect" || i.type === "path" && !i.layer && !["figure", "formula"].includes(i.kind) && i.box && i.box[2] - i.box[0] > 40 && i.box[3] - i.box[1] > 30).map(i => ({i, b: box(i)})), dots = m.items.filter(i => i.type === "path" && !i.layer && i.box && i.box[2] - i.box[0] < 12 && i.box[3] - i.box[1] < 12), marks = m.items.filter(i => by(i) === "mark" && seen(i, keep)), under = m.items.filter(i => by(i) === "line" && seen(i, keep)).map(i => ({b: box(i)}));
    const sizes = m.items.filter(i => i.type === "text").flatMap(i => i.lines.map(() => i.size)).sort((a, b) => a - b), body = sizes[Math.floor(sizes.length / 2)] || 11, inside = i => { const b = box(i), c = [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]; return frames.filter(f => c[0] > f.b[0] && c[0] < f.b[2] && c[1] > f.b[1] && c[1] < f.b[3]).sort((p, q) => (q.b[2] - q.b[0]) * (q.b[3] - q.b[1]) - (p.b[2] - p.b[0]) * (p.b[3] - p.b[1]))[0]; };
    const spans = i => { const out = []; for (const l of i.lines) { const w = words(l), y = l.y - i.size * .35; w.forEach(([t, r], n) => { if (r.f != null) return out.push({f: r.f, r, t: "", end: n === w.length - 1}); const x0 = l.at?.length === w.length ? l.at[n][0] : null, x1 = x0 == null ? null : n < w.length - 1 ? l.at[n + 1][0] : l.x + (l.w || 0), c = x0 == null ? 0 : (x0 + x1) / 2, k = x0 != null && marks.find(q => c > q.x && c < q.x + q.w && y > q.y - 2 && y < q.y + q.h + 2), u = x0 != null && under.some(q => c > q.b[0] - 2 && c < q.b[2] + 2 && q.b[1] - l.y > -2 && q.b[1] - l.y < i.size * .7); out.push({t, b: r.b, i: r.i, u: r.u || u, k: k ? k.fill : "", end: n === w.length - 1}); }); } return out; };
    const box_ = new Map(), into = i => { const f = inside(i); if (!f) return art; if (!box_.has(f.i)) { const e = h("aside", {}); box_.set(f.i, e); art.append(e); } return box_.get(f.i); };
    let cap = null;
    for (const i of order(m)) {
      if (i.type === "image") { last = null; art.append(h("figure", {"data-id": i.id}, h("img", {src: i.src, alt: "", style: {width: Math.min(100, i.w / (m.w * .87) * 100) + "%"}}))); continue; }
      if (i.type === "table") { last = null; const cell = n => m.items.filter(q => q.g === i.g && q.cell === n).sort((a, b) => a.lines[0].y - b.lines[0].y), rows = Array.from({length: i.ys.length - 1}, () => h("tr")); i.cells.map((c, n) => [c, n]).sort((a, b) => a[0][0] - b[0][0] || a[0][1] - b[0][1]).forEach(([[a, b, c, d], n]) => { const T = cell(n), e = h("td", {rowspan: c - a > 1 ? c - a : null, colspan: d - b > 1 ? d - b : null}); for (const t of T) for (const l of t.lines) { const q = h("div"); put(q, spans({...t, lines: [l]})); if (Math.abs(l.x + l.w / 2 - i.x - (i.xs[b] + i.xs[d]) / 2) < .06 * (i.xs[d] - i.xs[b])) q.style.textAlign = "center"; e.append(q); } rows[a].append(e); }); art.append(h("table", {}, h("colgroup", {}, i.xs.slice(1).map((x, n) => h("col", {style: {width: ((x - i.xs[n]) / i.w * 100).toFixed(1) + "%"}}))), h("tbody", {}, rows))); continue; }
      if (i.kind === "figure") { last = null; const [x0, y0, x1, y1] = box(i), own = m.items.filter(q => q.g === i.g && seen(q, keep)), v = s("svg", {viewBox: `${x0} ${y0} ${x1 - x0} ${y1 - y0}`, width: Math.min(100, (x1 - x0) / (m.w * .87) * 100) + "%"}, own.map(q => s("g", {}, draw(q)))); art.append(h("figure", {"data-id": i.id}, v)); continue; }
      const text = i.lines.map(l => l.runs.map(r => r.f != null ? `$${r.f}$` : r.t).join("")).join(" ").trim(); if (["header", "footer", "number", "aside_text"].includes(i.kind) || /^\d{1,4}$/.test(text) && i.lines.length === 1 && i.lines[0].y > m.h * .9) continue;
      if (/^\p{Lu}$/u.test(text) && i.size > 2.2 * body) { cap = text; continue; }                      // the large first letter goes back to its word
      const w = spans(i), at = into(i), y0 = i.lines[0].y, dot = dots.some(d => Math.abs((d.box[1] + d.box[3]) / 2 - y0 + i.size * .3) < i.size * .5 && d.box[2] <= i.x + 2 && i.x - d.box[2] < 26);
      const big = i.size > 1.5 * body, title = i.kind === "doc_title" || big, head = !title && (i.kind === "paragraph_title" || i.lines.length === 1 && text.length < 60 && i.lines[0].runs.every(r => r.b));
      if (cap) { w[0].t = cap + w[0].t; }
      const p = last, joined = p && !cap && !title && !head && !dot && p.at === at && p.size === i.size && p.kind === i.kind && !/^(\d{1,2}|[a-hA-H]|[ivx]{1,4})\s*[)/.°-]/.test(text) && !["figure_title", "footnote"].includes(i.kind) && (Math.abs(y0 - p.y - (i.lead || i.size * 1.2)) < .35 * i.size && Math.abs(i.lines[0].x - (i.lines[1]?.x ?? i.lines[0].x)) < i.size * .6 || !/[.!?:»”)]$/.test(p.text) && /^\p{Ll}/u.test(text)); cap = null;
      if (joined) { put(p.e, w, true); p.y = i.lines[i.lines.length - 1].y; p.text = text; continue; }
      let e; if (title) e = art.querySelector("h1") ? h("p", {class: "sub"}) : h("h1"); else if (head) e = h("h2"); else if (i.kind === "figure_title" || i.kind === "vision_footnote") { const f = art.lastElementChild; e = h("figcaption"); f?.tagName === "FIGURE" ? f.append(e) : art.append(e); put(e, w); last = null; continue; } else if (dot) { let l = at.lastElementChild; if (l?.tagName !== "UL") at.append(l = h("ul")); e = h("li"); put(e, w); l.append(e); last = null; continue; } else if (i.kind === "footnote" || i.kind === "reference") { for (const l of i.lines) { const q = h("p"); put(q, spans({...i, lines: [l]})); small.push(q); } last = null; continue; } else e = h("p", {class: i.align === "center" && i.lines.length < 4 ? "mid" : null});
      if (i.dir === "rtl") e.dir = "rtl";
      put(e, w); at.append(e); last = title || head ? null : {e, at, size: i.size, kind: i.kind, y: i.lines[i.lines.length - 1].y, text};
    }
    for (const i of m.items) if (i.t && seen(i, keep) && by(i) === "hand") notes.push(i);
  }
  if (small.length) art.append(h("footer", {}, small)); if (notes.length) { const g = []; for (const n of notes) { const b = box(n), q = g.find(q => q.some(o => { const c = box(o); return b[0] < c[2] + 12 && b[2] > c[0] - 12 && b[1] - c[3] < 14 && b[1] > c[1]; })); q ? q.push(n) : g.push([n]); } art.append(h("section", {class: "marg"}, h("h2", {}, "Notes in the margin"), g.map(q => h("p", {}, q.map(n => n.t).join(" "))))); }
  return art;
}
/* Words back into sentences: a word cut at the end of a line is whole again. */
function put(e, w, more) {
  let before = more ? e.textContent : "";
  if (more && /\p{L}-$/u.test(before) && /^\p{Ll}/u.test(w[0]?.t || "")) { let n = e; while (n.lastChild) n = n.lastChild; n.data = n.data.replace(/-$/, ""); } else if (more) e.append(" ");
  let node = null, look_ = "", skip = -1; w.forEach((q, n) => { if (n === skip) return; if (q.f != null) { node = null; const x = h("span", {class: "m", dir: "ltr", "data-tex": q.f}); if (big(q.f) && !(q.r.h && q.r.h[0] + q.r.h[1] < 1.5 * (em(q.f).up + em(q.f).down) * 10 && w.length > 1 && !/\\(lim|begin)/.test(q.f))) x.append(katex("\\displaystyle " + q.f)); else x.append(katex(q.f)); const stop = w[n + 1]?.t; if (w[n + 1]?.f == null && /^[.,;:)?!]+$/.test(stop || "")) { e.append(h("span", {class: "nb"}, x, stop)); skip = n + 1; if (n + 2 < w.length) e.append(" "); return; } e.append(x); if (n < w.length - 1 && !/^[.,;:)?!]/.test(stop)) e.append(" "); return; } const cut = q.end && n < w.length - 1 && /\p{L}-$/u.test(q.t) && /^\p{Ll}/u.test(w[n + 1].t), gap = n < w.length - 1 && !(cut || q.end && /\p{L}-$/u.test(q.t)), key = z => `${z.b || 0}${z.i || 0}${z.u || 0}${z.k}`, k = key(q), same = gap && key(w[n + 1]) === k, t = (cut ? q.t.slice(0, -1) : q.t) + (same ? " " : ""); const rest = () => gap && !same && (e.append(" "), node = null); if (node && k === look_) { node.data += t; return void rest(); } node = document.createTextNode(t); look_ = k; let x = node; if (q.b && !/^H\d$/.test(e.tagName)) x = h("b", {}, x); if (q.i) x = h("i", {}, x); if (q.u) x = h("u", {}, x); if (q.k) x = h("mark", {style: {background: q.k}}, x); e.append(x); rest(); });
}
/* The clean version in the signs of the writing desk. name(id) gives the name of a figure. */
function markdown(art, name) {
  const inl = n => [...n.childNodes].map(c => { if (c.nodeType === 3) return c.data.replace(/([*_`$\\#|])/g, "\\$1"); if (c.dataset?.tex != null) return `$${c.dataset.tex.replace(/\s*\n\s*/g, " ")}$`; const t = inl(c); return !t.trim() ? t : c.nodeName === "B" ? `**${t.trim()}**` : c.nodeName === "I" ? `*${t.trim()}*` : t; }).join(""), out = [];
  /* A page that was written again: labels, choices, lines to write on. */
  const said = e => { const L = [...e.children].filter(q => q.className === "lb").map(q => q.textContent).join(" "), x = e.querySelector(":scope>.tx"); return x ? [L, inl(x).trim()].filter(Boolean).join(" ") : inl(e).trim(); };
  const item = (e, deep) => { const x = said(e); if (/^\d+[.)] /.test(x)) return x; if (/^• /.test(x)) return "   ".repeat(deep) + "- " + x.slice(2); if (/^[a-z]{1,4}[.)] /i.test(x)) return "   ".repeat(deep) + "- " + x; const l = e.querySelector(".lb")?.textContent; return l ? `**${l}** ${inl(e.querySelector(".tx")).trim()}` : x; };
  const put = (x, list) => { const p = out[out.length - 1], num = /^\d/.test(x); if (list && p?.list) { p.x += "\n" + x; p.num ||= num; } else out.push({x, list, num}); }, under = () => out[out.length - 1]?.num ? 1 : 0;
  const walk = e => { for (const c of e.children) { const t = c.nodeName;
    if (c.classList.contains("it")) { const l = !c.classList.contains("l0"); put(item(c, c.classList.contains("l1") || c.classList.contains("after") ? 0 : under()), l); continue; }
    if (c.classList.contains("ch")) { const deep = under(); [...c.children].filter(q => q.children.length).sort((a, b) => a.dataset.label.localeCompare(b.dataset.label, "en", {numeric: true})).forEach(q => put(item(q, deep), true)); continue; }
    if (c.classList.contains("wr")) { out.push("…".repeat(40)); continue; }
    if (t === "DIV") { walk(c); continue; }
    if (t === "H1") out.push("# " + inl(c).trim()); else if (t === "H2") out.push("## " + inl(c).trim());
    else if (t === "P") { const x = c.childNodes.length === 1 && c.firstChild.dataset?.tex; out.push(x ? `$$\n${x}\n$$` : inl(c).trim().replace(/^(\d+)([.)])\s/, "$1\\$2 ")); }
    else if (t === "UL") out.push([...c.children].map(l => "- " + inl(l).trim()).join("\n"));
    else if (t === "TABLE") { const g = []; [...c.querySelectorAll("tr")].forEach((r, y) => { g[y] ||= []; let x = 0; for (const d of r.children) { while (g[y][x] != null) x++; const v = (d.children.length && ![...d.childNodes].some(q => q.nodeType === 3 && q.data.trim()) && [...d.children].every(q => /^(DIV|P)$/.test(q.nodeName)) ? [...d.children].map(said) : [inl(d).trim()]).filter(Boolean).join(" / "); for (let a = 0; a < d.rowSpan; a++) for (let b = 0; b < d.colSpan; b++) (g[y + a] ||= [])[x + b] = a || b ? "" : v; x += d.colSpan; } }); const n = Math.max(...g.map(r => r.length)), row = r => "| " + Array.from({length: n}, (_, k) => r[k] || " ").join(" | ") + " |"; out.push([row(g[0]), "|" + " --- |".repeat(n), ...g.slice(1).map(row)].join("\n")); }
    else if (t === "FIGURE") { const q = c.querySelector("figcaption"); out.push(`![${q ? q.textContent.replace(/[\[\]]/g, " ").trim() : ""}](${name(c.dataset.id)})`); } else if (["ASIDE", "FOOTER", "SECTION"].includes(t)) walk(c); } };
  walk(art); return out.map(q => q.x ?? q).filter(Boolean).join("\n\n") + "\n";
}
/* New words in a text: broken into lines again, in the same place and with the same steps. */
function flow(i, runs) {
  const k = i.stretch || 1, old = i.lines, lead = i.lead || i.size * 1.22, out = [], last = old[old.length - 1];
  const x0 = i.align === "center" ? i.x : Math.min(...old.map(l => l.x)), right = Math.max(i.x + i.w, ...old.map(l => l.x + l.w));
  const lines = runs.reduce((a, r) => { if (r.f != null) { a[a.length - 1].push(r); return a; } r.t.split("\n").forEach((t, n) => { if (n) a.push([]); if (t) a[a.length - 1].push({...r, t}); }); return a; }, [[]]);
  const single = old.length === 1 && i.align !== "justify";
  for (const para of lines) {
    const list = para.flatMap(r => r.f != null ? [r] : r.t.split(/\s+/).filter(Boolean).map(t => ({...r, t}))); let cur = [], w = 0;
    const put = end => {
      const n = out.length, o = old[n], x = o && i.align !== "center" && i.dir !== "rtl" ? o.x : x0, room = right - x, r = [];
      for (const q of cur) { const p = r[r.length - 1]; if (q.f != null || p && p.f != null) { if (p && p.f == null) p.t += " "; r.push({...q}); continue; } if (p && !p.b === !q.b && !p.i === !q.i && !p.u === !q.u) p.t += " " + q.t; else { if (p) p.t += " "; r.push({...q}); } }
      out.push({x: i.align === "center" ? (x0 + right) / 2 - w / 2 : x, y: +(o && old.length === lines.length && single ? o.y : old[0].y + n * lead).toFixed(2), w: i.align === "justify" && !end ? room : w, runs: r.length ? r : [{t: ""}]});
      if (r.some(q => q.f != null)) {             // each piece keeps a place, for the paper and for the other program
        const l = out[out.length - 1], shut = (q, m) => m && q.f == null && /^[.,;:)?!]/.test(q.t) && cur[m - 1].f != null, gap = wide(i.font, {}, " ") * i.size * k, more = l.w > w && cur.length > 1 ? Math.min(1.5 * gap, (l.w - w) / (cur.length - 1)) : 0; let a = l.x;
        l.at = cur.map((q, m) => { if (m) a += shut(q, m) ? 0 : gap + more; const from = a; a += long(i, q, q.t); return [+from.toFixed(2), 0, +a.toFixed(2)]; }); l.w = +(a - l.x).toFixed(2);
      }
    };
    const room = () => { const o = old[out.length]; return right - (o && i.align !== "center" && i.dir !== "rtl" ? o.x : x0); };
    for (const q of list) { const a = long(i, q, q.t), b = wide(i.font, q, " ") * i.size * k; if (cur.length && !single && w + b + a > room() * 1.004) { put(false); cur = [q]; w = a; } else { w += (cur.length ? b : 0) + a; cur.push(q); } }
    put(true);
  }
  if (i.dir === "rtl") for (const l of out) { delete l.at; if (i.align !== "center") l.x = +(right - l.w).toFixed(2); }
  i.lines = out; if (single) i.w = Math.max(i.w, out[0].w); i.lead = lead; void last; return i;
}
/* Another word in the place of the one that was read, nearest to x. */
function swap(i, was, now, x) {
  let best = null; for (const l of i.lines) words(l).forEach(([t, r], n) => { if (r.f == null && t === was) { const d = Math.abs((l.at?.[n]?.[0] ?? l.x) - x); if (!best || d < best.d) best = {l, n, d}; } }); if (!best) return false;
  let n = -1; const {l} = best; l.runs = l.runs.map(r => { if (r.f != null) { n++; return r; } return {...r, t: r.t.replace(/\S+/g, t => ++n === best.n ? now : t)}; }); if (/\s/.test(now) || !now) delete l.at; else if (l.at) { const a = l.at, q = a[best.n], own = words(l)[best.n], more = long(i, own[1], own[0]) - ((q[2] ?? a[best.n + 1]?.[0] - .25 * i.size) - q[0]); q[1] = 0; if (more > 0) { if (q[2] != null) q[2] += more; for (const b of a.slice(best.n + 1)) { b[0] += more; if (b[2] != null) b[2] += more; } l.w += more; } } return true;
}
const box = i => { if (i.type === "text") { const up = (l, n, v) => Math.max(v, ...l.runs.filter(r => r.h).map(r => r.h[n])), y0 = Math.min(...i.lines.map(l => l.y - up(l, 0, i.size * .8))), y1 = Math.max(...i.lines.map(l => l.y + up(l, 1, i.size * .28))), x0 = Math.min(...i.lines.map(l => l.x)), x1 = Math.max(...i.lines.map(l => l.x + (l.w || 0))); return [x0, y0, x1, y1]; } if (i.type === "line") return [Math.min(i.x0, i.x1), Math.min(i.y0, i.y1) - 1, Math.max(i.x0, i.x1), Math.max(i.y0, i.y1) + 1]; if (i.type === "path") return i.box ? [i.box[0] + (i.dx || 0), i.box[1] + (i.dy || 0), i.box[2] + (i.dx || 0), i.box[3] + (i.dy || 0)] : [0, 0, 0, 0]; return [i.x, i.y, i.x + i.w, i.y + i.h]; };
function move(i, dx, dy) { const f = v => +v.toFixed(2); if (i.type === "text") { i.x = f(i.x + dx); for (const l of i.lines) { l.x = f(l.x + dx); l.y = f(l.y + dy); if (l.at) for (const a of l.at) { a[0] = f(a[0] + dx); if (a.length > 2) a[2] = f(a[2] + dx); } } } else if (i.type === "line") { i.x0 = f(i.x0 + dx); i.x1 = f(i.x1 + dx); i.y0 = f(i.y0 + dy); i.y1 = f(i.y1 + dy); } else if (i.type === "path") { i.dx = f((i.dx || 0) + dx); i.dy = f((i.dy || 0) + dy); } else { i.x = f(i.x + dx); i.y = f(i.y + dy); } }

/* ---------- an exercise sheet ---------- */
const RTL = /[\u0590-\u08ff]/;
function maths(t, beside) {                                    /* text with formulas between $ signs */
  const out = document.createDocumentFragment(), bits = t.split(/(\$[^$]*\$)/);
  bits.forEach((b, n) => {
    if (b.length > 2 && b.startsWith("$") && b.endsWith("$")) {
      const alone = !beside && bits.length === 3 && !bits[0].trim() && !bits[2].trim(), e = h("span", {class: alone ? "eq" : "m", dir: "ltr"}), tex = b.slice(1, -1);
      try { window.katex.render(!alone && /\\(lim|sum|int|frac|prod)(?![a-z])/.test(tex) ? "\\displaystyle " + tex : tex, e, {throwOnError: true, displayMode: alone, trust: false, strict: "ignore"}); } catch { e.textContent = tex; e.className = "wrong"; e.title = "This formula cannot be drawn. Check its LaTeX."; } out.append(e);
    } else if (b) out.append(b.replace(/\$/g, "")); void n;
  });
  return out;
}
const LABEL = /^(\d{1,2}[).°]|[a-hA-H]\)|[ivx]{1,4}\)|[•▪◦–-](?=\s))\s*/;
function para(t) {
  const deep = t.startsWith("\t"); t = t.trim(); let a = t.match(LABEL), first = "", second = "";
  if (a && /^\d/.test(a[1])) { first = a[1]; t = t.slice(a[0].length); a = t.match(/^([a-h]\))\s*/); if (a) { second = a[1]; t = t.slice(a[0].length); } } else if (a) { second = a[1]; t = t.slice(a[0].length); }
  return h("div", {class: "l" + (first ? " q" : "") + (deep && !first ? " in" : ""), dir: RTL.test(t) ? "rtl" : null}, first && h("b", {class: "n1"}, first), second && h("span", {class: "n2"}, second), h("span", {class: "t"}, maths(t, first || second)));
}
const SAY = {fr: {word: "Exercice", pt: ["pt", "pts"], year: "Année", total: "Note", name: "Nom et prénom", time: "Durée", version: "Version", key: "Réponses", was: "exercice %s de la version A", none: "Réponse à rédiger."}, en: {word: "Exercise", pt: ["pt", "pts"], year: "Year", total: "Mark", name: "Name", time: "Time", version: "Version", key: "Answers", was: "exercise %s of version A", none: "Answer to be written."}, ar: {word: "تمرين", pt: ["ن", "ن"], year: "السنة", total: "العدد", name: "الاسم واللقب", time: "المدة", version: "النسخة", key: "الإجابات", was: "التمرين %s من النسخة A", none: "تحرر الإجابة."}};
const points = e => { const v = parseFloat(String(e.points ?? "").replace(",", ".")); return v > 0 ? v : 0; };
const total = d => d.items.reduce((a, e) => a + points(e), 0);
const comma = (v, l) => String(+(+v).toFixed(2)).replace(".", l === "en" ? "." : ",");
function sheet(d) {
  const H = d.head || {}, L = {font: "Carlito", size: 11, style: "exam", renumber: true, ...d.look}, lang = SAY[H.lang] ? H.lang : "fr", W = SAY[lang], sum = total(d);
  const cell = (k, c) => H[k] ? h("div", {class: c || k}, H[k]) : null;
  const ver = d.version ? `${W.version} ${d.version}` : "", none = !["school", "teacher", "title", "subject", "klass", "year", "time", "name"].some(k => H[k]);
  const head = none ? ver && h("p", {class: "ver"}, h("b", {}, ver)) : L.style === "plain" ? h("header", {class: "hp"}, h("h1", {}, H.title || ""), h("p", {}, [H.subject, H.klass, H.teacher, H.year, H.time && `${W.time} : ${H.time}`, ver].filter(Boolean).join("   |   ")))
    : h("header", {class: "hx"}, h("div", {class: "hr"}, h("div", {class: "a"}, cell("school"), cell("teacher")), h("div", {class: "b"}, h("h1", {}, H.title || ""), cell("subject")), h("div", {class: "c"}, cell("klass"), cell("year"), H.time && h("div", {}, `${W.time} : ${H.time}`), ver && h("div", {}, h("b", {}, ver)))), H.name && h("div", {class: "nm"}, h("span", {}, `${W.name} :`), h("i", {}), sum > 0 && h("span", {}, `${W.total} :        / ${comma(sum, lang)}`)));
  const body = d.items.map((e, n) => {
    const p = points(e), figs = e.figures || [], side = f => (f.at || "right") !== "centre" && f.wide <= .62, num = L.renumber ? n + 1 : e.n;
    return h("section", {class: "ex", "data-n": n}, h("h2", {}, h("u", {}, `${e.word || W.word}${num !== "" && num != null ? " " + num : ""}`), e.title ? ` : ${e.title}` : " :", p > 0 && h("span", {class: "pts"}, ` (${comma(p, lang)} ${W.pt[+(p > 1)]})`)),
      figs.filter(side).map(f => h("img", {src: f.src, alt: "", class: "fig " + (f.at || "right"), style: {width: f.wide * 100 + "%"}})), String(e.text || "").split("\n").filter(t => t.trim()).map(para),
      figs.filter(f => !side(f)).map(f => h("img", {src: f.src, alt: "", class: "fig centre", style: {width: Math.min(1, f.wide) * 100 + "%"}})), +e.lines > 0 && h("div", {class: "ans"}, Array.from({length: Math.min(60, +e.lines)}, () => h("i", {}))));
  });
  return h("article", {class: `sheetp ${L.style}`, dir: lang === "ar" ? "rtl" : "ltr", lang, style: {fontFamily: `'${L.font}', Amiri, sans-serif`, fontSize: L.size + "pt"}}, head, h("div", {class: L.cols ? "two" : ""}, body), H.foot && h("p", {class: "end"}, H.foot));
}
/* The answers of every version, for the teacher. */
function key(k) {
  const H = k.head || {}, L = {font: "Carlito", size: 11, ...k.look}, lang = SAY[H.lang] ? H.lang : "fr", W = SAY[lang];
  return h("article", {class: "sheetp plain keyp", dir: lang === "ar" ? "rtl" : "ltr", lang, style: {fontFamily: `'${L.font}', Amiri, sans-serif`, fontSize: L.size + "pt"}}, h("header", {class: "hp"}, h("h1", {}, [H.title, W.key].filter(Boolean).join(" : ")), h("p", {}, [H.subject, H.klass, H.year].filter(Boolean).join("   |   "))),
    k.versions.map(v => h("section", {class: "kv"}, v.name && h("h2", {class: "kn"}, `${W.version} ${v.name}`), v.items.map((e, n) => h("section", {class: "ex"}, h("h2", {}, h("u", {}, `${e.word || W.word} ${L.renumber !== false ? n + 1 : e.n || n + 1}`), " :", v.name && v.name !== "A" && e.src !== n && h("span", {class: "pts"}, ` (${W.was.replace("%s", e.src + 1)})`)), String(e.answer || "").trim() ? String(e.answer).split("\n").filter(t => t.trim()).map(para) : !e.figures?.length && h("p", {class: "gone"}, W.none), (e.figures || []).map(f => h("img", {class: "kfig", src: f.src, alt: "", style: {width: Math.min(100, f.w / 6.9) + "%"}})))))));
}
window.Paper = {key, page, order, clean, by, seen, sheet, flow, box, move, maths, total, points, FAMILY, wide, fonts, katex, fitted, words, em, swap, markdown, hold, pieces: words, put, view: (own, b) => s("svg", {viewBox: `${b[0]} ${b[1]} ${b[2] - b[0]} ${b[3] - b[1]}`}, own.map(q => s("g", {}, draw(q))))};

/* ---------- printing ---------- */
if (window.DATA) (async () => {
  const D = window.DATA; await letters(D.pages); if (D.pages?.some(m => m.items.some(i => i.lines?.some(l => l.runs.some(r => r.f != null))))) await fonts(); document.title = D.title || "Papershelf";
  if (D.clean) document.body.append(clean(D.pages, D.notes));
  else if (D.pages) { const css = D.pages.map((m, n) => `@page p${n}{size:${m.w}pt ${m.h}pt;margin:0}.p${n}{page:p${n};width:${m.w}pt;height:${m.h}pt;overflow:hidden}`).join(""); document.head.append(h("style", {}, css)); D.pages.forEach((m, n) => document.body.append(h("div", {class: `p${n}`}, page(m, D.notes)))); }
  else if (D.key) document.body.append(key(D.key));
  else document.body.append(sheet(D.sheet));
})();
})();
