/* Ways to see files, as in a file explorer: icons of three sizes, a list, details, cards. And a look at a file without opening it. */
"use strict";
window.Looks = (() => {
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n.startsWith("on") ? e.addEventListener(n.slice(2), v) : n === "style" && typeof v === "object" ? Object.assign(e.style, v) : e.setAttribute(n, v === true ? "" : v); e.append(...k.flat(3).filter(x => x != null && x !== false && x !== "")); return e; };
const WAYS = {huge: ["Very large icons", "M4 4h16v16H4z"], large: ["Large icons", "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"], middle: ["Medium icons", "M4 4h4v4H4zM10 4h4v4h-4zM16 4h4v4h-4zM4 10h4v4H4zM10 10h4v4h-4zM16 10h4v4h-4zM4 16h4v4H4zM10 16h4v4h-4zM16 16h4v4h-4z"], list: ["List", "M4 6h2M4 12h2M4 18h2M9 6h4M9 12h4M9 18h4M15 6h1M15 12h1M15 18h1M18 6h3M18 12h3M18 18h3"], details: ["Details", "M4 6h2M4 12h2M4 18h2M9 6h11M9 12h11M9 18h11"], cards: ["Contents", "M4 4h5v7H4zM12 5h8M12 9h8M4 13h5v7H4zM12 14h8M12 18h8"]};
const load = k => { try { return localStorage.getItem("papershelf-look-" + k) || ""; } catch { return ""; } }, save = (k, v) => { try { localStorage.setItem("papershelf-look-" + k, v); } catch { /* not kept */ } };
const icon = d => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("class", "ic"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", d); s.append(p); return s; };
/* The buttons that change the view. where: the page that remembers its own. */
function bar(where, first, change, ways = Object.keys(WAYS)) {
  const now = way(where, first), box = h("div", {class: "looks", role: "group", "aria-label": "View"}, ways.map(w => h("button", {type: "button", title: WAYS[w][0], "aria-label": WAYS[w][0], "aria-pressed": String(w === now), onclick: () => { save(where, w); change(w); }}, icon(WAYS[w][1])))); return box;
}
const way = (where, first) => WAYS[load(where)] ? load(where) : first;
/* Ctrl and the wheel make the icons larger or smaller, as in Windows. */
function zoom(box, where, first, change) { box.addEventListener("wheel", e => { if (!e.ctrlKey) return; e.preventDefault(); const l = ["list", "middle", "large", "huge"], n = Math.max(0, l.indexOf(way(where, first))), m = Math.min(3, Math.max(0, n + (e.deltaY < 0 ? 1 : -1))); if (m !== n) { save(where, l[m]); change(l[m]); } }, {passive: false}); return box; }

/* ---------- pictures ---------- */
const PIC = /\.(jpe?g|png|gif|bmp|webp|tiff?|heic|heif|ico|jfif|pdf)$/i, HUE = {pdf: "#c2412d", document: "#2f6fbd", sheet: "#1d7f4e", slides: "#c9701d", picture: "#8a4fb3", video: "#7a3b52", sound: "#8a6d10", code: "#4b5d66", archive: "#8d6e4a", program: "#5b6470"}, enc = encodeURIComponent;
const ext = n => (/\.([a-z0-9]{1,5})$/i.exec(n || "") || ["", ""])[1].toUpperCase();
const sheet = (r, big) => h("span", {class: "ficon" + (big ? " big" : ""), style: {"--c": HUE[r.kind] || "#6b7a80"}, "aria-hidden": "true"}, h("b", {}, ext(r.name) || "?"));
/* r: {name, kind, path, book, private} */
function face(r, side = 320) {
  if (r.private) return h("span", {class: "ficon", style: {"--c": "#6b5b75"}, "aria-hidden": "true"}, window.Icons ? Icons.of("lock", 26) : h("b", {}, "…"));
  const src = r.book && side < 400 ? `papers/${r.book}/cover.webp` : r.book && !PIC.test(r.name) ? `papers/${r.book}/pages/1.webp` : r.path && PIC.test(r.name) ? `api/look-at?side=${side}&path=${enc(r.path)}` : r.book ? `papers/${r.book}/pages/1.webp` : "";
  if (!src) return sheet(r); const i = h("img", {src, alt: "", loading: side < 400 ? "lazy" : null, draggable: "false"}); i.onerror = () => i.replaceWith(sheet(r)); return i;
}

/* ---------- a look at one file ---------- */
const size = n => n == null ? "" : n < 1000 ? `${n} B` : n < 1e6 ? `${(n / 1e3).toFixed(0)} KB` : n < 1e9 ? `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} MB` : `${(n / 1e9).toFixed(1)} GB`, own = (t, c) => h("span", {class: "notr" + (c ? " " + c : ""), dir: "auto"}, t);
const memo = new Map();
async function inside(r) { if (!r.path) return {}; if (!memo.has(r.path)) { if (memo.size > 80) memo.clear(); memo.set(r.path, fetch("api/look-at?path=" + enc(r.path)).then(x => x.ok ? x.json() : {}).catch(() => ({}))); } return memo.get(r.path); }
const words = d => d.text ? h("pre", {class: "notr", dir: "auto"}, d.text) : d.rows?.length ? h("table", {class: "notr"}, h("tbody", {}, d.rows.map((x, n) => h("tr", {}, x.map(c => h(n ? "td" : "th", {dir: "auto"}, c)))))) : d.names ? h("div", {}, h("ul", {class: "notr"}, d.names.map(n => h("li", {}, n))), d.n > d.names.length && h("p", {class: "note"}, `${d.n} files inside`)) : null;
const facts = r => h("p", {class: "note"}, [r.what, r.pages > 1 && `${r.pages} pages`, size(r.size), r.time && new Date(r.time * 1000).toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric"})].filter(Boolean).map((x, n) => [n > 0 && ", ", h("span", {}, x)]));
async function fill(box, r, page) {
  const top = r.title && r.title !== r.name ? [own(r.title, "gt"), own(r.name, "gn")] : [own(r.name, "gt")], text = r.about && h("p", {class: "ga notr", dir: "auto"}, r.about);
  if (r.private) return box.replaceChildren(face(r), ...top, h("p", {class: "note"}, "This looks like a private paper, so it is not shown here."), facts(r));
  const pic = r.book && page ? h("img", {src: `papers/${r.book}/pages/${page}.webp`, alt: `Page ${page}`}) : r.book || PIC.test(r.name) ? face(r, 1000) : null; if (pic) pic.classList.add("gpic");
  box.replaceChildren(...[pic, ...top, facts(r), text].filter(Boolean)); if (!pic) { const d = words(await inside(r)); if (d && box.isConnected) box.prepend(h("div", {class: "gwords"}, d)); else if (!d) box.prepend(sheet(r, true)); }
}
/* It appears beside the file under the mouse after a moment, and goes with it. */
let tip = null, wait = 0, over = null; const off = () => { clearTimeout(wait); tip?.remove(); tip = null; over = null; };
function hover(e, get) {
  if (!matchMedia("(hover:hover)").matches) return e;
  e.addEventListener("pointerenter", v => { if (v.pointerType === "touch" || document.querySelector("#gpane")) return; clearTimeout(wait); over = e; wait = setTimeout(async () => { if (over !== e || !e.isConnected || v.buttons) return; tip?.remove(); const box = tip = h("div", {class: "gtip", role: "presentation"}); document.body.append(box); const r = e.getBoundingClientRect(), W = innerWidth, H = innerHeight, put = () => { if (box !== tip) return; const w = box.offsetWidth, t = box.offsetHeight, x = Math.min(Math.max(8, mx + 22 + w < W ? mx + 22 : mx - w - 18), W - w - 8); box.style.left = x + "px"; box.style.top = Math.min(Math.max(8, r.top + r.height / 2 - t / 2), Math.max(8, H - t - 8)) + "px"; box.classList.add("on"); }; await fill(box, get()); put(); box.querySelector("img")?.addEventListener("load", put); }, 420); });
  e.addEventListener("pointerleave", off); e.addEventListener("pointerdown", off); return e;
}
let mx = 0; addEventListener("pointermove", e => { mx = e.clientX; }, {passive: true}); addEventListener("scroll", off, {passive: true, capture: true}); addEventListener("hashchange", () => { off(); shut(); }); addEventListener("keydown", e => { if (e.key === "Escape") { off(); if (!document.querySelector("dialog[open]")) shut(); } });
/* The same at the side of the page, to stay: with its pages, and what can be done with it. */
let pane = null, at = null; const shut = () => { pane?.remove(); pane = null; at = null; document.body.classList.remove("withpane"); };
function show(r, acts = []) {
  off(); if (!pane) { pane = h("aside", {id: "gpane", "aria-label": "Preview"}); document.body.append(pane); document.body.classList.add("withpane"); } at = {r, page: 1};
  const box = h("div", {class: "gbox"}), turn = h("div", {class: "gturn"}), go = n => { at.page = n; draw(); }, draw = () => { fill(box, r, r.book && r.pages > 1 ? at.page : 0); turn.replaceChildren(...(r.book && r.pages > 1 && !r.private ? [h("button", {class: "btn", type: "button", disabled: at.page < 2, "aria-label": "The page before", onclick: () => go(at.page - 1)}, "‹"), h("span", {}, `Page ${at.page} of ${r.pages}`), h("button", {class: "btn", type: "button", disabled: at.page >= r.pages, "aria-label": "The next page", onclick: () => go(at.page + 1)}, "›")] : [])); };
  pane.replaceChildren(h("header", {}, h("b", {}, "Preview"), h("button", {class: "link", type: "button", onclick: shut}, "Close")), turn, box, h("div", {class: "gacts"}, acts)); draw(); pane.scrollTop = 0;
}
return {WAYS, bar, way, zoom, face, hover, show, shut, off, get open() { return !!pane; }};
})();
