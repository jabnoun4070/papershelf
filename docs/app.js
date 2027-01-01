"use strict";
(() => {
let LIB = window.LIBRARY || {papers: [], problems: [], name: ""};
const SAVE = !!window.CAN_SAVE, ADD = !!window.CAN_ADD;
const $ = (s, r = document) => r.querySelector(s);
const main = $("#main"), fillMain = main.replaceChildren.bind(main); main.replaceChildren = (...k) => { fillMain(...k.flat().filter(x => x != null && x !== false && x !== "")); named(); };
/* Every page has a name: as its first heading for those who hear the page, and in the title of the window. */
function named() {
  let t = main.querySelector("h1"); if (!t) { const n = $("#top nav [aria-current=page] span")?.textContent || (/^#\/search/.test(location.hash) ? "Search" : ""); if (!n) return; t = h("h1", {class: "vh"}, n); main.prepend(t); }
  const s = t.textContent.trim().slice(0, 80), l = LIB.name || "Papershelf"; document.title = s && s !== l ? `${s} – ${l}` : l;
}

/* ---------- small helpers ---------- */
function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") Object.assign(e.style, v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat(3)) if (k != null && k !== false) e.append(k);
  return tag === "button" || tag === "a" && /\bbtn\b/.test(props?.class || "") ? Icons.deco(e) : e;
}
const fold = window.foldText;
const plural = (n, a, b) => `${n.toLocaleString("en")} ${n === 1 ? a : b || a + "s"}`;
const label = i => Work.nameOf(i);
const shown = i => i.kind === "figure" || i.kind === "table";
const equations = Work.equations;
const files = p => `papers/${p.id}/`;
let toastTimer;
function toast(t) { $("#toast").replaceChildren(t); clearTimeout(toastTimer); toastTimer = setTimeout(() => $("#toast").replaceChildren(), t.nodeType ? 9000 : 2600); }
async function copy(text, done) {
  try { await navigator.clipboard.writeText(text); toast(done); }
  catch {
    const a = h("textarea", {style: {position: "fixed", opacity: 0}}, text); document.body.append(a); a.select();
    const ok = document.execCommand("copy"); a.remove(); toast(ok ? done : "The browser blocked copying.");
  }
}

/* ---------- your changes: tags, status, corrected details ---------- */
let user = window.USER || {};
if (!SAVE) try { user = {...user, ...JSON.parse(localStorage.getItem("papershelf") || "{}")}; } catch { /* storage is off */ }
let ORIGINAL, byId, EVERY = [];
function apply(p) {
  Object.assign(p, ORIGINAL.get(p.id));
  p.tags = []; p.status = ""; p.star = false; p.note_mine = ""; p.opens = 0; p.last = p.until = ""; p.page = 0;
  const u = user[p.id] || {};
  for (const k of ["title", "authors", "year", "keywords", "venue", "subject", "kind", "tags", "status", "star", "opens", "last", "page", "until"]) if (u[k] != null) p[k] = u[k];
  p.note_mine = u.note || "";
}
function useLibrary(lib) {
  for (const p of lib.papers) if (window.FIXED?.[p.id]) p.items = window.FIXED[p.id];
  LIB = {...lib, papers: lib.papers.filter(p => !p.edition_of)}; EVERY = lib.papers; ORIGINAL = new Map(EVERY.map(p => [p.id, {...p}])); byId = new Map(EVERY.map(p => [p.id, p])); EVERY.forEach(apply); index = null;
}
async function save(p, change) {
  const u = {...(user[p.id] || {})};
  for (const [k, v] of Object.entries(change)) if (v == null || v === "" || v === false || (Array.isArray(v) && !v.length)) delete u[k]; else u[k] = v;
  const before = user[p.id]; user[p.id] = u; apply(p); index = null;
  if (SAVE) {
    try {
      const r = await fetch("api/user", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: p.id, change})});
      if (!r.ok) throw (await r.json().catch(() => ({}))).error || "";
    } catch (e) { user[p.id] = before || {}; apply(p); toast(typeof e === "string" && e || "Not saved: the library server is not running."); return false; }
  } else try { localStorage.setItem("papershelf", JSON.stringify(user)); } catch { /* kept until the page closes */ }
  return true;
}

/* ---------- search ---------- */
const COMMON = new Set("a an the of in on at to for from by with and or is are was were be that this it as we le la les un une des du de et en dans sur pour par est que qui".split(" "));
let index = null;
useLibrary(LIB);
const words = s => fold(s).match(/[\p{L}\p{N}]+/gu) || [];
function stem(w) {
  if (w.length > 4 && w.endsWith("ies")) return w.slice(0, -3) + "y";
  if (w.length > 4 && /(ches|shes|sses|xes)$/.test(w)) return w.slice(0, -2);
  if (w.length > 3 && w.endsWith("s") && !/(ss|us|is)$/.test(w)) return w.slice(0, -1);
  return w;
}
let loading = null;
function loadText() {
  return loading ||= new Promise((ok, bad) => {
    if (window.PASSAGES) return ok();
    document.head.append(h("script", {src: "data/passages.js", onload: ok, onerror: () => { loading = null; bad(); }}));
  });
}
/* The text of one document, for marking words on its pages. With the library
   server it is fetched when needed; an exported copy has it all in one file. */
const texts = new Map();
async function textOf(id) {
  if (!SAVE) { await loadText(); return window.PASSAGES[id] || []; }
  if (!texts.has(id)) texts.set(id, fetch(`papers/${id}/text.json`).then(r => r.ok ? r.json() : Promise.reject(r.status)));
  return texts.get(id).catch(e => { texts.delete(id); throw e; });
}
async function find(q) {
  if (!SAVE) { await loadText(); return search(q, ""); }
  const r = await fetch("api/search?q=" + encodeURIComponent(q)); if (!r.ok) throw r.status;
  return (await r.json()).filter(x => byId.has(x.id) && !byId.get(x.id).edition_of).map(x => ({some: x.some, near: x.near, mean: x.mean, why: x.why, sense: x.sense, terms: x.terms, d: {kind: x.kind, p: byId.get(x.id), i: x.i, page: x.page, body: x.body}}));
}
function makeIndex() {
  const docs = [], post = new Map();
  const add = (d, text, weight = 1) => {
    const n = docs.length, tf = new Map(), ws = words(text);
    for (const w of ws) { const s = stem(w); tf.set(s, (tf.get(s) || 0) + weight); }
    d.len = ws.length || 1; docs.push(d);
    for (const [s, c] of tf) { let a = post.get(s); if (!a) post.set(s, a = []); a.push(n, c); }
  };
  for (const p of LIB.papers) {
    add({kind: "paper", p}, [p.title, p.title, p.authors.join(" "), p.keywords.join(" "), p.suggested.join(" "), p.tags.join(" "), p.abstract, p.note_mine].join(" "), 1.5);
    (window.PASSAGES[p.id] || []).forEach((t, i) => add({kind: "text", p, i, page: t.p, ref: t.r}, t.s + " " + t.l.map(l => l[4]).join(" ")));
    p.items.forEach((it, i) => add({kind: it.kind, p, i, page: it.page}, it.caption + " " + it.caption + " " + (it.text || "")));
  }
  index = {docs, post, avg: docs.reduce((a, d) => a + d.len, 0) / (docs.length || 1), vocab: [...post.keys()].sort()};
}
function parse(q) {
  const phrases = [...q.matchAll(/"([^"]+)"/g)].map(m => words(m[1]).map(stem)).filter(a => a.length);
  const all = words(q.replace(/"/g, " ")), kept = all.filter(w => !COMMON.has(w));
  return {phrases, terms: [...new Set((kept.length ? kept : all).map(stem))]};
}
function body(d) {
  if (d.kind === "text" && d.body) return d.body.replace(/([a-zà-ÿ])- ([a-zà-ÿ])/g, "$1$2");
  if (d.kind === "text") return window.PASSAGES[d.p.id][d.i].l.map(l => l[4]).join(" ").replace(/([a-zà-ÿ])- ([a-zà-ÿ])/g, "$1$2");
  if (d.kind === "paper") return d.p.abstract || "";
  return d.p.items[d.i].caption;
}
function search(q, kind) {
  if (!index) makeIndex();
  const {terms, phrases} = parse(q), N = index.docs.length, score = new Map(), hits = new Map();
  terms.forEach((t, ti) => {
    let use = index.post.has(t) ? [t] : [];
    if (t.length > 2) {                          // words that start the same: "token" finds "tokenizer"
      let a = 0, b = index.vocab.length;
      while (a < b) { const m = (a + b) >> 1; index.vocab[m] < t ? a = m + 1 : b = m; }
      for (; a < index.vocab.length && index.vocab[a].startsWith(t) && use.length < 25; a++) if (index.vocab[a] !== t) use.push(index.vocab[a]);
    }
    const seen = new Map();
    for (const u of use) {
      const a = index.post.get(u), idf = Math.log(1 + (N - a.length / 2 + .5) / (a.length / 2 + .5));
      for (let k = 0; k < a.length; k += 2) {
        const d = index.docs[a[k]], c = a[k + 1];
        const s = idf * c * 2.2 / (c + 1.2 * (.3 + .7 * d.len / index.avg)) * (u === t ? 1 : .55);
        if (s > (seen.get(a[k]) || 0)) seen.set(a[k], s);
      }
    }
    for (const [n, s] of seen) { score.set(n, (score.get(n) || 0) + s); hits.set(n, (hits.get(n) || 0) + 1); }
  });
  const need = terms.length <= 3 ? terms.length : Math.ceil(terms.length * .6);
  let out = [];
  for (const [n, s] of score) {
    const d = index.docs[n];
    if (kind && d.kind !== kind) continue;
    let v = s * (hits.get(n) / terms.length) ** 2;
    if (phrases.length) {
      const text = " " + words(d.kind === "paper" ? d.p.title + " " + d.p.abstract : body(d) + (d.kind === "text" ? "" : " " + (d.p.items[d.i].text || ""))).map(stem).join(" ") + " ";
      if (!phrases.every(f => text.includes(" " + f.join(" ") + " "))) continue;
    } else if (hits.get(n) < need) v *= .25;
    if (d.ref) v *= .35;
    if (d.kind === "paper") v *= 1.25;
    out.push({d, v, full: hits.get(n) >= need});
  }
  if (out.some(o => o.full)) out = out.filter(o => o.full);
  return out.sort((a, b) => b.v - a.v);
}
const isHit = (w, terms) => { const s = stem(fold(w)); return terms.some(t => s === t || (t.length > 2 && s.startsWith(t))); };
function marked(text, terms) {
  return text.split(/([\p{L}\p{N}\p{M}]+)/u).map((w, i) => i % 2 && isHit(w, terms) ? h("mark", {}, w) : w);
}
function snippet(text, terms, size = 300) {
  const re = /[\p{L}\p{N}\p{M}]+/gu; let m, at = [], best = 0, n = -1;
  while ((m = re.exec(text))) if (isHit(m[0], terms)) at.push(m.index);
  at.forEach((a, i) => { let c = 0; for (let j = i; j < at.length && at[j] < a + size - 60; j++) c++; if (c > n) { n = c; best = a; } });
  let a = Math.max(0, best - 60); if (a) a = text.indexOf(" ", a) + 1;
  let b = Math.min(text.length, a + size); if (b < text.length) b = text.lastIndexOf(" ", b);
  return [a ? "… " : "", ...marked(text.slice(a, b), terms), b < text.length ? " …" : ""];
}

/* ---------- topics, references and similar documents ---------- */
let TOPICS = window.TOPICS || {groups: [], of: {}, packs: []}, LINKS = null, asking = null;
const topicsOf = p => Object.entries(TOPICS.of[p.id] || {});
function links() {
  if (LINKS) return Promise.resolve(LINKS);
  return asking ||= new Promise((ok, bad) => { document.head.append(h("script", {src: "data/links.js?" + Date.now(), onload: () => { LINKS = window.LINKS; asking = null; ok(LINKS); }, onerror: () => { asking = null; bad(); }})); });
}
const site = w => w.doi ? `https://doi.org/${w.doi}` : w.arxiv ? `https://arxiv.org/abs/${w.arxiv}` : `https://scholar.google.com/scholar?q=${encodeURIComponent(w.t || "")}`;
const out = (w, text) => h("a", {href: site(w), target: "_blank", rel: "noopener"}, text);
const docLink = (id, text) => h("a", {href: route("paper/" + id)}, text || byId.get(id)?.title || "");

/* ---------- pieces ---------- */
const route = (path, q) => "#/" + path + (q ? "?" + new URLSearchParams(Object.entries(q).filter(([, v]) => v !== "" && v != null)) : "");
function by(p, max = 4) {
  const a = p.authors.length > max ? p.authors.slice(0, max - 1).join(", ") + ` and ${p.authors.length - max + 1} others` : p.authors.join(", ");
  return [p.made && p.what, a, p.venue, p.year].filter(Boolean).join(", ") || p.kind;
}
function keys(p) {
  return h("div", {class: "keys"},
    p.tags.map(t => h("a", {class: "key mine", href: route("", {tag: t}), style: {textDecoration: "none"}}, t)),
    p.keywords.map(k => h("a", {class: "key", href: route("search", {q: `"${k}"`}), style: {textDecoration: "none"}}, k)),
    !p.keywords.length && p.suggested.map(k => h("a", {class: "key made", title: "Suggested from the text", href: route("search", {q: `"${k}"`}), style: {textDecoration: "none"}}, k)));
}
function star(p) {
  const b = h("button", {class: "star", "aria-pressed": String(!!p.star), "aria-label": `Star ${p.title}`, onclick: async () => {
    if (await save(p, {star: !p.star})) { b.setAttribute("aria-pressed", String(!!p.star)); b.textContent = p.star ? "★" : "☆"; }
  }}, p.star ? "★" : "☆");
  return b;
}
const picture = (p, i, eager) => !i.file ? Work.piece(p, i.page, i.box, 0, label(i)) : h("img", {src: files(p) + i.file, width: i.size[0], height: i.size[1], loading: eager ? null : "lazy", alt: `${label(i)}: ${i.caption.slice(0, 140)}`});
function lead(p) {
  const f = p.items.filter(i => i.kind === "figure" && i.size[0] / i.size[1] < 5);
  return f.find(i => i.page <= 5) || f[0];
}
function card(p) {
  const f = lead(p);
  return h("article", {class: "paper"},
    h("a", {href: route("paper/" + p.id), tabindex: -1, "aria-hidden": "true", class: "cover"}, h("img", {src: files(p) + "cover.webp", alt: "", loading: "lazy", width: p.pages[0][0], height: p.pages[0][1], style: {height: "auto", width: "100%"}})),
    h("div", {class: "text"}, h("h2", {}, h("a", {href: route("paper/" + p.id)}, p.title)), h("p", {class: "by"}, by(p)),
      p.status && h("p", {class: "by"}, STATUS[p.status])),
    said(p) ? h("p", {class: "abs"}, p.abstract) : h("p", {class: "abs note"}, p.private ? "Its content is not shown here and is not in the search." : p.kind === "Administrative" ? "" : "No introduction found in this file."),
    keys(p),
    f && h("a", {class: "lead", href: item(p, f)}, h("img", {src: files(p) + f.file, alt: `${label(f)}: ${f.caption.slice(0, 120)}`, loading: "lazy"})),
    star(p));
}
const item = (p, i, q) => route(`read/${p.id}/${i.page}`, {m: p.items.includes(i) ? "i" + p.items.indexOf(i) : "", q});
/* One piece of a page: press it to open it on the workbench. */
const bench = (p, i, list, owner) => Work.open(p, i, {list, owner, byId, said: toast, done: () => { ORIGINAL.get(p.id).items = p.items; index = null; }, spread: all => { for (const [id, items] of Object.entries(all)) { const q = byId.get(id); if (q) { q.items = items; ORIGINAL.get(id).items = items; } } window.FIXED = all; }, closed: show});
const cutOut = (p, page) => Work.open(p, {kind: "figure", fresh: true, page, box: [0, 0, 1, 1], caption: "", num: ""}, {byId, said: toast, done: () => { ORIGINAL.get(p.id).items = p.items; }, closed: show});
function shot(p, i, full, list, owner) {
  return h("figure", {class: "shot"}, h("button", {class: "open", type: "button", "aria-label": `Open ${label(i)}`, onclick: () => bench(p, i, list, owner)}, picture(p, i)), h("p", {dir: "auto"}, h("b", {}, label(i)), i.caption ? ". " + i.caption.replace(/^\s*(?:table|tableau|tab|figure|fig)\.?\s*[A-Z]?[\d.]*[IVX]*\s*[.:–-]?\s*/i, "") : "", i.mine && h("span", {class: "note"}, " (corrected by you)")),
    h("p", {class: "from"}, h("a", {href: item(p, i)}, full ? `Page ${i.page}` : `${p.title}, page ${i.page}`)));
}
const STATUS = {toread: "To read", reading: "Reading", read: "Read"};
function select(name, value, options, change) {
  return h("select", {"aria-label": name, onchange: e => change(e.target.value)}, options.map(([v, t]) => h("option", {value: v, selected: String(v) === String(value || "")}, t)));
}
function paged(list, make, holder, step = 60) {
  let n = 0; const at = location.hash, many = Stay.many(at), more = h("button", {class: "btn more", onclick: () => { next(); Stay.keep(at, null, n); }});
  const next = () => { holder.append(...list.slice(n, n + step).map(make)); n += step; more.hidden = n >= list.length; more.textContent = `Show ${Math.min(step, list.length - n)} more`; };
  do next(); while (n < many && n < list.length); return more;
}

/* ---------- views ---------- */
function header(where, q) {
  const held = $("#top")?.contains(document.activeElement) && document.activeElement.matches("a, button") ? document.activeElement.textContent : "";
  const all = LIB.papers.flatMap(p => p.items), figs = all.filter(i => i.kind === "figure").length, tabs = all.filter(i => i.kind === "table").length, eqs = LIB.papers.reduce((n, p) => n + (p.equations?.length || 0), 0);
  const input = h("input", {type: "search", id: "q", value: q || "", placeholder: "Search inside every document", "aria-label": "Search inside every document", autocomplete: "off", enterkeyhint: "search"});
  const EXTRA = [["research", "Research", "globe"], ["code", "Code", "code"], ["mail", "Mail", "mail"]], INSIDE = ["figures", "logos", "people", "tables", "equations", "references", "topics", "found"], LESS = window.LESS || [], tab = (path, name, icon, n) => h("a", {href: route(path), "aria-current": where === path || path === "figures" && n == null && INSIDE.includes(where) || path === "writing" && ["templates", "sheet"].includes(where) ? "page" : null}, icon && Icons.of(icon, 18), h("span", {}, name), n != null && n !== true && [" ", h("b", {}, n)]);
  $("#top").replaceChildren(h("div", {class: "bar"},
    h("div", {class: "name"}, h("a", {href: "#/", class: "brand"}, h("img", {src: "icon.png", alt: "", width: 30, height: 30}), h("span", {}, LIB.name || "Papershelf")), location.protocol !== "file:" && h("a", {class: "shelves", href: "index.html"}, "Shelves")),
    h("form", {class: "find", role: "search", "aria-label": "Your library", onsubmit: e => { e.preventDefault(); const v = input.value.trim(); if (window.Magic?.hear(v)) return; if (Bench.isWish(v)) return Bench.open(v); location.hash = v ? route("search", {q: v}) : "#/"; input.blur(); }},
      input, h("button", {"aria-label": "Search"}, "⌕")),
    h("nav", {"aria-label": "Library"}, tab("today", "Today", "sun"), tab("", "Documents", "book", LIB.papers.length), tab("figures", "Inside them", "figure"), tab("files", "Files", "folder"), tab("quick", "Quick tasks", "convert"), tab("writing", "Writing", "pen"), ...EXTRA.filter(t => !LESS.includes(t[0]) || where === t[0]).map(t => tab(...t)), SAVE && window.SHOP && tab("business", "Business", "money"), SAVE && tab("calendar", "Calendar", "calendar"), SAVE && tab("reminders", "Reminders", "bell"), tab("explore", "Explore", "compass"), h("button", {class: "link magic", onclick: () => Magic.open()}, Icons.of("wand", 18), h("span", {}, "Spells")), h("a", {href: route("help"), class: "gear ask1", title: "Help", "aria-label": "Help", "aria-current": where === "help" ? "page" : null}, Icons.of("help", 20)), h("a", {href: route("settings"), class: "gear", title: "Settings", "aria-label": "Settings", "aria-current": where === "settings" ? "page" : null}, Icons.of("gear", 20))),
    INSIDE.includes(where) && h("nav", {class: "sub", "aria-label": "Inside them"}, tab("figures", "Figures", "figure", figs), SAVE && tab("logos", "Logos", "star", true), SAVE && tab("people", "People", "people", true), tab("tables", "Tables", "table", tabs), eqs > 0 && tab("equations", "Equations", "equation", eqs), tab("references", "References", "reference", true), tab("topics", "Topics", "tag", true), LIB.report && tab("found", "Report", "report", true)),
    h("button", {class: "btn bindery", onclick: () => Bench.open()}, "Bindery"),
    ADD && h("button", {class: "btn main add", onclick: () => $("#file").click()}, "Add files")));
  for (const on of document.querySelectorAll("#top nav [aria-current]")) { const n = on.parentElement, d = on.getBoundingClientRect(), b = n.getBoundingClientRect(); if (d.left < b.left || d.right > b.right) n.scrollLeft += d.left - b.left - 40; }
  fitNav(); progress();
  if (held) [...document.querySelectorAll("#top a, #top button")].find(e => e.textContent === held)?.focus({preventScroll: true});       // who walks with the keyboard goes on from the same place
}
/* On a narrower window the signs go first, then the words come closer. Only then does the line move sideways. */
function fitNav() { const n = $("#top nav"); if (!n) return; n.classList.remove("tight", "tighter"); if (innerWidth < 704) return; for (const c of ["tight", "tighter"]) if (n.scrollWidth > n.clientWidth + 1) n.classList.add(c); }
let navWidth = 0; new ResizeObserver(() => { const w = $("#top").clientWidth; if (w !== navWidth) { navWidth = w; fitNav(); } }).observe($("#top")); document.fonts?.ready.then(() => fitNav());
function empty(title, text) { return h("div", {class: "empty"}, h("h1", {}, title), h("p", {}, text)); }

function papersView(o) {
  header(""); o = {...o, sort: o.sort || Stay.habit("books")};
  if (!LIB.papers.length) return main.replaceChildren(problems(), empty("No documents yet", ADD ? "Press “Add files”, drop files on this page, or copy them into your folder." : "Run “papershelf build” on a folder, then reload this page."));
  const go = c => location.replace(route("", {...o, ...c})), filtered = Object.entries(o).some(([k, v]) => v && k !== "sort");
  const years = [...new Set(LIB.papers.map(p => p.year).filter(Boolean))].sort((a, b) => b - a);
  const tags = [...new Set(LIB.papers.flatMap(p => p.tags))].sort(), folders = [...new Set(LIB.papers.map(p => p.folder).filter(Boolean))].sort();
  const projects = [...new Set(LIB.papers.map(p => p.project).filter(Boolean))].sort();
  let list = LIB.papers.filter(p => (!o.project || p.project === o.project) && (!o.year || p.year == o.year) && (!o.subject || p.subject === o.subject) && (!o.kind || p.kind === o.kind) && (!o.tag || p.tags.includes(o.tag)) && (!o.topic || topicsOf(p).some(([, v]) => v.includes(o.topic))) && (!o.folder || p.folder === o.folder || p.folder.startsWith(o.folder + "/"))
    && (!o.is || p.is === o.is) && (!o.show || (o.show === "star" ? p.star : o.show === "unsure" ? p.unsure : p.status === o.show)));
  const sorts_ = new Map(); for (const p of LIB.papers) if (p.is && !p.private) sorts_.set(p.is, [p.suggested?.[0] || p.is, (sorts_.get(p.is)?.[1] || 0) + 1]); const odd = LIB.papers.filter(p => p.unsure && !p.private).length;
  const values = k => { const n = new Map(); LIB.papers.forEach(p => n.set(p[k], (n.get(p[k]) || 0) + 1)); return [...n].sort((a, b) => (a[0] === "Unsorted") - (b[0] === "Unsorted") || (a[0] < b[0] ? -1 : 1)).map(([v, c]) => [v, `${v} (${c})`]); };
  const sorts = {added: (a, b) => a.added < b.added ? 1 : -1, title: (a, b) => fold(a.title) < fold(b.title) ? -1 : 1, new: (a, b) => (b.year || 0) - (a.year || 0), old: (a, b) => (a.year || 9999) - (b.year || 9999),
    author: (a, b) => fold((a.authors[0] || "~").split(" ").pop()) < fold((b.authors[0] || "~").split(" ").pop()) ? -1 : 1, titler: (a, b) => fold(a.title) < fold(b.title) ? 1 : -1, kind: (a, b) => a.kind === b.kind ? (fold(a.title) < fold(b.title) ? -1 : 1) : a.kind < b.kind ? -1 : 1, big: (a, b) => (b.stored || 0) - (a.stored || 0), changed: (a, b) => (b.changed || 0) - (a.changed || 0)};
  list.sort(sorts[o.sort] || sorts.title);
  const seen = window.Looks ? Looks.way("books", "cards") : "cards", [holder, more] = shelf(list, seen, o, go);
  const redraw = () => { const y = scrollY; papersView(o); scrollTo(0, y); }; if (window.Looks) Looks.zoom(holder, "books", "cards", redraw);
  main.replaceChildren(problems(), !filtered && window.Living?.strip() || "", h("div", {class: "tools"},
    select("Sort", o.sort, [["", "Title A to Z"], ["new", "Newest first"], ["old", "Oldest first"], ["author", "First author"], ["kind", "By kind"], ["big", "Largest first"], ["changed", "Last changed"], ["added", "Last added"]], v => { Stay.habit("books", v); go({sort: v}); }),
    select("Subject", o.subject, [["", "All subjects"], ...values("subject")], v => go({subject: v})),
    select("Kind", o.kind, [["", "All kinds"], ...values("kind")], v => go({kind: v})),
    h("details", {class: "morebox", open: !!(o.year || o.project || o.folder || o.tag || o.topic || o.show || o.is)}, h("summary", {class: "btn"}, "More filters"), h("div", {class: "tools"}, select("Year", o.year, [["", "Any year"], ...years.map(y => [y, y])], v => go({year: v})),
    projects.length > 0 && select("Project", o.project, [["", "All projects"], ...projects.map(f => [f, f])], v => go({project: v})),
    folders.length > 0 && select("Folder", o.folder, [["", "All folders"], ...folders.map(f => [f, f])], v => go({folder: v})),
    tags.length > 0 && select("Tag", o.tag, [["", "All tags"], ...tags.map(f => [f, f])], v => go({tag: v})),
    TOPICS.groups.length > 0 && select("Topic", o.topic, [["", "All topics"], ...TOPICS.groups.flatMap(g => g.labels.map(([t, n]) => [t, `${t} (${n})`]))], v => go({topic: v})),
    select("Show", o.show, [["", "Read or not"], ["star", "Starred"], odd > 0 && ["unsure", "Not recognised yet"], ...Object.entries(STATUS)].filter(Boolean), v => go({show: v})), sorts_.size > 0 && select("What it is", o.is, [["", "Anything"], ...[...sorts_].sort((a, b) => b[1][1] - a[1][1]).map(([k, [t]]) => [k, t])], v => go({is: v})))),
    list.length < LIB.papers.length && h("span", {class: "note"}, plural(list.length, "document")), filtered && h("button", {class: "link", onclick: () => location.replace(route("", {sort: o.sort}))}, "Show everything"), window.Looks && h("div", {class: "lookline"}, Looks.bar("books", "cards", redraw), h("button", {class: "btn", "aria-pressed": String(Looks.open), onclick: e => { if (Looks.open) Looks.shut(); else if (list.length) Looks.show(fileOf(list[0]), []); e.currentTarget.setAttribute("aria-pressed", String(Looks.open)); }}, "Preview"))),
    odd > 0 && (!filtered || o.show === "unsure") && SAVE && h("p", {class: "note"}, h("span", {}, odd === 1 ? "I do not know what 1 file is." : `I do not know what ${odd} files are.`), " ", o.show === "unsure" ? "Open one and name it: I give the same name to those that look like it." : h("a", {href: route("", {show: "unsure"})}, "Show them")) || "",
    list.length ? holder : empty("No document matches", "Change a filter above to see more."), more);
}
const KINDOF = f => ({pdf: "pdf", docx: "document", doc: "document", odt: "document", rtf: "document", txt: "document", md: "document", tex: "document", xlsx: "sheet", xls: "sheet", csv: "sheet", tsv: "sheet", ods: "sheet", pptx: "slides", ppt: "slides", odp: "slides", png: "picture", jpg: "picture", jpeg: "picture", gif: "picture", webp: "picture", heic: "picture", zip: "archive", rar: "archive", "7z": "archive", mp4: "video", mp3: "sound", wav: "sound"})[(f.split(".").pop() || "").toLowerCase()] || "code";
const fileOf = p => ({name: p.file.split("/").pop(), title: p.title, book: p.id, kind: KINDOF(p.file), private: !!p.private, pages: p.pages.length, size: p.stored, time: p.changed, what: p.kind, about: p.private ? "" : said(p)});
/* The first words of a photo that could not be read are no introduction. */
const said = p => /[\p{L}]{3}.*[\p{L}]{3}/u.test(p.abstract || "") ? p.abstract : "";
/* The documents in the way that the reader chose. */
function shelf(list, seen, o, go) {
  const acts = p => [h("a", {class: "btn main", href: route("paper/" + p.id)}, "Open"), h("button", {class: "btn", onclick: () => readOn(p, 1)}, "Read"), SAVE && h("button", {class: "btn", onclick: () => reveal(p)}, "Show in folder"), SAVE && h("button", {class: "btn", onclick: () => Aide.share({books: [p.id]})}, "Share")].filter(Boolean);
  const aim = (e, p) => { e.addEventListener("click", v => { if (!Looks.open || v.target.closest(".star, input, button")) return; v.preventDefault(); e.parentElement.querySelectorAll(".on").forEach(x => x.classList.remove("on")); e.classList.add("on"); Looks.show(fileOf(p), acts(p)); }); e.addEventListener("dblclick", () => { location.hash = route("paper/" + p.id); }); e.addEventListener("keydown", v => { if (v.key === " " && !v.target.closest("input, button")) { v.preventDefault(); Looks.show(fileOf(p), acts(p)); } }); return e; };
  if (seen === "cards" || !window.Looks) { const box = h("div"); return [box, paged(list, p => { const c = card(p); return window.Looks ? aim(c, p) : c; }, box, 40)]; }
  if (seen === "details") {
    const body = h("tbody"), th = (c, t, up, down) => h("th", {class: c}, h("button", {onclick: () => { const v = o.sort === up && down ? down : up; Stay.habit("books", v); go({sort: v}); }}, t));
    return [h("table", {class: "dbooks"}, h("thead", {}, h("tr", {}, th("", "Title", "", "titler"), th("t2", "Kind", "kind"), th("t3", "First author", "author"), th("t4", "Year", "new", "old"), th("t5", "Size", "big"), th("t6", "Changed", "changed"))), body), paged(list, p => aim(h("tr", {}, Looks.hover(h("td", {title: p.file}, h("a", {href: route("paper/" + p.id), class: "notr", dir: "auto"}, p.title)), () => fileOf(p)), h("td", {class: "t2"}, p.kind), h("td", {class: "t3 notr", dir: "auto"}, p.authors[0] || ""), h("td", {class: "t4"}, p.year ? String(p.year) : ""), h("td", {class: "t5"}, sizeOf(p.stored)), h("td", {class: "t6"}, p.changed ? new Date(p.changed * 1000).toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric"}) : "")), p), body, 120)];
  }
  if (seen === "list") { const box = h("div", {class: "listv"}), C = {pdf: "#c2412d", document: "#2f6fbd", sheet: "#1d7f4e", slides: "#c9701d", picture: "#8a4fb3", archive: "#8d6e4a", video: "#7a3b52", sound: "#8a6d10"}; return [box, paged(list, p => aim(Looks.hover(h("div", {class: "li1"}, h("i", {style: {background: C[KINDOF(p.file)] || "#4b5d66"}}), h("a", {href: route("paper/" + p.id), class: "notr", dir: "auto"}, p.title)), () => fileOf(p)), p), box, 300)]; }
  const box = h("div", {class: "gridv " + seen}); return [box, paged(list, p => { const f = fileOf(p), t = h("div", {class: "tile"}, h("a", {class: "tpic", href: route("paper/" + p.id), tabindex: -1, "aria-hidden": "true"}, Looks.face(f, seen === "huge" ? 1000 : 320)), h("a", {class: "nm notr", dir: "auto", href: route("paper/" + p.id)}, p.title), h("span", {class: "st"}, p.star ? "★" : "")); Looks.hover(t.firstChild, () => f); return aim(t, p); }, box, 90)];
}
const sizeOf = n => !n ? "" : n < 1e6 ? `${Math.max(1, Math.round(n / 1e3))} KB` : `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} MB`;
function problems() {
  if (!LIB.problems.length) return "";
  return h("details", {class: "warn"}, h("summary", {}, `${plural(LIB.problems.length, "file")} need attention`.replace("1 file need", "1 file needs")),
    h("ul", {}, LIB.problems.map(p => h("li", {}, h("b", {}, p.file), ": ", p.message))));
}
function galleryView(kind, o) {
  header(kind + "s");
  const of = p => kind === "equation" ? equations(p) : p.items.filter(i => i.kind === kind), q = fold(o.find || "").trim(), look = i => !q || fold(`${i.caption} ${i.text || ""} ${i.latex || ""}`).includes(q);
  const all = LIB.papers.filter(p => !o.paper || p.id === o.paper).flatMap(p => of(p).filter(look).map(i => [p, i])), list = all.map(x => x[1]), own = new Map(all.map(([p, i]) => [i, p]));
  const wall = h("div", {class: "wall" + (kind === "figure" ? "" : " wide")});
  const more = paged(all, ([p, i]) => shot(p, i, !!o.paper, list, i => own.get(i)), wall, 48);
  const say = {table: "Press a table to correct its borders and cells, to export it or to draw it.", figure: "Press a picture to correct its borders, read the text inside, find it elsewhere or read values from a curve.", equation: "Press an equation to get its LaTeX."}[kind];
  main.replaceChildren(h("div", {class: "tools"}, select("Paper", o.paper, [["", "All documents"], ...LIB.papers.filter(p => of(p).length).map(p => [p.id, p.title.slice(0, 70)])], v => location.replace(route(kind + "s", {...o, paper: v}))),
      h("form", {class: "narrow", onsubmit: e => { e.preventDefault(); location.replace(route(kind + "s", {...o, find: e.target.elements.f.value.trim()})); }}, h("input", {name: "f", type: "search", value: o.find || "", placeholder: `Find a ${kind}`, "aria-label": `Find a ${kind}`})), SAVE && kind === "table" && o.paper && all.length > 1 && h("button", {class: "btn", onclick: e => excelAll(byId.get(o.paper), all.map(x => x[1]), e.target)}, "All in one Excel file")),
    h("p", {class: "note", style: {marginBottom: ".8rem"}}, all.length ? say : ""), all.length ? wall : empty(`No ${kind}s found`, q ? "Try another word." : `You can cut one out yourself: open a document, read it, and press “Cut out”.`), more);
}
async function excelAll(p, list, b) {
  const t = list.filter(i => i.rows); if (!t.length) return toast("The cells of these tables were not read."); b.disabled = true;
  try { const r = await fetch("api/piece", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: p.id, do: "excel", name: p.title.slice(0, 70) + " tables", tables: t.slice(0, 200).map(i => ({name: label(i), caption: i.caption || label(i), from: `${p.title}, page ${i.page}`, rows: i.rows, head: i.head ?? 1, spans: i.spans || [], rtl: i.rtl, file: i.file}))})}), d = await r.json(); if (!r.ok) throw d.error; h("a", {href: "made/" + encodeURIComponent(d.file), download: d.file}).click(); } catch (e) { toast(typeof e === "string" ? e : "The library server is not answering."); } b.disabled = false;
}
async function searchView(o) {
  header("search", o.q);
  const q = o.q || "";
  const mine = location.hash; let all;
  if (!SAVE && !window.PASSAGES) main.replaceChildren(h("p", {class: "note"}, "Opening the text of your documents…"));
  try { all = await find(q); } catch { return main.replaceChildren(empty("The text could not be loaded", "Reload the page. If it happens again, build the library again.")); }
  if (location.hash !== mine) return;
  all = all.filter(x => x.d.kind === "paper" || x.d.kind === "text" || shown(x.d) && x.d.p.items[x.d.i] && shown(x.d.p.items[x.d.i]));
  const {terms} = parse(q), n = k => all.filter(x => x.d.kind === k).length;
  const list = o.in ? all.filter(x => x.d.kind === o.in) : all;
  const holder = h("div");
  const more = paged(list, ({d, mean, why, sense, terms: other}) => {
    const p = d.p, it = shown(d) ? p.items[d.i] : null, pas = d.kind === "text";
    const seen = mean && other?.length ? other.flatMap(words).map(stem) : terms, look = mean && other?.length ? other.join(" ") : q, href = d.kind === "paper" ? route("paper/" + p.id) : it ? item(p, it, look) : route(`read/${p.id}/${d.page}`, {m: "t" + d.i, q: look});
    return h("article", {class: "hit"}, h("a", {class: "go", href},
      h("h2", {}, marked(p.title, d.kind === "paper" ? terms : [])),
      h("p", {class: "where"}, it ? `${label(it)}, page ${it.page}` : pas ? `Page ${d.page}` : by(p)),
      h("p", {class: "quote", dir: "auto"}, snippet(body(d), seen)), it && picture(p, it)),
      sense && h("p", {class: "why"}, "It says something like it, with other words."), why?.length > 0 && h("p", {class: "why"}, "By meaning: ", why.map(([a, b], i) => [i ? ", " : "", h("b", {}, a), " is ", h("b", {dir: "auto"}, b)])));
  }, holder, 25);
  const names = h("div"), fits = h("div"); if (SAVE && !o.in) window.Suggest?.of(q).then(e => e && fits.isConnected && fits.prepend(e)); if (SAVE && !o.in) window.Living?.answer(q).then(e => e && fits.isConnected && fits.append(e)); if (SAVE && !o.in) window.Files?.names(q).then(r => { if (r?.rows.length && names.isConnected) names.append(h("details", {class: "sheet fnames", open: !all.length}, h("summary", {}, `${plural(r.n, "file name")} of this computer`), h("ul", {}, r.rows.map(x => h("li", {}, h("a", {href: route("files", {path: x.dir})}, x.name), h("p", {class: "note"}, x.dir)))), h("a", {href: route("files", {see: "find", q})}, "All of them"))); }); if (SAVE && !o.in && q) window.Mail?.names(q).then(r => r && names.isConnected && names.append(r), () => {});
  const few = all.length && all.every(x => x.some), near = all.some(x => x.near);
  main.replaceChildren(fits, h("div", {class: "tools"},
    select("Search in", o.in, [["", `Everything (${all.length})`], ["paper", `Titles and abstracts (${n("paper")})`], ["text", `Text (${n("text")})`], ["figure", `Figures (${n("figure")})`], ["table", `Tables (${n("table")})`]], v => location.replace(route("search", {...o, in: v}))),
    h("span", {class: "note"}, list.length ? `Found in ${plural(new Set(list.map(x => x.d.p.id)).size, "document")}` : "")), few ? h("p", {class: "note"}, "No document has all these words. These have some of them.") : near ? h("p", {class: "note"}, "No book has these exact words. These have words written almost the same.") : "", names,
    list.length ? holder : empty(`Nothing found for “${q}”`, "Try fewer words, or remove the quotation marks. Quotation marks search for the exact phrase."), more, ...(SAVE && window.NEAR === "get" && q ? [h("p", {class: "note"}, "The library can also find what says the same with other words, or in another language. ", h("a", {href: route("ready")}, "Fetch this part"))] : []));
}
function bibtex(p) {
  const last = fold((p.authors[0] || "unknown").split(" ").pop()).replace(/[^a-z]/g, ""), w = words(p.title).find(x => !COMMON.has(x) && x.length > 3) || "paper";
  const f = [["title", `{${p.title}}`], ["author", p.authors.join(" and ")], ["year", p.year], ["journal", p.arxiv && (!p.venue || p.venue === "arXiv") ? `arXiv preprint arXiv:${p.arxiv}` : p.venue], ["doi", p.doi]].filter(x => x[1]);
  return `@${p.venue || p.arxiv ? "article" : "misc"}{${last}${p.year || ""}${w},\n${f.map(([k, v]) => `  ${k} = {${v}}`).join(",\n")}\n}`;
}
function paperView(id) {
  const p = byId.get(id); header("paper");
  if (!p) return main.replaceChildren(empty("This document is not in the library", "It may have been removed from the folder."));
  const figs = p.items.filter(i => i.kind === "figure"), tabs = p.items.filter(i => i.kind === "table"), eqs = equations(p);
  const latex = h("section", {class: "sheet", hidden: true}), web = h("div"), more = h("div"), tied = h("div"), edit = h("div"), names = h("div", {"data-names": p.id}, SAVE && window.People?.block(p)), same = (p.same || []).map(i => byId.get(i)).filter(s => s && !s.edition_of && !p.edition_of);
  const src = p.arxiv ? `https://arxiv.org/abs/${p.arxiv}` : p.doi ? `https://doi.org/${p.doi}` : "", all = [window.More?.actions(p) || []].flat(9).filter(e => e instanceof Element);
  main.replaceChildren(h("section", {class: "sheet", style: {position: "relative"}},
      h("h1", {style: {paddingInlineEnd: "2.2rem"}}, p.title), star(p), h("p", {class: "by"}, by(p, 40)), h("p", {class: "by"}, [p.kind, p.subject !== p.kind && p.subject].filter(Boolean).join(", "), p.project && [", in ", h("a", {href: route("", {project: p.project})}, p.project)]), p.odd && h("p", {class: "note"}, p.odd), keys(p), SAVE && p.missing && window.Files?.gone(p),
      topicsOf(p).length > 0 && h("p", {class: "by topics"}, topicsOf(p).map(([g, v]) => h("span", {}, `${g}: `, v.map((t, i) => [i ? ", " : "", h("a", {href: route("", {topic: t})}, t)])))),
      h("div", {class: "acts"}, (!p.missing || p.missing.pages) && h("button", {class: "btn main", onclick: () => readOn(p, 1)}, "Read"), window.Together?.drawing(p) && h("button", {class: "btn main", onclick: () => Together.open(p)}, "Open in FlowCraft"), window.Together?.program(p) && h("button", {class: "btn", title: "As a flowchart. The program is read, never run", onclick: () => Together.code(p)}, "Draw it in FlowCraft"), p.page > 1 && p.page <= p.pages.length && h("button", {class: "btn", onclick: () => readOn(p, p.page)}, `Go on at page ${p.page}`),
        SAVE && (!p.missing || p.missing.pages) && h("a", {class: "btn", href: "pdf/" + p.id, target: "_blank"}, p.made ? "As a PDF" : "Open the PDF"),
        SAVE && p.made && !p.missing && h("a", {class: "btn", href: "original/" + p.id, download: ""}, "Original file"), SAVE && /\.(ipynb|py)$/i.test(p.file) && !p.inside && h("a", {class: "btn", href: route("code/open", {book: p.id})}, "Run it"),  SAVE && /\.docx$/i.test(p.file) && !p.inside && h("a", {class: "btn", href: route("writing/word", {book: p.id})}, "Correct the mistakes"),
        SAVE && window.FACTS?.of?.[p.id]?.agenda && h("a", {class: "btn main", href: route("calendar/from/" + p.id)}, `Mark its ${window.FACTS.of[p.id].agenda.n} dates`), SAVE && h("button", {class: "btn", onclick: () => Aide.share({books: [p.id]})}, "Share"),   SAVE && h("button", {class: "btn", onclick: () => Aide.remind({book: p.id, say: p.title.slice(0, 120)})}, "Remind me"), SAVE && !p.private && h("a", {class: "btn", href: route("quick/" + p.id, {task: "translate"})}, "Translate"), SAVE && !p.private && h("a", {class: "btn", href: route("quick/" + p.id, {task: "convert"})}, "Convert"), all.filter(e => e.classList.contains("main")),
        h("details", {class: "morebox"}, h("summary", {class: "btn"}, "More"), h("div", {class: "acts"}, SAVE && !p.private && p.kind === "Research paper" && h("a", {class: "btn", href: route("code/paper", {title: p.title, arxiv: p.arxiv, id: p.id})}, "Find its code"),
        SAVE && !p.private && p.kind === "Research paper" && h("a", {class: "btn", href: route("research/check/" + p.id, {go: 1})}, "Check the references"),
        SAVE && !p.private && p.kind === "Research paper" && h("a", {class: "btn", href: route("research/around", {doi: p.doi, arxiv: p.arxiv, title: p.title, what: "citing"})}, "Who cites it"),
        SAVE && !p.private && window.People && h("button", {class: "btn", onclick: () => { names.replaceChildren(People.block(p, true)); names.scrollIntoView({block: "nearest"}); }}, "Names on its cover"), SAVE && h("button", {class: "btn", onclick: () => reveal(p)}, "Show in folder"),
        src && h("a", {class: "btn", href: src, target: "_blank", rel: "noopener"}, p.arxiv ? "arXiv page" : "Publisher page"),
        !p.private && (!p.made || p.authors.length > 0) && h("button", {class: "btn", onclick: () => copy(bibtex(p), "BibTeX copied")}, "Copy BibTeX"),
        SAVE && !p.private && p.kind !== "Picture" && h("button", {class: "btn", onclick: () => { latex.hidden = false; latexBox(p, latex, true); }}, "LaTeX"),
        h("button", {class: "btn", onclick: () => edit.childElementCount ? edit.replaceChildren() : edit.replaceChildren(editor(p))}, "Edit details"), all.filter(e => !e.classList.contains("main")))))), latex, edit,
    h("div", {class: "two"}, h("div", {},
      h("section", {class: "sheet"}, h("h2", {}, p.kind === "Research paper" ? "Abstract" : p.kind === "Exercises and exams" ? "What is inside" : p.made ? "In short" : "First paragraph"), h("p", {class: "prose"}, p.private ? `This file looks like ${p.private}. Its content is not in the search and it is never published. Its pages open only when you press Read.` : p.kind === "Data" && p.facts ? p.abstract.split(". ")[0].replace(/\.?$/, ".") : p.abstract || "Nothing could be summarised."),
        p.facts && h("ul", {class: "facts"}, p.facts.map(f => h("li", {}, f)))),
      names, SAVE && window.People?.folks(p), SAVE && !p.private && window.Sight?.gist(p), SAVE && p.kind === "Picture" && !p.private && window.Sight?.block(p), window.More?.sheetOf(p), versions(p),
      p.note_mine && h("section", {class: "sheet"}, h("h2", {}, "Your note"), h("p", {class: "prose", style: {whiteSpace: "pre-wrap"}}, p.note_mine)),
      figs.length > 0 && h("section", {}, h("div", {class: "sheet", style: {marginBottom: 0, paddingBottom: 0}}, h("h2", {}, plural(figs.length, "figure"))), h("div", {class: "wall wide"}, figs.map(i => shot(p, i, true, figs)))),
      tabs.length > 0 && h("section", {}, h("div", {class: "sheet", style: {marginBottom: 0, paddingBottom: 0}}, h("h2", {}, plural(tabs.length, "table"))), h("div", {}, tabs.map(i => shot(p, i, true, tabs)))), eqs.length > 0 && h("section", {class: "sheet"}, h("h2", {}, plural(eqs.length, "equation")), h("div", {class: "eqs"}, eqs.slice(0, 24).map(i => h("button", {class: "open", type: "button", "aria-label": label(i), onclick: () => bench(p, i, eqs)}, Work.piece(p, i.page, i.box, 0, label(i)), h("span", {class: "note"}, `Page ${i.page}`)))), eqs.length > 24 && h("a", {class: "btn", href: route("equations", {paper: p.id})}, `All ${eqs.length}`)), exercisesOf(p), web),
     h("div", {}, boundFrom(p), tied, more, partsOf(p),
      p.sections.length > 0 && h("section", {class: "sheet"}, h("h2", {}, "Sections"), h("ul", {class: "outline"}, (p.sections.some(s => s.d != null) ? p.sections.filter(s => (s.d || 0) < 2) : p.sections).filter(s => !/^\W*(abstract|résumé)\W*$/i.test(s.t)).slice(0, 80).map(s => h("li", {}, h("a", {style: {paddingInlineStart: (s.d || 0) + "rem"}, href: route(`read/${p.id}/${s.p}`)}, h("span", {}, s.t), h("span", {}, s.p)))))),
      h("section", {class: "sheet"}, h("h2", {}, p.copies.length ? `File, in ${p.copies.length + 1} places` : "File"), h("ul", {class: "atplaces notr"}, [p.file, ...p.copies].map(f => h("li", {class: p.missing ? "gone" : null}, h("bdi", {}, f)))), h("p", {class: "note"}, plural(p.pages.length, "page"), p.scanned.length ? `, ${p.scanned.length} read from a scan` : "", `. ${p.made ? `Made from: ${p.what}${p.with ? `, with ${p.with}` : ""}.` : `Details from ${p.details_from === "PDF" ? "the PDF" : p.details_from}.`}`),
        same.length > 0 && h("p", {}, "Other version: ", same.map(s => h("a", {href: route("paper/" + s.id)}, s.file, " ")))))));
  connections(p, web, more, tied);
  if (SAVE) fetch("api/latex/" + p.id).then(r => r.json()).then(x => { if (latex.isConnected && latex.hidden && (x.state === "ready" || x.state === "busy")) { latex.hidden = false; latexBox(p, latex, false); } }, () => {});
}
function exercisesOf(p) {
  const D = Bench.data, list = D.items.filter(e => e.doc === p.id && !e.intro); if (!list.length) return "";
  const kin = e => (D.near[e.id] || []).filter(r => r[1] !== "near" && byId.has(r[0].split(":")[0])).slice(0, 2).map(([o, k]) => h("p", {class: "note"}, k === "same" ? "Nearly the same exercise is in " : "The same task with another story is in ", docLink(o.split(":")[0]), "."));
  return h("section", {}, h("div", {class: "sheet", style: {marginBottom: 0, paddingBottom: 0}}, h("h2", {}, plural(list.filter(e => !e.whole).length, "exercise"))), list.map(e => h("article", {class: "hit"}, h("h2", {}, Bench.name(e), e.pts ? ` (${e.pts} ${e.pts === 1 ? "point" : "points"})` : ""), e.whole && h("p", {class: "where"}, `The whole problem, in ${e.whole} parts`),
    (D.used[e.id] || []).map(([d, w]) => byId.has(d) && h("p", {class: "note"}, "Bound in ", docLink(d), w ? ` on ${w}` : "", ".")), kin(e), h("details", {}, h("summary", {}, "Show it"), h("img", {src: Bench.strip(e), alt: e.x.slice(0, 200), loading: "lazy", style: {maxHeight: "none", width: "100%"}})), h("button", {class: "btn", style: {marginTop: ".6rem"}, onclick: () => Bench.add(e.id)}, "Add to the Bindery"))));
}
const TIE = {uses: ["This file names it", "It names this file"], inside: ["This file comes out of it", "Found inside this archive"], made: ["This book was made from it", "A spell made it from this file"], answers: ["This is its solution", "Its solution"]};
async function reveal(p) {
  try { const r = await fetch("api/show", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: p.id})}); toast(r.ok ? "The folder is open" : (await r.json()).error); } catch { toast("The library server is not answering."); }
}
function versions(p) {
  if (p.edition_of) return h("section", {class: "sheet"}, h("p", {}, "Another version of this file is on the shelf: ", docLink(p.edition_of), "."));
  if (!p.editions?.length) return "";
  const lines = (t, a, c) => a.length > 0 && h("div", {}, h("h3", {}, t), h("ul", {class: "diff " + c}, a.map(x => h("li", {}, Array.isArray(x) ? [h("del", {}, x[0]), " ", h("ins", {}, x[1])] : x))));
  return h("section", {class: "sheet"}, h("h2", {}, plural(p.editions.length, "other version")), p.editions.map(e => h("div", {class: "version"}, h("p", {}, h("a", {href: route("paper/" + e.id), style: {overflowWrap: "anywhere"}}, e.file), `, ${e.diff ? `${Math.floor(e.alike * 100)}% the same` : "same content"}`),
    e.diff && (e.diff.n.some(Boolean) ? h("details", {}, h("summary", {}, `What changed in this one: ${[[e.diff.n[0], "changed"], [e.diff.n[1], "added"], [e.diff.n[2], "removed"]].filter(x => x[0]).map(x => x.join(" ")).join(", ")}`), lines("Changed", e.diff.changed, "both"), lines("Added", e.diff.added, "in"), lines("Removed", e.diff.removed, "out")) : h("p", {class: "note"}, "Only the layout is different.")))));
}
function partsOf(p) {
  if (!p.parts?.length) return ""; return h("section", {class: "sheet"}, h("h2", {}, "Its technical files"), h("p", {class: "note"}, "They belong to this document and have no book of their own."), h("ul", {class: "near"}, p.parts.map(x => h("li", {}, x.file.split("/").pop(), h("p", {class: "note"}, x.what)))));
}
function foundView() {
  header("found"); const R = LIB.report; if (!R) return main.replaceChildren(empty("No report yet", "It is written each time the library reads your folder."));
  const names = {private: "Private", check: "Worth checking", copies: "Copies", versions: "Versions", placed: "Found their place", todo: "Unfinished"}, by = {}; R.notes.forEach(n => (by[n.k] ||= []).push(n));
  const line = [plural(R.files, "file"), "became", plural(R.books, "book")].join(" ");
  const rest = [R.copies && plural(R.copies, "exact copy", "exact copies"), R.versions && plural(R.versions, "older or parallel version"), R.parts && plural(R.parts, "technical file"), R.inside && `${plural(R.inside, "file")} taken out of archives`].filter(Boolean);
  main.replaceChildren(h("section", {class: "sheet"}, h("h1", {}, line), rest.length > 0 && h("p", {class: "prose"}, `Along the way: ${rest.join(", ")}.`), R.projects > 0 && h("p", {}, `${plural(R.projects, "project")}: `, [...new Set(LIB.papers.map(p => p.project).filter(Boolean))].sort().map((t, i) => [i ? ", " : "", h("a", {href: route("", {project: t})}, t)])),
      h("p", {class: "note"}, "Your files were only read. Nothing in your folder was moved, renamed or deleted.")),
    problems(), ...Object.keys(names).filter(k => by[k]).map(k => h("section", {class: "sheet"}, h("h2", {}, names[k]), by[k].map(n => h("div", {class: "finding"}, h("p", {}, n.t), n.ids.length > 0 && h("ul", {class: "near"}, n.ids.filter(i => byId.has(i)).slice(0, 12).map(i => h("li", {}, docLink(i)))))))));
}
function boundFrom(p) {
  if (!p.bound) return ""; const rows = p.bound.items.filter(i => i.from); return h("section", {class: "sheet"}, h("h2", {}, "Bound from"), h("ul", {class: "near"}, rows.map(i => { const id = (i.from.id || "").split(":")[0]; return h("li", {}, i.t || i.from.t, h("p", {class: "note"}, byId.has(id) ? docLink(id) : i.from.doc)); })));
}
async function connections(p, web, more, tied) {
  let L; try { L = await links(); } catch { return; }
  if (!web.isConnected) return;
  const ties = (L.ties || []).filter(t => t.includes(p.id) && byId.has(t[0]) && byId.has(t[1])).map(([a, b, w]) => [a === p.id ? b : a, TIE[w]?.[a === p.id ? 0 : 1] || w]);
  if (ties.length) tied.append(h("section", {class: "sheet"}, h("h2", {}, "Works with"), h("ul", {class: "near"}, ties.map(([i, w]) => h("li", {}, docLink(i), h("p", {class: "note"}, w))))));
  const refs = L.refs[p.id] || [], near = (L.similar[p.id] || []).filter(x => byId.has(x[0])), work = refs.map(x => L.works[x[1]]);
  const mine = L.works.find(w => w.in === p.id), cited = (mine?.by || []).filter(i => byId.has(i));
  if (near.length) more.append(h("section", {class: "sheet"}, h("h2", {}, "Similar documents"), h("ul", {class: "near"}, near.map(([id, , w]) => h("li", {}, docLink(id), h("p", {class: "note"}, "Both speak of ", w.map((x, i) => [i ? ", " : "", h("bdi", {}, x.split(" = ")[0]), x.includes(" = ") && [" (", h("bdi", {}, x.split(" = ")[1]), ")"]]))))),
    h("a", {class: "btn", href: route("compare", {ids: [p.id, ...near.slice(0, 2).map(x => x[0])].join(",")})}, "Compare them")));
  if (cited.length) more.append(h("section", {class: "sheet"}, h("h2", {}, `Cited by ${plural(cited.length, "document")} here`), h("ul", {class: "near"}, cited.map(i => h("li", {}, docLink(i))))));
  if (!refs.length) return;
  const row = ([t, , page], i) => { const w = work[i], others = w ? w.by.filter(x => x !== p.id && byId.has(x)) : [];
    return h("li", {}, h("p", {}, t.replace(/https?:\/\/\S+/g, "").trim()), h("p", {class: "note"}, w?.in && byId.has(w.in) && w.in !== p.id ? ["In your library: ", docLink(w.in, "open it"), ". "] : "", others.length ? `Also cited by ${others.length === 1 ? byId.get(others[0]).title.slice(0, 60) : `${others.length} other documents`}. ` : "",
      h("a", {href: route(`read/${p.id}/${page}`)}, `Page ${page}`))); };
  const shared = refs.map((x, i) => [x, i]).filter(([, i]) => work[i]), list = h("ol", {class: "refs"}, shared.map(([x, i]) => row(x, i))), all = h("ol", {class: "refs", hidden: true}, refs.map(row));
  web.append(h("section", {class: "sheet"}, h("h2", {}, plural(refs.length, "reference")), shared.length ? h("p", {class: "note"}, `${shared.length} of them connect to other documents of your library:`) : h("p", {class: "note"}, "None is shared with another document of your library."), list,
    h("button", {class: "btn", style: {marginTop: ".8rem"}, onclick: e => { all.hidden = !all.hidden; list.hidden = !all.hidden; e.target.textContent = all.hidden ? "Show all references" : "Show only the shared ones"; }}, "Show all references")));
}
/* LaTeX is made only when you ask for it, for this document. */
async function latexBox(p, box, start) {
  const ask = async make => { const r = await fetch("api/latex" + (make ? "" : "/" + p.id), make ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: p.id})} : {}); if (!r.ok) throw (await r.json()).error; return r.json(); };
  let s; try { s = await ask(false); if (s.state === "none" && start || start === "again") s = await ask(true); } catch (e) { box.replaceChildren(h("h2", {}, "LaTeX"), h("p", {}, typeof e === "string" ? e : "The library server is not answering. Start it again.")); return; }
  if (!box.isConnected) return;
  const i = s.info, again = h("button", {class: "btn", onclick: () => latexBox(p, box, "again")}, "Make it again");
  if (s.state === "busy") { box.replaceChildren(h("h2", {}, "LaTeX"), h("p", {role: "status"}, `${s.step}…`), h("p", {class: "note"}, "A paper takes a few seconds, a long book about a minute.")); return setTimeout(() => latexBox(p, box, false), 900); }
  if (s.state === "failed") return box.replaceChildren(h("h2", {}, "LaTeX"), h("p", {}, s.error), h("div", {class: "acts"}, again));
  if (s.state !== "ready") return;
  const checks = [i.compiled ? `Compiled: ${plural(i.pages, "page")}, the original has ${i.original_pages}. ${(i.words * 100).toFixed(1)}% of its words are in the result.` : i.engine ? "It did not compile. See report.txt." : `LaTeX is not installed on this computer, so it was not compiled. Overleaf can open the zip. ${(i.words * 100).toFixed(1)}% of the words are in the files.`,
    i.equations && `${plural(i.equations, "displayed equation")} kept as ${i.equations === 1 ? "a picture" : "pictures"}.`, i.tables && `${i.tables - i.table_pictures} of ${plural(i.tables, "table")} rebuilt as LaTeX, the others are pictures.`, i.references && `${plural(i.references, "reference")} included.`, "Compare it with the original before you use it."];
  box.replaceChildren(h("h2", {}, "LaTeX"), h("ul", {class: "near"}, checks.filter(Boolean).map(t => h("li", {}, t))), h("div", {class: "acts"}, h("a", {class: "btn main", href: "latex/" + p.id, download: ""}, "Download the zip"), again));
}
async function referencesView(o) {
  header("references");
  let L; try { L = await links(); } catch { return main.replaceChildren(empty("The references could not be loaded", "Build the library again, then reload this page.")); }
  const by = w => w.by.filter(i => byId.has(i)), missing = L.works.filter(w => !w.in && w.t && by(w).length > 1).sort((a, b) => by(b).length - by(a).length || (b.year || 0) - (a.year || 0)), inside = L.works.filter(w => w.in && byId.has(w.in) && by(w).length).sort((a, b) => by(b).length - by(a).length);
  const row = w => h("article", {class: "hit"}, h("h2", {}, w.in ? docLink(w.in) : w.t), h("p", {class: "where"}, [w.a, w.year].filter(Boolean).join(", "), !w.in && [w.a || w.year ? ". " : "", out(w, w.doi || w.arxiv ? "Find it" : "Search for it")]),
    h("details", {}, h("summary", {}, `Cited by ${plural(by(w).length, "document")} here`), h("ul", {class: "near"}, by(w).map(i => h("li", {}, docLink(i))))));
  const list = o.show === "inside" ? inside : missing, holder = h("div"), more = paged(list, row, holder, 40);
  main.replaceChildren(h("div", {class: "tools"}, select("Show", o.show, [["", `Often cited, not in your folder (${missing.length})`], ["inside", `In your folder and cited here (${inside.length})`]], v => location.replace(route("references", {show: v})))),
    list.length ? holder : empty("Nothing to show yet", "Works appear here when two documents of your folder cite them. Add more papers to see them."), more);
}
async function compareView(o) {
  header("compare");
  const ids = (o.ids || "").split(",").filter(i => byId.has(i)).slice(0, 4), ps = ids.map(i => byId.get(i));
  let L = {refs: {}, works: []}; try { L = await links(); } catch { /* the rest can still be shown */ }
  const go = a => location.replace(route("compare", {ids: a.join(",")}));
  const set = p => new Set((L.refs[p.id] || []).map(x => x[1]).filter(i => i >= 0)), sets = ps.map(set), common = ps.length > 1 ? L.works.filter((w, i) => sets.filter(s => s.has(i)).length > 1) : [];
  const line = (name, f) => { const v = ps.map(f); return v.some(Boolean) && h("tr", {}, h("th", {scope: "row"}, name), v.map(x => h("td", {}, x || "–"))); };
  const pick = select("Add a document", "", [["", "Add a document"], ...LIB.papers.filter(p => !ids.includes(p.id)).map(p => [p.id, p.title.slice(0, 70)])], v => v && go([...ids, v]));
  main.replaceChildren(h("div", {class: "tools"}, ps.length < 4 && pick), ps.length ? h("div", {class: "cells"}, h("table", {class: "compare"}, h("thead", {}, h("tr", {}, h("td", {}), ps.map(p => h("th", {scope: "col"}, docLink(p.id), h("button", {class: "link", onclick: () => go(ids.filter(i => i !== p.id))}, "Remove"))))),
    h("tbody", {}, line("Authors", p => by({...p, venue: "", year: ""})), line("Year", p => p.year), line("Kind", p => p.kind), line("Subject", p => p.subject), TOPICS.groups.map(g => line(g.name, p => (TOPICS.of[p.id]?.[g.name] || []).join(", "))),
      line("Length", p => plural(p.pages.length, "page")), line("Figures, tables", p => `${p.items.filter(i => i.kind === "figure").length}, ${p.items.filter(i => i.kind === "table").length}`), line("References", p => (L.refs[p.id] || []).length || ""), line("Summary", p => (p.abstract || "").slice(0, 420) + (p.abstract?.length > 420 ? "…" : "")),
      line("Main figure", p => { const f = lead(p); return f && h("a", {href: item(p, f)}, h("img", {src: files(p) + f.file, alt: label(f), loading: "lazy"})); })))) : empty("Choose the documents to compare", "Pick up to four. Their details, topics and shared references appear side by side."),
    common.length > 0 && h("section", {class: "sheet"}, h("h2", {}, plural(common.length, "shared reference")), h("ul", {class: "near"}, common.map(w => h("li", {}, w.in && byId.has(w.in) ? docLink(w.in) : w.t || "Without a title", w.year ? `, ${w.year}` : "")))),
    ps.length > 1 && !common.length && h("p", {class: "note"}, "They share no reference that could be recognised."));
}
function topicsView(o) {
  header("topics");
  const years = [...new Set(LIB.papers.map(p => p.year).filter(Boolean))].sort(), a = Math.max(years[0] || 0, (years[years.length - 1] || 0) - 11), span = years.length ? Array.from({length: years[years.length - 1] - a + 1}, (_, i) => a + i) : [];
  const group = g => { const top = Math.max(...g.labels.map(x => x[1])), hit = t => LIB.papers.filter(p => (TOPICS.of[p.id]?.[g.name] || []).includes(t));
    const per = g.labels.map(([t]) => { const n = new Map(); hit(t).forEach(p => n.set(p.year, (n.get(p.year) || 0) + 1)); return span.map(y => n.get(y) || 0); }), high = Math.max(1, ...per.flat());
    return h("section", {class: "sheet"}, h("h2", {}, g.name), h("ul", {class: "bars"}, g.labels.map(([t, n], k) => h("li", {}, h("a", {href: route("", {topic: t})}, t), h("span", {class: "bar1"}, h("i", {style: {width: 100 * n / top + "%"}}), h("b", {}, n)),
      span.length > 1 && h("span", {class: "years", role: "img", "aria-label": `Per year: ${span.map((y, i) => per[k][i] ? `${y}: ${per[k][i]}` : "").filter(Boolean).join(", ")}`, title: span.map((y, i) => per[k][i] ? `${y}: ${per[k][i]}` : "").filter(Boolean).join(", ")}, per[k].map(v => h("i", {style: {height: v ? 15 + 85 * v / high + "%" : "2px"}})))))),
      span.length > 1 && h("p", {class: "note"}, `The small columns show ${span[0]} to ${span[span.length - 1]}.`)); };
  const send = async d => { const r = await fetch("api/topics", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)}); const v = await r.json(); if (!r.ok) throw v.error; TOPICS = v.topics; return v; };
  const act = (d, done) => send(d).then(() => { toast(done); topicsView(o); }, e => toast(typeof e === "string" ? e : "Not saved: the library server is not running."));
  const open = TOPICS.packs.find(p => p.file === o.pack), fresh = o.pack === "new";
  const box = h("textarea", {rows: 18, spellcheck: "false", "aria-label": "Text of the pack"}); box.value = open ? open.text : "# My topics\n\n## Theme\nFirst topic: a word, another word, un mot en français\nSecond topic: some other words\n";
  const edit = (open || fresh) && h("form", {class: "edit sheet", onsubmit: e => { e.preventDefault(); send({file: open ? open.file : "", text: box.value}).then(v => { toast("Saved. The labels are up to date."); location.hash = route("topics", {pack: v.file}); topicsView({pack: v.file}); }, x => err.textContent = typeof x === "string" ? x : "Not saved: the library server is not running."); }},
    h("h2", {}, open ? open.name : "New pack"), h("p", {class: "note"}, "Write one label on each line, then a colon and the words that show it. A document gets the label when one of these words is in its title or summary, or often enough in its text. A line “Only for: Course, Slides” limits the pack to some kinds."), box, h("p", {class: "bad", role: "alert"}));
  const err = edit && edit.lastChild; if (edit) edit.append(h("div", {class: "acts"}, h("button", {class: "btn main"}, "Save pack"), h("a", {class: "btn", href: route("topics")}, "Close"), open?.mine && h("button", {class: "btn", type: "button", onclick: () => { if (confirm(`Remove your version of “${open.name}”?`)) { act({file: open.file, remove: true}, "Removed"); location.hash = route("topics"); } }}, "Remove")));
  main.replaceChildren(edit || "", TOPICS.groups.length ? h("div", {class: "pair"}, TOPICS.groups.map(group)) : empty("No topic found yet", "The packs below look for certain words. Edit one, or write your own for your subject."),
    SAVE && h("section", {class: "sheet"}, h("h2", {}, "Topic packs"), h("ul", {class: "packs"}, TOPICS.packs.map(p => h("li", {}, h("label", {}, h("input", {type: "checkbox", checked: p.on, onchange: e => act({file: p.file, on: e.target.checked}, e.target.checked ? "Pack switched on" : "Pack switched off")}), " ", p.name, p.mine && " (yours)"), h("a", {href: route("topics", {pack: p.file})}, "Edit"), p.error && h("p", {class: "bad"}, p.error)))),
      h("div", {class: "acts"}, h("a", {class: "btn", href: route("topics", {pack: "new"})}, "Write a new pack"))));
}
function editor(p) {
  const f = (name, value, tag = "input", extra = {}) => { const e = h(tag, {name, ...extra}); e.value = value ?? ""; return e; };
  const list = v => v.split(/[,;\n]/).map(s => s.trim()).filter(Boolean), o = ORIGINAL.get(p.id);
  const status = h("select", {name: "status"}, h("option", {value: ""}, "Not set"), Object.entries(STATUS).map(([v, t]) => h("option", {value: v, selected: p.status === v}, t)));
  const form = h("form", {class: "edit", onsubmit: async e => {
    e.preventDefault(); const d = Object.fromEntries(new FormData(form)), a = list(d.authors), k = list(d.keywords), y = parseInt(d.year) || null;
    const ok = await save(p, {title: d.title.trim() === o.title ? null : d.title.trim(), authors: a.join() === o.authors.join() ? null : a, year: y === o.year ? null : y,
      keywords: k.join() === o.keywords.join() ? null : k, subject: d.subject === o.subject ? null : d.subject, kind: d.kind === o.kind ? null : d.kind, tags: list(d.tags), until: d.until, status: d.status, note: d.note.trim()});
    if (ok) { toast(SAVE ? "Details saved" : "Saved in this browser only"); paperView(p.id); }
  }},
    h("label", {}, "Title", f("title", p.title, "textarea", {rows: 2, required: true})), h("label", {}, "Authors, separated by commas", f("authors", p.authors.join(", "), "textarea", {rows: 2})),
    h("label", {}, "Subject", f("subject", p.subject, "input", {list: "subjects", required: true}), h("datalist", {id: "subjects"}, [...new Set(LIB.papers.map(x => x.subject))].sort().map(v => h("option", {value: v})))),
    h("label", {}, "Kind", f("kind", p.kind, "input", {list: "kinds", required: true}), h("datalist", {id: "kinds"}, ["Research paper", "Book", "Course", "Exercises and exams", "Slides", "Administrative", "Data", "Code", "Picture", "Web page", "Archive", "Email", "Document"].map(v => h("option", {value: v})))),
    h("label", {}, "Year", f("year", p.year, "input", {inputmode: "numeric"})), h("label", {}, "Keywords, separated by commas", f("keywords", p.keywords.join(", "))),
    h("label", {}, "Your tags, separated by commas", f("tags", p.tags.join(", "))), h("label", {}, "Reading status", status), h("label", {}, "Your own deadline", f("until", p.until, "input", {type: "date"})), h("label", {}, "Your note", f("note", p.note_mine, "textarea", {rows: 4})),
    h("div", {class: "acts"}, h("button", {class: "btn main"}, "Save details")));
  return h("section", {class: "sheet"}, h("h2", {}, "Edit details"), form);
}
/* Where a word sits inside a printed line: the line position is known, the
   word position is estimated from the width of the letters. */
const pen = document.createElement("canvas").getContext("2d");
function wordBoxes(line, terms) {
  const [x0, y0, x1, y1, t] = line; pen.font = "20px 'Times New Roman',Times,serif";
  const k = (x1 - x0) / (pen.measureText(t).width || 1), out = [];
  for (const m of t.matchAll(/[\p{L}\p{N}\p{M}]+/gu)) if (isHit(m[0], terms)) {
    const a = x0 + pen.measureText(t.slice(0, m.index)).width * k; out.push([a - 1, y0 - 1, a + pen.measureText(m[0]).width * k + 1, y1 + 1]);
  }
  return out;
}
/* The whole book in one window, from this page on. */
function readOn(p, n, o = {}) {
  Reader.open({id: p.id, title: p.title, pages: p.pages, sections: p.sections, items: p.items, doubt: p.doubt, work: Work.forReader(p, {byId, said: toast, done: () => { ORIGINAL.get(p.id).items = p.items; index = null; }}), still: !SAVE, rtl: /[\u0590-\u08ff]/.test(p.title), page: k => k !== p.page && visit(p, k), shut: k => { if (k !== n || !location.hash.startsWith("#/read/")) { if (location.hash.startsWith("#/read/")) location.hash = route(`read/${p.id}/${k}`, {q: o.q}); else show(); } }}, n);
}
/* Where you stopped, kept quietly. */
function visit(p, n) {
  const change = {last: new Date().toISOString(), page: n}; user[p.id] = {...(user[p.id] || {}), ...change}; p.last = change.last; p.page = n;
  if (SAVE) fetch("api/user", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id: p.id, change})}).catch(() => {}); else try { localStorage.setItem("papershelf", JSON.stringify(user)); } catch { /* not kept */ }
}
async function readView(id, n, o) {
  const p = byId.get(id); header("read", o.q); n = Math.max(1, parseInt(n) || 1);
  if (!p || n > p.pages.length) return main.replaceChildren(empty("This page is not in the library", "The paper may have been removed from the folder."));
  const [w, ht] = p.pages[n - 1], box = (b, c) => h("i", {class: c || null, style: {left: b[0] / w * 100 + "%", top: b[1] / ht * 100 + "%", width: (b[2] - b[0]) / w * 100 + "%", height: (b[3] - b[1]) / ht * 100 + "%"}});
  const page = h("div", {class: "page", style: {aspectRatio: `${w} / ${ht}`}}, h("img", {src: `${files(p)}pages/${n}.webp`, alt: `Page ${n} of ${p.title}`, onerror: e => e.target.replaceWith(h("p", {style: {padding: "1rem", color: "#12262c"}}, "This page can only be shown when the library is open with “papershelf serve”."))}));
  const turn = d => n + d >= 1 && n + d <= p.pages.length ? h("a", {class: "btn", href: route(`read/${id}/${n + d}`, {q: o.q}), "aria-label": d < 0 ? "Previous page" : "Next page"}, d < 0 ? "‹" : "›") : h("span", {class: "btn", style: {opacity: .35}, "aria-hidden": "true"}, d < 0 ? "‹" : "›");
  const act = h("div", {class: "acts", style: {margin: 0}}, SAVE && !p.private && h("button", {class: "btn", onclick: () => cutOut(p, n)}, "Cut out a piece"), window.More?.aloud(p, n)); visit(p, n);
  main.replaceChildren(h("div", {class: "reader"}, h("div", {class: "head"}, h("h1", {}, h("a", {href: route("paper/" + id), style: {color: "inherit"}}, p.title)),
    h("div", {class: "turn"}, turn(-1), h("span", {}, `${n} of ${p.pages.length}`), turn(1), h("button", {class: "btn main", onclick: () => readOn(p, n, o)}, "Read the book"))), act, h("div", {class: "scroll"}, page)));
  const kind = (o.m || "")[0], i = parseInt((o.m || "").slice(1)); let first = null;
  if (kind === "i" && p.items[i]?.page === n) {
    page.append(first = box(p.items[i].box, "box"));
    act.append(h("button", {class: "btn", onclick: () => bench(p, p.items[i])}, `Open ${label(p.items[i])}`));
  }
  if (o.q) {
    const mine = location.hash;
    let all; try { all = await textOf(id); } catch { return; }
    if (location.hash !== mine) return;
    const {terms} = parse(o.q);
    all.forEach((t, k) => {
      if (t.p !== n) return;
      if (kind === "t" && k === i) {
        let run = []; const put = () => { if (run.length) { const b = [Math.min(...run.map(l => l[0])) - 9, run[0][1], Math.max(...run.map(l => l[2])), Math.max(...run.map(l => l[3]))], e = box(b, "frame"); page.append(e); first ||= e; run = []; } };
        for (const l of t.l) { const last = run[run.length - 1]; if (last && (l[1] < last[1] - 20 || l[1] - last[3] > 40)) put(); run.push(l); } put();
        act.append(h("button", {class: "btn", onclick: () => copy(`${body({kind: "text", body: t.l.map(l => l[4]).join(" ")})}\n(${p.title}, page ${n})`, "Passage copied")}, "Copy this passage"));
      }
      for (const l of t.l) for (const b of wordBoxes(l, terms)) page.append(box(b));
    });
  }
  if (first) requestAnimationFrame(() => { const r = first.getBoundingClientRect(); scrollTo(0, scrollY + r.top - 190); });
}

/* ---------- new files ---------- */
let state = null, sending = "";
function progress() {
  const t = sending || (state?.busy ? state.total ? `Reading ${state.done} of ${state.total}: ${state.file}` : "New files found" : state?.error || "");
  if (!t && window.waitsForPlug?.($("#work"), state?.waiting)) return;
  $("#work").textContent = t; $("#work").hidden = !t;
}
const given = (text, name) => { const at = text.indexOf(`window.${name}=`) + name.length + 8, end = text.indexOf(";window.", at); return JSON.parse(text.slice(at, end < 0 ? undefined : end)); };      // one of the values in data/user.js, whatever stands after it
async function reload() {
  const old = new Set(EVERY.map(p => p.id));      // the other versions of a document too, or they are called new every time
  const [a, b] = await Promise.all(["data/library.js", "data/user.js"].map(u => fetch(u, {cache: "no-store"}).then(r => r.text())));
  const lib = JSON.parse(a.slice(a.indexOf("=") + 1, -1)); user = given(b, "USER"); window.FIXED = given(b, "FIXED");
  try { const t = await (await fetch("data/topics.js", {cache: "no-store"})).text(); TOPICS = JSON.parse(t.slice(t.indexOf("=") + 1, -1)); } catch { /* keep the old ones */ }
  try { const t = await (await fetch("data/exercises.js", {cache: "no-store"})).text(); window.EXERCISES = JSON.parse(t.slice(t.indexOf("=") + 1, -1)); } catch { /* keep the old ones */ }
  window.LIBRARY = lib; window.USER = user; try { const t = await (await fetch("data/facts.js", {cache: "no-store"})).text(); window.FACTS = JSON.parse(t.slice(t.indexOf("=") + 1, -1)); } catch { /* keep the old ones */ } Bench.update(window.EXERCISES || Bench.data, user);
  LINKS = null; useLibrary(lib); const fresh = LIB.papers.filter(p => !old.has(p.id));
  const again = new Set(Object.entries(lib.now || {}).filter(([a]) => old.has(a)).map(([, b]) => b)); for (const p of fresh.filter(p => again.has(p.id))) if (fresh.length < 4) toast(`Read again: ${p.title.slice(0, 60)}`);
  fresh.splice(0, fresh.length, ...fresh.filter(p => !again.has(p.id))); if (fresh.length) toast(fresh.length === 1 ? `Added: ${fresh[0].title.slice(0, 60)}, in ${fresh[0].subject}` : `${fresh.length} documents added`);
  const on = location.hash.match(/^#\/(\w+)/)?.[1], at = document.activeElement, typing = main.contains(at) && at.matches("textarea, input:not([type=checkbox], [type=radio], [type=range])");      // a page where someone works is not drawn again under the hands
  if (!typing && !main.querySelector("form.edit") && !/^#\/(read|cards|versus|theatre|steps|sheet\/|remake|form|phone|care|power|logos|templates|reminders|calendar|recall|legal|about|research|mail|writing|minds|code|spirit)/.test(location.hash)) { const y = scrollY; here = null; show(); scrollTo(0, y); } else header(["sheet", "phone", "care", "power", "templates", "reminders", "recall", "legal", "spirit", "research", "mail", "writing", "code"].includes(on) ? on : on === "calendar" ? "reminders" : "paper");
}
let shown_ = null, took_ = 0, last_ = 0;      // the version of the lists on this page, how long it took to load them, and when that was
async function poll() {
  try {
    const s = await (await fetch("api/state")).json(); state = s; window.Works?.news(s); window.Door?.news(s.phone); window.Home?.news(s);
    if (shown_ == null) shown_ = s.version;
    else if (s.version !== shown_ && !(s.busy && performance.now() - last_ < Math.max(5000, 30 * took_))) { const t = performance.now(); shown_ = s.version; await reload(); last_ = performance.now(); took_ = last_ - t; }      // while many files come in, a large library is not loaded again for each of them
  } catch { state = {busy: false, error: "The library server has stopped. Start it again to add or save."}; }
  progress(); setTimeout(poll, state.busy ? 1200 : document.hidden ? 15000 : 3500);
}
async function send(files) {
  const ok = [...files]; let bad = 0;
  for (const [i, f] of ok.entries()) {
    sending = `Adding ${i + 1} of ${ok.length}: ${f.name}`; progress();
    try { const r = await fetch("api/add", {method: "POST", headers: {"Content-Type": "application/x-papershelf", "X-Name": encodeURIComponent(f.name)}, body: f}); if (!r.ok) { bad++; toast((await r.json()).error); } } catch { bad++; }
  }
  sending = ""; progress(); if (bad) toast(`${plural(bad, "file")} could not be added`);
}
if (ADD) {
  $("#file").onchange = e => { send(e.target.files); e.target.value = ""; };
  addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) e.preventDefault(); });
  addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); send(e.dataTransfer.files); } });
  poll();
}

/* ---------- routing ---------- */
let here = null;
function show(e) {
  const from = here, last = e?.oldURL?.includes("#") ? "#" + e.oldURL.split("#")[1] : from, to = Stay.arrive(last === "#" ? "" : last, location.hash), came = from == null || Stay.at(last) !== Stay.at(to);
  if (from != null && last !== to) Stay.keep(last, scrollY);
  if (to !== location.hash) history.replaceState(history.state, "", to);      // the page as it was left: its filters and its search
  here = location.hash;
  const was = location.hash.match(/^#\/(\w+)\/([0-9a-f]{12})\b/), today = was && !byId.has(was[2]) && LIB.now?.[was[2]]; if (today) { history.replaceState(history.state, "", location.hash.replace(was[2], today)); here = location.hash; }      // the file was saved again: the same book under its new number
  const [path, qs] = (location.hash.slice(2) || "").split("?"), o = Object.fromEntries(new URLSearchParams(qs)), a = path.split("/");
  document.title = (byId.get(a[1])?.title || LIB.name || "Papershelf").slice(0, 90);
  scrollTo(0, 0); window.More?.hush();
  const done = window.Views?.[a[0]] ? Views[a[0]](a, o) : a[0] === "figures" ? galleryView("figure", o) : a[0] === "tables" ? galleryView("table", o) : a[0] === "equations" ? galleryView("equation", o) : a[0] === "search" ? searchView(o)
    : a[0] === "references" ? referencesView(o) : a[0] === "compare" ? compareView(o) : a[0] === "topics" ? topicsView(o) : a[0] === "found" ? foundView() : a[0] === "paper" ? paperView(a[1]) : a[0] === "read" ? readView(a[1], a[2], o) : papersView(o);
  if (a[0] !== "read" && (back || came && Stay.list(path))) { const h = here; Promise.resolve(done).then(() => Stay.down(h)); }
  back = false;
}
let back = false;
if (window.NOTE) $("#foot").append(...window.NOTE.split(/(https?:\/\/[^\s]+[^\s.,)])/).map((t, i) => i % 2 ? h("a", {href: t, target: "_blank", rel: "noopener"}, t.replace(/^https?:\/\//, "")) : t));
addEventListener("popstate", () => { back = true; });
addEventListener("hashchange", show);
document.addEventListener("bench", e => { if (e.detail.type === "bound") toast("The new book will appear in a moment"); });
addEventListener("keydown", e => {
  if (e.target.matches("input,textarea,select") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === "/") { e.preventDefault(); $("#q").focus(); }
  const t = {ArrowLeft: "Previous page", ArrowRight: "Next page"}[e.key];
  if (t) $(`a[aria-label="${t}"]`)?.click();
});
window.App = {change: save, h, main, shot, paged, route, header, plural, docLink, empty, files, toast, select, links, textOf, save: SAVE, home: () => papersView({}), get lib() { return LIB; }, get byId() { return byId; }, start: show};
})();
