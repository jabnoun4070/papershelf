/* Keeps the last faults of the pages for the report, and says what the reader should know: a damaged file that was mended, a new version. */
"use strict";
(() => {
/* A part of the page that did not arrive leaves it half dead. Then the page is asked for once more, at most twice in a minute. */
let leaving = false; addEventListener("beforeunload", () => { leaving = true; }); addEventListener("error", e => { if (leaving || e.target?.tagName !== "SCRIPT" || !e.target.src?.startsWith(location.origin)) return; try { const t = Date.now(), l = (JSON.parse(sessionStorage.getItem("papershelf-lost")) || []).filter(x => t - x < 60000); if (l.length < 2) { sessionStorage.setItem("papershelf-lost", JSON.stringify([...l, t])); location.reload(); } } catch { /* storage is off */ } }, true);
const KEY = "papershelf-faults", load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch { return []; } };
const sent = new Set();
const add = (kind, say, at) => { try { const l = load().filter(x => x.say !== say || x.at !== at); l.push({kind, say, at}); localStorage.setItem(KEY, JSON.stringify(l.slice(-12))); if (window.CAN_SAVE && !/ResizeObserver/.test(say) && !sent.has(say + at) && sent.size < 8) { sent.add(say + at); fetch("api/care", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({do: "fault", kind, say, at})}).catch(() => {}); } } catch { /* storage is off */ } };
const where = s => (String(s || "").match(/[\w-]+\.(?:js|mjs|html)(?:\?[^:\s)]*)?:\d+:\d+/) || [""])[0].replace(/\?[^:]*/, "");
addEventListener("error", e => { if (e.message) add(e.error?.name || "Error", e.message.replace(/^Uncaught (\w+: )?/, "").slice(0, 200), where(e.error?.stack) || where(`${e.filename}:${e.lineno}:${e.colno}`)); });
addEventListener("unhandledrejection", e => { if (e.reason instanceof Error && e.reason.name !== "AbortError") add(e.reason.name, e.reason.message.slice(0, 200), where(e.reason.stack)); });
window.Faults = {list: load, clear: () => { try { localStorage.removeItem(KEY); } catch { /* storage is off */ } }};

/* On the battery, long reading waits for the plug. The reader can say no. */
window.waitsForPlug = (el, n) => {
  if (!n) { delete el.dataset.waits; return false; } if (el.dataset.waits === String(n) && !el.hidden && el.querySelector("button")) return true; el.dataset.waits = n; const b = document.createElement("button"); b.textContent = "Read now"; b.className = "link"; b.onclick = () => { b.disabled = true; fetch("api/power", {method: "POST", headers: {"Content-Type": "application/json"}, body: '{"do":"now"}'}).catch(() => { b.disabled = false; }); };
  el.replaceChildren(`${n} new ${n === 1 ? "file waits" : "files wait"} for the plug, to spare the battery. `, b); el.hidden = false; return true;
};

function bar(text, link, hide) {
  const b = document.createElement("div"), a = document.createElement("a"), x = document.createElement("button"); b.className = "tellbar"; b.setAttribute("role", "status");
  a.href = "list.html#/care"; a.textContent = link; x.textContent = "Close"; x.onclick = () => { b.remove(); hide?.(); }; a.onclick = () => b.remove(); b.append(text + " ", a, x); document.body.append(b);
}
addEventListener("load", async () => {
  if (!window.CAN_SAVE || location.hash.startsWith("#/care")) return; let d; try { const r = await fetch("api/care", {cache: "no-store"}); if (!r.ok) return; d = await r.json(); } catch { return; }
  const u = d.update, last = d.told.at(-1), once = (k, v) => { try { if (localStorage.getItem(k) === v) return false; } catch { return true; } return () => { try { localStorage.setItem(k, v); } catch { /* storage is off */ } }; }; let f;
  if (last) bar(last.say, "See");
  else if (u.result && (!u.result.ok || !window.Guide)) bar(u.result.ok ? `Papershelf is now version ${u.result.version}.` : `Version ${u.result.version} was not installed. ${u.result.why}`, "See", () => fetch("api/care", {method: "POST", headers: {"Content-Type": "application/json"}, body: '{"do":"read"}'}).catch(() => {}));
  else if (u.found && u.can && (f = once("papershelf-known", u.found.version))) bar(`Version ${u.found.version} is out.`, "Update", f);
});
})();
