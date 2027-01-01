/* Proposals under a field of a form as well: such a field says itself what fits (field.offer), and how much of its text a choice replaces (field.cut). */
/* Proposals under a search field: what was asked before, and while somebody types, the people, places, books and senders that begin like this. They are chosen with the arrows or the mouse; Enter alone searches as always. */
"use strict";
(() => {
const A = window.App; if (!A) return; const {h} = A, ASKED = "papershelf-asked", PICKED = "papershelf-picked", read = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) || d; } catch { return d; } }, write = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* not kept */ } };
const ICON = {person: "people", place: "home", book: "book", word: "tag", sender: "people", subject: "mail", asked: "clock"}, SAY = {place: "Place", word: "Subject", subject: "Subject of a mail"}, live = A.save && !window.DATA;
/* Which field asks what. The fields that filter a list while somebody types need no proposals. */
const scope = i => i.offer ? "form" : i.id === "q" ? "all" : i.closest("#main form") && /^#\/mail\b/.test(location.hash) ? "mail" : i.closest("#main form") && /^#\/(research|code|figures|tables|equations)\b/.test(location.hash) ? location.hash.slice(2).split("?")[0] : "";
let on = null, box = null, l = [], at = -1, turn = 0, timer = 0;
const asked = (s, t) => { const d = read(ASKED, {}), o = d[s] || []; if (t) { d[s] = [t, ...o.filter(x => x.toLowerCase() !== t.toLowerCase())].slice(0, 20); write(ASKED, d); } return d[s] || []; };
const drop = (s, t) => { const d = read(ASKED, {}); d[s] = t ? (d[s] || []).filter(x => x !== t) : []; write(ASKED, d); };
const picked = k => { const d = read(PICKED, {}); d[k] = [(d[k]?.[0] || 0) + 1, Date.now()]; const o = Object.entries(d).sort((a, b) => b[1][1] - a[1][1]).slice(0, 200); write(PICKED, Object.fromEntries(o)); };
function shut() { clearTimeout(timer); turn++; box?.remove(); box = null; l = []; at = -1; if (on) { on.removeAttribute("aria-activedescendant"); on.setAttribute("aria-expanded", "false"); } }
const place = () => { if (!box || !on?.isConnected) return shut(); const r = on.getBoundingClientRect(); Object.assign(box.style, {top: r.bottom + 6 + "px", left: r.left + "px", width: r.width + "px", maxHeight: Math.max(160, innerHeight - r.bottom - 20) + "px"}); };
function mark(n) { at = n; [...box.querySelectorAll("[role=option]")].forEach((e, i) => { e.setAttribute("aria-selected", String(i === n)); if (i === n) { e.scrollIntoView({block: "nearest"}); on.setAttribute("aria-activedescendant", e.id); } }); if (n < 0) on.removeAttribute("aria-activedescendant"); }
/* The piece of a field that is being written: the whole of it, one line, or what stands after the last comma. */
function piece(i) { const v = i.value, c = i.cut, n = i.selectionStart ?? v.length; if (!c) return [0, v.length]; let a = Math.max(v.lastIndexOf("\n", n - 1), c === "part" ? Math.max(v.lastIndexOf(",", n - 1), v.lastIndexOf(";", n - 1)) : -1) + 1, b = n; while (b < v.length && !(c === "part" ? /[\n,;]/ : /\n/).test(v[b])) b++; while (v[a] === " ") a++; return [a, b]; }
function put(i, x) { const [a, b] = piece(i); i.setRangeText(x.v ?? x.t, a, b, "end"); shut(); i.said = true; for (const n of ["input", "change"]) i.dispatchEvent(new Event(n, {bubbles: true})); x.then?.(); i.focus(); }
function take(x) {
  if (on.offer && !x.go) return put(on, x); if (on.offer) { shut(); location.hash = x.go; return; }
  const i = on, s = scope(i); picked(x.k + ":" + x.t); shut(); if (x.go) { const [p, q] = x.go.split("?"); i.blur(); const to = A.route(p, q ? Object.fromEntries([[q.slice(0, q.indexOf("=")), q.slice(q.indexOf("=") + 1)]]) : null); if (to === location.hash) return; location.hash = to; return; }
  i.value = x.k === "subject" ? x.t.replace(/["“”]/g, " ") : x.t; asked(s, i.value); i.form?.requestSubmit();
}
/* The part that was typed is thin, the rest is what the program adds. */
const lit = (t, q) => { const w = q.trim().toLowerCase(), k = w ? t.toLowerCase().indexOf(w) : -1; return k < 0 ? t : [t.slice(0, k), h("i", {}, t.slice(k, k + w.length)), t.slice(k + w.length)]; };
function draw(rows, q) {
  l = rows; at = -1; if (!l.length || !on || document.activeElement !== on) return shut(); const s = scope(on), old = l[0].k === "asked" && !q;
  const b = h("div", {id: "prop", role: "listbox", "aria-label": "Proposals"}, l.map((x, i) => h("div", {role: "option", id: "prop" + i, "aria-selected": "false", onpointerdown: e => { e.preventDefault(); if (e.button) return; e.target.closest(".less") ? (drop(s, x.t), look()) : take(x); }, onpointermove: () => at !== i && mark(i)}, Icons.of(ICON[x.k] || "search", 18), h("span", {class: "pt notr", dir: "auto"}, lit(x.t, q)), (x.s || SAY[x.k]) && h("span", {class: x.s ? "ps notr" : "ps", dir: "auto"}, x.s || SAY[x.k]), x.k === "asked" && h("span", {class: "less", title: "Forget this search"}, "×"))), old && h("button", {type: "button", class: "link", tabindex: -1, onpointerdown: e => { e.preventDefault(); drop(s); shut(); }}, "Forget these searches"));
  box?.remove(); box = b; document.body.append(b); place(); on.setAttribute("aria-expanded", "true");
}
async function look() {
  if (!on) return; if (on.offer) { const i = on, mine = ++turn, q = i.value.slice(...piece(i)).trim(); let r = []; try { r = await i.offer(q); } catch { /* no proposals */ } if (mine === turn && on === i) draw(r.filter(x => (x.v ?? x.t) !== q).slice(0, 8), i.said_ ? i.said_(q) : q); return; }
  const i = on, q = i.value, s = scope(i), mine = ++turn, w = foldText(q).trim(), before = asked(s).filter(t => !w || foldText(t).startsWith(w) && foldText(t) !== w).slice(0, w ? 2 : 6).map(t => ({k: "asked", t}));
  if (!w) return draw(before, ""); if (i.dataset.done === q) return;
  let r = []; if (["all", "mail"].includes(s)) try { r = live ? await (await fetch(`api/suggest?in=${s}&q=${encodeURIComponent(q)}`)).json() : A.lib.papers.filter(p => foldText(p.title).split(/\s+/).some(x => x.startsWith(w)) || foldText(p.title).includes(w)).slice(0, 7).map(p => ({k: "book", t: p.title, s: p.kind, go: "paper/" + p.id})); } catch { r = []; }
  if (mine !== turn || on !== i || !Array.isArray(r)) return; const P = read(PICKED, {}), n = x => P[x.k + ":" + x.t]?.[0] || 0, seen = new Set(before.map(x => foldText(x.t)));
  draw([...before, ...r.filter(x => x.go || !seen.has(foldText(x.t))).map((x, k) => [k - 1.5 * Math.min(4, n(x)), x]).sort((a, b) => a[0] - b[0]).map(x => x[1])].slice(0, 9), q);
}
addEventListener("focusin", e => { const i = e.target; if (!i.offer && (!i.matches?.("input[type=search]") || !scope(i))) return on && !i.closest?.("#prop") && (shut(), on = null); if (on === i) return; shut(); on = i; for (const [k, v] of [["role", "combobox"], ["autocomplete", "off"], ["aria-autocomplete", "list"], ["aria-controls", "prop"], ["aria-expanded", "false"]]) i.setAttribute(k, v); if (i.offer && !i.value.trim()) look(); });
addEventListener("focusout", e => { if (e.target === on) setTimeout(() => { if (document.activeElement !== on) { shut(); on = null; } }, 60); });
addEventListener("pointerdown", e => { if (on && e.target === on && !box) look(); });
addEventListener("input", e => { if (e.target !== on) return; if (on.said) { on.said = false; return; } delete on.dataset.done; clearTimeout(timer); timer = setTimeout(look, 90); });
addEventListener("keydown", e => {
  if (e.target !== on) return;
  if (e.key === "ArrowDown" && !box && !(on.offer && on.value.includes("\n"))) { e.preventDefault(); delete on.dataset.done; return look(); } if (!box) return;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); mark(((at + (e.key === "ArrowDown" ? 1 : -1)) + l.length + 1 + 1) % (l.length + 1) - 1); }
  else if (e.key === "Enter" && at >= 0) { e.preventDefault(); e.stopPropagation(); take(l[at]); } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); shut(); } else if (e.key === "Tab") shut();
}, true);
addEventListener("submit", e => { const i = e.target.querySelector?.("input[type=search]"), s = i && scope(i), t = i?.value.trim(); if (s && t && t.length < 120) { asked(s, t); i.dataset.done = i.value; shut(); } }, true);
addEventListener("hashchange", shut); addEventListener("scroll", () => box && place(), {passive: true, capture: true}); addEventListener("resize", place);
/* For the page of results: the people and places that a search means. */
window.Suggest = {of: async q => { if (!live) return null; try { const r = (await (await fetch(`api/suggest?in=all&q=${encodeURIComponent(q)}`)).json()).filter(x => ["person", "place"].includes(x.k)).slice(0, 4); return r.length ? h("ul", {class: "meant"}, r.map(x => h("li", {}, Icons.of(ICON[x.k], 22), h("div", {}, h("a", {class: "notr", dir: "auto", href: x.k === "place" ? A.route("people/at", {n: x.t}) : A.route(x.go)}, x.t), x.s && h("p", {class: "note notr", dir: "auto"}, x.s))))) : null; } catch { return null; } }};
})();
