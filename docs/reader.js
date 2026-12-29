/* Parts that are left out ("x && part") must not be written on the page as the word "false". */
for (const n of ["append", "prepend", "after", "before", "replaceChildren"]) { const real = Element.prototype[n]; Element.prototype[n] = function (...k) { return real.apply(this, k.filter(x => x != null && x !== false)); }; }
/* Reading a whole book: every page under the other, search inside, two pages side by side, and it opens where you stopped. */
(() => {
"use strict";
const SAME = { "ٱ": "ا", "ى": "ي", "ة": "ه", "ی": "ي", "ک": "ك", "ہ": "ه", "ھ": "ه" };
/* Lower case, without accents or vowel signs, and with the forms of an Arabic letter made equal. The server does the same. */
window.foldText = s => (s || "").normalize("NFKD").replace(/[\u0300-\u036f\u0610-\u061a\u0640\u064b-\u065f\u0670\u200b-\u200f\u202a-\u202e]/g, "").replace(/[ٱىةیکہھ]/g, c => SAME[c]).replace(/[\u0660-\u0669]/g, c => c.charCodeAt(0) - 0x660).toLowerCase();
const el = (t, p = {}, ...kids) => { const e = Object.assign(document.createElement(t), p); e.append(...kids); return e; };
const texts = new Map(), GAP = 14;
let now = null, box = null;
const saved = (() => { try { return JSON.parse(localStorage.getItem("papershelf-reader") || "{}"); } catch { return {}; } })();
const remember = () => { try { localStorage.setItem("papershelf-reader", JSON.stringify(saved)); } catch { /* not kept */ } };

async function textOf(id) {
  if (window.PASSAGES?.[id]) return window.PASSAGES[id];
  if (!texts.has(id)) texts.set(id, fetch(`papers/${id}/text.json`).then(async r => { if (r.ok) return r.json(); await new Promise((ok, no) => document.head.append(el("script", { src: "data/passages.js", onload: ok, onerror: no }))); return window.PASSAGES[id] || []; }).catch(() => { texts.delete(id); return []; }));
  return texts.get(id);
}

function build() {
  const b = (text, label, fn, more = {}) => el("button", { type: "button", textContent: text, title: label, ariaLabel: label, onclick: fn, ...more });
  box = { count: el("output"), page: el("input", { inputMode: "numeric", size: 3, ariaLabel: "Page" }), of: el("span"), q: el("input", { type: "search", placeholder: "Find in this book", ariaLabel: "Find in this book" }), title: el("h2"), pages: el("div", { className: "rd-pages" }), parts: el("select", { ariaLabel: "Go to a section" }), zoom: el("output"), doubt: b("Uncertain words", "Show words that may be read wrongly", () => { root.classList.toggle("rd-doubts"); box.doubt.ariaPressed = root.classList.contains("rd-doubts"); }) };
  box.two = b("Two pages", "Show two pages side by side", () => { saved.two = !saved.two; remember(); const p = now.page; layout(); go(p); });
  box.cut = b("Cut out", "Take a table, a picture or an equation out of this page", () => now.b.work.cut(now.page, again));
  const find = el("form", { className: "rd-find", onsubmit: e => { e.preventDefault(); step(1); } }, box.q, box.count, b("↑", "Previous result", () => step(-1)), b("↓", "Next result", () => step(1)));
  const root = el("div", { id: "rd", hidden: true, role: "dialog", ariaModal: "true", ariaLabel: "Book" },
    el("header", {}, b("Close", "Close the book (Esc)", close), box.title, el("div", { className: "rd-tools" }, box.parts, b("‹", "Previous page", () => go(now.page - (saved.two ? 2 : 1))), el("label", {}, box.page, box.of), b("›", "Next page", () => go(now.page + (saved.two ? 2 : 1))), b("−", "Smaller", () => scale(1 / 1.2)), box.zoom, b("+", "Larger", () => scale(1.2)), b("Fit", "Fit to the window", () => { saved.zoom = 1; remember(); keep(layout); }), box.two, box.doubt, box.cut), find),
    box.pages);
  box.root = root; document.body.append(root);
  box.page.onchange = () => go(Math.round(+box.page.value) || now.page);
  box.parts.onchange = () => { if (box.parts.value) go(+box.parts.value); box.pages.focus({ preventScroll: true }); };
  box.pages.tabIndex = 0; box.pages.addEventListener("scroll", seen, { passive: true });
  let wait; box.q.oninput = () => { clearTimeout(wait); wait = setTimeout(() => search(box.q.value), 180); };
  box.pages.addEventListener("wheel", e => { if (e.ctrlKey) { e.preventDefault(); scale(e.deltaY < 0 ? 1.1 : 1 / 1.1); } }, { passive: false });
  addEventListener("resize", () => now && keep(layout));
}

/* The room of every page is known before its picture arrives, so the scroll bar is right from the start. */
function layout() {
  const wide = box.pages.clientWidth - 28, two = !!saved.two && innerWidth > 700, z = saved.zoom || 1, b = now.b; box.two.ariaPressed = two; box.zoom.textContent = `${Math.round(z * 100)}%`;
  const fit = two ? (wide - GAP) / 2 : Math.min(wide, 920); now.w = fit * z; now.rows = []; let y = GAP;
  for (let n = 1; n <= b.pages.length; n += two ? 2 : 1) {
    const row = [n, ...(two && n < b.pages.length ? [n + 1] : [])], tall = Math.max(...row.map(k => now.w * b.pages[k - 1][1] / b.pages[k - 1][0])), all = row.length * now.w + (row.length - 1) * GAP, left = Math.max(14, (box.pages.clientWidth - all) / 2);
    row.forEach((k, i) => { const p = now.leaves[k - 1], at = b.rtl && row.length > 1 ? row.length - 1 - i : i; Object.assign(p.style, { left: `${left + at * (now.w + GAP)}px`, top: `${y}px`, width: `${now.w}px`, height: `${now.w * b.pages[k - 1][1] / b.pages[k - 1][0]}px` }); p.style.setProperty("--k", now.w / b.pages[k - 1][0]); });
    now.rows.push({ y, tall, row }); y += tall + GAP;
  }
  now.sheet.style.height = `${y}px`; now.sheet.style.width = `${Math.max(box.pages.clientWidth, now.w * (two ? 2 : 1) + 42)}px`; seen();
}
function keep(fn) { const n = now.page, r = now.rows.find(r => r.row.includes(n)), part = r ? (box.pages.scrollTop - r.y) / r.tall : 0; fn(); const q = now.rows.find(r => r.row.includes(n)); if (q) box.pages.scrollTop = q.y + part * q.tall; }
function scale(k) { saved.zoom = Math.min(4, Math.max(.4, (saved.zoom || 1) * k)); if (Math.abs(saved.zoom - 1) < .04) saved.zoom = 1; remember(); keep(layout); }

/* Only the pages near the window are loaded; far ones are let go, so a book of a thousand pages stays light. */
let asked = false;
function seen() { if (asked) return; asked = true; requestAnimationFrame(() => { asked = false; if (now) look(); }); }
function look() {
  const t = box.pages.scrollTop, h = box.pages.clientHeight, mid = t + h * .35; let lo = 0, hi = now.rows.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; now.rows[m].y <= mid ? lo = m : hi = m - 1; }
  const page = now.rows[lo].row[0]; if (page !== now.page && !(now.rows[lo].row.includes(now.page))) now.page = page;
  if (document.activeElement !== box.page) box.page.value = now.page;
  for (const r of now.rows) { const near = r.y < t + h * 2.2 && r.y + r.tall > t - h * 1.2, far = r.y > t + h * 5 || r.y + r.tall < t - h * 4; for (const n of r.row) if (near) load(n); else if (far) drop(n); }
  clearTimeout(now.wait); now.wait = setTimeout(() => { if (now && now.page !== now.told) { now.told = now.page; now.b.page?.(now.page); } }, 700);
}
const big = () => now.w * devicePixelRatio > 1700 && !now.b.still;
function load(n) {
  const p = now.leaves[n - 1], want = `papers/${now.b.id}/${big() ? "big" : "pages"}/${n}.webp`; if (p.dataset.src === want) return; const old = p.querySelector("img"), im = new Image(); p.dataset.src = want; im.alt = `Page ${n}`; im.decoding = "async";
  im.onload = () => { old?.remove(); p.classList.add("rd-in"); }; im.onerror = () => { if (want.includes("/big/")) { im.onerror = null; im.src = want.replace("/big/", "/pages/"); } else p.classList.add("rd-none"); }; im.src = want; p.prepend(im); if (!old) letters(n);
}
function drop(n) { const p = now.leaves[n - 1]; if (!p.dataset.src) return; delete p.dataset.src; p.replaceChildren(); p.classList.remove("rd-in", "rd-none"); }
/* Tables, pictures and equations of the page: a small button opens them on the workbench. */
function spots(n) {
  const p = now.leaves[n - 1]; p.querySelector(".rd-spots")?.remove(); const w = now.b.work; if (!w || !p.dataset.src) return; const all = (now.spots ||= w.pieces()).filter(i => i.page === n); if (!all.length) return; const g = el("div", { className: "rd-spots" });
  for (const i of all) { const e = el("i"); e.style.cssText = place(i.box); e.append(el("button", { type: "button", textContent: w.name(i).replace(/ on page.*/, ""), title: `Open ${w.name(i)}`, onclick: () => w.open(i, again) })); g.append(e); } p.append(g);
}
function again() { if (!now) return; now.spots = null; now.leaves.forEach((p, i) => p.dataset.src && spots(i + 1)); box.pages.focus({ preventScroll: true }); }
let ruler;
/* The words lie unseen over the picture, so they can be selected and copied. */
async function letters(n) {
  const me = now, p = me.leaves[n - 1], t = me.text || await textOf(me.b.id); if (me !== now || !p.dataset.src || p.querySelector(".rd-text")) return; me.text = t; ruler ||= document.createElement("canvas").getContext("2d");
  const layer = el("div", { className: "rd-text" });
  for (const [k, q] of t.entries()) if (q.p === n) for (const [i, [x0, y0, x1, y1, s]] of q.l.entries()) { if (x1 - x0 < 1) continue; const size = Math.max(3, (y1 - y0) * .78); ruler.font = `${size}px sans-serif`; const w = ruler.measureText(s).width || 1, e = el("span", { textContent: s, dir: "auto" }); e.style.cssText = `left:calc(${x0}px*var(--k));top:calc(${y0}px*var(--k));height:calc(${y1 - y0}px*var(--k));font-size:calc(${size}px*var(--k));transform:scaleX(${(x1 - x0) / w})`; e.dataset.at = `${k}.${i}`; layer.append(e, "\n"); }
  p.append(layer);
  const d = me.doubts?.[n]; if (d) { const g = el("div", { className: "rd-doubt" }); for (const [x0, y0, x1, y1] of d) { const e = el("i", { title: "This word was hard to read. Compare it with the page." }); e.style.cssText = place([x0, y0, x1, y1]); g.append(e); } p.append(g); }
  mark(n); spots(n);
}
const place = ([x0, y0, x1, y1]) => `left:calc(${x0}px*var(--k));top:calc(${y0}px*var(--k));width:calc(${x1 - x0}px*var(--k));height:calc(${y1 - y0}px*var(--k))`;
function mark(n) {
  const p = now.leaves[n - 1]; p.querySelector(".rd-marks")?.remove(); const on = now.hits.filter(h => h.p === n); if (!on.length || !p.dataset.src) return; const g = el("div", { className: "rd-marks" });
  for (const h of on) for (const l of h.boxes) { const e = el("i"); e.style.cssText = place(l); if (h === now.hits[now.hit]) e.className = "rd-on"; g.append(e); } p.append(g);
}

/* Every line that has the words; the part of the line is guessed from the place of the letters. */
async function search(q, first) {
  const me = now, old = new Set(me.hits.map(h => h.p)); me.hits = []; me.hit = -1; const f = foldText(q).trim().replace(/\s+/g, " ");
  if (f.length > 1) {
    const t = me.text ||= await textOf(me.b.id); if (me !== now || !me.root) return;
    for (const pass of t) for (const l of pass.l) { const s = foldText(l[4]).replace(/\s+/g, " "); let at = s.indexOf(f), n = 0; while (at >= 0 && n++ < 8) { const w = (l[2] - l[0]) / Math.max(s.length, 1), rtl = /[\u0590-\u08ff]/.test(s) && (s.match(/[\u0590-\u08ff]/g).length > s.length * .4), a = rtl ? l[2] - (at + f.length) * w : l[0] + at * w; me.hits.push({ p: pass.p, y: l[1], boxes: [[Math.max(l[0], a - 1), l[1], Math.min(l[2], a + f.length * w + 1), l[3]]] }); at = s.indexOf(f, at + f.length); } }
    for (const t of me.b.items || []) if (t.kind === "table" && t.rows?.length && t.box) {      // the words of a table are kept with the table, not with the lines of the page
      const [x0, y0, x1, y1] = t.box, tall = (y1 - y0) / t.rows.length; if (me.hits.some(h => h.p === t.page && h.y >= y0 - 2 && h.y < y1)) continue;
      t.rows.forEach((r, i) => { if (foldText(r.map(c => c ?? "").join(" ")).replace(/\s+/g, " ").includes(f)) me.hits.push({ p: t.page, y: y0 + i * tall, boxes: [[x0, y0 + i * tall, x1, y0 + (i + 1) * tall]] }); });
    }
    me.hits.sort((a, b) => a.p - b.p || a.y - b.y); if (me.hits.length) me.hit = Math.max(0, me.hits.findIndex(h => h.p >= (first || me.page)));
  }
  told(); for (const n of new Set([...old, ...me.hits.map(h => h.p)])) mark(n); if (me.hit >= 0) show();
}
function told() { box.count.textContent = box.q.value.trim().length < 2 ? "" : now.hits.length ? `${now.hit + 1} of ${now.hits.length}` : "Not found"; }
function step(k) { if (!now.hits.length) return; const a = now.hits[now.hit]; now.hit = (now.hit + k + now.hits.length) % now.hits.length; told(); mark(a.p); show(); }
function show() { const h = now.hits[now.hit], r = now.rows.find(r => r.row.includes(h.p)); mark(h.p); box.pages.scrollTo({ top: r.y + h.y * now.w / now.b.pages[h.p - 1][0] - box.pages.clientHeight * .35 }); }

function go(n) { if (!now) return; n = Math.min(now.b.pages.length, Math.max(1, n)); const r = now.rows.find(r => r.row.includes(n)); now.page = n; box.page.value = n; box.pages.scrollTop = Math.max(0, r.y - GAP); seen(); }

/* b: {id, title, pages: [[width, height]…], sections, doubt, still (a copy on the web), page(n) told when the reader stays on a page, shut(n)} */
async function open(b, page = 1, found = null) {
  if (!box) build(); now = { b, page, hits: [], hit: -1, rows: [], told: page, root: box.root, leaves: b.pages.map((_, i) => el("section", { className: "rd-page" })), sheet: el("div", { className: "rd-sheet" }), from: document.activeElement };
  box.title.textContent = b.title; box.title.dir = "auto"; box.of.textContent = `of ${b.pages.length}`; box.page.value = page; box.q.value = ""; box.count.textContent = ""; box.doubt.hidden = !b.doubt; box.cut.hidden = !b.work?.cut; box.root.classList.remove("rd-doubts"); box.doubt.ariaPressed = false;
  const parts = (b.sections || []).filter(s => s.t && s.p); box.parts.hidden = !parts.length; box.parts.replaceChildren(new Option("Contents", ""), ...parts.map(s => new Option("\u2003".repeat(Math.min(s.d || 0, 3)) + s.t.slice(0, 70), s.p)));
  now.sheet.append(...now.leaves); box.pages.replaceChildren(now.sheet); box.root.hidden = false; document.body.classList.add("rd-open"); layout(); go(page); box.pages.focus({ preventScroll: true });
  const me = now; if (b.doubt) fetch(`papers/${b.id}/doubt.json`).then(r => r.ok ? r.json() : null).then(d => { if (me === now && d) { me.doubts = d; me.leaves.forEach((p, i) => { if (p.dataset.src && d[i + 1]) { p.querySelector(".rd-text")?.remove(); p.querySelector(".rd-doubt")?.remove(); letters(i + 1); } }); } }).catch(() => {});
  if (found?.boxes?.length) { me.hits = [{ p: page, y: found.boxes[0][1], boxes: found.boxes }]; me.hit = 0; mark(page); show(); }
}
function close() { if (!now) return; const { b, page, from, wait } = now; clearTimeout(wait); box.root.hidden = true; document.body.classList.remove("rd-open"); box.pages.replaceChildren(); now = null; if (from?.isConnected) from.focus({ preventScroll: true }); if (page) b.page?.(page); b.shut?.(page); }

addEventListener("keydown", e => {
  if (!now || document.querySelector("dialog.work")) return; const typing = e.target.matches?.("input,select"); e.stopImmediatePropagation();
  if (e.key === "Escape") { e.preventDefault(); if (typing && box.q.value) { box.q.value = ""; search(""); box.pages.focus(); } else close(); return; }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f" || e.key === "/" && !typing) { e.preventDefault(); box.q.focus(); box.q.select(); return; }
  if (e.key === "Enter" && e.target === box.q && e.shiftKey) { e.preventDefault(); return step(-1); }
  if (e.key === "Tab") { const f = [...box.root.querySelectorAll("button,input,select,[tabindex]")].filter(x => x.offsetParent), i = f.indexOf(document.activeElement); if (e.shiftKey ? i <= 0 : i === f.length - 1) { e.preventDefault(); f[e.shiftKey ? f.length - 1 : 0].focus(); } return; }
  if (typing || e.ctrlKey || e.metaKey || e.altKey) return; const s = saved.two ? 2 : 1, rtl = now.b.rtl ? -1 : 1, k = { ArrowRight: s * rtl, ArrowLeft: -s * rtl, PageDown: s, PageUp: -s }[e.key];
  if (k) { e.preventDefault(); go(now.page + k); } else if (e.key === "Home") { e.preventDefault(); go(1); } else if (e.key === "End") { e.preventDefault(); go(now.b.pages.length); } else if (e.key === "+" || e.key === "=") scale(1.2); else if (e.key === "-") scale(1 / 1.2);
}, true);
window.Reader = { open, close, go, get state() { return now && { page: now.page, hits: now.hits.length, hit: now.hit, loaded: now.leaves.filter(p => p.dataset.src).length, zoom: saved.zoom || 1, two: !!saved.two }; } };
})();
