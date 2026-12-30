/* Where am I, and the way back. The window of the app has no arrows of a browser, so they stand here: Back, On, the name of this place, the last places, and what can be done here. */
"use strict";
(() => {
const A = window.App; if (!A) return; const {h, main} = A, S = A.save, KEY = "papershelf-trail";
const SECTION = {people: "Inside them", "": "Documents", paper: "Documents", read: "Documents", remake: "Documents", family: "Documents", versus: "Documents", figures: "Inside them", logos: "Inside them", tables: "Inside them", equations: "Inside them", references: "Inside them", topics: "Inside them", found: "Inside them", files: "Files", quick: "Quick tasks", writing: "Writing", templates: "Writing", sheet: "Writing", figure: "Writing", research: "Research", code: "Code", mail: "Mail", calendar: "Calendar", reminders: "Reminders", recall: "Explore", explore: "Explore", time: "Explore", map: "Explore", galaxy: "Explore", city: "Explore", colours: "Explore", album: "Explore", ghosts: "Explore", play: "Explore", today: "Today", settings: "Settings", minds: "Settings", pictures: "Settings", ready: "Settings", care: "Settings", power: "Settings", together: "Settings", spirit: "Settings", about: "Settings", legal: "Settings", help: "Help", search: "Search"};
const HOME = {Documents: "", "Inside them": "figures", Files: "files", "Quick tasks": "quick", Writing: "writing", Research: "research", Code: "code", Mail: "mail", Calendar: "calendar", Reminders: "reminders", Explore: "explore", Today: "today", Settings: "settings", Help: "help", Search: "search"};
let T = {l: [], at: -1}, cards = null; try { T = JSON.parse(sessionStorage.getItem(KEY)) || T; } catch { /* a new window has no way behind it */ }
const keep = () => { try { sessionStorage.setItem(KEY, JSON.stringify(T)); } catch { /* only for this page then */ } };
const place = hash => { const p = (hash || "").replace(/^#\/?/, "").split("?")[0].split("/"), s = SECTION[p[0]] || "Documents"; return {p, s}; };
const bar = h("nav", {id: "trail", "aria-label": "Where you are"}); document.querySelector("#top").after(bar);
const step = n => { const to = T.at + n; if (to < 0 || to >= T.l.length) return; if (n === -1) { T.go = to; keep(); history.back(); } else if (n === 1) { T.go = to; keep(); history.forward(); } else { T.go = to; keep(); location.hash = T.l[to].h || "#/"; } };
/* The name of this place: the heading of the page, or its section. */
const name = () => { const e = main.querySelector("h1"), t = e && e.innerText.trim(); return t && t.length > 1 ? t.replace(/\s+/g, " ").slice(0, 70) : ""; };
function draw() {
  const now = T.l[T.at], {s, p} = place(location.hash), t = now?.t || "", home = HOME[s] ?? "", top = p.join("/") === home && !location.hash.includes("?"), before = T.l[T.at - 1], after = T.l[T.at + 1], own = x => h("bdi", {class: x.own ? "notr" : null}, x.t || place(x.h).s);
  const last = [...new Map(T.l.slice(0, T.at).reverse().map(x => [x.h, x])).values()].filter(x => x.h !== location.hash).slice(0, 8);
  bar.replaceChildren(h("button", {class: "back", disabled: !before, title: "Alt and ←", onclick: () => step(-1)}, h("span", {}, "Back"), before && h("span", {class: "to"}, " ", own(before))),
    after && h("button", {class: "on1", title: "Alt and →", "aria-label": "On again", onclick: () => step(1)}, "›"),
    h("span", {class: "here"}, top ? h("b", {}, s) : [h("a", {href: "#/" + home}, s), t && t !== s && [h("span", {class: "sep", "aria-hidden": "true"}, "›"), h("b", {class: now.own ? "notr" : null}, t)]]),
    last.length > 1 && h("details", {class: "last"}, h("summary", {}, "Last places"), h("ul", {}, last.map(x => h("li", {}, h("a", {href: x.h || "#/"}, own(x)))))),
    S && h("button", {class: "what", onclick: what}, "What can I do here?"));
}
async function what() {
  const {p} = place(location.hash); try { cards ||= await (await fetch("guide/cards.json")).json(); } catch { cards = []; }
  const root = {remake: "quick", paper: "find", read: "find", sheet: "sheet", figure: "figure", figures: "figures", tables: "quick", equations: "figures"}[p[0]] || p[0], fits = cards.filter(c => c.go && c.go.split(/[?/]/)[0] === root || root === "find" && c.id === "find-anything" || p[0] === "remake" && ["rebuild-a-page", "check-beside-the-photo"].includes(c.id)), l = document.documentElement.lang, some = [...new Set(fits)].slice(0, 6);
  const d = h("dialog", {class: "whatbox", "aria-label": "What can I do here?"}, h("div", {class: "pagehead"}, h("h2", {}, "What can I do here?"), h("button", {class: "btn", onclick: () => d.close()}, "Close")), some.length ? some.map((c, i) => h("details", {open: i === 0 || null}, h("summary", {class: l === "en" || !l ? "notr" : "notr"}, l === "fr" || l === "ar" ? c[l].split(/[.:]/)[0] : c.name), l === "fr" || l === "ar" ? h("p", {class: "notr", dir: "auto"}, c[l]) : h("ol", {class: "notr"}, c.parts.Steps.map(s => h("li", {}, s.replace(/[*`]/g, "")))))) : h("p", {}, "Ask Warqa in your own words, or look at the help."), h("div", {class: "acts"}, h("a", {class: "btn", href: "#/help", onclick: () => d.close()}, "Help"), h("a", {class: "btn", href: "guide/guide.pdf", target: "_blank", rel: "noopener"}, "The guide, as a PDF"), window.Spirit && h("button", {class: "btn", onclick: () => { d.close(); Spirit.open(); }}, "Ask Warqa")));
  document.body.append(d); d.addEventListener("close", () => d.remove()); d.addEventListener("click", e => { if (e.target === d) d.close(); }); d.showModal();
}
/* After each change of the address: one step back, one step on, or a new place. */
function moved() {
  const x = location.hash; if (T.go != null && T.l[T.go]?.h === x) T.at = T.go; else if (T.l[T.at]?.h === x) { /* the same page again */ } else if (T.l[T.at - 1]?.h === x && T.pop) T.at--; else if (T.l[T.at + 1]?.h === x && T.pop) T.at++; else { T.l = [...T.l.slice(0, T.at + 1), {h: x, t: ""}].slice(-60); T.at = T.l.length - 1; }
  delete T.go; delete T.pop; const n = T.at; keep(); draw();
  for (const ms of [250, 900, 2200]) setTimeout(() => { if (T.at !== n || location.hash !== x) return; const t = name(), e = main.querySelector("h1"); if (t && T.l[n] && T.l[n].t !== t) { T.l[n].t = t; T.l[n].own = !!(e.classList.contains("notr") || e.querySelector(".notr") || ["paper", "read", "remake", "family", "versus"].includes(place(x).p[0])); keep(); draw(); } }, ms);
}
addEventListener("popstate", () => { T.pop = true; }); addEventListener("hashchange", () => setTimeout(moved)); moved();
window.Trail = {back: () => step(-1), list: () => T};
})();
