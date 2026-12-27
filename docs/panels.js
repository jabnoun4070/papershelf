/* Floating panels: any page of the library in a small window of its own, over the shelves or beside another page. Two of them side by side make a split view. */
"use strict";
window.Panels = (() => {
if (window.DATA) return null;
const INSIDE = new URLSearchParams(location.search).has("panel"), deep = !!document.getElementById("scene"), KEY = "papershelf-panels", MOST = 4;
if (INSIDE) {                                         /* this page is itself in a panel */
  document.documentElement.classList.add("inpanel"); if (new URLSearchParams(location.search).get("panel") === "wood") document.documentElement.classList.add("parchment");
  const say = () => parent.postMessage({panel: "at", hash: location.hash, title: document.title}, location.origin); addEventListener("hashchange", () => setTimeout(say, 60)); addEventListener("load", say);
  addEventListener("keydown", e => { if (e.key === "Escape" && !e.defaultPrevented && !document.querySelector("dialog[open],#magic,#wq,.rd")) parent.postMessage({panel: "shut"}, location.origin); });
  document.addEventListener("click", e => { const a = e.target.closest?.("a[href]"); if (a && /index\.html/.test(a.getAttribute("href"))) { e.preventDefault(); parent.postMessage({panel: "shut"}, location.origin); } }, true);
  return {inside: true, open: r => { location.hash = "/" + r; }};
}
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n.startsWith("on") ? e.addEventListener(n.slice(2), v) : e.setAttribute(n, v === true ? "" : v); e.append(...k.flat().filter(x => x != null && x !== false)); return e; };
const all = []; let top = 60;
const kept = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const lift = p => { p.el.style.zIndex = ++top; all.forEach(q => q.el.classList.toggle("front", q === p)); };
const fit = p => { const s = p.el.style, w = p.el.offsetWidth, t = p.el.offsetHeight; s.left = Math.max(8 - w + 120, Math.min(innerWidth - 120, parseFloat(s.left) || 0)) + "px"; s.top = Math.max(4, Math.min(innerHeight - 52, parseFloat(s.top) || 0)) + "px"; if (w > innerWidth) s.width = innerWidth - 12 + "px"; if (t > innerHeight) s.height = innerHeight - 12 + "px"; };
function keep(p) { const d = kept(); d[p.kind] = [p.el.offsetLeft / innerWidth, p.el.offsetTop / innerHeight, p.el.offsetWidth, p.el.offsetHeight].map(x => +x.toFixed(3)); try { localStorage.setItem(KEY, JSON.stringify(d)); } catch { /* not kept */ } }
function shut(p) { const i = all.indexOf(p); if (i < 0) return; all.splice(i, 1); p.el.remove(); document.body.classList.toggle("haspanels", all.length > 0); p.from?.focus?.({preventScroll: true}); dispatchEvent(new Event("panels")); }
/* route: what comes after #/ in the plain pages. */
function open(route, title, icon, from) {
  if (innerWidth < 720) { location.href = `list.html#/${route}`; return null; }
  const kind = route.split(/[/?]/)[0] || "books", same = all.find(p => p.kind === kind);
  if (same) { same.frame.contentWindow.location.hash = "/" + route; lift(same); return same; }
  if (all.length >= MOST) shut(all[0]);
  const old = kept()[kind], W = Math.min(innerWidth - 40, old?.[2] || 760), H = Math.min(innerHeight - 40, old?.[3] || Math.max(420, innerHeight * .8)), n = all.length;
  const frame = h("iframe", {src: `list.html?panel=${deep ? "wood" : "1"}#/${route}`, title: title || "Papershelf"}), name = h("b", {}, title || ""), p = {kind, frame, from: from || document.activeElement};
  const bar = h("header", {}, window.Icons && Icons.of(icon || "book", 20), name, h("span", {class: "pspace"}), h("button", {title: "Side by side", "aria-label": "Side by side", onclick: () => tile(p)}, Icons.of("tile", 18)), h("a", {title: "Open the whole page", "aria-label": "Open the whole page", href: "#", onclick: e => { e.preventDefault(); location.href = "list.html" + frame.contentWindow.location.hash; if (!deep) shut(p); }}, Icons.of("full", 18)), h("button", {title: "Close", "aria-label": "Close", onclick: () => shut(p)}, Icons.of("close", 18)));
  p.el = h("section", {class: "panel" + (deep ? " wood" : ""), role: "dialog", "aria-label": title || "Papershelf", style: `width:${W}px;height:${H}px;left:${old ? old[0] * innerWidth : Math.max(20, (innerWidth - W) / 2 + n * 34)}px;top:${old ? old[1] * innerHeight : Math.max(16, (innerHeight - H) / 2 + n * 28)}px`}, bar, frame, h("i", {class: "pgrip", "aria-hidden": "true"}));
  p.name = name; document.body.append(p.el); all.push(p); document.body.classList.add("haspanels"); fit(p); lift(p); dispatchEvent(new Event("panels"));
  const drag = (e, grip) => { if (e.button || e.target.closest("button,a")) return; e.preventDefault(); lift(p); const x = e.clientX, y = e.clientY, l = p.el.offsetLeft, t = p.el.offsetTop, w = p.el.offsetWidth, k = p.el.offsetHeight; document.body.classList.add("dragging");
    const move = v => { const dx = v.clientX - x, dy = v.clientY - y; if (grip) { p.el.style.width = Math.max(340, w + dx) + "px"; p.el.style.height = Math.max(240, k + dy) + "px"; } else { p.el.style.left = l + dx + "px"; p.el.style.top = Math.max(0, t + dy) + "px"; } }, up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); document.body.classList.remove("dragging"); fit(p); keep(p); }; addEventListener("pointermove", move); addEventListener("pointerup", up); };
  bar.addEventListener("pointerdown", e => drag(e)); p.el.lastChild.addEventListener("pointerdown", e => drag(e, true)); bar.addEventListener("dblclick", e => { if (!e.target.closest("button,a")) tile(p); }); p.el.addEventListener("pointerdown", () => lift(p));
  frame.addEventListener("load", () => { try { frame.contentWindow.addEventListener("pointerdown", () => lift(p)); frame.focus(); } catch { /* another page */ } }); return p;
}
/* This panel and the one before it, or the page behind it, share the window. */
function tile(p) {
  const others = all.filter(q => q !== p), q = others.at(-1), put = (r, x, w) => Object.assign(r.el.style, {left: x + "px", top: "6px", width: w + "px", height: innerHeight - 12 + "px"}), half = innerWidth / 2 - 9;
  if (q) { put(q, 6, half); put(p, innerWidth / 2 + 3, half); lift(q); } else put(p, innerWidth / 2 + 3, half); lift(p); all.forEach(keep);
}
addEventListener("message", e => { if (e.origin !== location.origin) return; const p = all.find(q => q.frame.contentWindow === e.source); if (!p) return; if (e.data?.panel === "shut") shut(p); if (e.data?.panel === "at") { const k = (e.data.hash || "").slice(2).split(/[/?]/)[0]; if (/^(read|paper)$/.test(k) && e.data.title) p.name.textContent = e.data.title; } if (e.data?.panel === "open") open(e.data.route, e.data.title, e.data.icon); if (e.data?.panel === "book") { dispatchEvent(new CustomEvent("bringbook", {detail: e.data.id})); } });
addEventListener("resize", () => all.forEach(fit));
return {inside: false, open, tile, shut: () => [...all].forEach(shut), get n() { return all.length; }};
})();
