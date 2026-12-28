/* The workbench: one piece of a page, a table, a picture or an equation, with its borders, its content and what can be made of it. */
"use strict";
window.Work = (() => {
const h = (tag, props, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) { if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "style") Object.assign(e.style, v); else e.setAttribute(k, v === true ? "" : v); }
  for (const k of kids.flat(4)) if (k != null && k !== false) e.append(k);
  return e;
};
const SAVE = () => !!window.CAN_SAVE, svgNS = "http://www.w3.org/2000/svg";
const s = (tag, props, ...kids) => { const e = document.createElementNS(svgNS, tag); for (const [k, v] of Object.entries(props || {})) if (v != null) e.setAttribute(k, v); for (const k of kids.flat(3)) if (k != null && k !== false) e.append(k); return e; };
const clone = x => JSON.parse(JSON.stringify(x));
async function call(body) {
  let r; try { r = await fetch("api/piece", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); } catch { throw "The library server is not answering. Start it again."; }
  const d = await r.json().catch(() => ({})); if (!r.ok) throw d.error || "It could not be done."; return d;
}
const keyOf = i => { if (i.made) return i.made; const b = i.was || i.box, k = i.real || i.kind; return i.num ? `${k}:${i.num}` : `${k}:${i.page}:${Math.floor(b[0] / 12)}:${Math.floor(b[1] / 12)}`; };
const nameOf = i => i.kind === "equation" ? (i.num ? `Equation ${i.num}` : `Equation on page ${i.page}`) : (i.kind === "table" ? "Table" : "Figure") + (i.num ? ` ${i.num}` : ` on page ${i.page}`);
const cutName = (page, b, turn) => `cut/${page}_${b.map(v => Math.max(0, Math.round(v * 10))).join("_")}${turn ? "_r" + turn : ""}.webp`;
/* Part of a page as a picture. A copy without the server cuts it from the picture of the page. */
function piece(p, page, box, turn, alt) {
  if (SAVE()) return h("img", {src: `papers/${p.id}/${cutName(page, box, turn)}`, loading: "lazy", alt: alt || ""});
  const [w, t] = p.pages[page - 1], bw = box[2] - box[0], bh = box[3] - box[1];
  return h("span", {class: "slice", role: "img", "aria-label": alt || "", style: {aspectRatio: `${bw} / ${bh}`, width: Math.round(bw * 1.6) + "px", backgroundImage: `url(papers/${p.id}/pages/${page}.webp)`, backgroundSize: `${100 * w / bw}% ${100 * t / bh}%`, backgroundPosition: `${w === bw ? 0 : 100 * box[0] / (w - bw)}% ${t === bh ? 0 : 100 * box[1] / (t - bh)}%`}});
}
const near = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
/* The equations of a document, with the ones corrected by the reader in their place. */
const equations = p => { const mine = p.items.filter(i => i.kind === "equation"); return [...(p.equations || []).map(([page, box, num, text]) => mine.find(i => i.page === page && near(i.box, box)) || {kind: "equation", page, box, num, text, caption: ""}), ...mine.filter(i => !(p.equations || []).some(e => e[0] === i.page && near(e[1], i.box)))].sort((a, b) => a.page - b.page || a.box[1] - b.box[1]); };
const pieces = p => p.private ? [] : [...p.items.filter(i => i.kind === "table" || i.kind === "figure"), ...equations(p)];
/* What the reader window needs to open a piece of the page or to cut a new one. */
const forReader = (p, o) => ({pieces: () => pieces(p), open: (i, then) => open(p, i, {...o, closed: then}), cut: SAVE() && !p.private ? (page, then) => open(p, {kind: "figure", fresh: true, page, box: [0, 0, 1, 1], caption: "", num: ""}, {...o, closed: then}) : null, name: nameOf});
let katex = null;
const math = () => katex ||= new Promise((ok, bad) => { document.head.append(h("link", {rel: "stylesheet", href: "vendor/katex/katex.min.css"}), h("script", {src: "vendor/katex/katex.min.js", onload: () => ok(window.katex), onerror: bad})); });
async function save(text, name, kind) { const u = URL.createObjectURL(new Blob([text], {type: kind || "text/plain;charset=utf-8"})); h("a", {href: u, download: name}).click(); setTimeout(() => URL.revokeObjectURL(u), 9000); }
const slug = t => (t || "table").normalize("NFKD").replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").slice(0, 60) || "table";

/* ---------- numbers in cells ---------- */
const DIGITS = {"٠": 0, "١": 1, "٢": 2, "٣": 3, "٤": 4, "٥": 5, "٦": 6, "٧": 7, "٨": 8, "٩": 9};
function value(t) {
  t = (t || "").replace(/[٠-٩]/g, d => DIGITS[d]).replace(/[\u00a0\u202f]/g, " ").replace(/[−–](?=[\d.])/g, "-").trim();
  const m = t.match(/^[~≈<>*†‡]?\s*([-+]?(?:\d{1,3}(?:[ ,]\d{3})+(?!\d)|\d+)?(?:[.,]\d+)?(?:e[-+]?\d+)?)\s*(%|DT|TND|€|\$|[a-z]{0,3})?\s*(?:±\s*([\d.,]+))?/i);
  if (!m || !/\d/.test(m[1])) return null;
  let a = m[1]; a = /^[-+]?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?$/.test(a) ? a.replace(/[ ,]/g, "") : a.replace(",", ".");
  const v = parseFloat(a), rest = t.slice(m[0].length).trim();
  if (!Number.isFinite(v) || /^[a-zà-ÿ]{4,}/i.test(rest) || /^[-/]\d/.test(rest)) return null;
  return {v, err: m[3] ? parseFloat(m[3].replace(",", ".")) : 0, pct: m[2] === "%", dec: (a.split(".")[1] || "").replace(/e.*/i, "").length};
}

/* ---------- a table that can be corrected ---------- */
function Sheet(T, changed) {
  let sel = {r: Math.min(T.head || 0, T.rows.length - 1), c: 0, r2: 0, c2: 0}, editing = null; sel.r2 = sel.r;
  const past = [], next = [], table = h("table", {class: "grid", tabindex: 0, role: "grid", "aria-label": "Cells of the table"});
  const wide = () => T.rows[0].length;
  const spanAt = (r, c) => (T.spans || []).find(x => r >= x[0] && r < x[0] + x[2] && c >= x[1] && c < x[1] + x[3]);
  const area = () => { let a = [Math.min(sel.r, sel.r2), Math.min(sel.c, sel.c2), Math.max(sel.r, sel.r2), Math.max(sel.c, sel.c2)], grown = true;
    while (grown) { grown = false; for (const x of T.spans || []) if (x[0] <= a[2] && x[0] + x[2] > a[0] && x[1] <= a[3] && x[1] + x[3] > a[1]) { const b = [Math.min(a[0], x[0]), Math.min(a[1], x[1]), Math.max(a[2], x[0] + x[2] - 1), Math.max(a[3], x[1] + x[3] - 1)]; if (b.some((v, k) => v !== a[k])) { a = b; grown = true; } } }
    return a; };
  function step(fn) { past.push(clone(T)); if (past.length > 120) past.shift(); next.length = 0; fn(); tidy(); draw(); changed(T); }
  function tidy() {
    const n = Math.max(1, ...T.rows.map(r => r.length)); T.rows.forEach(r => { while (r.length < n) r.push(""); });
    T.spans = (T.spans || []).filter(x => x[2] * x[3] > 1 && x[0] + x[2] <= T.rows.length && x[1] + x[3] <= n && x[2] > 0 && x[3] > 0); T.head = Math.max(0, Math.min(T.head || 0, T.rows.length));
    T.doubt = (T.doubt || []).filter(d => d[0] < T.rows.length && d[1] < n);
    sel.r = Math.min(sel.r, T.rows.length - 1); sel.c = Math.min(sel.c, n - 1); sel.r2 = Math.min(sel.r2, T.rows.length - 1); sel.c2 = Math.min(sel.c2, n - 1);
  }
  const letter = n => { let t = ""; for (n++; n; n = (n - 1) / 26 | 0) t = String.fromCharCode(65 + (n - 1) % 26) + t; return t; };
  function draw() {
    const hid = new Set(), at = new Map(); for (const x of T.spans || []) { at.set(x[0] + "," + x[1], x); for (let r = x[0]; r < x[0] + x[2]; r++) for (let c = x[1]; c < x[1] + x[3]; c++) if (r !== x[0] || c !== x[1]) hid.add(r + "," + c); }
    const odd = new Set((T.doubt || []).map(d => d.join(",")));
    table.dir = T.rtl ? "rtl" : "ltr";
    table.replaceChildren(h("thead", {}, h("tr", {}, h("th", {}), T.rows[0].map((_, c) => h("th", {"data-c": c, scope: "col"}, letter(c))))), h("tbody", {}, T.rows.map((row, r) => h("tr", {}, h("th", {"data-r": r, scope: "row"}, r + 1), row.map((v, c) => { if (hid.has(r + "," + c)) return null; const x = at.get(r + "," + c);
      return h("td", {"data-r": r, "data-c": c, rowspan: x && x[2] > 1 ? x[2] : null, colspan: x && x[3] > 1 ? x[3] : null, dir: "auto", class: [r < T.head && "head", x && "wide", value(v) && r >= T.head && "num", odd.has(r + "," + c) && "odd"].filter(Boolean).join(" ") || null, title: odd.has(r + "," + c) ? "Hard to read: compare it with the picture" : null}, v); })))));
    mark();
  }
  function mark() { const a = area(); for (const td of table.querySelectorAll("td")) { const r = +td.dataset.r, c = +td.dataset.c; td.classList.toggle("on", r >= a[0] && r <= a[2] && c >= a[1] && c <= a[3]); td.classList.toggle("at", r === sel.r && c === sel.c); } state(); }
  const cell = (r, c) => { const x = spanAt(r, c); return table.querySelector(`td[data-r="${x ? x[0] : r}"][data-c="${x ? x[1] : c}"]`); };
  function pick(r, c, more) { stop(true); r = Math.max(0, Math.min(T.rows.length - 1, r)); c = Math.max(0, Math.min(wide() - 1, c)); if (more) { sel.r2 = r; sel.c2 = c; } else sel = {r, c, r2: r, c2: c}; mark(); cell(r, c)?.scrollIntoView({block: "nearest", inline: "nearest"}); }
  function edit(first) { const x = spanAt(sel.r, sel.c), r = x ? x[0] : sel.r, c = x ? x[1] : sel.c, td = cell(r, c); if (!td || editing) return; editing = {td, r, c, was: T.rows[r][c]}; if (first != null) td.textContent = first; td.contentEditable = "true"; td.focus(); const g = getSelection(); g.selectAllChildren(td); if (first != null) g.collapseToEnd(); }
  function stop(keep) { if (!editing) return; const {td, r, c, was} = editing, v = td.textContent.replace(/\s+/g, " ").trim(); editing = null; td.contentEditable = "inherit"; if (keep && v !== was) step(() => { T.rows[r][c] = v; T.doubt = (T.doubt || []).filter(d => d[0] !== r || d[1] !== c); }); else td.textContent = was; }
  let down = false;
  table.addEventListener("pointerdown", e => { const td = e.target.closest("td"), th = e.target.closest("th"); if (td && editing?.td === td) return;
    if (td) { pick(+td.dataset.r, +td.dataset.c, e.shiftKey); down = e.pointerType === "mouse"; }
    else if (th?.dataset.c != null) { stop(true); sel = {r: 0, c: +th.dataset.c, r2: T.rows.length - 1, c2: +th.dataset.c}; mark(); }
    else if (th?.dataset.r != null) { stop(true); sel = {r: +th.dataset.r, c: 0, r2: +th.dataset.r, c2: wide() - 1}; mark(); }
    if (!editing) table.focus({preventScroll: true}); });
  table.addEventListener("pointermove", e => { if (!down || editing) return; const td = document.elementFromPoint(e.clientX, e.clientY)?.closest?.("td"); if (td && table.contains(td)) { sel.r2 = +td.dataset.r; sel.c2 = +td.dataset.c; mark(); } });
  addEventListener("pointerup", () => down = false);
  table.addEventListener("dblclick", e => { if (e.target.closest("td")) edit(); });
  table.addEventListener("focusout", e => { if (editing && !table.contains(e.relatedTarget)) stop(true); });
  table.addEventListener("keydown", e => {
    const mod = e.ctrlKey || e.metaKey;
    if (editing) { if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); const dr = e.key === "Enter" ? (e.shiftKey ? -1 : 1) : 0, dc = e.key === "Tab" ? (e.shiftKey ? -1 : 1) : 0; stop(true); pick(sel.r + dr, sel.c + dc); table.focus(); } else if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); stop(false); table.focus(); } return; }
    const go = {ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, T.rtl ? 1 : -1], ArrowRight: [0, T.rtl ? -1 : 1], Tab: [0, e.shiftKey ? -1 : 1], Enter: [1, 0]}[e.key];
    if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); } else if (mod && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); }
    else if (mod && e.key.toLowerCase() === "a") { e.preventDefault(); sel = {r: 0, c: 0, r2: T.rows.length - 1, c2: wide() - 1}; mark(); }
    else if (mod) return;
    else if (e.key === "Enter" && !e.shiftKey || e.key === "F2") { e.preventDefault(); edit(); }
    else if (go) { if (e.key === "Tab" && (sel.c + go[1] < 0 || sel.c + go[1] >= wide())) return; e.preventDefault(); const x = spanAt(sel.r, sel.c); let r = sel.r + go[0], c = sel.c + go[1]; if (x) { if (go[0] > 0) r = x[0] + x[2]; if (go[1] > 0) c = x[1] + x[3]; } e.shiftKey && e.key.startsWith("Arrow") ? pick(sel.r2 + go[0], sel.c2 + go[1], true) : pick(r, c); }
    else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); const a = area(); step(() => each(a, (r, c) => T.rows[r][c] = "")); }
    else if (e.key.length === 1) { e.preventDefault(); edit(e.key); }
  });
  const each = (a, fn) => { for (let r = a[0]; r <= a[2]; r++) for (let c = a[1]; c <= a[3]; c++) fn(r, c); };
  const part = a => T.rows.slice(a[0], a[2] + 1).map(r => r.slice(a[1], a[3] + 1));
  table.addEventListener("copy", e => { if (editing) return; const a = area(), all = a[0] === a[2] && a[1] === a[3] ? null : part(a); if (!all) { e.clipboardData.setData("text/plain", T.rows[a[0]][a[1]]); e.preventDefault(); return; } e.clipboardData.setData("text/plain", all.map(r => r.join("\t")).join("\n")); e.clipboardData.setData("text/html", html({rows: all, head: 0, spans: []})); e.preventDefault(); });
  table.addEventListener("paste", e => { if (editing) return; e.preventDefault(); const t = e.clipboardData.getData("text/plain").replace(/\r?\n$/, "").split(/\r?\n/).map(r => r.split("\t")); if (!t[0]?.[0] && t.length < 2) return; const a = area(); step(() => t.forEach((row, i) => { while (T.rows.length <= a[0] + i) T.rows.push(T.rows[0].map(() => "")); row.forEach((v, j) => T.rows[a[0] + i][a[1] + j] = v.trim()); })); });
  /* Rows and columns come and go; merged cells follow. */
  const addRow = at => { T.rows.splice(at, 0, T.rows[0].map(() => "")); T.spans = (T.spans || []).map(x => x[0] >= at ? [x[0] + 1, x[1], x[2], x[3]] : x[0] + x[2] > at ? [x[0], x[1], x[2] + 1, x[3]] : x); T.doubt = (T.doubt || []).map(d => d[0] >= at ? [d[0] + 1, d[1]] : d); if (at < T.head) T.head++; };
  const addCol = at => { T.rows.forEach(r => r.splice(at, 0, "")); T.spans = (T.spans || []).map(x => x[1] >= at ? [x[0], x[1] + 1, x[2], x[3]] : x[1] + x[3] > at ? [x[0], x[1], x[2], x[3] + 1] : x); T.doubt = (T.doubt || []).map(d => d[1] >= at ? [d[0], d[1] + 1] : d); };
  const cutRow = at => { for (const x of T.spans || []) if (x[0] === at && x[2] > 1 && T.rows[at + 1]) T.rows[at + 1][x[1]] ||= T.rows[at][x[1]]; T.rows.splice(at, 1); T.spans = (T.spans || []).map(x => x[0] > at ? [x[0] - 1, x[1], x[2], x[3]] : x[0] + x[2] > at ? [x[0], x[1], x[2] - 1, x[3]] : x).filter(x => x[2] > 0); T.doubt = (T.doubt || []).filter(d => d[0] !== at).map(d => d[0] > at ? [d[0] - 1, d[1]] : d); if (at < T.head) T.head--; };
  const cutCol = at => { for (const x of T.spans || []) if (x[1] === at && x[3] > 1) T.rows[x[0]][at + 1] ||= T.rows[x[0]][at]; T.rows.forEach(r => r.splice(at, 1)); T.spans = (T.spans || []).map(x => x[1] > at ? [x[0], x[1] - 1, x[2], x[3]] : x[1] + x[3] > at ? [x[0], x[1], x[2], x[3] - 1] : x).filter(x => x[3] > 0); T.doubt = (T.doubt || []).filter(d => d[1] !== at).map(d => d[1] > at ? [d[0], d[1] - 1] : d); };
  const inside = (x, a) => x[0] >= a[0] && x[0] + x[2] - 1 <= a[2] && x[1] >= a[1] && x[1] + x[3] - 1 <= a[3];
  const undo = () => { if (past.length) { next.push(clone(T)); Object.assign(T, past.pop()); tidy(); draw(); changed(T); } }, redo = () => { if (next.length) { past.push(clone(T)); Object.assign(T, next.pop()); tidy(); draw(); changed(T); } };
  const acts = {
    Merge() { const a = area(); if (a[0] === a[2] && a[1] === a[3]) return "Select two cells or more: hold Shift and press another cell."; step(() => { const t = []; each(a, (r, c) => { if (T.rows[r][c]) t.push(T.rows[r][c]); T.rows[r][c] = ""; }); T.spans = (T.spans || []).filter(x => !inside(x, a)); T.rows[a[0]][a[1]] = t.join(" "); T.spans.push([a[0], a[1], a[2] - a[0] + 1, a[3] - a[1] + 1]); }); sel = {r: a[0], c: a[1], r2: a[0], c2: a[1]}; mark(); },
    Unmerge() { const a = area(); if (!(T.spans || []).some(x => inside(x, a))) return "This cell is not merged."; step(() => T.spans = T.spans.filter(x => !inside(x, a))); },
    "Join rows"() { const a = area(); if (a[0] === a[2]) return "Select the rows to join: press one row number, then another with Shift."; step(() => { for (let c = 0; c < wide(); c++) T.rows[a[0]][c] = T.rows.slice(a[0], a[2] + 1).map(r => r[c]).filter(Boolean).join(" "); for (let r = a[2]; r > a[0]; r--) cutRow(r); T.spans = T.spans.filter(x => x[0] !== a[0] || x[2] === 1); }); },
    "Join columns"() { const a = area(); if (a[1] === a[3]) return "Select the columns to join: press one letter, then another with Shift."; step(() => { T.rows.forEach(r => r[a[1]] = r.slice(a[1], a[3] + 1).filter(Boolean).join(" ")); for (let c = a[3]; c > a[1]; c--) cutCol(c); T.spans = T.spans.filter(x => x[1] !== a[1] || x[3] === 1); }); },
    "Split column"() { const a = area(), c = a[1], got = T.rows.map((r, k) => k < T.head && a[0] > k ? [r[c]] : r[c].match(/\S+(?:\s*±\s*\S+)?/g) || [""]), body = got.slice(T.head), n = Math.max(1, ...(body.some(g => g.every(x => value(x))) ? body.filter(g => g.every(x => value(x))) : body).map(g => g.length));
      if (n < 2 || n > 14) return "The cells of this column have no spaces to split at."; step(() => { for (let k = 1; k < n; k++) addCol(c + 1); T.rows.forEach((r, i) => { const g = i < T.head ? T.rows[i][c].split(/\s+/) : got[i]; if (i < T.head && g.length !== n || g.length > n) { if (i >= T.head) for (let k = 0; k < n; k++) r[c + k] = k < n - 1 ? g[k] : g.slice(n - 1).join(" "); return; } for (let k = 0; k < n; k++) r[c + k] = g[k] || ""; }); }); },
    "Row above"() { const a = area(); step(() => addRow(a[0])); }, "Row below"() { const a = area(); step(() => addRow(a[2] + 1)); sel = {r: a[2] + 1, c: a[1], r2: a[2] + 1, c2: a[1]}; mark(); },
    "Column before"() { const a = area(); step(() => addCol(a[1])); }, "Column after"() { const a = area(); step(() => addCol(a[3] + 1)); sel = {r: a[0], c: a[3] + 1, r2: a[0], c2: a[3] + 1}; mark(); },
    "Delete rows"() { const a = area(); if (a[2] - a[0] + 1 >= T.rows.length) return "A table needs one row."; step(() => { for (let r = a[2]; r >= a[0]; r--) cutRow(r); }); }, "Delete columns"() { const a = area(); if (a[3] - a[1] + 1 >= wide()) return "A table needs one column."; step(() => { for (let c = a[3]; c >= a[1]; c--) cutCol(c); }); },
    "Title rows"() { const a = area(); step(() => T.head = T.head === a[2] + 1 ? 0 : a[2] + 1); },
    "Turn it"() { step(() => { const R = T.rows; T.rows = R[0].map((_, c) => R.map(r => r[c])); T.spans = T.spans.map(x => [x[1], x[0], x[3], x[2]]); T.doubt = T.doubt.map(d => [d[1], d[0]]); T.head = 1; }); sel = {r: 0, c: 0, r2: 0, c2: 0}; mark(); },
  };
  let state = () => {}; tidy(); draw();
  return {el: table, acts, undo, redo, get can() { return [past.length > 0, next.length > 0]; }, set onstate(f) { state = f; f(); }, set(t) { step(() => { T.rows = t.rows; T.spans = t.spans || []; T.head = t.head ?? 1; T.doubt = t.doubt || []; T.rtl = t.rtl; }); }, area, get T() { return T; }, stop};
}
/* A total that does not add up shows a wrong digit better than any eye. */
function sums(T) {
  const out = [], say = (n, d) => n.toFixed(d), test = (get, put, count, other) => {
    for (let k = T.head; k < count; k++) {
      const name = get(k, 0) || "", all = /^(total|sum|somme|المجموع|الجملة)\b/i.test(name.trim()), mean = /^((macro |micro )?(average|avg|mean|moyenne)|المعدل)/i.test(name.trim());
      if (!all && !mean) continue; let good = 0; const bad = [];
      for (let c = 1; c < other; c++) { const t = value(get(k, c)); if (!t) continue; const vs = []; for (let r = T.head; r < k; r++) { const v = value(get(r, c)); if (v && !/^(total|sum|somme|average|avg|mean|macro|weighted|micro)/i.test(get(r, 0) || "")) vs.push(v); } if (vs.length < 2) continue;
        const sum = vs.reduce((a, b) => a + b.v, 0), want = all ? sum : sum / vs.length, room = (all ? vs.length * .5 : .5) * 10 ** -Math.min(t.dec, ...vs.map(v => v.dec)) + .5 * 10 ** -t.dec + 1e-9;
        Math.abs(want - t.v) <= room ? good++ : bad.push([c, t, want]); }
      if (good && bad.length && good >= bad.length) bad.forEach(([c, t, w]) => out.push({bad: true, t: `“${name}”, column ${put(c)}: ${say(t.v, t.dec)} is printed, the rows give ${say(w, t.dec)}.`})); else if (good > 1 && !bad.length) out.push({t: `“${name}” agrees with its rows.`});
    } };
  const title = c => T.rows[Math.max(0, T.head - 1)]?.[c] || c + 1; test((r, c) => T.rows[r]?.[c], title, T.rows.length, T.rows[0].length);
  return out;
}

/* ---------- LaTeX, HTML, CSV and Markdown of a table ---------- */
const TEX = {"\\": "\\textbackslash{}", "&": "\\&", "%": "\\%", "$": "\\$", "#": "\\#", _: "\\_", "{": "\\{", "}": "\\}", "~": "\\textasciitilde{}", "^": "\\textasciicircum{}", "±": "$\\pm$", "×": "$\\times$", "−": "$-$", "→": "$\\rightarrow$", "↑": "$\\uparrow$", "↓": "$\\downarrow$", "←": "$\\leftarrow$", "≤": "$\\leq$", "≥": "$\\geq$", "≈": "$\\approx$", "∼": "$\\sim$", "∞": "$\\infty$", "✓": "$\\checkmark$", "Δ": "$\\Delta$", "∆": "$\\Delta$", "μ": "$\\mu$", "σ": "$\\sigma$", "α": "$\\alpha$", "β": "$\\beta$", "γ": "$\\gamma$", "λ": "$\\lambda$", "π": "$\\pi$", "θ": "$\\theta$", "δ": "$\\delta$", "ε": "$\\varepsilon$", "–": "--", "—": "---", "“": "``", "”": "''", "’": "'", "†": "\\dag{}", "‡": "\\ddag{}"};
const bare = t => (t || "").replace(/^\s*(?:table|tableau|tab|figure|fig)\.?\s*[A-Z]?[\d.]*[IVX]*\s*[.:–-]?\s*/i, "");
const texOf = t => [...(t || "")].map(c => TEX[c] || c).join("").replace(/\$ \$|\$\$/g, " ");
function toTex(T, o = {}) {
  const n = T.rows[0].length, at = new Map(), hid = new Map(); for (const x of T.spans || []) { at.set(x[0] + "," + x[1], x); for (let r = x[0]; r < x[0] + x[2]; r++) for (let c = x[1]; c < x[1] + x[3]; c++) if (r !== x[0] || c !== x[1]) hid.set(r + "," + c, x); }
  const num = T.rows[0].map((_, c) => { const v = T.rows.slice(T.head).map(r => r[c]).filter(Boolean); return c > 0 && v.length && v.filter(value).length > .6 * v.length; });
  const L = [], lines = o.lines;
  T.rows.forEach((row, r) => { const cells = []; for (let c = 0; c < n; c++) { const x = at.get(r + "," + c), y = hid.get(r + "," + c); let t = texOf(row[c]);
      if (r < T.head && t) t = `\\textbf{${t}}`;
      if (x) { if (x[2] > 1) t = `\\multirow{${x[2]}}{*}{${t}}`; if (x[3] > 1) { t = `\\multicolumn{${x[3]}}{${lines ? "|c|" : x[3] === n ? "l" : "c"}}{${t}}`; c += x[3] - 1; } } else if (y && y[3] > 1) { t = `\\multicolumn{${y[3]}}{${lines ? "|c|" : "c"}}{}`; c = y[1] + y[3] - 1; } cells.push(t); }
    L.push("  " + (/^\[/.test(cells[0]) ? "{}" : "") + cells.join(" & ") + " \\\\");
    if (lines) { const open = []; for (let c = 0; c < n; c++) if (![...(T.spans || [])].some(x => x[0] <= r && x[0] + x[2] - 1 > r && c >= x[1] && c < x[1] + x[3])) open.push(c + 1); if (open.length === n) L.push("  \\hline"); else { let a = open[0]; open.forEach((c, k) => { if (open[k + 1] !== c + 1) { L.push(`  \\cline{${a}-${c}}`); a = open[k + 1]; } }); } }
    else if (r === T.head - 1 && T.rows.length > T.head) L.push("  \\midrule");
    else if (r < T.head) { const g = (T.spans || []).filter(x => x[0] === r && x[3] > 1 && x[3] < n && T.rows[r][x[1]]); if (g.length) L.push("  " + g.map(x => `\\cmidrule(lr){${x[1] + 1}-${x[1] + x[3]}}`).join(" ")); } });
  const cols = num.map(v => v ? "r" : "l"), spec = lines ? "|" + cols.join("|") + "|" : cols.join("");
  return `\\begin{table}[ht]\n\\centering\n${o.caption ? `\\caption{${texOf(bare(o.caption))}}\n` : ""}\\begin{tabular}{${spec}}\n  ${lines ? "\\hline" : "\\toprule"}\n${L.join("\n")}\n${lines ? "" : "  \\bottomrule\n"}\\end{tabular}\n\\end{table}\n`;
}
/* LaTeX written by hand becomes the table again. */
function fromTex(t) {
  const m = t.match(/\\begin\{(tabular[x*]?|array|longtable|tblr)\}(?:\[[^\]]*\])?/); if (!m) throw "There is no \\begin{tabular} in this text.";
  let k = m.index + m[0].length; const skip = () => { let d = 0; do { if (t[k] === "{") d++; if (t[k] === "}") d--; k++; if (k > t.length) throw "A brace is not closed."; } while (d > 0); };
  while (/\s/.test(t[k])) k++; if (m[1] === "tabularx" || m[1] === "tabular*") { skip(); while (/\s/.test(t[k])) k++; } skip();
  const end = t.indexOf(`\\end{${m[1]}}`, k); if (end < 0) throw `\\end{${m[1]}} is missing.`;
  const body = t.slice(k, end).replace(/(^|[^\\])%.*$/gm, "$1"), rows = [[""]]; let d = 0, inMath = false, head = -1;
  for (let i = 0; i < body.length; i++) { const c = body[i], two = body.substr(i, 2);
    if (two === "\\\\" && d === 0) { rows.push([""]); i++; const o = body.slice(i + 1).match(/^\s*\[[-\d.\s]*(?:pt|ex|em|mm|cm)\]/); if (o) i += o[0].length; continue; }
    if (c === "\\" && /[&%$#_{}]/.test(body[i + 1] || "")) { rows[rows.length - 1][rows[rows.length - 1].length - 1] += two; i++; continue; }
    if (c === "{") d++; if (c === "}") d--; if (c === "$") inMath = !inMath; if (c === "&" && d === 0) { rows[rows.length - 1].push(""); continue; }
    rows[rows.length - 1][rows[rows.length - 1].length - 1] += c; }
  const RULE = /\\(?:toprule|bottomrule|hline|addlinespace(?:\[[^\]]*\])?|endhead|endfirsthead|endfoot|(?:cmidrule(?:\([lr]*\))?|cline|specialrule)\{[^}]*\}(?:\{[^}]*\})*)/g, out = [], spans = [];
  rows.forEach((r, k) => { if (/\\midrule/.test(r[0]) && head < 0) head = out.length; r[0] = r[0].replace(/\\midrule/g, "").replace(RULE, ""); if (k === rows.length - 1 && r.length === 1 && !r[0].trim()) return;
    const line = []; for (let v of r) { v = v.trim(); let w = 1, tall = 1, m; if (m = v.match(/^\\multicolumn\{(\d+)\}\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}\{([\s\S]*)\}$/)) { w = +m[1]; v = m[2]; } if (m = v.match(/^\\multirow\{(\d+)\}(?:\[[^\]]*\])?\{[^{}]*\}\{([\s\S]*)\}$/)) { tall = +m[1]; v = m[2]; }
      const c = line.length; if (w * tall > 1 && !(w > 1 && !v.trim() && spans.some(x => x[0] < out.length && x[0] + x[2] > out.length && x[1] === c))) spans.push([out.length, c, tall, w]); line.push(plain(v)); for (let k = 1; k < w; k++) line.push(""); } out.push(line); });
  if (!out.length) throw "The table has no rows."; const n = Math.max(...out.map(r => r.length)); out.forEach(r => { while (r.length < n) r.push(""); });
  return {rows: out, spans: spans.filter(x => x[0] + x[2] <= out.length && x[1] + x[3] <= n), head: head > 0 ? head : 1, doubt: []};
}
const BACK = Object.fromEntries(Object.entries(TEX).filter(([, v]) => v.startsWith("$")).map(([k, v]) => [v.slice(1, -1), k]));
function plain(v) {
  v = v.trim(); for (let k = 0; k < 6; k++) v = v.replace(/\\(?:textbf|textit|emph|texttt|textsc|underline|mathrm|mathbf|text|makecell|textsubscript|textsuperscript)(?:\[[^\]]*\])?\{((?:[^{}]|\\[{}])*)\}/g, "$1");
  return v.replace(/\\\\/g, " ").replace(/\$([^$]*)\$/g, (_, m) => m.replace(/\\[A-Za-z]+|-/g, x => BACK[x] || x)).replace(/\\textbackslash\{\}/g, "\\").replace(/\\textasciitilde\{\}/g, "~").replace(/\\textasciicircum\{\}/g, "^").replace(/\\d?dag\{\}/g, x => x[1] === "d" && x[2] === "d" ? "‡" : "†").replace(/\\([&%$#_{}])/g, "$1").replace(/---/g, "—").replace(/--/g, "–").replace(/``/g, "“").replace(/''/g, "”").replace(/^\{\}/, "").replace(/~/g, " ").replace(/\s+/g, " ").trim();
}
const esc = t => (t || "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
function html(T) { const at = new Map(), hid = new Set(); for (const x of T.spans || []) { at.set(x[0] + "," + x[1], x); for (let r = x[0]; r < x[0] + x[2]; r++) for (let c = x[1]; c < x[1] + x[3]; c++) if (r !== x[0] || c !== x[1]) hid.add(r + "," + c); }
  return `<table${T.rtl ? ' dir="rtl"' : ""}>` + T.rows.map((r, i) => "<tr>" + r.map((v, c) => { if (hid.has(i + "," + c)) return ""; const x = at.get(i + "," + c), t = i < T.head ? "th" : "td"; return `<${t}${x && x[2] > 1 ? ` rowspan="${x[2]}"` : ""}${x && x[3] > 1 ? ` colspan="${x[3]}"` : ""}>${esc(v)}</${t}>`; }).join("") + "</tr>").join("") + "</table>"; }
const csv = T => "\ufeff" + T.rows.map(r => r.map(c => /[",;\n]/.test(c) ? `"${c.replace(/"/g, '""')}"` : c).join(",")).join("\r\n");
const markdown = T => { const row = r => "| " + r.map(c => c.replace(/\|/g, "\\|") || " ").join(" | ") + " |", H = T.head ? T.rows.slice(0, T.head).reduce((a, r) => a.map((v, c) => [v, r[c]].filter(Boolean).join(" ")), T.rows[0].map(() => "")) : T.rows[0].map(() => ""); return [row(H), "|" + H.map(() => " --- |").join(""), ...T.rows.slice(T.head).map(row)].join("\n") + "\n"; };

/* ---------- a chart of any table ---------- */
const HUES = [["#257de0", "#338ced"], ["#f47230", "#e76624"], ["#00b894", "#00a888"], ["#f2a600", "#d28e05"], ["#ee7fac", "#e24d8b"], ["#008a17", "#0aac23"], ["#6a4ce2", "#9887ef"], ["#ec4647", "#eb6263"]];
const dark = () => matchMedia("(prefers-color-scheme:dark)").matches;
function columns(T) {                                /* the names over each column, with the title they stand under */
  const n = T.rows[0].length, up = Array.from({length: n}, () => []);
  for (let r = 0; r < T.head; r++) { const own = T.rows[r].slice(); for (const x of T.spans || []) if (x[0] === r && x[3] > 1 && x[3] < n) for (let c = x[1]; c < x[1] + x[3]; c++) own[c] = T.rows[r][x[1]]; for (const x of T.spans || []) if (x[0] === r && x[3] >= n) own.fill(""); own.forEach((v, c) => v && up[c].at(-1) !== v && up[c].push(v)); }
  return up.map((u, c) => u.join(" ") || `Column ${c + 1}`);
}
function series(T, o) {
  const names = columns(T), n = names.length; let group = "", seen = [];
  for (let r = T.head; r < T.rows.length; r++) { const row = T.rows[r]; if ((T.spans || []).some(x => x[0] === r && x[3] >= n) || row.filter(Boolean).length < 2 && n > 2 || row.every((v, c) => !v || v === T.rows[T.head - 1]?.[c])) { if (row.filter(Boolean).length === 1) group = row.find(Boolean); continue; }
    const kept = row.map((v, c) => { if (v) return v; const x = (T.spans || []).find(x => x[1] === c && x[0] < r && x[0] + x[2] > r); return x ? T.rows[x[0]][c] : ""; }); seen.push({row: kept, group, r}); }
  const labels = seen.map(s => { const t = (o.by || [0]).map(c => s.row[c]).filter(Boolean).join(" "); return (s.group && new Set(seen.map(z => z.group)).size > 1 ? s.group + ": " : "") + (t || `Row ${s.r + 1}`); });
  const cols = names.map((name, c) => ({name, c, v: seen.map(s => value(s.row[c]))})).filter(x => !(o.by || [0]).includes(x.c) && x.v.filter(Boolean).length >= Math.max(1, .5 * seen.length));
  return {labels, cols, names};
}
const nice = (a, b, n = 5) => { const span = b - a || Math.abs(b) || 1, p = 10 ** Math.floor(Math.log10(span / n)), k = [1, 2, 2.5, 5, 10].find(k => span / (k * p) <= n) || 10, st = k * p, out = []; for (let v = Math.ceil(a / st - 1e-9) * st; v <= b + st * 1e-6; v += st) out.push(+v.toPrecision(12)); return out; };
const show = v => Math.abs(v) >= 1e4 ? v.toLocaleString("en", {maximumFractionDigits: 1}) : String(+v.toPrecision(6));
function chart(D, o) {
  const night = o.light ? 0 : +dark(), W = 860, ink = night ? "#efefef" : "#191919", soft = night ? "#9c9c9c" : "#666666", line = night ? "#38464b" : "#dfe5e7", paper = night ? "#191919" : "#ffffff", col = k => HUES[k % 8][night];
  let L = D.labels, C = D.cols.filter(c => o.use.includes(c.c)).slice(0, 8); if (o.swap) { const l = C.map(c => c.name); C = L.map((name, i) => ({name, c: i, v: C.map(c => c.v[i])})).slice(0, 8); L = l; }
  const all = C.flatMap(c => c.v.filter(Boolean).flatMap(v => [v.v - v.err, v.v + v.err])); if (!all.length) return null;
  const svg = s("svg", {xmlns: svgNS, role: "img", "aria-label": o.title || "Chart", "font-family": "system-ui, sans-serif", "font-size": 13}), tip = o.tip || (() => {}), text = (x, y, t, a = {}) => s("text", {x, y, fill: a.fill || soft, "text-anchor": a.at || "start", "dominant-baseline": a.base || "auto", "font-weight": a.bold, transform: a.turn ? `rotate(${a.turn} ${x} ${y})` : null, "font-size": a.size}, t), add = (...k) => svg.append(...k.filter(Boolean));
  const short = (t, n) => t.length > n ? t.slice(0, n - 1) + "…" : t; let H = 460, top = 18; add(s("rect", {width: "100%", height: "100%", fill: paper}));
  if (o.title) { add(text(20, 30, short(o.title, 100), {fill: ink, bold: 600, size: 16})); top = 52; }
  if (C.length > 1 && o.type !== "heat") { let x = 20, y = top + 4; C.forEach((c, k) => { const t = short(c.name, 34), w = t.length * 7.2 + 34; if (x + w > W - 10 && x > 20) { x = 20; y += 21; } add(s("rect", {x, y: y - 6, width: 12, height: 12, rx: 3, fill: col(k)}), text(x + 18, y + .5, t, {base: "middle", fill: ink})); x += w; }); top = y + 24; }
  const say = (e, i, c) => { const v = c.v[i]; e.addEventListener("pointerenter", ev => tip(ev, L[i], c.name, v)); e.addEventListener("pointerleave", () => tip(null)); e.append(s("title", {}, `${L[i]}, ${c.name}: ${show(v.v)}${v.err ? ` ± ${show(v.err)}` : ""}${v.pct ? "%" : ""}`)); return e; };
  if (o.type === "heat") {
    const lw = Math.min(260, Math.max(...L.map(t => t.length)) * 7 + 24), cw = (W - lw - 20) / C.length, rh = Math.min(38, Math.max(20, 560 / L.length)), a = Math.min(...all), b = Math.max(...all), ramp = night ? ["#14283c", "#7fb8f5"] : ["#e6f0fc", "#0d4a8f"], mix = t => "#" + [1, 3, 5].map(k => Math.round(parseInt(ramp[0].substr(k, 2), 16) * (1 - t) + parseInt(ramp[1].substr(k, 2), 16) * t).toString(16).padStart(2, "0")).join(""), tilt = C.some(c => c.name.length * 7 > cw); top += tilt ? 70 : 22; H = top + rh * L.length + 20;
    C.forEach((c, k) => { const x = lw + cw * (k + .5); add(text(x, top - 8, short(c.name, tilt ? 16 : 30), {at: tilt ? "start" : "middle", turn: tilt ? -35 : 0})); c.v.forEach((v, i) => { if (!v) return; const t = (v.v - a) / (b - a || 1); add(say(s("rect", {x: lw + cw * k + 1, y: top + rh * i + 1, width: cw - 2, height: rh - 2, rx: 3, fill: mix(t)}), i, c), cw > 34 && text(x, top + rh * (i + .5), show(v.v), {at: "middle", base: "middle", fill: (night ? t > .55 : t < .5) ? "#12262c" : "#ffffff"})); svg.lastChild.setAttribute("pointer-events", "none"); }); });
    L.forEach((t, i) => add(text(lw - 8, top + rh * (i + .5), short(t, 34), {at: "end", base: "middle", fill: ink})));
  } else {
    const bars = o.type === "bar", flat = bars && (L.length * C.length > 26 || L.some(t => t.length > 16)); let a = Math.min(...all), b = Math.max(...all); if (bars) { a = Math.min(0, a); b = Math.max(0, b); } else { const m = (b - a || Math.abs(b) || 1) * .08; a -= m; b += m; if (a < 0 && Math.min(...all) >= 0) a = 0; }
    if (flat) {
      const lw = Math.min(300, Math.max(...L.map(t => Math.min(t.length, 40))) * 6.8 + 26), th = Math.max(8, Math.min(20, 90 / C.length)), gh = th * C.length + 2 * (C.length - 1) + 12, tk = nice(a, b, 6), X = v => lw + (v - Math.min(a, tk[0])) / (Math.max(b, tk.at(-1)) - Math.min(a, tk[0])) * (W - lw - 60); H = top + gh * L.length + 36;
      tk.forEach(v => add(s("line", {x1: X(v), x2: X(v), y1: top, y2: H - 30, stroke: line}), text(X(v), H - 12, show(v), {at: "middle"})));
      L.forEach((t, i) => { add(text(lw - 10, top + gh * i + (gh - 12) / 2 + 4, short(t, 40), {at: "end", base: "middle", fill: ink})); C.forEach((c, k) => { const v = c.v[i]; if (!v) return; const y = top + gh * i + (th + 2) * k + 4, x0 = X(0), x1 = X(v.v); add(say(s("rect", {x: Math.min(x0, x1), y, width: Math.max(1.5, Math.abs(x1 - x0)), height: th, rx: Math.min(4, th / 3), fill: col(k)}), i, c)); if (v.err) add(s("line", {x1: X(v.v - v.err), x2: X(v.v + v.err), y1: y + th / 2, y2: y + th / 2, stroke: ink, "stroke-width": 1.4})); if (C.length < 3) add(text(Math.max(x1, X(v.v + v.err)) + 6, y + th / 2 + .5, show(v.v) + (v.pct ? "%" : ""), {base: "middle", size: 12})); }); });
      add(s("line", {x1: X(0), x2: X(0), y1: top, y2: H - 30, stroke: soft}));
    } else {
      const turn = L.some(t => Math.min(t.length, 18) * 7.2 > (W - 80) / L.length - 6), foot = turn ? 96 : 34, tk = nice(a, b), lo = Math.min(a, tk[0]), hi = Math.max(b, tk.at(-1)), lw = Math.max(...tk.map(v => show(v).length)) * 7.6 + 26, Y = v => top + (hi - v) / (hi - lo) * (H - top - foot), gw = (W - lw - 18) / L.length, num = !bars && L.every(t => value(t) && /^[-+\d.,\s%]+$/.test(t)), xs = L.map(t => value(t)?.v), xa = Math.min(...xs), xb = Math.max(...xs), X = i => num && xb > xa ? lw + 14 + (xs[i] - xa) / (xb - xa) * (W - lw - 50) : lw + gw * (i + .5);
      tk.forEach(v => add(s("line", {x1: lw, x2: W - 12, y1: Y(v), y2: Y(v), stroke: line}), text(lw - 8, Y(v), show(v), {at: "end", base: "middle"}))); let last = -99;
      L.forEach((t, i) => { if (!turn && X(i) - last < 26) return; last = X(i); add(text(X(i), H - foot + 20, short(t, turn ? 18 : 24), {at: turn ? "end" : "middle", turn: turn ? -38 : 0})); });
      if (bars) { const w = Math.min(46, (gw - 10) / C.length - 2); C.forEach((c, k) => c.v.forEach((v, i) => { if (!v) return; const x = X(i) - (w + 2) * C.length / 2 + (w + 2) * k + 1, y0 = Y(0), y1 = Y(v.v); add(say(s("rect", {x, y: Math.min(y0, y1), width: w, height: Math.max(1.5, Math.abs(y1 - y0)), rx: Math.min(4, w / 3), fill: col(k)}), i, c)); if (v.err) add(s("path", {d: `M${x + w / 2} ${Y(v.v - v.err)}V${Y(v.v + v.err)}`, stroke: ink, "stroke-width": 1.4})); if (C.length === 1 && gw > 34) add(text(x + w / 2, Math.min(y0, Y(v.v + v.err)) - 6, show(v.v) + (v.pct ? "%" : ""), {at: "middle", size: 12})); })); add(s("line", {x1: lw, x2: W - 12, y1: Y(0), y2: Y(0), stroke: soft})); }
      else C.forEach((c, k) => { const pts = c.v.map((v, i) => v && [X(i), Y(v.v), v, i]).filter(Boolean); if (num) pts.sort((p, q) => p[0] - q[0]); if (o.type === "line") add(s("path", {d: "M" + pts.map(p => p[0].toFixed(1) + " " + p[1].toFixed(1)).join("L"), fill: "none", stroke: col(k), "stroke-width": 2, "stroke-linejoin": "round"})); for (const [x, y, v, i] of pts) { if (v.err) add(s("path", {d: `M${x} ${Y(v.v - v.err)}V${Y(v.v + v.err)}`, stroke: col(k), "stroke-width": 1.4})); if (pts.length < 80) add(say(s("circle", {cx: x, cy: y, r: o.type === "line" ? 4 : 5.5, fill: col(k), stroke: paper, "stroke-width": 2}), i, c)); } });
    }
  }
  svg.setAttribute("viewBox", `0 0 ${W} ${Math.round(H)}`); svg.setAttribute("width", W); svg.setAttribute("height", Math.round(H)); return svg;
}
function python(D, o) {
  let L = D.labels, C = D.cols.filter(c => o.use.includes(c.c)).slice(0, 8); if (o.swap) { const l = C.map(c => c.name); C = L.map((name, i) => ({name, v: C.map(c => c.v[i])})).slice(0, 8); L = l; } const q = t => JSON.stringify(t), err = C.some(c => c.v.some(v => v?.err));
  const data = `import matplotlib.pyplot as plt\nimport numpy as np\n\nlabels = [${L.map(q).join(", ")}]\ndata = {\n${C.map(c => `    ${q(c.name)}: [${c.v.map(v => v ? v.v : "np.nan").join(", ")}],`).join("\n")}\n}\n${err ? `errors = {\n${C.map(c => `    ${q(c.name)}: [${c.v.map(v => v ? v.err : 0).join(", ")}],`).join("\n")}\n}\n` : ""}colors = [${HUES.slice(0, Math.max(1, C.length)).map(c => q(c[0])).join(", ")}]\n\n`;
  const end = `${o.title ? `ax.set_title(${q(o.title)}, loc="left")\n` : ""}ax.spines[["top", "right"]].set_visible(False)\n${C.length > 1 && o.type !== "heat" ? "ax.legend(frameon=False)\n" : ""}fig.tight_layout()\nfig.savefig("chart.pdf")\nplt.show()\n`, e = err ? ", yerr=errors[name], capsize=3" : "";
  if (o.type === "heat") return data + `fig, ax = plt.subplots(figsize=(8, ${Math.max(3, L.length * .38).toFixed(1)}))\nm = np.array(list(data.values())).T\nax.imshow(m, cmap="Blues", aspect="auto")\nax.set_xticks(range(len(data)), data.keys())\nax.set_yticks(range(len(labels)), labels)\nmid = (np.nanmin(m) + np.nanmax(m)) / 2\nfor (r, c), v in np.ndenumerate(m):\n    if not np.isnan(v):\n        ax.text(c, r, f"{v:g}", ha="center", va="center", color="white" if v > mid else "black")\n` + end;
  if (o.type === "bar") return data + `x = np.arange(len(labels))\nwidth = 0.8 / len(data)\nfig, ax = plt.subplots(figsize=(8, 4.5))\nfor k, (name, values) in enumerate(data.items()):\n    ax.bar(x + (k - (len(data) - 1) / 2) * width, values, width * 0.94, label=name, color=colors[k]${e})\nax.set_xticks(x, labels${L.some(t => t.length > 8) ? ', rotation=35, ha="right"' : ""})\nax.grid(axis="y", alpha=0.3)\nax.set_axisbelow(True)\n` + end;
  const num = L.every(t => value(t)); return data + `x = ${num ? `[${L.map(t => value(t).v).join(", ")}]` : "np.arange(len(labels))"}\nfig, ax = plt.subplots(figsize=(8, 4.5))\nfor k, (name, values) in enumerate(data.items()):\n    ax.${err ? "errorbar" : "plot"}(x, values, "${o.type === "line" ? "o-" : "o"}", label=name, color=colors[k], linewidth=2${e})\n${num ? "" : `ax.set_xticks(x, labels${L.some(t => t.length > 8) ? ', rotation=35, ha="right"' : ""})\n`}ax.grid(alpha=0.3)\n` + end;
}
async function png(svg, name, wide = 2) {
  const u = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], {type: "image/svg+xml"})), im = new Image(); im.src = u; await im.decode(); const c = h("canvas", {width: svg.viewBox.baseVal.width * wide, height: svg.viewBox.baseVal.height * wide}); c.getContext("2d").drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(u); c.toBlob(b => save(b, name, "image/png"));
}

/* ---------- the window ---------- */
let box = null;
function open(p, i, o = {}) {
  close(true); const eq = i.kind === "equation", fresh = !!i.fresh, mine = {page: i.page, box: i.box.slice(), turn: i.turn || 0, cols: null}, first = {box: i.box.slice(), turn: i.turn || 0};
  let key = fresh ? null : eq ? null : keyOf(i), item = i, dirty = false, timer = 0, sheet = null, T = null, tab = "", kind = i.kind;
  const status = h("p", {class: "wstate", role: "status"}), say = (t, bad) => { status.textContent = t; status.classList.toggle("bad", !!bad); };
  const list = o.list || [], at = list.indexOf(i), go = d => { const n = list[at + d]; if (n) open(o.owner ? o.owner(n) : p, n, o); };
  /* the page with its borders */
  const [pw, ph] = p.pages[mine.page - 1], img = h("img", {src: `papers/${p.id}/pages/${mine.page}.webp`, alt: `Page ${mine.page}`, draggable: "false"}), frame = h("div", {class: "wbox"}), shade = h("div", {class: "wshade"}), bars = h("div", {class: "wbars"}), sheetEl = h("div", {class: "wpage"}, img, shade, bars, frame), scroll = h("div", {class: "wscroll"}, sheetEl);
  if (SAVE()) { const sharp = new Image(); sharp.onload = () => { if (img.isConnected) img.src = sharp.src; }; sharp.src = `papers/${p.id}/big/${mine.page}.webp`; }
  let scale = 1; const place = () => { const [a, b, c, d] = mine.box, k = scale; sheetEl.style.width = pw * k + "px"; sheetEl.style.height = ph * k + "px"; Object.assign(frame.style, {left: a * k + "px", top: b * k + "px", width: (c - a) * k + "px", height: (d - b) * k + "px"});
    shade.style.clipPath = `polygon(evenodd,0 0,100% 0,100% 100%,0 100%,0 0,${a * k}px ${b * k}px,${c * k}px ${b * k}px,${c * k}px ${d * k}px,${a * k}px ${d * k}px,${a * k}px ${b * k}px)`;
    bars.replaceChildren(...(mine.cols || []).map((x, n) => { const e = h("button", {class: "wcol", type: "button", "aria-label": `Border of column ${n + 1}, drag it or press Delete`, style: {left: x * k + "px", top: b * k + "px", height: (d - b) * k + "px"}}); drag(e, (dx) => { mine.cols[n] = Math.max(a + 3, Math.min(c - 3, x + dx / k)); e.style.left = mine.cols[n] * k + "px"; }, () => { mine.cols.sort((x, y) => x - y); place(); touch(); }); e.addEventListener("keydown", ev => { if (ev.key === "Delete" || ev.key === "Backspace") { ev.preventDefault(); mine.cols.splice(n, 1); place(); touch(); } }); e.addEventListener("dblclick", () => { mine.cols.splice(n, 1); place(); touch(); }); return e; })); };
  function drag(e, move, end) { e.addEventListener("pointerdown", ev => { ev.preventDefault(); ev.stopPropagation(); e.focus?.({preventScroll: true}); e.setPointerCapture(ev.pointerId); const x = ev.clientX, y = ev.clientY; let went = false; const m = v => { went = true; move(v.clientX - x, v.clientY - y); }, u = () => { e.removeEventListener("pointermove", m); e.removeEventListener("pointerup", u); e.removeEventListener("pointercancel", u); if (went) end(); }; e.addEventListener("pointermove", m); e.addEventListener("pointerup", u); e.addEventListener("pointercancel", u); }); }
  for (const side of ["n", "s", "e", "w", "ne", "nw", "se", "sw"]) { const e = h("button", {class: "wh " + side, type: "button", "aria-label": `Move the ${({n: "top", s: "bottom", e: "right", w: "left", ne: "top right", nw: "top left", se: "bottom right", sw: "bottom left"})[side]} border`}); let from; e.addEventListener("pointerdown", () => from = mine.box.slice());
    const shift = (dx, dy) => { const b = from.slice(); if (side.includes("w")) b[0] = Math.max(0, Math.min(b[2] - 10, b[0] + dx)); if (side.includes("e")) b[2] = Math.min(pw, Math.max(b[0] + 10, b[2] + dx)); if (side.includes("n")) b[1] = Math.max(0, Math.min(b[3] - 8, b[1] + dy)); if (side.includes("s")) b[3] = Math.min(ph, Math.max(b[1] + 8, b[3] + dy)); mine.box = b; place(); };
    drag(e, (dx, dy) => shift(dx / scale, dy / scale), touch); e.addEventListener("keydown", ev => { const m = {ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0]}[ev.key]; if (m) { ev.preventDefault(); from = mine.box.slice(); const k = ev.shiftKey ? 10 : 1; shift(m[0] * k, m[1] * k); touch(); } }); frame.append(e); }
  if (fresh) scroll.classList.add("cross");
  sheetEl.addEventListener("pointerdown", ev => { if (ev.target.closest("button") || !scroll.classList.contains("cross")) return; ev.preventDefault(); const r = sheetEl.getBoundingClientRect(), x = (ev.clientX - r.left) / scale, y = (ev.clientY - r.top) / scale; sheetEl.setPointerCapture(ev.pointerId); const m = v => { const a = (v.clientX - r.left) / scale, b = (v.clientY - r.top) / scale; mine.box = [Math.max(0, Math.min(x, a)), Math.max(0, Math.min(y, b)), Math.min(pw, Math.max(x, a)), Math.min(ph, Math.max(y, b))]; place(); }, u = () => { sheetEl.removeEventListener("pointermove", m); sheetEl.removeEventListener("pointerup", u); if (mine.box[2] - mine.box[0] > 10 && mine.box[3] - mine.box[1] > 8) touch(); }; sheetEl.addEventListener("pointermove", m); sheetEl.addEventListener("pointerup", u); });
  function zoom(whole) { const w = scroll.clientWidth - 24, H = scroll.clientHeight - 24, b = mine.box; scale = whole ? w / pw : Math.min(3.2, w / (b[2] - b[0] + 40), Math.max(.8, H / (b[3] - b[1] + 40))); if (scale < w / pw && !whole) scale = Math.min(w / pw, 3); place(); scroll.scrollTo((b[0] + b[2]) / 2 * scale - w / 2, whole ? 0 : Math.max(0, b[1] * scale - 40)); }
  /* what changed goes to the server; the pieces of the paper follow */
  async function send(change, quiet) {
    if (!SAVE()) { Object.assign(item, change); say("Kept until this page closes. The full app keeps it."); return item; }
    if (eq && !key) change = {kind: "equation", num: i.num || "", page: mine.page, text: i.text || "", box: mine.box, ...change};
    if (fresh && !key) change = {kind, page: mine.page, box: mine.box, caption: "", ...change};
    const r = await call({id: p.id, do: "save", key, change}); key = r.key; p.items.splice(0, p.items.length, ...r.items); item = p.items[r.index] || item; (window.FIXED ||= {})[p.id] = r.items; if (!quiet) say("Saved."); o.done?.(p, item); return item;
  }
  function touch() { dirty = true; reread.disabled = false; foot(); if (kind !== "table") { clearTimeout(timer); timer = setTimeout(() => keep(), 450); } }
  async function keep() { if (mine.box[2] - mine.box[0] < 10) return; busy(true); try { await send({box: mine.box.map(v => +v.toFixed(1)), ...(mine.turn ? {turn: mine.turn} : item.turn ? {turn: null} : {})}); dirty = false; draw(); offer(); } catch (e) { say(e, true); } busy(false); }
  const busy = b => dialog.classList.toggle("busy", b);
  /* the same form comes back every month: the border can be given to all of them at once */
  async function offer() { if (!SAVE() || fresh || eq || i.made) return; try { const r = await call({id: p.id, do: "alike", key}); near.replaceChildren(...(r.files.length ? [h("span", {}, `${r.files.length} other ${r.files.length === 1 ? "file has" : "files have"} the same ${kind} at the same place.`), " ", h("button", {class: "link", type: "button", onclick: async () => { busy(true); try { const d = await call({id: p.id, do: "spread", key, to: r.files.map(f => ({id: f.id, key: f.key}))}); o.spread?.(d.fixed); near.replaceChildren(`${d.done} ${d.done === 1 ? "file has" : "files have"} the new borders.`); } catch (e) { say(e, true); } busy(false); }}, "Give them these borders")] : [])); } catch { /* only an offer */ } }
  async function again() { busy(true); say("Reading the cells…"); try { const t = await call({id: p.id, do: "cells", page: mine.page, box: mine.box, cols: mine.cols}); if (!t.rows.length) throw "No rows and columns were found inside these borders. Add the borders of the columns, then read again."; const box = mine.box.map(v => +v.toFixed(1)); await send({box, rows: t.rows, head: t.head, spans: t.spans, doubt: t.doubt?.length ? t.doubt : null, rtl: t.rtl || null, cols: mine.cols}, true); T = null; dirty = false; reread.disabled = true; say(`${t.rows.length} rows and ${t.rows[0].length} columns were read.`); draw(); offer(); } catch (e) { say(e, true); } busy(false); }
  const near = h("p", {class: "wnear"}), reread = h("button", {class: "btn main", type: "button", disabled: true, onclick: again}, "Read the cells again"), back = h("button", {class: "btn", type: "button", hidden: true, onclick: async () => { busy(true); try { if (SAVE() && key) { const r = await call({id: p.id, do: "forget", key}); p.items.splice(0, p.items.length, ...r.items); (window.FIXED ||= {})[p.id] = r.items; if (r.item) item = r.item; else return close(); o.done?.(p, item); } else item.box = first.box.slice(); mine.box = item.box.slice(); mine.turn = 0; mine.cols = null; T = null; dirty = false; say("Back to what was read."); zoom(); draw(); foot(); } catch (e) { say(e, true); } busy(false); }}, "Undo all my changes");
  const lines = h("button", {class: "btn", type: "button", hidden: true, onclick: () => { if (mine.cols) mine.cols = null; else { const n = T?.rows[0].length || 3, [a, , c] = mine.box; mine.cols = (item.cols?.length ? item.cols : item.guess) || Array.from({length: n - 1}, (_, k) => a + (c - a) * (k + 1) / n); } place(); foot(); if (mine.cols) { reread.disabled = false; say("Drag the lines to the borders of the columns. Press twice on a line to remove it."); } }}), more = h("button", {class: "btn", type: "button", hidden: true, onclick: () => { const [a, , c] = mine.box, all = [a, ...mine.cols, c]; let g = 0; for (let k = 1; k < all.length - 1; k++) if (all[k + 1] - all[k] > all[g + 1] - all[g]) g = k; mine.cols.push((all[g] + all[g + 1]) / 2); mine.cols.sort((x, y) => x - y); place(); touch(); }}, "Add a line");
  function foot() { const t = kind === "table" && SAVE(); reread.hidden = lines.hidden = !t; more.hidden = !t || !mine.cols; lines.textContent = mine.cols ? "Hide column lines" : "Set the columns"; back.hidden = !(item.mine || dirty) || eq || fresh && !item.made; turnB.hidden = kind !== "figure" || !SAVE(); }
  const turnB = h("button", {class: "btn", type: "button", onclick: () => { mine.turn = (mine.turn + 90) % 360; touch(); }}, "Turn it"), view = h("button", {class: "btn", type: "button", onclick: () => { const w = view.textContent === "Whole page"; view.textContent = w ? "Zoom to it" : "Whole page"; zoom(w); }}, "Whole page");
  const left = h("section", {class: "wleft", "aria-label": "Borders on the page"}, scroll, h("div", {class: "wtools"}, view, turnB, lines, more, reread, back), near);
  const body = h("div", {class: "wbody"}), tabs = h("div", {class: "wtabs", role: "tablist"}), right = h("section", {class: "wright"}, tabs, body, status);
  const title = h("h2", {}), caption = h("input", {class: "wcap", "aria-label": "Caption", placeholder: "Write a caption", dir: "auto", onchange: () => send({caption: caption.value.trim()}).catch(e => say(e, true))});
  const gone = h("button", {class: "btn", type: "button", onclick: async () => { try { if (item.made || fresh || eq) { if (key) await call({id: p.id, do: "forget", key}).then(r => { p.items.splice(0, p.items.length, ...r.items); (window.FIXED ||= {})[p.id] = r.items; }); } else { const r = await call({id: p.id, do: "save", key, change: {gone: true}}); p.items.splice(0, p.items.length, ...r.items); (window.FIXED ||= {})[p.id] = r.items; } o.done?.(p, null); close(); o.said?.("Taken off the list. The page itself is unchanged."); } catch (e) { say(e, true); } }}, "Take off the list");
  const dialog = h("dialog", {class: "work", "aria-label": "Workbench"}, h("header", {}, h("div", {class: "wname"}, title, h("p", {}, p.title, `, page ${mine.page}`)), list.length > 1 && h("div", {class: "wturn"}, h("button", {class: "btn", type: "button", "aria-label": "Previous", disabled: at < 1, onclick: () => go(-1)}, "‹"), h("span", {}, `${at + 1} of ${list.length}`), h("button", {class: "btn", type: "button", "aria-label": "Next", disabled: at > list.length - 2, onclick: () => go(1)}, "›")), h("button", {class: "btn", type: "button", onclick: () => close()}, "Close")), h("div", {class: "wmain"}, left, right));
  const choose = (all, now, act) => tabs.replaceChildren(...all.map(t => h("button", {role: "tab", type: "button", "aria-selected": String(t === now), onclick: () => { sheet?.stop(true); tab = t; act(); }}, t)));

  /* ----- what is shown on the right ----- */
  function draw() {
    title.textContent = fresh && !key ? "A new piece" : nameOf(item); caption.value = item.caption || ""; foot();
    if (fresh && !key) return pickKind();
    if (kind === "table") tableTab(); else if (kind === "equation") equation(); else figureTab();
  }
  function pickKind() { tabs.replaceChildren(); body.replaceChildren(h("div", {class: "wask"}, h("p", {}, "Draw a border around the part of the page you want. Then say what it is."), h("div", {class: "acts"}, [["table", "A table"], ["figure", "A picture"], ["equation", "An equation"]].map(([k, t]) => h("button", {class: "btn", type: "button", onclick: async () => { if (mine.box[2] - mine.box[0] < 10) return say("Draw the border first.", true); kind = k; scroll.classList.remove("cross"); if (k === "table") return again(); busy(true); try { await send({box: mine.box.map(v => +v.toFixed(1))}); zoom(); draw(); } catch (e) { say(e, true); kind = "figure"; } busy(false); }}, t))))); }
  let wait = 0; const now = () => { wait = 0; return send({rows: T.rows, head: T.head, spans: T.spans, doubt: T.doubt?.length ? T.doubt : null, rtl: T.rtl || null}).catch(e => say(e, true)); }, store = () => { clearTimeout(wait); wait = setTimeout(now, 700); if (!SAVE()) say("Kept until this page closes. The full app keeps it."); else say("Saving…"); };
  function tableTab() {
    if (!T && item.rows) T = {rows: clone(item.rows), head: item.head ?? 1, spans: clone(item.spans || []), doubt: clone(item.doubt || []), rtl: item.rtl};
    choose(["Sheet", "LaTeX", "Plot"], tab ||= "Sheet", tableTab);
    if (!T) return body.replaceChildren(h("div", {class: "wask"}, h("p", {}, "The cells of this table could not be read."), h("p", {class: "note"}, SAVE() ? "Check the borders on the page, then press “Read the cells again”. You can also set the borders of the columns yourself." : "The full app can read them again inside other borders."), h("button", {class: "btn", type: "button", onclick: () => { T = {rows: [["", "", ""], ["", "", ""], ["", "", ""]], head: 1, spans: [], doubt: []}; tableTab(); }}, "Type it myself")));
    tab === "Sheet" ? sheetTab() : tab === "LaTeX" ? texTab() : plotTab();
  }
  function sheetTab() {
    const note = h("p", {class: "wcheck"}), fresh = () => { const c = sums(T); note.replaceChildren(...[(T.doubt || []).length > 0 && h("span", {}, `${T.doubt.length} ${T.doubt.length === 1 ? "cell was" : "cells were"} hard to read. They are underlined: compare them with the page. `), ...c.slice(0, 4).map(x => h("span", {class: x.bad ? "bad" : null}, x.t + " "))].filter(Boolean)); };
    sheet = Sheet(T, () => { fresh(); store(); }); const run = n => { sheet.stop(true); const why = sheet.acts[n](); if (why) say(why, true); sheet.el.focus({preventScroll: true}); }, b = (n, t) => h("button", {type: "button", onclick: () => run(n), title: t}, n);
    const un = h("button", {type: "button", onclick: () => sheet.undo()}, "Undo"), re = h("button", {type: "button", onclick: () => sheet.redo()}, "Redo");
    const from = `${p.title}, page ${mine.page}`, name = slug(`${p.title.slice(0, 40)} ${nameOf(item)}`);
    const copy = async (t, what) => { try { await navigator.clipboard.writeText(t); say(what); } catch { say("The browser blocked copying.", true); } };
    const rich = async () => { try { await navigator.clipboard.write([new ClipboardItem({"text/html": new Blob([html(T)], {type: "text/html"}), "text/plain": new Blob([T.rows.map(r => r.join("\t")).join("\n")], {type: "text/plain"})})]); say("Copied. Paste it in Word, Excel or a message."); } catch { copy(T.rows.map(r => r.join("\t")).join("\n"), "Copied"); } };
    const excel = async () => { sheet.stop(true); busy(true); try { const r = await call({id: p.id, do: "excel", name: `${p.title.slice(0, 50)} ${nameOf(item)}`, tables: [{name: nameOf(item), caption: item.caption || nameOf(item), from, rows: T.rows, head: T.head, spans: T.spans, rtl: T.rtl, file: item.file}]}); h("a", {href: "made/" + encodeURIComponent(r.file), download: r.file}).click(); say("The Excel file is in your downloads, with the picture beside the numbers."); } catch (e) { say(e, true); } busy(false); };
    body.replaceChildren(caption, h("div", {class: "wacts", role: "toolbar", "aria-label": "Change the table"}, un, re, h("i"), b("Merge", "Make one cell of the selected cells"), b("Unmerge"), h("i"), b("Join rows", "One row of several, for a text that was cut"), b("Join columns"), b("Split column", "Several numbers in one cell become columns"), h("i"), b("Row above"), b("Row below"), b("Column before"), b("Column after"), b("Delete rows"), b("Delete columns"), h("i"), b("Title rows", "The rows down to this one are titles"), b("Turn it", "Rows become columns")),
      h("div", {class: "wgrid"}, sheet.el), note, h("div", {class: "acts"}, SAVE() && h("button", {class: "btn main", type: "button", onclick: excel}, "Excel file"), h("button", {class: "btn", type: "button", onclick: rich}, "Copy"), h("button", {class: "btn", type: "button", onclick: () => save(csv(T), name + ".csv", "text/csv")}, "CSV"), h("button", {class: "btn", type: "button", onclick: () => copy(markdown(T), "Copied as Markdown")}, "Markdown"), SAVE() && gone));
    sheet.onstate = () => { const c = sheet.can; un.disabled = !c[0]; re.disabled = !c[1]; }; fresh();
  }
  function texTab() {
    let lines = false; const area = h("textarea", {class: "wtex", spellcheck: "false", "aria-label": "LaTeX of the table"}), fill = () => area.value = toTex(T, {lines, caption: item.caption}); fill(); let t = 0;
    area.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { try { const n = fromTex(area.value); const same = JSON.stringify(n.rows) === JSON.stringify(T.rows) && JSON.stringify(n.spans) === JSON.stringify(T.spans); if (!same) { Object.assign(T, {rows: n.rows, spans: n.spans, head: n.head}); store(); } say(same ? "" : "The sheet follows this text."); } catch (e) { say(typeof e === "string" ? e : "This LaTeX could not be read.", true); } }, 500); });
    body.replaceChildren(caption, h("p", {class: "note"}, "Change it here if you like: the sheet follows. It needs the packages booktabs and multirow."), area, h("div", {class: "acts"}, h("button", {class: "btn main", type: "button", onclick: async () => { try { await navigator.clipboard.writeText(area.value); say("LaTeX copied"); } catch { area.select(); document.execCommand("copy"); say("LaTeX copied"); } }}, "Copy LaTeX"), h("button", {class: "btn", type: "button", onclick: () => save(area.value, slug(nameOf(item)) + ".tex")}, "Save .tex"), h("label", {class: "wtick"}, h("input", {type: "checkbox", onchange: e => { lines = e.target.checked; fill(); }}), " Lines around the cells")));
  }
  let P = null;
  function plotTab() {
    const names = columns(T); P ||= (() => { const text = names.map((_, c) => c).filter(c => T.rows.slice(T.head).filter(r => value(r[c])).length < .4 * (T.rows.length - T.head)); const by = text.length ? text.slice(0, 2) : [0], D = series(T, {by}); return {type: "bar", by, use: D.cols.slice(0, 6).map(c => c.c), title: "", swap: false}; })();
    const D = series(T, P), tip = h("div", {class: "wtip", hidden: true}), hold = h("div", {class: "wplot"}); P.use = P.use.filter(c => D.cols.some(x => x.c === c)); if (!P.use.length) P.use = D.cols.slice(0, 1).map(c => c.c);
    const make = light => chart(D, {...P, light, tip: (e, l, n, v) => { tip.hidden = !e; if (!e) return; tip.replaceChildren(h("b", {}, show(v.v) + (v.pct ? "%" : "") + (v.err ? ` ± ${show(v.err)}` : "")), h("span", {}, n), h("span", {}, l)); const r = hold.getBoundingClientRect(); tip.style.left = Math.min(r.width - 150, e.clientX - r.left + 14) + "px"; tip.style.top = e.clientY - r.top + 12 + "px"; }}), svg = D.cols.length && make(false), name = slug(nameOf(item));
    const pickType = h("div", {class: "wkinds"}, [["bar", "Bars"], ["line", "Line"], ["dot", "Points"], ["heat", "Heat map"]].map(([k, t]) => h("button", {type: "button", "aria-pressed": String(P.type === k), onclick: () => { P.type = k; plotTab(); }}, t)));
    const label = names.map((n, c) => h("label", {class: "wtick"}, h("input", {type: "checkbox", checked: P.by.includes(c), onchange: e => { P.by = e.target.checked ? [...P.by, c].sort((a, b) => a - b) : P.by.filter(x => x !== c); if (!P.by.length) P.by = [0]; P.use = P.use.filter(x => !P.by.includes(x)); plotTab(); }}), " ", n.slice(0, 40)));
    const use = D.cols.map(x => h("label", {class: "wtick"}, h("input", {type: "checkbox", checked: P.use.includes(x.c), onchange: e => { P.use = e.target.checked ? [...P.use, x.c] : P.use.filter(c => c !== x.c); plotTab(); }}), " ", x.name.slice(0, 40)));
    hold.append(svg || h("p", {class: "note"}, "No column of numbers was found. Correct the cells in the sheet first."), tip);
    body.replaceChildren(pickType, hold, D.cols.length > 0 && h("div", {class: "acts"}, h("button", {class: "btn main", type: "button", onclick: () => png(make(true), name + ".png")}, "Save picture"), h("button", {class: "btn", type: "button", onclick: () => save(new XMLSerializer().serializeToString(make(true)), name + ".svg", "image/svg+xml")}, "SVG"), h("button", {class: "btn", type: "button", onclick: async () => { const t = python(D, P); try { await navigator.clipboard.writeText(t); say("Python code copied"); } catch { save(t, name + ".py"); } }}, "Copy Python code"), h("label", {class: "wtick"}, h("input", {type: "checkbox", checked: P.swap, onchange: e => { P.swap = e.target.checked; plotTab(); }}), " Swap rows and columns")),
      h("label", {class: "wfield"}, "Title", h("input", {value: P.title, onchange: e => { P.title = e.target.value.trim(); plotTab(); }})), h("fieldset", {}, h("legend", {}, "Draw these columns"), use), h("fieldset", {}, h("legend", {}, "Names come from"), label), P.use.length > 8 && h("p", {class: "note"}, "Eight columns at most are drawn, so that the colours stay easy to tell apart."));
  }
  const look = () => SAVE() ? h("img", {src: `papers/${p.id}/${item.file}`, alt: item.caption || nameOf(item), class: "wpic"}) : piece(p, mine.page, mine.box);
  function figureTab() {
    choose(["Picture", "Text inside", "Values of a curve", "Same picture"], tab ||= "Picture", figureTab); const name = slug(`${p.title.slice(0, 40)} ${nameOf(item)}`);
    if (tab === "Picture") body.replaceChildren(caption, look(), h("div", {class: "acts"}, SAVE() && h("button", {class: "btn main", type: "button", onclick: async () => { const im = new Image(); im.src = `papers/${p.id}/${item.file}`; await im.decode(); const c = h("canvas", {width: im.naturalWidth, height: im.naturalHeight}); c.getContext("2d").drawImage(im, 0, 0); c.toBlob(b => save(b, name + ".png", "image/png")); }}, "Save picture"), SAVE() && window.Together && h("button", {class: "btn", type: "button", title: "Its shapes and words can be changed there", onclick: () => window.Together.send(p, {...item, page: mine.page, box: mine.box, turn: mine.turn})}, "Change it in FlowCraft"), SAVE() && gone));
    else if (tab === "Text inside") { const area = h("textarea", {class: "wtex", dir: "auto", "aria-label": "Text inside the picture", onchange: () => send({text: area.value}).catch(e => say(e, true))}); area.value = item.text || ""; const read = h("button", {class: "btn main", type: "button", onclick: async () => { busy(true); say("Reading the text…"); try { const r = await call({id: p.id, do: "words", page: mine.page, box: mine.box, turn: mine.turn}); area.value = r.text; await send({text: r.text}, true); say(r.text ? "The search finds this text now." : "No text was found in this picture."); } catch (e) { say(e, true); } busy(false); }}, "Read it again"); body.replaceChildren(area, h("div", {class: "acts"}, SAVE() && read, h("button", {class: "btn", type: "button", onclick: () => navigator.clipboard.writeText(area.value).then(() => say("Copied"), () => say("The browser blocked copying.", true))}, "Copy")), h("p", {class: "note"}, "You can correct it. The search looks here too.")); if (!area.value && SAVE()) read.click(); }
    else if (tab === "Same picture") { body.replaceChildren(h("p", {class: "note"}, "Looking through the pictures of your library…")); if (!SAVE()) return body.replaceChildren(h("p", {class: "note"}, "This works in the full app.")); call({id: p.id, do: "same", index: p.items.indexOf(item), ...(item.box !== i.box || item.mine ? {page: mine.page, box: mine.box} : {})}).then(r => { const f = r.found.filter(x => o.byId?.has(x[0])); if (tab !== "Same picture") return; body.replaceChildren(h("p", {}, f.length ? `Found in ${f.length} other ${f.length === 1 ? "place" : "places"}, at any size:` : "This picture is nowhere else in your library."), h("div", {class: "wsame"}, f.map(([id, n]) => { const q = o.byId.get(id), it = n == null ? null : q.items[n]; return h("a", {href: `list.html#/${it ? `read/${id}/${it.page}?m=i${n}` : `paper/${id}`}`, onclick: () => close()}, h("img", {src: `papers/${id}/${it ? it.file : "cover.webp"}`, alt: "", loading: "lazy"}), h("span", {}, q.title.slice(0, 70), it ? `, page ${it.page}` : "")); }))); }).catch(e => body.replaceChildren(h("p", {class: "bad"}, e))); }
    else curve();
  }
  /* Numbers out of a drawn curve: two known points on each axis, then the colour of the line is followed. */
  function curve() {
    const cv = h("canvas", {class: "wcurve"}), g = cv.getContext("2d", {willReadFrequently: true}), im = new Image(), A = [], pts = [], ask = h("p", {class: "wstep"}), vals = h("div", {class: "wvals"}), acts = h("div", {class: "acts"}), lines = []; let pix = null, now = [];
    const NAME = ["one known place on the horizontal axis", "a second one on the horizontal axis", "one known place on the vertical axis", "a second one on the vertical axis"];
    im.onload = () => { const k = Math.min(1, 1400 / im.naturalWidth); cv.width = im.naturalWidth * k; cv.height = im.naturalHeight * k; g.drawImage(im, 0, 0, cv.width, cv.height); pix = g.getImageData(0, 0, cv.width, cv.height); paint(); }; im.onerror = () => body.replaceChildren(h("p", {class: "note"}, "The picture could not be opened.")); im.src = SAVE() ? `papers/${p.id}/${item.file}` : `papers/${p.id}/pages/${mine.page}.webp`;
    const X = x => A[0].v + (x - A[0].x) * (A[1].v - A[0].v) / (A[1].x - A[0].x), Y = y => A[2].v + (y - A[2].y) * (A[3].v - A[2].v) / (A[3].y - A[2].y), ready = () => A.length === 4 && A.every(a => Number.isFinite(a.v)) && A[0].x !== A[1].x && A[2].y !== A[3].y && A[0].v !== A[1].v && A[2].v !== A[3].v;
    function paint() { if (!pix) return; g.putImageData(pix, 0, 0); const r = cv.width / 160; A.forEach((a, n) => { g.strokeStyle = n < 2 ? "#0b5563" : "#8a3b12"; g.lineWidth = r / 2; g.beginPath(); g.moveTo(a.x - 3 * r, a.y); g.lineTo(a.x + 3 * r, a.y); g.moveTo(a.x, a.y - 3 * r); g.lineTo(a.x, a.y + 3 * r); g.stroke(); }); [...lines, now].forEach(l => l.forEach(q => { g.fillStyle = "#12262c"; g.beginPath(); g.arc(q[0], q[1], r * .8, 0, 7); g.fill(); g.strokeStyle = "#ffe45c"; g.lineWidth = r / 3; g.stroke(); }));
      ask.textContent = A.length < 4 ? `Step ${A.length + 1} of 5. Press ${NAME[A.length]}, then write its value.` : ready() ? "Step 5 of 5. Press a line in the picture: its colour is followed. Press single places with Shift to add them by hand." : "Write the value of each marked place.";
      vals.replaceChildren(...A.map((a, n) => h("label", {}, `${n < 2 ? "Horizontal" : "Vertical"} ${n % 2 + 1}`, h("input", {inputmode: "decimal", value: Number.isFinite(a.v) ? a.v : "", oninput: e => { a.v = parseFloat(e.target.value.replace(",", ".")); if (ready()) { ask.textContent = "Step 5 of 5. Press a line in the picture: its colour is followed. Press single places with Shift to add them by hand."; } }})))); const last = vals.querySelector("label:last-child input"); if (last && !last.value) last.focus();
      acts.replaceChildren(...[now.length > 0 && h("button", {class: "btn", type: "button", onclick: () => { lines.push(now); now = []; paint(); }}, "Next line"), (now.length > 0 || lines.length > 0) && h("button", {class: "btn main", type: "button", onclick: table}, "Open as a table"), (A.length > 0 || now.length > 0) && h("button", {class: "btn", type: "button", onclick: () => { now.length ? now = [] : lines.length ? lines.pop() : A.pop(); paint(); }}, "Step back")].filter(Boolean)); }
    cv.addEventListener("click", e => { const r = cv.getBoundingClientRect(), x = (e.clientX - r.left) * cv.width / r.width, y = (e.clientY - r.top) * cv.height / r.height; if (A.length < 4) { if (A.length && !Number.isFinite(A.at(-1).v)) return say("Write the value of the last place first.", true); A.push({x, y, v: NaN}); say(""); return paint(); } if (!ready()) return; if (e.shiftKey) { now.push([x, y]); now.sort((a, b) => a[0] - b[0]); return paint(); } now = follow(x, y); say(now.length ? `${now.length} points on this line.` : "No line was found here. Press exactly on its colour.", !now.length); paint(); });
    function follow(x, y) {
      const W = cv.width, H = cv.height, d = pix.data, at = (x, y) => { const k = (y * W + x) * 4; return [d[k], d[k + 1], d[k + 2]]; }; let best = null; const R = Math.max(8, Math.round(W * .014)); for (let a = -R; a <= R; a++) for (let b = -R; b <= R; b++) { const u = Math.round(x + a), v = Math.round(y + b); if (u < 0 || v < 0 || u >= W || v >= H) continue; const c = at(u, v), dark = 255 - Math.min(...c), sat = Math.max(...c) - Math.min(...c), s = sat * 1.4 + dark * .5 - Math.hypot(a, b) * 60 / R; if (dark > 40 && (!best || s > best.s)) best = {s, c, u, v}; } if (!best) return [];
      const like = (x, y) => { const c = at(x, y); return Math.abs(c[0] - best.c[0]) + Math.abs(c[1] - best.c[1]) + Math.abs(c[2] - best.c[2]) < 95; }, x0 = Math.max(0, Math.min(A[0].x, A[1].x) - W), column = (x, near) => { let runs = [], s = -1; for (let y = 0; y <= H; y++) { const on = y < H && like(x, y); if (on && s < 0) s = y; if (!on && s >= 0) { runs.push([(s + y - 1) / 2, y - s]); s = -1; } } runs = runs.filter(r => Math.abs(r[0] - near) < H * .16); return runs.length ? runs.reduce((a, b) => Math.abs(a[0] - near) <= Math.abs(b[0] - near) ? a : b)[0] : null; };
      const got = new Map(); for (const dir of [1, -1]) { let near = best.v, gap = 0, slope = 0; for (let x = best.u; x >= x0 && x < W && gap < W * .05; x += dir) { const y = column(x, near + slope); if (y == null) { gap++; continue; } slope = slope * .7 + Math.max(-6, Math.min(6, y - near)) * .3 * (gap ? 0 : 1); near = y; gap = 0; got.set(x, y); } }
      const xs = [...got.keys()].sort((a, b) => a - b); if (xs.length < 8) return []; const n = Math.min(40, Math.max(8, Math.round((xs.at(-1) - xs[0]) / (W / 45)))), out = []; for (let k = 0; k < n; k++) { const want = xs[0] + (xs.at(-1) - xs[0]) * k / (n - 1), i = xs.reduce((a, b) => Math.abs(b - want) < Math.abs(a - want) ? b : a); out.push([i, got.get(i)]); } return out;
    }
    async function table() {
      const all = [...lines, ...(now.length ? [now] : [])], dx = Math.abs(A[1].v - A[0].v) / Math.abs(A[1].x - A[0].x), dy = Math.abs(A[3].v - A[2].v) / Math.abs(A[3].y - A[2].y), f = (v, d) => String(+v.toFixed(Math.max(0, Math.min(8, Math.ceil(-Math.log10(d))))));
      const base = all[0], rows = [["x", ...all.map((_, k) => all.length > 1 ? `Line ${k + 1}` : "y")], ...base.map(q => [f(X(q[0]), dx), ...all.map((l, k) => { if (!k) return f(Y(q[1]), dy); const j = l.findIndex(z => z[0] >= q[0]); if (j < 0 || j === 0 && l[0][0] - q[0] > 4) return ""; const b = l[j], a = l[j - 1] || b, t = b[0] === a[0] ? 0 : (q[0] - a[0]) / (b[0] - a[0]); return f(Y(a[1] + (b[1] - a[1]) * t), dy); })])];
      const next = {kind: "table", num: "", page: mine.page, box: mine.box, caption: `Values read from ${nameOf(item)}`, rows, head: 1, spans: []};
      try { if (SAVE()) { const r = await call({id: p.id, do: "save", key: null, change: next}); p.items.splice(0, p.items.length, ...r.items); (window.FIXED ||= {})[p.id] = r.items; o.done?.(p, r.item); open(p, r.item, {...o, list: []}); } else open(p, {...next, file: ""}, {...o, list: []}); } catch (e) { say(e, true); }
    }
    body.replaceChildren(ask, cv, vals, acts);
  }
  async function equation() {
    choose(["LaTeX"], "LaTeX", equation); const area = h("textarea", {class: "wtex low", spellcheck: "false", "aria-label": "LaTeX of the equation", placeholder: "Press “Read it”, or write the LaTeX here."}), out = h("div", {class: "wmath"}), note = h("p", {class: "note"}); area.value = item.latex || ""; let t = 0;
    const print = async () => { if (!area.value.trim()) return out.replaceChildren(); try { const k = await math(); k.render(area.value.replace(/\\cal\b/g, "\\mathcal").replace(/\\bf\b/g, "\\mathbf").replace(/\\tag\{[^}]*\}/g, ""), out, {displayMode: true, throwOnError: true, strict: false}); out.classList.remove("bad"); } catch (e) { out.textContent = "This LaTeX does not print yet: " + String(e.message || e).replace(/^KaTeX parse error: /, ""); out.classList.add("bad"); } };
    area.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { print(); send({latex: area.value.trim() || null}).catch(e => say(e, true)); }, 600); });
    const read = h("button", {class: "btn main", type: "button", onclick: async () => { const st = await fetch("api/equations").then(r => r.json()).catch(() => null); if (!st) return say("The library server is not answering.", true); if (!st.can) return say("This computer has no engine for it. Install it with: pip install onnxruntime opencv-python-headless", true); if (!st.ready) return fetchIt(st); busy(true); say("Reading the equation…"); try { const r = await call({id: p.id, do: "latex", page: mine.page, box: mine.box}); area.value = r.latex; await send({latex: r.latex}, true); print(); say(r.sure > .97 ? "Its letters agree with the letters of the file." : `${Math.round(r.sure * 100)}% of its letters agree with the file. Compare it with the picture.`, r.sure < .8); } catch (e) { say(e, true); } busy(false); }}, "Read it");
    const fetchIt = st => { note.replaceChildren(`This needs the eyes of the library: small models that read formulas and photographs on this computer. They are downloaded once: about ${Math.round(st.size / 1e6) + 60} MB. `, h("button", {class: "link", type: "button", onclick: async () => { await fetch("api/equations", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"}); const tick = async () => { const w = await fetch("api/work").then(r => r.json()).catch(() => ({})); if (!note.isConnected) return; if (w.busy) { note.textContent = `Downloading: ${w.done || 0} of ${w.total || Math.round(st.size / 1e6)} MB`; setTimeout(tick, 700); } else { note.textContent = w.say || ""; if (w.ok) read.click(); } }; tick(); }}, "Download it")); };
    body.replaceChildren(piece(p, mine.page, mine.box, 0, "The equation as it is printed"), out, area, h("div", {class: "acts"}, SAVE() && read, h("button", {class: "btn", type: "button", onclick: () => navigator.clipboard.writeText(area.value).then(() => say("LaTeX copied"), () => say("The browser blocked copying.", true))}, "Copy LaTeX")), note, item.text && h("details", {}, h("summary", {}, "Letters found in the file"), h("p", {class: "note"}, item.text)));
    print();
  }
  dialog.addEventListener("cancel", e => { e.preventDefault(); close(); }); box = {dialog, o, flush: () => { sheet?.stop(true); if (wait) { clearTimeout(wait); now(); } }};
  dialog.addEventListener("keydown", e => { if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && e.altKey) { e.preventDefault(); go(e.key === "ArrowLeft" ? -1 : 1); } });
  document.body.append(dialog); dialog.showModal(); draw(); requestAnimationFrame(() => zoom(fresh)); if (fresh) mine.box = [0, 0, 0, 0], place();
}
function close(quiet) { if (!box) return; const b = box; box = null; b.flush(); b.dialog.close(); b.dialog.remove(); if (!quiet) b.o.closed?.(); }
return {open, close, piece, equations, pieces, forReader, nameOf, keyOf, chart, series, toTex, fromTex, value, sums, html, csv};
})();
