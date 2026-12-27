/* The Bindery: choose exercises from the whole library, put them in order and bind them into a new book.
   The page around it can listen to "bench" events on the document, for its own magic. */
"use strict";
(() => {
let E = window.EXERCISES || { items: [], near: {}, used: {}, heads: [], bound: {} };
const LIBRARY = () => window.LIBRARY || { papers: [] }, SAVE = !!window.CAN_SAVE;
const h = (tag, props, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) { if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else e.setAttribute(k, v === true ? "" : v); }
  for (const k of kids.flat(4)) if (k != null && k !== false && k !== "") e.append(k); return e;
};
const fold = window.foldText, words = s => fold(s).match(/[a-z0-9+#]+/g) || [];
const stem = w => w.length > 4 && /(ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith("s") && !/(ss|us|is)$/.test(w) ? w.slice(0, -1) : w;
const SKIP = new Set("un une des le la les de du d l et ou en sur pour par avec dans au aux a an the of on for with in and or me moi fais faire fait create make bind build give donne crée cree examen exam ds devoir controle test tp td feuille sheet exercice exercise question point pt h heure hour minute min mn durée duree type about sujet qui que je veux want need new nouveau nouvelle".split(" ").map(fold));
let byId = new Map(), docs = new Map(), user = window.USER || {};
function load() { byId = new Map(E.items.map(e => [e.id, e])); docs = new Map(LIBRARY().papers.map(p => [p.id, { ...p, ...Object.fromEntries(Object.entries(user[p.id] || {}).filter(([, v]) => v)) }])); }
load();
const doc = e => docs.get(e.doc) || { title: "" }, name = e => e.intro ? "Shared text" : [e.word && `${e.word} ${e.n}`.trim() || (e.part ? `Part ${e.n}` : ""), e.t].filter(Boolean).join(": ") || "Exercise";
const strip = e => `papers/${e.doc}/ex/${e.i}.webp`, tell = (type, more) => document.dispatchEvent(new CustomEvent("bench", { detail: { type, ...more } }));
const num = v => { const n = parseFloat(String(v ?? "").replace(",", ".")); return n > 0 ? n : null; };

/* ---------- the draft, kept until it is bound ---------- */
const KEY = "papershelf-bench"; let draft = { head: {}, items: [] }, seq = 1;
try { const d = JSON.parse(localStorage.getItem(KEY)); if (d?.items) draft = d; } catch { /* start with an empty one */ }
draft.items = draft.items.filter(i => i.text != null || byId.has(i.id)); draft.items.forEach(i => { i.k = seq++; i.lead = (i.lead || []).filter(x => byId.has(x)); });
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(draft)); } catch { /* kept while the page is open */ } };
const year = new Date().getMonth() > 7 ? new Date().getFullYear() : new Date().getFullYear() - 1;
function defaults() {
  const H = draft.head; H.lang ||= E.items.filter(e => /\b(le|les|une|des)\b/.test(e.x)).length * 2 >= E.items.length ? "fr" : "en"; H.title ??= H.lang === "fr" ? "Nouvelle feuille d’exercices" : "New exercise sheet";
  H.year ??= `${year}-${year + 1}`; H.name ??= false; if (H.copy === undefined || H.copy && !E.heads.includes(H.copy)) { H.copy = E.heads[0] || ""; H.auto = true; }
}

/* ---------- asking for a whole sheet ---------- */
const NUMBER = { un: 1, une: 1, one: 1, deux: 2, two: 2, trois: 3, three: 3, quatre: 4, four: 4, cinq: 5, five: 5, six: 6, sept: 7, seven: 7, huit: 8, eight: 8, dix: 10, ten: 10 };
function wish(q) {
  const f = fold(q), n = "(\\d{1,2}|" + Object.keys(NUMBER).join("|") + ")", m = f.match(new RegExp(n + "\\s+(?:\\w+\\s+)?(?:exerci|exo|question|probl)\\w*")), t = f.match(/(\d)\s*h(?:eures?|ours?)?\s*(\d{2})?|(\d{2,3})\s*(?:min|mn)/), p = f.match(/(\d{1,3})\s*(?:points?|pts?)\b/);
  const topic = [...new Set(words(f.replace(m?.[0] || "\u0000", " ").replace(t?.[0] || "\u0000", " ").replace(p?.[0] || "\u0000", " ")).filter(w => !SKIP.has(w) && !SKIP.has(stem(w)) && !/^\d+$/.test(w) && !NUMBER[w]).map(stem))];
  return { count: m ? NUMBER[m[1]] || +m[1] : 0, time: t ? t[3] ? `${t[3]} min` : `${t[1]} h${t[2] ? " " + t[2] : ""}` : "", total: p ? +p[1] : 0, topic };
}
const isWish = q => /\b(exam|examen|ds|devoir|controle|test|feuille|sheet|td|tp|exercices?|exercises?|exos?)\b/.test(fold(q)) && (/\b(fais|faire|cree|creer|make|create|bind|build|compose|composer|prepare|preparer|genere|generer|assemble)\b/.test(fold(q)) || /\d+\s*(exerci|exo)|(exerci|exo).*\d/.test(fold(q)));
const starts = (w, t) => w === t || t.length > 3 && w.startsWith(t) && w.length - t.length < 4;     // "java" is not "javascript"
let bags = null;
function find(topic, near = (w, t) => w === t || t.length > 2 && w.startsWith(t)) {
  bags ||= new Map(E.items.map(e => { const d = doc(e), T = new Map(), add = (s, w) => words(s).forEach(x => T.set(stem(x), (T.get(stem(x)) || 0) + w)); add(e.t, 5); add(d.title, 3); add(e.x, 1); (d.tags || []).forEach(t => add(t, 4)); add(d.subject, 1); add((window.TOPICS?.of?.[e.doc] ? Object.values(window.TOPICS.of[e.doc]).flat().join(" ") : ""), 3); return [e.id, T]; }));
  if (!topic.length) return E.items.filter(e => !e.intro).map(e => ({ e, s: 1, all: true }));
  const df = topic.map(t => [...bags.values()].filter(B => [...B.keys()].some(w => near(w, t))).length);
  return E.items.filter(e => !e.intro).map(e => { let s = 0, k = 0; topic.forEach((t, i) => { let c = 0; for (const [w, v] of bags.get(e.id)) if (near(w, t)) c += v; if (c) { k++; s += (1 + Math.log(c)) * Math.log(1 + E.items.length / df[i]); } }); return { e, s: s * (k / topic.length), all: k === topic.length }; }).filter(x => x.s > 0).sort((a, b) => b.s - a.s);
}
/* Different documents first, no repeats, and what was bound before comes last. */
function choose(q) {
  const w = wish(q), found = find(w.topic, starts).filter((x, i, a) => !x.e.part && x.s > .3 * a[0].s), n = w.count || 4, out = [], from = new Map(), close = (a, b) => (E.near[a.id] || []).some(r => r[0] === b.id && r[1] !== "near");
  const top = found[0]?.s || 1, pool = found.map(x => ({ e: x.e, s: x.s / top - (E.used[x.e.id]?.length ? .5 : 0) - (x.e.whole ? .35 : 0) }));
  while (out.length < n && pool.length) { pool.forEach(x => x.v = x.s - .22 * (from.get(x.e.doc) || 0)); pool.sort((a, b) => b.v - a.v); const { e } = pool.shift(); if (out.some(o => close(o, e))) continue; out.push(e); from.set(e.doc, (from.get(e.doc) || 0) + 1); }
  return { ...w, out, enough: out.length >= n, asked: n };
}

/* ---------- the workbench ---------- */
let box, list, pool, info, view, busy = false, seen = 0, opener = null;
const label = (text, input) => h("label", {}, h("span", {}, text), input);
function field(k, text, more = {}) { return label(text, h("input", { value: draft.head[k] || "", maxlength: 160, autocomplete: "off", oninput: e => { draft.head[k] = e.target.value; changed(); }, ...more })); }
function build() {
  const H = draft.head; defaults();
  const typed = h("div", { class: "typed", hidden: !!H.copy }, field("school", "School"), field("course", "Course"), field("teacher", "Teacher"), field("level", "Level or class"), field("year", "Year"));
  list = h("ol", { class: "chosen" }); pool = h("div", { class: "pool" }); info = h("p", { class: "total", role: "status" }); view = h("div", { class: "pages" });
  const q = h("input", { type: "search", placeholder: "Find an exercise: index, héritage, SPARQL…", "aria-label": "Find an exercise", autocomplete: "off", oninput: () => drawPool(q.value) });
  box = h("section", { id: "bench", role: "dialog", "aria-label": "Bindery" },
    h("header", {}, h("h2", {}, "Bindery"), h("button", { class: "quiet", onclick: close }, "Close")),
    h("div", { class: "scroll" },
      h("div", { class: "head" }, field("title", "Title of the new book"),
        h("div", { class: "row" }, field("duration", "Time", { placeholder: "1 h 30" }), field("rules", "Rules", { placeholder: H.lang === "fr" ? "Documents non autorisés" : "No documents" })),
        h("div", { class: "row" }, label("Head of the page", h("select", { onchange: e => { H.copy = e.target.value; H.auto = false; typed.hidden = !!H.copy; changed(); } }, E.heads.map(i => h("option", { value: i, selected: H.copy === i }, `As in ${docs.get(i)?.title || "a document"}`)), h("option", { value: "", selected: !H.copy }, "Written by me"))),
          label("Language", h("select", { onchange: e => { H.lang = e.target.value; changed(); } }, h("option", { value: "fr", selected: H.lang === "fr" }, "Français"), h("option", { value: "en", selected: H.lang === "en" }, "English")))),
        typed, h("label", { class: "check" }, h("input", { type: "checkbox", checked: H.name, onchange: e => { H.name = e.target.checked; changed(); } }), "Lines for the student’s name and group"),
        label("Versions, with the exercises in another order", h("select", { onchange: e => { H.versions = +e.target.value; keep(); } }, [[1, "One version"], [2, "A and B"], [3, "A, B and C"], [4, "A, B, C and D"]].map(([v, t]) => h("option", { value: v, selected: (H.versions || 1) === v }, t))))),
      list, h("div", { class: "more" }, h("button", { onclick: own }, "Write an exercise"), h("button", { class: "quiet", onclick: () => { if (draft.items.length && !confirm("Empty the workbench?")) return; draft = { head: { copy: draft.head.copy, auto: draft.head.auto, lang: draft.head.lang }, items: [] }; keep(); const s = box; build(); s.replaceWith(box); drawList(); drawPool(""); tell("change", { items: [] }); } }, "Start again")),
      h("h3", {}, "Exercises in your library"), q, pool, h("h3", { class: "pv" }, "Pages"), view),
    h("footer", {}, info, SAVE ? h("button", { class: "main", onclick: bind }, "Bind the book") : h("p", {}, "Binding needs the library on your computer.")));
  box.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
}
function chain(e, seenIds = new Set()) {           // everything this exercise builds on, oldest first
  for (const [j] of e.needs || []) { const o = E.items.find(x => x.doc === e.doc && x.i === j); if (o && !seenIds.has(o.id)) { chain(o, seenIds); seenIds.add(o.id); } } return [...seenIds].map(i => byId.get(i));
}
const has = id => draft.items.some(i => i.id === id || i.lead?.includes(id) || byId.get(i.id)?.whole && byId.get(id)?.doc === byId.get(i.id).doc);
function add(id, quiet) {
  const e = byId.get(id); if (!e || has(id)) return; const it = { k: seq++, id, t: e.t, pts: e.pts ?? null, lead: [] };
  const story = (e.needs || []).map(([j]) => E.items.find(x => x.doc === e.doc && x.i === j)).find(x => x?.intro); if (story && !has(story.id)) it.lead.push(story.id);   // a shared text comes along by itself
  draft.items.push(it); if (!quiet) changed(true); tell("add", { doc: e.doc, id }); return it;
}
function own() { const it = { k: seq++, t: "", pts: null, text: "" }; draft.items.push(it); changed(true); list.lastElementChild?.querySelector("textarea")?.focus(); }
const move = (i, d) => { const a = draft.items, [x] = a.splice(i, 1); a.splice(i + d, 0, x); changed(true); list.children[i + d]?.querySelector(d < 0 ? ".up" : ".down")?.focus(); };
function warnings(it, i) {
  const e = byId.get(it.id), out = []; if (!e) return out;
  for (const [j, names] of e.needs || []) { const o = E.items.find(x => x.doc === e.doc && x.i === j); if (!o || has(o.id)) { if (o && draft.items.findIndex(x => x.id === o.id) > i) out.push(h("p", { class: "warn" }, `${name(o)} should come before this one.`)); continue; }
    out.push(h("p", { class: "warn" }, `Uses ${names.slice(0, 3).join(", ")} from ${o.intro ? "the text above the first exercise" : name(o)}. `, h("button", { onclick: () => { const c = chain(e).filter(x => !has(x.id)); if (o.intro) it.lead.push(o.id); else for (const x of c) if (x.intro) it.lead.push(x.id); else { draft.items.splice(draft.items.indexOf(it), 0, { k: seq++, id: x.id, t: x.t, pts: x.pts ?? null, lead: [] }); tell("add", { doc: x.doc, id: x.id }); } changed(true); } }, "Add it"))); }
  for (const [d, when] of (E.used[e.id] || []).slice(-2)) out.push(h("p", { class: "memory" }, `Already given in “${docs.get(d)?.title || "another book"}”${when ? `, bound on ${when}` : ""}.`));
  for (const [o, kind] of (E.near[e.id] || []).filter(r => r[1] !== "near").slice(0, 2)) { const x = byId.get(o); if (x) out.push(h("p", { class: "memory" }, kind === "same" ? `Nearly the same as ${name(x)} in “${doc(x).title}”.` : `The same task with another story is in “${doc(x).title}”.`)); }
  return out;
}
function drawList() {
  list.replaceChildren(...draft.items.map((it, i) => {
    const e = byId.get(it.id), body = it.text != null ? h("div", {}, h("textarea", { rows: Math.min(18, Math.max(6, it.text.split("\n").length + 1)), "aria-label": "Text of the exercise", placeholder: "Write here. A line that starts with 1. is a question.\n```\ncode goes between two lines like these\n```", oninput: x => { it.text = x.target.value; changed(); } }, it.text), e && h("button", { class: "quiet", onclick: () => { delete it.text; changed(true); } }, "Back to the original print"))
      : h("div", { class: "print" }, it.lead?.map(l => h("div", { class: "lead" }, h("img", { src: strip(byId.get(l)), alt: "Shared text", loading: "lazy" }), h("button", { class: "quiet", onclick: () => { it.lead = it.lead.filter(x => x !== l); changed(true); } }, "Remove this text"))), h("img", { src: strip(e), alt: e.x.slice(0, 200), loading: "lazy" }));
    return h("li", {}, h("div", { class: "line" }, h("b", {}, i + 1), h("input", { class: "t", value: it.t, placeholder: "Title", "aria-label": "Title", oninput: x => { it.t = x.target.value; changed(); } }), h("input", { class: "p", value: it.pts ?? "", inputmode: "decimal", placeholder: "pts", "aria-label": "Points", oninput: x => { it.pts = num(x.target.value); changed(); } })),
      e && h("p", { class: "from" }, `${name(e)}, ${doc(e).title}`), warnings(it, i), body,
      h("div", { class: "tools" }, h("button", { class: "up", disabled: !i, onclick: () => move(i, -1) }, "Up"), h("button", { class: "down", disabled: i === draft.items.length - 1, onclick: () => move(i, 1) }, "Down"), e && it.text == null && SAVE && h("button", { onclick: () => edit(it) }, "Edit the text"), h("button", { onclick: () => { draft.items.splice(i, 1); changed(true); } }, "Remove")));
  }));
  if (!draft.items.length) list.append(h("li", { class: "none" }, "The new book is empty. Choose exercises below, or ask the library for a sheet, for example: “examen NoSQL, 4 exercices, 1h30”."));
  total();
}
async function edit(it) { try { const r = await fetch(`api/exercise/${it.id}`), d = await r.json(); if (!r.ok) throw d.error; const lead = []; for (const l of it.lead || []) { const x = await fetch(`api/exercise/${l}`); if (x.ok) lead.push((await x.json()).text); } it.text = [...lead, d.text].join("\n"); it.lead = []; changed(true); } catch (x) { note(typeof x === "string" ? x : "The library server is not answering. Start it again."); } }
function total() { const p = draft.items.reduce((a, i) => a + (i.pts || 0), 0), n = draft.items.length; info.textContent = n ? `${n} ${n === 1 ? "exercise" : "exercises"}${p ? `, ${p.toLocaleString("en")} points` : ""}${n === short[0] ? `. ${short[1]}` : ""}` : ""; }
let short = [0, ""];                               // said again after each preview, until the reader adds one
const note = t => { info.textContent = t; };
let limit = 12;
function drawPool(q) {
  const w = words(q).map(stem), found = find(w), some = found.filter(x => x.all), rows = (some.length ? some : found).filter(x => !has(x.e.id));
  pool.replaceChildren(...rows.slice(0, limit).map(({ e }) => h("article", {}, h("h4", {}, name(e)), h("p", { class: "from" }, doc(e).title, e.whole ? `, the whole problem in ${e.whole} parts` : e.q > 1 ? `, ${e.q} questions` : ""), E.used[e.id] && h("p", { class: "memory" }, `Given ${E.used[e.id].length === 1 ? "once" : E.used[e.id].length + " times"} before.`), h("img", { src: strip(e), alt: e.x.slice(0, 200), loading: "lazy" }), h("button", { onclick: () => { add(e.id); drawPool(q); } }, "Add"))),
    rows.length > limit ? h("button", { class: "quiet", onclick: () => { limit += 24; drawPool(q); } }, `Show more (${rows.length - limit})`) : "", !E.items.length ? h("p", {}, "No exercises were found yet. They are read from TPs, TDs, exams and courses with titles such as “Exercice 1”.") : !rows.length ? h("p", {}, "Nothing else matches. Try fewer words.") : "");
}
const payload = () => ({ head: draft.head, items: draft.items.map(({ id, t, pts, lead, text }) => ({ id, t, pts, lead, text })) });
const post = async b => { const r = await fetch("api/bind", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }), d = await r.json(); if (!r.ok) throw d.error; return d; };
let timer;
/* The head of the page follows the first exercise until the reader chooses one. */
function follow() { const H = draft.head, d = draft.items.map(i => byId.get(i.id)?.doc).find(d => E.heads.includes(d)); if (H.auto && d && d !== H.copy) { H.copy = d; const s = box?.querySelector(".head select"); if (s) s.value = d; } }
function changed(redraw) { follow(); keep(); if (redraw) drawList(); else { total(); } clearTimeout(timer); timer = setTimeout(preview, redraw ? 350 : 900); }
async function preview() {
  if (!SAVE || !box?.isConnected) return; const me = ++seen; if (!draft.items.length) { view.replaceChildren(h("p", {}, "The pages appear here as you work.")); tell("pages", { pages: [] }); return; }
  if (busy) { timer = setTimeout(preview, 500); return; } busy = true;
  try { const r = await post({ ...payload(), preview: true }); if (me === seen) { const pages = Array.from({ length: r.pages }, (_, i) => `preview/${i + 1}.webp?${me}-${Date.now()}`); view.replaceChildren(...pages.map((s, i) => h("img", { src: s, alt: `Page ${i + 1}`, loading: i > 1 ? "lazy" : null }))); tell("pages", { pages }); total(); if (r.pictures) info.textContent += `. ${r.pictures} part${r.pictures > 1 ? "s" : ""} kept as a picture.`; } }
  catch (x) { note(typeof x === "string" ? x : "The library server is not answering. Start it again."); } busy = false;
}
async function bind() {
  if (busy) return note("One moment, the pages are being prepared."); clearTimeout(timer); const b = box.querySelector("footer .main"); b.disabled = true; busy = true; note("Binding…");
  try { const p = payload(), many = Math.min(4, draft.head.versions || 1), title = p.head.title || (p.head.lang === "fr" ? "Exercices" : "Exercises"), used = new Set(); let r;
    if (many > 1 && p.items.length < 2) throw "Another order needs at least two exercises.";
    for (let k = 0; k < many; k++) { let order = p.items.map((_, i) => i); for (let n = 0; k && n < 60; n++) { for (let i = order.length - 1; i; i--) { const j = Math.floor(Math.random() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; } if (!used.has(order.join()) && (n > 30 || order.every((v, i) => v !== i))) break; } used.add(order.join()); r = await post(many > 1 ? { head: { ...p.head, title: `${title}, version ${"ABCD"[k]}` }, items: order.map(i => p.items[i]) } : p); }
    tell("bound", { file: r.file, docs: [...new Set(draft.items.map(i => byId.get(i.id)?.doc).filter(Boolean))] }); draft = { head: { ...draft.head, title: undefined }, items: [] }; keep(); close(true); }
  catch (x) { note(typeof x === "string" ? x : "Not bound: the library server is not answering."); } b.disabled = false; busy = false;
}
function open(q) {
  opener = document.activeElement; if (box?.isConnected) box.remove(); build(); document.body.append(box); document.body.classList.add("bench"); tell("open", {});
  let text = ""; short = [0, ""]; if (q) { const c = choose(q); if (c.out.length) { draft.items = []; draft.head.auto = true; if (c.time) draft.head.duration = c.time; const topic = c.topic.length ? q.match(new RegExp(c.topic.map(t => `[^\\s,;.]*${t.replace(/[+#]/g, "\\$&")}[^\\s,;.]*`).join("|"), "i"))?.[0] : ""; draft.head.title = (/\b(exam|examen|ds|devoir|controle|test)\b/.test(fold(q)) ? draft.head.lang === "fr" ? "Examen" : "Exam" : draft.head.lang === "fr" ? "Exercices" : "Exercises") + (topic ? (draft.head.lang === "fr" ? " : " : ": ") + topic : "");
      const given = c.out.every(e => e.pts), size = e => given ? e.pts : 1 + Math.min(6, e.q || 1),     // the printed points keep their proportions
         sum = c.out.reduce((a, e) => a + size(e), 0), goal = !c.enough ? 0 : c.total || (/^Exam/.test(draft.head.title) ? 20 : 0); let left = goal * 2;
      c.out.forEach((e, i) => { const it = add(e.id, true); if (it && goal) { it.pts = i === c.out.length - 1 ? left / 2 : Math.max(1, Math.round(goal * 2 * size(e) / sum)) / 2; left -= it.pts * 2; } });
      box.querySelector(".head input").value = draft.head.title; box.querySelectorAll(".head input")[1].value = draft.head.duration || ""; if (!c.enough) text = `Only ${c.out.length} of ${c.asked} fit this request. Add more below.`; if (!c.enough) { short = [c.out.length, text]; text = ""; } }
    else text = "No exercise was found about this. Try another word below."; }
  drawList(); drawPool(""); changed(); if (text) note(text); box.querySelector("header button").focus({ preventScroll: true });
}
function close(done) { box?.remove(); document.body.classList.remove("bench"); tell("close", { bound: done === true }); opener?.isConnected && opener.focus?.({ preventScroll: true }); }
window.Bench = { open, add: id => { if (!box?.isConnected) open(); add(id); drawPool(""); }, isWish, get data() { return E; }, name, strip,
  update(data, u) { E = data; if (u) user = u; bags = null; load(); draft.items = draft.items.filter(i => i.text != null || byId.has(i.id)); if (box?.isConnected) { drawList(); drawPool(""); } }, get draft() { return draft; } };
})();
