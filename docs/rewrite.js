/* A photographed sheet written again: the same words, formulas, tables and figures, set cleanly in one style.
 * The paper is only read for what it means: what is a heading, a question, a choice, a table, a figure beside the text. */
"use strict";
window.Rewrite = (() => {
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n === "style" ? Object.assign(e.style, v) : e.setAttribute(n, v); e.append(...k.flat().filter(x => x != null && x !== false)); return e; };
const HEAD = /^(exercice|exercise|exercises|probl[eè]me|problem|partie|part|activity|activit[eé]|lesson|section|question|example|exemple|chapitre|chapter|تمرين|مسألة|نشاط)\s*[\d°n:]?/i, FIG = /^(figure|fig\.?|graph|graphique|sch[eé]ma)\s*\d+\s*$/i;
const LABEL = /^(\(?\d{1,2}|\(?[a-hA-H]|\(?[ivx]{1,4})(?:[.)°]-?|\s?[/-])$/, GLUED = /^(\d{1,2}|[a-h])(?:([.)/])-?|-)(?=[A-Za-zÀ-ÿ«“$(])/, ROMAN = /^[IVX]{1,5}\s?[.)-]$/, BULLET = /^[•▪◦●·*–]$/;
const mid = b => [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], median = l => l.length ? [...l].sort((a, b) => a - b)[l.length >> 1] : 0, lower = t => /^[\p{Ll}(]/u.test(t);
const kind = l => { const t = l.replace(/[^\dA-Za-z•]/g, ""); return /^\d/.test(t) ? 1 : /^•/.test(t) || !t ? 3 : /^[ivx]+$/.test(t) && !/^[ivx]$/.test(t) ? 3 : 2; };

/* The pieces of text of a region, as rows from top to bottom: {y, size, segs: [{x0, x1, tokens}]}. */
function rows(texts, dots) {
  const L = [];
  for (const i of texts) for (const l of i.lines) {
    const W = Paper.pieces(l), at = l.at && l.at.length === W.length ? l.at : null; if (!W.length) continue; let segs = [];
    W.forEach(([t, r], n) => { const x0 = at ? at[n][0] : n ? null : l.x, x1 = at ? at[n][2] ?? at[n + 1]?.[0] ?? l.x + l.w : l.x + l.w, q = {t, r, c: i.colour, b: r.b, i: r.i, u: r.u, f: r.f, x: x0}, p = segs[segs.length - 1]; if (p && (x0 == null || x0 - p.x1 < 1.7 * i.size)) { p.tokens.push(q); p.x1 = x1; } else segs.push({x0, x1, tokens: [q]}); });
    L.push({y: l.y, size: i.size, kind: i.kind, light: i.light, segs});
  }
  L.sort((a, b) => a.y - b.y); const out = [];
  for (const l of L) { const p = out.slice(-4).reverse().find(p => Math.abs(p.y - l.y) < .42 * Math.max(p.size, l.size) && !p.segs.some(s => l.segs.some(q => q.x0 < s.x1 - 2 && s.x0 < q.x1 - 2))); if (p) { p.segs.push(...l.segs); p.size = Math.max(p.size, l.size); p.segs.sort((a, b) => a.x0 - b.x0); } else out.push(l); }
  for (const r of out) {
    const s = []; for (const q of r.segs) { const p = s[s.length - 1]; if (p && q.x0 - p.x1 < 1.1 * r.size && !(LABEL.test(q.tokens[0].t) && q.tokens.length > 1)) { p.tokens.push(...q.tokens); p.x1 = q.x1; } else s.push(q); } r.segs = s;
    r.x0 = s[0].x0; r.x1 = s[s.length - 1].x1; r.text = s.map(q => said(q.tokens)).join("   ");
    const d = dots.find(b => Math.abs((b[1] + b[3]) / 2 - r.y + .3 * r.size) < .5 * r.size && b[2] <= r.x0 + 2 && r.x0 - b[2] < 3 * r.size); if (d) { r.dot = true; r.x0 = d[0]; }
  }
  return out;
}
const said = T => T.map(q => q.f != null ? `$${q.f}$` : q.t).join(" ").trim();
/* The label before a question: it is taken off the words. */
function label(T) {
  const q = T[0]; if (!q || q.f != null) return null; if (LABEL.test(q.t) || BULLET.test(q.t)) return T.length > 1 || LABEL.test(q.t) ? [q.t, T.slice(1)] : null;
  if (T[1] && T[1].f == null && LABEL.test(q.t + T[1].t) && /^[.)/-]+$/.test(T[1].t)) return [q.t + T[1].t, T.slice(2)];
  const m = GLUED.exec(q.t); return m ? [m[1] + (m[2] || ")"), [{...q, t: q.t.slice(m[0].length)}, ...T.slice(1)]] : null;
}
const mathOnlyRow = T => T.every(q => q.f != null);
const bold = T => { const w = T.filter(q => q.f == null && /[\p{L}\d]/u.test(q.t)); return w.length > 0 && w.filter(q => q.b).length > .7 * w.length; };

/* Rows, pictures and tables of one column become blocks. */
function blocks(R, things, box, cell) {
  const out = [], wide = cell ? box[2] : Math.max(...R.map(r => r.x1), box[0]), size = median(R.map(r => r.size)) || 11; let cur = null, n = 0;
  const put = b => { out.push(b); cur = b.t === "p" || b.t === "item" ? b : null; return b; }, all = [...R.map(r => ({y: r.y - .5 * r.size, r})), ...things.map(o => ({y: o.y, o}))].sort((a, b) => a.y - b.y);
  for (; n < all.length; n++) {
    const {r, o} = all[n]; if (o) { if (o.side && out.length && out[out.length - 1].t === "choice") out.splice(-1, 0, o); else put(o); continue; }
    const T = r.segs[0].tokens, lab = r.dot ? ["•", T] : label(T), rest = r.segs.slice(1), near = cur && r.y - cur.y < 2.3 * Math.max(cur.lead || 0, 1.25 * r.size), prev = out[out.length - 1];
    // choices beside each other: a. … c. …
    const cells = []; for (const s of r.segs) { const l = label(s.tokens); if (l && (!cells.length || /\d/.test(l[0]) === /\d/.test(cells[0].label)) && /[a-h\d]/i.test(l[0]) && !/[ivx]{2}/.test(l[0])) cells.push({label: l[0].replace(/^\(/, "").replace(/[.)/-]+$/, ""), T: l[1], x: s.x0}); else if (cells.length) cells[cells.length - 1].T.push(...s.tokens); else { cells.length = 0; break; } }
    if (cells.length > 1) { for (const c of cells) c.label = c.label.toLowerCase() === c.label || !/[a-h]/.test(cells[0].label) ? c.label : c.label.toLowerCase(); const g = prev?.t === "choice" ? prev : put({t: "choice", rows: [], level: 2}); g.rows.push(cells); g.y = r.y; cur = null; continue; }
    if (cells.length === 1 && prev?.t === "choice" && rest.length === 0 && /\d/.test(cells[0].label) === /\d/.test(prev.rows[0][0].label) && prev.rows.some(q => q.some(c => Math.abs(c.x - cells[0].x) < 1.5 * size))) { prev.rows.push(cells); prev.y = r.y; cur = null; continue; }
    // a name and what it says: "Description:   …"
    if (!lab && rest.length === 1 && /:$/.test(said(T)) && T.length < 4 && bold(T)) { put({t: "item", label: said(T), T: [...rest[0].tokens], level: 0, x: r.x0, tx: rest[0].x0, y: r.y, x1: r.x1, size: r.size}); continue; }
    // several pieces in line, again and again: a table without lines
    if (r.segs.length > (lab ? 2 : 1) && !(lab && LABEL.test(said(T)))) {
      const same = q => q && q.t !== undefined ? q.t === "grid" : false, S = lab && lab[1].length ? [{...r.segs[0], tokens: lab[1]}, ...rest] : r.segs; if (same(prev) && r.y - prev.y < 3.2 * r.size) { prev.rows.push(S); prev.y = r.y; cur = null; continue; }
      put({t: "grid", rows: [S], y: r.y}); continue;
    }
    const words = lab ? [...lab[1], ...rest.flatMap(s => s.tokens)] : r.segs.flatMap(s => s.tokens), text = said(words), strong = bold(words);
    // headings
    const roman = !lab && ROMAN.test(T[0]?.t || ""), top = r.kind === "doc_title" || r.size > 1.5 * size && text.length < 90, own = HEAD.test(text) && text.length < 60 && (strong || /points?|marks?|pts/i.test(text) || r.x1 < box[0] + .5 * (box[2] - box[0])) && !/[,;]$/.test(text);
    if (top && !lab) { if (prev?.t === "h" && prev.level === 1 && r.y - prev.y < 2 * r.size) { prev.T.push(...words); prev.y = r.y; cur = null; } else put({t: "h", level: 1, T: words, y: r.y, mid: Math.abs((r.x0 + r.x1) / 2 - (box[0] + box[2]) / 2) < .06 * (box[2] - box[0])}); continue; }
    if (own || roman && strong || !lab && strong && text.length < 70 && !(near && lower(text)) && (!cur || r.x0 <= cur.x + size || /:$/.test(text)) && !/[.;,]$/.test(text)) { const mid_ = r.x0 - box[0] > .14 * (box[2] - box[0]) && Math.abs((r.x0 + r.x1) / 2 - (box[0] + box[2]) / 2) < .05 * (box[2] - box[0]); put({t: "h", level: 2, T: words, y: r.y, mid: mid_}); continue; }
    if (lab) {
      const level = kind(lab[0]), sub = words.length && label(words); if (sub && level === 1 && kind(sub[0]) === 2 && sub[1].length) { put({t: "item", label: lab[0], T: [], level: 1, x: r.x0, tx: r.x0, y: r.y, x1: r.x1, size: r.size, open: true}); put({t: "item", label: sub[0], T: sub[1], level: 2, x: r.x0, tx: r.x0 + 3 * size, y: r.y, x1: r.x1, size: r.size}); continue; }
      put({t: "item", label: lab[0], T: words, level, x: r.x0, tx: rest.length && !lab[1].length ? rest[0].x0 : words[0]?.x > r.x0 + 1.5 * size ? words[0].x : null, y: r.y, x1: r.x1, size: r.size}); continue;
    }
    if (cur?.t === "item" && cur.tx > cur.x + 1.5 * size && r.x0 < cur.x + .5 * size && !lower(text) && !mathOnlyRow(words)) cur = null;      // back at the edge of the numbers: the question is over
    const full = cur && (cur.x1 > wide - 3.5 * size || cur.x1 > cur.x + .8 * (box[2] - cur.x)), mathOnly = words.length < 3 && words.every(q => q.f != null);
    if (cur && near && !mathOnly && (lower(text) || full && !/[:;]$/.test(cur.text || "") && r.x0 < (cur.tx ?? cur.x + 3 * size) + 2 * size && r.x0 > cur.x - 4 * size && !(r.x0 - (cur.left ?? cur.x) > 1.6 * size && /[.?!”"]$/.test(cur.text || "")))) { cur.T.push(...words); cur.lead = Math.max(cur.lead || 0, r.y - cur.y); cur.y = r.y; cur.x1 = r.x1; cur.left = Math.min(cur.left ?? r.x0, r.x0); cur.text = text; if (cur.tx == null) cur.tx = r.x0; continue; }
    const up = [...out].reverse().find(b => b.t === "item"), under = up && out.slice(out.lastIndexOf(up)).every(b => b.t !== "h") && r.x0 > up.x + .8 * size ? up : null, centre = r.x0 - box[0] > .16 * (box[2] - box[0]) && Math.abs((r.x0 + r.x1) / 2 - (box[0] + box[2]) / 2) < .05 * (box[2] - box[0]);
    put({t: "p", T: words, level: under && !centre ? under.level : -1, x: r.x0, y: r.y, x1: r.x1, size: r.size, mid: centre, text});
  }
  for (let k = 1; k < out.length; k++) { const p = out[k - 1], q = out[k]; if (p.t === "item" && q.t === "item" && /^\(?[a-g][.)]/.test(p.label) && /^\(?[B-H][.)]/.test(q.label) && q.label.toLowerCase().replace("(", "").charCodeAt(0) === p.label.replace("(", "").charCodeAt(0) + 1) q.label = q.label.toLowerCase(); }
  for (const b of out) if (b.text == null && b.T) b.text = said(b.T);
  return out;
}

/* ---------- a page ---------- */
const inside = (b, c) => { const [x, y] = mid(b); return x > c[0] - 1 && x < c[2] + 1 && y > c[1] - 1 && y < c[3] + 1; };
function read(m, keep) {
  const P = Paper, box = P.box, I = m.items.filter(i => P.seen(i, keep) && P.by(i) !== "hand"), texts = I.filter(i => i.type === "text" && i.cell == null && i.kind !== "figure_letter" && i.g == null && !["header", "footer", "number", "aside_text"].includes(i.kind)), W = m.w, H = m.h;
  const sizes = texts.flatMap(i => i.lines.map(() => i.size)), size = median(sizes) || 11, dots = I.filter(i => i.type === "path" && !i.kind && i.box && i.box[2] - i.box[0] < .8 * size && i.box[3] - i.box[1] < .8 * size).map(i => i.box);
  const area = b => (b[2] - b[0]) * (b[3] - b[1]), pics = [], used = new Set();
  for (const i of I) if (i.type === "image" || i.kind === "figure") {
    const own = i.g != null ? I.filter(q => q.g === i.g) : [i], b = own.map(box).reduce((a, c) => [Math.min(a[0], c[0]), Math.min(a[1], c[1]), Math.max(a[2], c[2]), Math.max(a[3], c[3])]), words = own.filter(q => q.type === "text").map(q => q.lines.map(l => l.runs.map(r => r.t || "").join("")).join("")).join("");
    if ((b[1] > .86 * H || b[3] < .12 * H) && b[2] - b[0] > .5 * W && b[3] - b[1] < .1 * H && /^\s*\d{0,4}\s*$/.test(words)) continue;                  // the ornament around a page number
    if (i.type === "image" && b[2] - b[0] < 7 * size && b[3] - b[1] < 5 * size && Math.abs((b[0] + b[2]) / 2 - W / 2) < .08 * W && !I.some(q => q !== i && !own.includes(q) && q.type !== "line" && box(q)[1] > b[3])) continue;      // the same, when it was cut out as a picture
    if (b[2] - b[0] < 1.6 * size && b[3] - b[1] < 1.6 * size) continue; pics.push({t: "pic", i, own, b, y: b[1]});
  }
  const flat = texts.filter(i => { const t = i.lines.map(l => l.runs.map(r => r.t || "$").join("")).join(" ").trim(); if (/^\d{1,4}$/.test(t) && i.lines.length === 1 && (i.lines[0].y > .9 * H || i.lines[0].y < .06 * H)) return false; const f = FIG.test(t) && [...pics].sort((p, q) => gap(p.b, box(i)) - gap(q.b, box(i)))[0]; if (f && gap(f.b, box(i)) < 4 * size) { f.say = i.lines[0]; return false; } return true; });
  // tables, and frames with words in them
  const tables = I.filter(i => i.type === "table").map(i => ({t: "table", i, b: box(i), y: i.y, cells: i.cells.map((c, n) => { const q = I.filter(k => k.type === "text" && k.g === i.g && k.cell === n), b = [i.x + i.xs[c[1]], i.y + i.ys[c[0]], i.x + i.xs[c[3]], i.y + i.ys[c[2]]]; return {c, tint: i.tints?.[n], mid: q.length > 0 && q.every(k => k.lines.every(l => Math.abs(l.x + l.w / 2 - (b[0] + b[2]) / 2) < .07 * (b[2] - b[0]))), B: blocks(rows(q, dots.filter(d => inside(d, b))), pics.filter(p => inside(p.b, b) && (used.add(p), true)), b, true)}; })}));
  const frames = I.filter(i => (i.type === "rect" || i.back) && area(box(i)) < .5 * W * H && area(box(i)) > 6 * size * size).map(i => ({t: "box", i, b: box(i), y: box(i)[1]})).filter(f => !pics.some(p => inside(f.b, p.b)) && !tables.some(p => inside(f.b, p.b))).sort((p, q) => area(p.b) - area(q.b));
  for (const f of frames) { f.texts = flat.filter(i => !used.has(i) && inside(box(i), f.b)); f.texts.forEach(i => used.add(i)); }
  const boxes = frames.filter(f => f.texts.length); for (const f of boxes) f.B = blocks(rows(f.texts, dots.filter(d => inside(d, f.b))), pics.filter(p => !used.has(p) && inside(p.b, f.b) && (used.add(p), true)), f.b);
  const lines = I.filter(i => i.type === "line" && i.dots && !tables.some(t => inside(box(i), t.b))).map(i => ({t: "write", b: box(i), y: i.y0 - size, w: i.x1 - i.x0})), left = flat.filter(i => !used.has(i)), free = pics.filter(p => !used.has(p));
  // two columns: a line between them, or a gap from top to bottom
  const R = rows(left, dots), cut = gutter(R, I, W, H, size), sides = cut ? [[0, cut], [cut, W]] : [[0, W]], out = [];
  for (const [a, z] of sides) {
    const here = b => (b[0] + b[2]) / 2 >= a && (b[0] + b[2]) / 2 < z, own = cut ? rows(left.filter(i => here(box(i))), dots) : R, L = own.map(r => r.x0), X = own.map(r => r.x1), b = own.length ? [Math.min(...L), 0, Math.max(...X), H] : [a, 0, z, H], F = free.filter(p => here(p.b));
    for (const p of F) { const beside = own.filter(r => r.y > p.b[1] && r.y - r.size < p.b[3] && (r.x1 < p.b[0] + 4 || r.x0 > p.b[2] - 4) && !HEAD.test(r.text)); p.side = beside.length > 1 && p.b[2] - p.b[0] < .62 * (b[2] - b[0]) ? (p.b[0] + p.b[2]) / 2 > (b[0] + b[2]) / 2 ? "right" : "left" : ""; const lead = own.filter(r => r.y > p.b[1] && r.y < p.b[3]).sort((q, r) => q.y - r.y)[0]; if (p.side && lead && HEAD.test(lead.text)) p.y = lead.y + .1 * lead.size; else if (p.side && beside.length) p.y = Math.min(p.y, ...beside.map(r => r.y - r.size)) - .1; p.share = (p.b[2] - p.b[0]) / Math.max(1, b[2] - b[0]); }
    // a figure that begins beside the last lines of a question stands at the head of what it lies beside
    const things = [...F, ...[...tables, ...boxes, ...lines].filter(t => here(t.b))].map(t => ({...t, share: Math.min(1, (t.b[2] - t.b[0]) / Math.max(1, b[2] - b[0])), centre: Math.abs((t.b[0] + t.b[2]) / 2 - (b[0] + b[2]) / 2) < .08 * (b[2] - b[0])})); out.push(blocks(own, things, b));
  }
  return {cols: out, cut: !!cut};
}
const gap = (a, b) => Math.max(0, Math.max(a[0], b[0]) - Math.min(a[2], b[2])) + Math.max(0, Math.max(a[1], b[1]) - Math.min(a[3], b[3]));
function gutter(R, I, W, H, size) {
  const S = R.flatMap(r => r.segs.map(s => ({...s, y: r.y}))), test = x => { const l = S.filter(s => s.x1 < x + 2), r = S.filter(s => s.x0 > x - 2); return l.length + r.length === S.length && l.length > 7 && r.length > 7 && Math.min(l.filter(s => s.tokens.length > 3).length, r.filter(s => s.tokens.length > 3).length) > 2; };
  for (const i of I) if (i.type === "line" && Math.abs(i.x0 - i.x1) < 2 && Math.abs(i.y1 - i.y0) > .45 * H && i.x0 > .25 * W && i.x0 < .75 * W && test(i.x0)) return i.x0;
  for (let x = .35 * W; x < .65 * W; x += 3) if (test(x)) return x; return 0;
}

/* ---------- setting it ---------- */
function words(e, T) {
  const w = T.filter(q => q.f == null && /\p{L}/u.test(q.t)), few = w.filter(q => q.b).map(q => q.t).join("").replace(/[^\p{L}]/gu, "").length < 3, dark = c => !c || /^#(1[0-9a-f]|0[0-9a-f]){3}$/i.test(c), pale = c => /^#[0-9a-f]{6}$/i.test(c) && [1, 3, 5].reduce((a, k, n) => a + parseInt(c.slice(k, k + 2), 16) * [.3, .6, .1][n], 0) > 170, c = T.length && !dark(T[0].c) && !pale(T[0].c) && T.every(q => q.c === T[0].c) ? T[0].c : null;
  Paper.put(e, T.map((q, n) => ({...q, b: few && !/^H\d$/.test(e.tagName) ? 0 : q.b, t: q.t && q.t.replace(/^([;:,])(?=\p{L})/u, "$1 "), r: q.r, end: false, k: ""}))); if (c) e.style.color = c; return e;
}
function picture(p) {
  const i = p.i, pct = Math.min(100, p.share * 100 * (p.side ? .96 : 1)); let v;
  if (i.type === "image" && p.own.length === 1) v = h("img", {src: i.src, alt: ""}); else if (i.geo) v = drawing(i.geo); else v = Paper.view(p.own, p.b);
  const f = h("figure", {class: p.side || "", "data-id": i.id, style: {width: (i.geo ? Math.min(38, Math.max(28, pct)) : pct).toFixed(1) + "%"}}, v); if (p.say) { const c = h("figcaption"); words(c, Paper.pieces(p.say).map(([t, r]) => ({t, r, f: r.f}))); f.append(c); } return f;
}
/* A figure of geometry, drawn from what the text says: straight lines, points, names in slanted letters. */
function drawing(g) {
  const NS = "http://www.w3.org/2000/svg", s = (t, a, ...k) => { const e = document.createElementNS(NS, t); for (const [n, v] of Object.entries(a)) if (v != null) e.setAttribute(n, v); e.append(...k); return e; };
  const P = Object.entries(g.pts), xs = [...P.map(p => p[1][0]), ...g.circles.flatMap(c => [c[0] - c[2], c[0] + c[2]])], ys = [...P.map(p => p[1][1]), ...g.circles.flatMap(c => [c[1] - c[2], c[1] + c[2]])], x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys), k = 220 / Math.max(.01, x1 - x0, (y1 - y0) * 1.1), X = x => (x - x0) * k + 24, Y = y => (y1 - y) * k + 24, w = (x1 - x0) * k + 48, t = (y1 - y0) * k + 48, c = [(x0 + x1) / 2, (y0 + y1) / 2], at = n => g.pts[n];
  const v = s("svg", {viewBox: `0 0 ${w.toFixed(1)} ${t.toFixed(1)}`, fill: "none", stroke: "#111", "stroke-width": 1.1, "stroke-linecap": "round"}); for (const [a, b, look] of g.segs) if (at(a) && at(b)) v.append(s("line", {x1: X(at(a)[0]), y1: Y(at(a)[1]), x2: X(at(b)[0]), y2: Y(at(b)[1]), "stroke-dasharray": look === "dash" ? "4 3" : null}));
  for (const [a, b, r] of g.circles) v.append(s("circle", {cx: X(a), cy: Y(b), r: r * k})); for (const [a, n, b] of g.right || []) if (at(a) && at(n) && at(b)) { const u = q => { const d = Math.hypot(q[0] - at(n)[0], q[1] - at(n)[1]) || 1; return [(q[0] - at(n)[0]) / d * 9 / k, (q[1] - at(n)[1]) / d * 9 / k]; }, p = u(at(a)), q = u(at(b)), o = at(n); v.append(s("path", {d: `M${X(o[0] + p[0])} ${Y(o[1] + p[1])}L${X(o[0] + p[0] + q[0])} ${Y(o[1] + p[1] + q[1])}L${X(o[0] + q[0])} ${Y(o[1] + q[1])}`})); }
  for (const [n, p] of P) { v.append(s("circle", {cx: X(p[0]), cy: Y(p[1]), r: 2.4, fill: "#111", stroke: "none"})); const edge = [p[0] === x0 ? -1 : p[0] === x1 ? 1 : 0, p[1] === y0 ? -1 : p[1] === y1 ? 1 : 0], d = edge[0] || edge[1] ? edge : [Math.sign(p[0] - c[0]) || 1, Math.sign(p[1] - c[1]) || 1]; v.append(s("text", {x: X(p[0]) + d[0] * 11, y: Y(p[1]) - d[1] * 12 + 5, "text-anchor": "middle", fill: "#111", stroke: "none", style: "font:italic 16px 'Latin Modern Roman',serif"}, n)); }
  return v;
}
const LV = {0: "l0", 1: "l1", 2: "l2", 3: "l3"};
function set(B, art) {
  let first = "";
  for (let n = 0; n < B.length; n++) {
    const b = B[n];
    if (b.t === "h") {
      const e = h(b.level === 1 ? "h1" : "h2", {class: b.mid ? "mid" : null}), m = /^([\p{L}]+\s*\d+)\s*[:.]?\s*(.*)$/u.exec(b.text || ""); if (HEAD.test(b.text) && m && b.T.every(q => q.f == null)) e.append(h("u", {}, m[1].replace(/([\p{L}])(\d)/u, "$1 $2")), m[2] ? " " + m[2].replace(/^\(\s+/, "(").replace(/\s+\)$/, ")") : ""); else words(e, b.T.map(q => ({...q, b: 0}))); art.append(e); }
    else if (b.t === "p") art.append(words(h("p", {class: [b.mid && "mid", b.level >= 0 && "in " + LV[b.level]].filter(Boolean).join(" ") || null}), b.T));
    else if (b.t === "item") { const l = b.label, sign = z => h("span", {class: "lb"}, /^[•▪◦●·*–]$/.test(z) ? "•" : b.level === 0 ? z : z.replace(/^\(/, "").replace(/[.)°/-]+$/, "") + (/\./.test(z) && !/\)/.test(z) ? "." : ")")); if (b.open && B[n + 1]?.t === "item") { first = l; continue; } const e = h("p", {class: `it ${LV[b.level]}${first ? " after" : ""}`, "data-label": first ? `${first} ${l}` : l}, first && sign(first), sign(l)), t = h("span", {class: "tx"}); first = ""; words(t, b.T); e.append(t); art.append(e); }
    else if (b.t === "choice") { const w = Math.max(...b.rows.map(r => r.length)), long = Math.max(...b.rows.flat().map(c => said(c.T).length)), G = h("div", {class: "ch", style: {gridTemplateColumns: `repeat(${w},${w > 2 || long > 34 ? "1fr" : "minmax(0,15em)"})`}}); for (const r of b.rows) for (let k = 0; k < w; k++) { const c = r[k], t = h("span", {class: "tx"}); if (c) words(t, c.T); G.append(c ? h("p", {class: "c", "data-label": c.label + "."}, h("span", {class: "lb"}, c.label + "."), " ", t) : h("p")); } art.append(G); }
    else if (b.t === "grid") { const w = Math.max(...b.rows.map(r => r.length)); art.append(h("table", {class: "bare"}, h("tbody", {}, b.rows.map(r => h("tr", {}, Array.from({length: w}, (_, k) => r[k] ? words(h("td"), r[k].tokens) : h("td"))))))); }
    else if (b.t === "table") { const i = b.i, tr = Array.from({length: i.ys.length - 1}, () => h("tr")); for (const q of [...b.cells].sort((p, q) => p.c[0] - q.c[0] || p.c[1] - q.c[1])) { const [r, c, z, d] = q.c, e = h("td", {rowspan: z - r > 1 ? z - r : null, colspan: d - c > 1 ? d - c : null, class: q.mid && !q.B.some(k => k.t === "item") ? "mid" : null, style: q.tint ? {background: q.tint} : {}}); set((b === B[0] ? q.B.map(k => k.T ? {...k, T: k.T.map(z => ({...z, i: 0, u: 0}))} : k) : q.B).map(k => k.t === "h" ? {...k, t: "p", level: -1, mid: false, T: k.T.map(z => ({...z, b: 1}))} : k), e); tr[r].append(e); } art.append(h("table", {style: {width: b.share > .86 ? "100%" : (b.share * 100).toFixed(0) + "%", marginInline: b.centre && b.share <= .86 ? "auto" : null}}, h("colgroup", {}, i.xs.slice(1).map((x, n) => h("col", {style: {width: ((x - i.xs[n]) / i.w * 100).toFixed(1) + "%"}}))), h("tbody", {}, tr))); }
    else if (b.t === "box") { const e = h("aside", {class: b.B.length === 1 && b.B[0].mid !== false && b.B[0].t !== "item" ? "mid" : null, style: {background: b.i.fill && !/^#(f[c-f]){3}$/i.test(b.i.fill) && b.i.fill !== "none" && !dark(b.i.fill) ? b.i.fill : null, width: b.share < .8 ? Math.max(24, b.share * 100).toFixed(0) + "%" : null}}); set(b.B, e); art.append(e); }
    else if (b.t === "write") art.append(h("p", {class: "wr", style: {width: Math.min(100, b.share * 100).toFixed(0) + "%"}}));
    else if (b.t === "pic") { const row = [b]; while (!b.side && B[n + 1]?.t === "pic" && !B[n + 1].side && B[n + 1].b[1] < b.b[3] - .3 * (b.b[3] - b.b[1])) row.push(B[++n]); if (row.length > 1) art.append(h("div", {class: "row"}, row.sort((p, q) => p.b[0] - q.b[0]).map(p => picture(p)))); else art.append(picture(b)); }
  }
  return art;
}
const dark = c => { const v = [1, 3, 5].map(k => parseInt(c.slice(k, k + 2), 16)); return v[0] * .3 + v[1] * .6 + v[2] * .1 < 120; };
/** All pages as one clean document. */
function make(pages, keep = true) {
  const art = h("article", {class: "rw"}), all = pages.map(m => read(m, keep)); if (all.some(p => p.cols.flat().some(b => /[\u0590-\u08ff]/.test(b.text || "")))) art.dir = "rtl";
  for (const p of all) if (p.cut) art.append(h("div", {class: "two"}, p.cols.map(c => set(c, h("div"))))); else set(p.cols[0], art);
  return art;
}
return {make, read, drawing};
})();
