/* Everything that is at work now, in one small box: what it is, how far it is, and a button to stop it. */
"use strict";
(() => {
if (location.protocol === "file:") return;
const el = (t, o = {}, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(o)) if (n.startsWith("on")) e[n] = v; else if (v != null && v !== false) e.setAttribute(n, v === true ? "" : v); e.append(...k.flat(3).filter(x => x || x === 0)); return e; };
const post = async b => { const r = await fetch("api/works", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)}), d = await r.json(); if (!r.ok) throw d.error; return d; };
let box = null, open = false, last = "", rows = [], left = []; const born = {};
const far = r => r.total > 0 && r.total < 1e5 ? `${r.done} / ${r.total}` : r.total ? `${Math.round(100 * r.done / r.total)}%` : "";
/* The rows of what runs. Used here, and by the page for updates. */
function list(l) {
  return el("ul", {class: "wrows"}, l.map(r => el("li", {}, el("p", {}, el("b", {}, r.what), r.about && [": ", el("bdi", {class: "notr"}, r.about)]), r.id === "old" && el("small", {}, r.paused ? "It waits for an hour, or until the computer is plugged in." : "Once only. New files come first, and what is done is kept."), r.waiting ? el("small", {class: "wwait"}, "It waits for its turn") : el("progress", r.total ? {max: r.total, value: r.done} : {}), el("div", {class: "wfoot"}, el("small", {class: "notr", dir: "ltr"}, far(r)), r.pause ? el("button", {class: "link", type: "button", onclick: async e => { e.target.disabled = true; try { news(await post({do: r.paused ? "go" : "stop", id: r.id})); } catch { e.target.disabled = false; } }}, r.paused ? "Go on" : "Pause") : r.ending ? el("small", {}, "It ends in a moment") : r.stop ? el("button", {class: "link", type: "button", onclick: async e => { e.target.disabled = true; try { news(await post({do: "stop", id: r.id})); } catch (x) { e.target.disabled = false; e.target.title = typeof x === "string" ? x : ""; } }}, "Stop") : ""))));
}
function news(s) {
  if (!Array.isArray(s?.rows || s?.works)) return;
  rows = (s.rows || s.works).filter(r => r.id !== "watch"); left = s.left || [];      // new files have their own line below
  // what the program does by itself is told only when it takes a while
  const t = Date.now(); for (const r of rows) born[r.id] ||= t; for (const k in born) if (!rows.some(r => r.id === k)) delete born[k]; rows = rows.filter(r => !r.own || t - born[r.id] > 6000 || open);
  const now = JSON.stringify([rows, left, open]); if (now === last) return; last = now;
  if (!rows.length && !left.length) { box?.remove(); box = null; open = false; return; }
  const mine = rows.filter(r => !r.own), alone = rows.filter(r => r.own), held = box?.contains(document.activeElement);
  if (!box) { box = el("div", {id: "works", role: "region", "aria-label": "At work now"}); document.body.append(box); }
  const head = el("button", {class: "whead", type: "button", "aria-expanded": String(open || !rows.length), onclick: () => { open = !open; last = ""; news({rows, left}); }}, rows.length > 0 && el("i", {class: "wspin" + (mine.length ? "" : " calm"), "aria-hidden": "true"}), el("span", {}, rows.length === 1 ? rows[0].what : mine.length === 1 ? mine[0].what : rows.length ? `${rows.length} things are running` : "Not finished"), rows.length > 1 && mine.length === 1 ? el("small", {class: "notr", dir: "ltr"}, `+${rows.length - 1}`) : rows.length === 1 && el("small", {class: "notr", dir: "ltr"}, far(rows[0])));
  box.replaceChildren(head, ...open && mine.length ? [list(mine)] : [], ...open && alone.length ? [el("p", {class: "walone"}, "By itself, in the background"), list(alone)] : [], ...left.length ? [el("div", {class: "wleft"}, el("p", {}, "This was cut short when Papershelf closed:"), el("ul", {}, left.map(r => el("li", {}, el("b", {}, r.what), r.about && [": ", el("bdi", {class: "notr"}, r.about)]))), el("p", {}, "What was done before is kept. Start it again when you like."), el("button", {class: "link", type: "button", onclick: async () => news(await post({do: "seen"}))}, "Got it"))] : []);
  box.classList.toggle("calm", !mine.length && !left.length && !open); if (held) head.focus();
}
window.Works = {news, list, now: async () => (await fetch("api/works", {cache: "no-store"})).json()};
})();
