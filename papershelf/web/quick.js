/* The small window: file names, words inside files and living shelves, all while you type. */
"use strict";
(() => {
const $ = i => document.getElementById(i), q = $("q"), out = $("out"), P = new Map(window.LIBRARY.papers.map(p => [p.id, p])), enc = encodeURIComponent;
const get = u => fetch(u, {cache: "no-store"}).then(r => r.ok ? r.json() : null).catch(() => null), post = (path, do_) => fetch("api/files", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({do: do_, path})}).then(r => r.json());
let n = 0, at = 0, rows = [], root = null;
const make = (t, ...k) => { const e = document.createElement(t); e.append(...k); return e; };
const full = p => /^([a-z]:|[\\/])/i.test(p.file) ? p.file : root + (root.includes("\\") ? "\\" + p.file.replaceAll("/", "\\") : "/" + p.file);
const gone = () => { window.close(); setTimeout(() => { q.value = ""; out.replaceChildren(); q.focus(); }, 200); };
async function go(r, e) { if (e?.shiftKey && r.id) return void window.open("list.html#/paper/" + r.id, "_blank"); const x = await post(r.path, e?.ctrlKey ? "show" : "open"); if (x.error) { $("foot").textContent = x.error; if (r.id) window.open("list.html#/paper/" + r.id, "_blank"); return; } gone(); }
function mark(i) { at = Math.max(0, Math.min(rows.length - 1, i)); rows.forEach((r, k) => r.e.setAttribute("aria-selected", k === at)); rows[at]?.e.scrollIntoView({block: "nearest"}); }
async function run() {
  const mine = ++n, t = q.value.trim(); if (!t) { rows = []; return out.replaceChildren(); } root ??= (await get("api/disk"))?.library[0] || ""; const names = get(`api/names?limit=9&q=${enc(t)}`); await new Promise(r => setTimeout(r, 60)); if (mine !== n) return;
  const [a, b, c] = await Promise.all([names, get("api/search?q=" + enc(t)), get("api/shelves?say=" + enc(t))]); if (mine !== n) return;
  const seen = new Set(), next = [], box = [], group = (title, list) => { list = list.filter(r => !seen.has(r.path) && seen.add(r.path)); if (!list.length) return; box.push(make("h2", title)); for (const r of list) { const x = make("bdi", r.name), e = make("button", make("b", x)); if (r.note) e.append(make("small", r.note)); e.className = "r"; e.setAttribute("role", "option"); e.onclick = v => go(r, v); e.onmousemove = () => at !== next.indexOf(r) && mark(next.indexOf(r)); r.e = e; next.push(r); box.push(e); } };
  const u = c?.rule || {}, hard = ["low", "high", "since", "until", "types", "lang", "folder"].some(k => u[k] != null) || !u.words && (u.sorts || u.kinds), book = (id, note) => { const p = P.get(id); return p && !p.inside && {id, name: p.title, path: full(p), note: note || p.file}; };
  if (hard && c.books.length) group(`Fits: ${u.chips.join(", ")}`, c.books.slice(0, 6).map(x => book(x.id, x.why)).filter(Boolean));
  const ids = [...new Map((b || []).filter(x => !x.some).map(x => [x.id, x])).values()].slice(0, 8), inside = ids.map(x => book(x.id, x.mean ? "By meaning: " + (x.why.map(w => w.join(" is ")).join(", ") || x.body.slice(0, 120)) : x.kind === "text" ? `Page ${x.page}: ${x.body.slice(0, 140)}` : "")).filter(Boolean);
  group("File names", (a?.rows || []).map(r => ({id: r.id, name: r.name, path: r.dir.replace(/[\\/]$/, "") + (r.dir.includes("\\") ? "\\" : "/") + r.name, note: r.dir}))); group("Inside files", inside);
  out.replaceChildren(...(box.length ? box : [make("h2", "Nothing found. Try fewer words.")])); rows = next; mark(0);
}
/* The second side of the window: tasks for a file. */
let side = "find", ready = false;
async function turn(to, files) {
  side = to; for (const k of ["find", "do"]) { $(k).hidden = k !== to; $("t" + k).setAttribute("aria-selected", k === to); }
  if (to === "find") return q.focus(); if (!ready) { ready = true; await Quick.mount($("do"), files || []); } else if (files) Quick.put(files); $("do").querySelector("button")?.focus({preventScroll: true});
}
$("tfind").onclick = () => turn("find"); $("tdo").onclick = () => turn("do");
async function withIt(r) { try { await turn("do", await Quick.point([r.path])); } catch (e) { $("foot").textContent = typeof e === "string" ? e : "It could not be done."; turn("find"); } }
const m = /^#do=([0-9a-f,]*)$/.exec(location.hash); if (m) Quick.take(m[1].split(",").filter(Boolean)).then(f => turn("do", f), () => turn("do"));
q.addEventListener("input", run); addEventListener("keydown", e => { if (side === "do") { if (e.key === "Escape" && !e.target.matches("input")) gone(); return; } if (e.key === "Tab" && !e.shiftKey && e.target === q && !q.value) { e.preventDefault(); return void turn("do"); } if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "d" && rows[at]) { e.preventDefault(); return void withIt(rows[at]); } if (e.key === "ArrowDown") { e.preventDefault(); mark(at + 1); } else if (e.key === "ArrowUp") { e.preventDefault(); mark(at - 1); } else if (e.key === "Enter" && rows[at]) { e.preventDefault(); go(rows[at], e); } else if (e.key === "Escape") { q.value ? (q.value = "", run()) : gone(); } });
if (!m) q.focus();
})();
