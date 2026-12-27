/* Safety and updates: the copies of what the reader wrote, new versions, and the report of a problem. */
"use strict";
(() => {
const A = window.App, { h, main, route, header, toast, plural } = A;
const send = async (url, body, type) => { let r; try { r = await fetch(url, body === undefined ? {cache: "no-store"} : {method: "POST", headers: {"Content-Type": type || "application/json"}, body: type ? body : JSON.stringify(body)}); } catch { throw "The library server is not answering. Start it again."; } const d = await r.json().catch(() => ({})); if (!r.ok) throw d.error || "It could not be done."; return d; };
const care = b => send("api/care", b), why = e => typeof e === "string" ? e : "It could not be done.", mb = n => n < 1e6 ? `${Math.max(1, Math.round(n / 1e3))} KB` : `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)} MB`;
const when = r => { const d = new Date(r.at * 1000), t = d.toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"}), n = new Date(); return `${d.toDateString() === n.toDateString() ? "Today" : d.toLocaleDateString("en-GB", {weekday: "long", day: "numeric", month: "long"})}, ${t}`; };
const KIND = {day: "", yours: "Made by you", before: "Made before a change"};
const sheet = (...k) => h("section", {class: "sheet"}, k), wait = ms => new Promise(ok => setTimeout(ok, ms));
let S = null;

function copies() {
  const rows = S.copies, say = h("p", {class: "bad", role: "alert"}), first = rows[0];
  const now = h("button", {class: "btn main", onclick: async () => { now.disabled = true; try { S = await care({do: "copy"}); toast("The copy is made"); draw(); } catch (e) { say.textContent = why(e); now.disabled = false; } }}, "Make a copy now");
  const back = r => { const box = h("div", {class: "sure"}, h("p", {}, "Your notes, tags, corrections, sheets and shelves become as they were then. What you have now is copied first, and sheets made later stay."), h("div", {class: "acts"}, h("button", {class: "btn main", onclick: async e => { e.target.disabled = true; try { await care({do: "restore", name: r.name}); try { sessionStorage.setItem("papershelf-say", "Everything is back as it was in that copy"); } catch { /* storage is off */ } location.reload(); } catch (x) { say.textContent = why(x); e.target.disabled = false; } }}, "Take this copy back"), h("button", {class: "btn", onclick: () => box.remove()}, "Cancel"))); return box; };
  const line = r => { const li = h("li", {}, h("span", {}, when(r), h("small", {}, [KIND[r.kind], mb(r.size)].filter(Boolean).join(", "))), h("span", {class: "two"}, h("button", {class: "link", onclick: () => { main.querySelectorAll(".sure").forEach(x => x.remove()); li.after(back(r)); }}, "Take back"), h("a", {class: "link", href: "copies/" + encodeURIComponent(r.name), download: r.name}, "Save a copy elsewhere"))); return li; };
  return sheet(h("h2", {}, "Your own work"), h("p", {class: "prose"}, "Your notes, tags, corrections, exercise sheets, rebuilt pages and shelves cannot be read again from your files, so they are copied on every day you change something. The files in your folders are not in these copies: Spells, Keep safe makes a backup of them."),
    h("p", {}, first ? ["Last copy: ", h("b", {}, when(first).replace(/^Today/, "today"))] : "No copy yet. The first one is made a minute after you change something."), h("div", {class: "acts"}, now), say,
    rows.length > 0 && h("ul", {class: "own"}, rows.slice(0, 5).map(line)), rows.length > 5 && h("details", {}, h("summary", {}, `${plural(rows.length - 5, "older copy", "older copies")}`), h("ul", {class: "own"}, rows.slice(5).map(line))));
}

function updates() {
  const u = S.update, say = h("p", {class: "bad", role: "alert"}), box = h("div", {}), fail = e => { say.textContent = why(e); draw.busy = false; };
  const again = async () => { S = await send("api/care"); draw(); };
  const run = async (b, fn) => { b.disabled = true; say.textContent = ""; try { await fn(); } catch (e) { fail(e); b.disabled = false; } };
  const apply = async () => {
    const r = await care({do: "apply"}); box.replaceChildren(h("p", {role: "status"}, h("b", {}, "Papershelf closes and opens again. "), "Keep this window open, it comes back by itself.")); draw.busy = true;
    for (let n = 0; n < 260; n++) { await wait(1000); let w; try { w = await (await fetch("api/where", {cache: "no-store"})).json(); } catch { continue; } if (w.version === r.version || n > 6) { const s = await send("api/care").catch(() => null); if (s?.update.result) { location.reload(); return; } } }
    fail("Papershelf did not come back. Start it from its icon."); };
  const fetchIt = async b => { await care({do: "fetch"}); const bar = h("progress", {max: 1}); b.replaceWith(bar); for (;;) { await wait(400); const w = await send("api/work"); if (w.total) { bar.max = w.total; bar.value = w.done; } if (!w.busy) { if (!w.ok) throw w.say; break; } } await apply(); };
  const pick = h("input", {type: "file", accept: ".zip", hidden: true, onchange: async e => { const f = e.target.files[0]; e.target.value = ""; if (!f) return; say.textContent = ""; try { S.update = (await send("api/update", f, "application/x-papershelf")).update; draw(); } catch (x) { fail(x); } }});
  const look = h("button", {class: "btn", onclick: () => run(look, async () => { S = await care({do: "look"}); draw(); if (!S.update.found) toast("You have the newest version"); })}, "Look for a new version");
  const file = u.can && h("button", {class: "btn", onclick: () => pick.click()}, "Update from a file"), r = u.result;
  if (u.ready) { const go = h("button", {class: "btn main", onclick: () => run(go, apply)}, `Change to ${u.ready.version}`); box.append(h("p", {}, `Version ${u.ready.version} is ready, ${mb(u.ready.size)}. Take update files only from someone you trust: they change the program.`), h("div", {class: "acts"}, go)); }
  else if (u.found) { const small = u.found.small, go = small && u.can && h("button", {class: "btn main", onclick: () => run(go, () => fetchIt(go))}, `Update to ${u.found.version}, ${mb(small.size)}`);
    box.append(h("p", {}, h("b", {}, `Version ${u.found.version} is out.`)), u.found.notes ? h("p", {class: "prose notes"}, u.found.notes) : "", h("div", {class: "acts"}, go || h("a", {class: "btn main", href: u.page, target: "_blank", rel: "noopener"}, u.can ? "Get the new installer" : "See it on GitHub"))); }
  return sheet(h("h2", {}, "Version"), h("p", {}, "You have ", h("b", {}, `Papershelf ${u.version}`), u.looked && !u.found ? `, the newest one on ${new Date(u.looked * 1000).toLocaleDateString("en-GB", {day: "numeric", month: "long"})}.` : "."),
    r && h("p", {class: r.ok ? "good" : "bad"}, r.ok ? `The change from ${r.before} to ${r.version} went well.` : `Version ${r.version} was not installed. ${r.why}`), box,
    h("p", {class: "prose"}, u.can ? "An update brings only the program, a few MB. Your notes are copied before it. If the new version does not start, the one you have comes back by itself." : "This Papershelf was not put here by its installer, so it is updated the way it was installed."),
    h("div", {class: "acts"}, look, file, pick), u.can && h("label", {class: "wtick"}, h("input", {type: "checkbox", checked: u.weekly, onchange: async e => { try { S = await care({do: "weekly", on: e.target.checked}); } catch (x) { fail(x); } }}), " Look once a week by itself. Only the public page of the project is asked, and nothing about you is sent."), say);
}

function page() {
  const c = document.createElement("canvas"), g = c.getContext("webgl2"), i = g?.getExtension("WEBGL_debug_renderer_info"); let set = ""; try { const w = localStorage.getItem("papershelf-graphics") || "auto", l = JSON.parse(localStorage.getItem("papershelf-grade") || "null"), D = ["rich", "balanced", "light", "lightest"]; set = w === "auto" ? `automatic: ${l ? D[l.grade] || l.grade : "not opened yet"}${l?.pinch < 1 ? `, at ${Math.round(l.pinch * 100)}% size` : ""}` : `chosen: ${D[+w] || w}`; } catch { /* storage is off */ }
  const r = {gpu: g ? g.getParameter(i ? i.UNMASKED_RENDERER_WEBGL : g.RENDERER) : "no 3D graphics", screen: `${screen.width} x ${screen.height}, ${devicePixelRatio} pixels for one`, agent: navigator.userAgent, drawn: set, errors: window.Faults?.list() || []}; g?.getExtension("WEBGL_lose_context")?.loseContext(); return r;
}
function problem() {
  const out = h("div", {}), told = h("textarea", {rows: 3, id: "what", placeholder: "For example: I pressed Read on a book and the page stayed white"}), say = h("p", {class: "bad", role: "alert"});
  const go = h("button", {class: "btn", onclick: async () => { go.disabled = true; try { const {text} = await care({do: "report", page: page()}), all = () => (told.value.trim() ? `What happened: ${told.value.trim()}\n\n` : "") + text, pre = h("pre", {class: "cmd rep", tabindex: "0"}, all()); told.oninput = () => { pre.textContent = all(); };
    out.replaceChildren(pre, h("div", {class: "acts"}, h("button", {class: "btn main", onclick: () => navigator.clipboard.writeText(all()).then(() => toast("Copied"), () => toast("The browser blocked copying. Save it instead."))}, "Copy"), h("button", {class: "btn", onclick: () => window.Work.save(all(), "papershelf-report.txt")}, "Save as a file"))); } catch (e) { say.textContent = why(e); } go.disabled = false; }}, "Show the report");
  return sheet(h("h2", {}, "Report a problem"), h("p", {class: "prose"}, "The report says how the app and this computer are, and which lines of the program failed. It holds no file name, folder, title, note or search. You see all of it first, and nothing is sent: you copy it or save it, and give it to whoever helps you."),
    h("label", {class: "what", for: "what"}, "What happened, in your words"), told, h("div", {class: "acts"}, go), say, out);
}
function draw() {
  const t = S.told; main.replaceChildren(h("h1", {}, "Safety and updates"), t.length > 0 && sheet(h("h2", {}, "Something was mended"), h("ul", {class: "own"}, t.map(x => h("li", {}, h("span", {}, x.say, h("small", {}, x.on))))), h("div", {class: "acts"}, h("button", {class: "btn", onclick: async () => { S = await care({do: "read"}); draw(); }}, "Understood"))), copies(), updates(), problem());
}
async function view() {
  header("care"); if (!A.save) return main.replaceChildren(sheet(h("h1", {}, "Safety and updates"), h("p", {class: "prose"}, "In the full app, this page keeps copies of your notes, updates Papershelf and writes a report when something goes wrong.")));
  try { S = await send("api/care"); } catch (e) { return main.replaceChildren(h("p", {class: "note"}, why(e))); }
  draw(); let s = ""; try { s = sessionStorage.getItem("papershelf-say"); sessionStorage.removeItem("papershelf-say"); } catch { /* storage is off */ } if (s) toast(s); if (S.update.result) care({do: "read"}).catch(() => {});
}
Object.assign(window.Views ||= {}, {care: view});
if (A.save) document.querySelector("#foot").prepend(h("p", {}, h("a", {href: route("care")}, "Safety and updates")));
})();
if (/^#\/care/.test(location.hash)) window.App.start();
