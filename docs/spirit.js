/* Warqa, the spirit of the library. She is awake while somebody is here: she looks around, plays, speaks when there is something to say, and sleeps when nobody needs her for a while. */
"use strict";
(() => {
if (!window.CAN_SAVE || window.DATA || window.Panels?.inside) return;
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n.startsWith("on") ? e.addEventListener(n.slice(2), v) : n === "value" ? e.value = v : e.setAttribute(n, v === true ? "" : v); e.append(...k.flat(4).filter(x => x != null && x !== false && x !== "")); return e; };
const post = async (d, url = "api/spirit") => { let r; try { r = await fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)}); } catch { throw "The library server is not answering. Start it again."; } const v = await r.json().catch(() => ({})); if (!r.ok) throw v.error || "It could not be done."; return v; };
const deep = !!document.getElementById("scene"), KEY = "papershelf-spirit", kept = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } }, keep = o => { try { localStorage.setItem(KEY, JSON.stringify({...kept(), ...o})); } catch { /* only for this page */ } };
const size = n => n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : Math.round(n / 1e6) + " MB", why = e => typeof e === "string" ? e : "Something went wrong. Ask again.";
const link = (id, n) => `list.html#/${n ? `read/${id}/${n}` : `paper/${id}`}`, bookOf = id => (window.LIBRARY?.papers || []).find(p => p.id === id);

/* ---------- how she looks ---------- */
const BODY = `<svg viewBox="0 0 160 148" aria-hidden="true"><defs><linearGradient id="wg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fffaf0"/><stop offset=".62" stop-color="#f3e3ff"/><stop offset="1" stop-color="#c9b3ea"/></linearGradient><linearGradient id="wh" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6d4a93"/><stop offset="1" stop-color="#3c2a5e"/></linearGradient><linearGradient id="wp" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e2596a"/><stop offset="1" stop-color="#9c2a47"/></linearGradient></defs>
<g class="pillow"><path d="M26 112q-7-13 8-14 46-6 92 0 15 1 8 14 7 14-8 15-46 6-92 0-15-1-8-15Z" fill="url(#wp)"/><path d="M36 103q44-6 88 0" fill="none" stroke="#f7a3a8" stroke-width="2.4" stroke-linecap="round" opacity=".8"/><g fill="#f2c14e"><circle cx="27" cy="99" r="3.6"/><circle cx="133" cy="99" r="3.6"/><path d="m24 124-5 9 4-1 1 4 3-1 1-10ZM136 124l5 9-4-1-1 4-3-1-1-10Z"/></g></g>
<g class="sleep"><g class="breath"><path d="M50 98C48 78 66 66 88 68c24 2 42 12 44 26 1 6-6 8-14 8H60c-6 0-10 0-10-4Z" fill="url(#wg)"/><path d="M118 98c10-2 20-8 23-17 3 9-3 21-17 22Z" fill="#d9c6f2"/><path d="M84 72c12 6 18 16 18 28M100 72c10 6 16 14 18 26" fill="none" stroke="#bfa6e0" stroke-width="1.6" stroke-linecap="round"/></g>
<g transform="rotate(-9 52 80)"><path d="M29 84c-6-24 8-41 27-41 20 0 31 15 28 34 7 9 4 21-4 25-10-3-16-6-26-8-12 1-20-2-25-10Z" fill="url(#wh)"/><circle cx="51" cy="80" r="20.5" fill="#fff3e6"/><path d="M30 76c4-15 14-21 24-20 11 1 18 8 18 21-7-2-12-7-15-12-5 7-15 11-27 11Z" fill="url(#wh)"/><path d="M38 84q4.500 4 9 0M55 84q4.500 4 9 0" fill="none" stroke="#3c2a5e" stroke-width="2.200" stroke-linecap="round"/><circle cx="38" cy="90" r="3.400" fill="#f9b4b4" opacity=".75"/><circle cx="65" cy="90" r="3.400" fill="#f9b4b4" opacity=".75"/><path d="M49 92.500q2.500 1.600 5 0" fill="none" stroke="#a34b62" stroke-width="1.800" stroke-linecap="round"/><circle cx="60" cy="42" r="9" fill="url(#wh)"/><path d="M48 50 78 31c4-3 9-3 12-1-3 3-7 6-12 6L52 53Z" fill="#fff" stroke="#cbb8dc" stroke-width="1"/></g>
<path d="M58 97c7-5 15-5 20 0" fill="none" stroke="#fff3e6" stroke-width="7" stroke-linecap="round"/></g>
<g><text aria-hidden="true" class="z" x="86" y="52">z</text><text aria-hidden="true" class="z" x="92" y="48">z</text><text aria-hidden="true" class="z" x="98" y="45">z</text></g>
<g class="leaves"><g fill="#fffdf4" stroke="#cbb8dc"><path d="M74 6h13v17H74Z"/><path d="M132 92h13v17h-13Z"/><path d="M15 92h13v17H15Z"/></g><path d="M77 11h7M77 15h7M77 19h4M135 97h7M135 101h7M18 97h7M18 101h7" stroke="#8a6fb0" stroke-width="1.200"/></g>
<g class="up"><path d="M54 104C50 80 60 66 80 66s30 14 26 38c-2 7-10 3-14 7-4 4-8-3-12 0-4 3-8 3-11 0-5-4-13 0-15-7Z" fill="url(#wg)"/><path d="M59 84c-9 2-14 8-15 15M101 84c9 2 14 8 15 15" fill="none" stroke="#e8d8f7" stroke-width="6.500" stroke-linecap="round"/><circle cx="44" cy="100" r="3.600" fill="#fff3e6"/><circle cx="116" cy="100" r="3.600" fill="#fff3e6"/>
<path d="M52 52c-3-25 11-37 28-37s31 12 28 37c4 12 3 24-3 30-6-3-9-8-9-14H64c0 6-3 11-9 14-6-6-7-18-3-30Z" fill="url(#wh)"/><circle cx="80" cy="50" r="23" fill="#fff3e6"/><path d="M57 46c2-17 12-24 23-24s21 7 23 24c-9-2-15-7-18-13-5 8-15 13-28 13Z" fill="url(#wh)"/>
<g class="eyes"><ellipse cx="71" cy="53" rx="3.700" ry="4.700" fill="#3c2a5e"/><ellipse cx="90" cy="53" rx="3.700" ry="4.700" fill="#3c2a5e"/><circle cx="72.400" cy="51.200" r="1.300" fill="#fff"/><circle cx="91.400" cy="51.200" r="1.300" fill="#fff"/></g><g fill="#fff3e6"><rect class="lid" x="66" y="47.500" width="10" height="11"/><rect class="lid" x="85" y="47.500" width="10" height="11"/></g><circle cx="64" cy="60" r="3.600" fill="#f9b4b4" opacity=".75"/><circle cx="97" cy="60" r="3.600" fill="#f9b4b4" opacity=".75"/><ellipse class="mouth" cx="80.500" cy="62.500" rx="3" ry="1.500" fill="#a34b62"/><circle cx="80" cy="14" r="10" fill="url(#wh)"/><path d="M66 21 100 2c5-3 10-3 13-1-3 4-8 7-13 7L70 25Z" fill="#fff" stroke="#cbb8dc"/></g></svg>`;
const she = h("button", {id: "warqa", "aria-label": "Wake the spirit of the library", title: "Wake her"}); she.innerHTML = BODY; const seat = e => { const t = document.querySelector("#top"), bar = t && /sticky|fixed/.test(getComputedStyle(t).position) ? t.offsetHeight : 0; document.documentElement.style.setProperty("--bar", bar + "px"); if (e) { const high = deep && innerWidth < 1100; e.classList.toggle("high", high); e.classList.toggle("room", deep && !high); } return e; }; seat(she);
addEventListener("resize", () => { seat(she); seat(box); seat(bubble); });      // a window that is made wider later
const pose = s => { she.classList.toggle("on", s !== "sleep"); she.classList.toggle("think", s === "think"); she.classList.toggle("talk", s === "talk"); };
const eyes = she.querySelector(".eyes"); addEventListener("pointermove", e => { if (!she.classList.contains("on")) return; const r = she.getBoundingClientRect(), x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.height / 3, d = Math.hypot(x, y) || 1; eyes.setAttribute("transform", `translate(${x / d * Math.min(3, d / 60)} ${y / d * Math.min(2.4, d / 60)})`); }, {passive: true});

/* ---------- her words ---------- */
let S = null, box = null, log = null, input, past = [], busy = false, doze = 0, stop = null;
const state = async wide => S = await (await fetch("api/spirit" + (wide ? "?wide=1" : ""), {cache: "no-store"})).json();
const life = () => kept().life || "lively", QUIET = 12 * 60_000; let touched = Date.now(), tucked = false;      /* tucked: she was sent to sleep */
try { tucked = sessionStorage.getItem("papershelf-tucked") === "1"; } catch { /* then she is awake */ }
const tuck = on => { tucked = on; try { on ? sessionStorage.setItem("papershelf-tucked", "1") : sessionStorage.removeItem("papershelf-tucked"); } catch { /* only here */ } };
const rests = () => !box && !bubble && !busy && (tucked || life() === "calm" || Date.now() - touched > QUIET);
const settle = () => { clearTimeout(doze); if (box || busy || bubble) { if (!she.classList.contains("on")) pose("up"); } else pose(rests() ? "sleep" : "up"); };
const nap = () => { clearTimeout(doze); doze = setTimeout(settle, box ? 0 : life() === "calm" ? 60_000 : 400); };
for (const k of ["pointermove", "pointerdown", "keydown", "scroll"]) addEventListener(k, () => { const long = Date.now() - touched; touched = Date.now(); if (long > QUIET) { settle(); if (long > 45 * 60_000) setTimeout(() => quip("back"), 1500); } }, {passive: true, capture: true});
let small; const sub = t => { if (small) small.textContent = t; };
function here() { const m = location.hash.match(/^#\/(?:paper|read|remake|family|form)\/([0-9a-f]{12})/); if (m) return m[1]; const b = deep && window.library?.held; return b?.b?.id || b?.id || ""; }
const down = () => { const q = [...log.querySelectorAll(".me")].pop(), end = log.scrollHeight - log.clientHeight; log.scrollTop = q ? Math.min(end, q.offsetTop - log.offsetTop - 8) : end; };      // a long answer is read from its start
const OPEN = "papershelf-talk", stay = on => { try { on ? sessionStorage.setItem(OPEN, "1") : sessionStorage.removeItem(OPEN); } catch { /* only on this page */ } };
function close() { stay(false); Aide.hush(); if (log) spot = log.scrollTop; box?.remove(); box = null; she.setAttribute("aria-label", "Wake the spirit of the library"); she.focus({preventScroll: true}); if (!busy) nap(); }
const settings = () => { close(); unsay(); Aide.go("spirit"); };
she.addEventListener("contextmenu", e => { e.preventDefault(); settings(); });
let spot = 0, fresh = true;
async function open(say, still) {
  if (box) { if (say) ask(say); return; }
  try { await state(); } catch { return; } unsay(true); tuck(false); const first = !log;
  small = h("small", {}, S.ready ? S.state === "awake" ? "awake" : "half asleep" : "without a mind yet"); log ||= h("div", {class: "log", role: "log", "aria-live": "polite"}); input = h("textarea", {rows: 1, "aria-label": "What do you wish?", placeholder: "What do you wish?", dir: "auto"});
  const send = () => { const t = input.value.trim(); if (t && !busy) { input.value = ""; grow(); ask(t); } }, grow = () => { input.style.height = "auto"; input.style.height = Math.min(144, input.scrollHeight + 2) + "px"; }; input.addEventListener("input", grow); input.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Escape") return close(); if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  box = h("div", {id: "wq", role: "dialog", "aria-label": S.name, onkeydown: e => { if (e.key === "Escape") { e.stopPropagation(); close(); } }}, h("header", {role: "group"}, h("b", {}, S.name, small), h("button", {onclick: e => { Aide.keepVoice({on: !Aide.voice.on}); if (!Aide.voice.on) Aide.hush(); else if (!Aide.speak(T("Yes?"))) sub("no voice installed"); e.currentTarget.replaceChildren(Icons.of(Aide.voice.on ? "voice" : "mute", 18)); }, title: "Her voice", "aria-label": "Her voice on or off"}, Icons.of(Aide.voice.on ? "voice" : "mute", 18)), h("button", {onclick: settings, title: "Her settings: mind, keys, voice"}, "Settings"), h("button", {title: "Begin a new conversation. The old one is forgotten.", onclick: async () => { if (busy) stop?.abort(); await post({do: "clear"}).catch(() => 0); S.spoken = 0; past = []; log.replaceChildren(); greet(); input.focus(); }}, "New"), h("button", {onclick: async () => { await post({do: "sleep"}).catch(() => 0); tuck(true); close(); pose("sleep"); }}, "Sleep"), h("button", {onclick: close}, "Close")), log, h("form", {onsubmit: e => { e.preventDefault(); send(); }}, input, h("button", {}, "Ask")));
  document.body.append(seat(box)); pose("up"); she.setAttribute("aria-label", "Close"); clearTimeout(doze); stay(true); if (busy) pose("think");
  if (first) { if (await again() && !say) down(); else if (!say) greet(); } else { log.scrollTop = spot; if (!log.children.length) greet(); }
  if (say) return ask(say); if (!still && matchMedia("(hover:hover)").matches) input.focus({preventScroll: true});
}
function greet() {
  const id = here(), b = id && bookOf(id), can = b ? ["Sum up this book", "Suggest a name for this file"] : ["What do I have to do?", "I do not remember the name of a file", "What can you do?"], more = b ? ["Convert this to Word", "Send this to my phone"] : ["Find my last invoices", "Write a letter of recommendation"];
  log.append(h("div", {class: "she"}, h("p", {}, b ? `You are holding “${b.title.slice(0, 70)}”. What shall I do with it?` : past.length ? "Yes?" : "Here I am! Ask me anything: about your files, or just so. I find, read, write, remind, and I show you the way."), h("div", {class: "chips"}, [...can, ...more].map(t => h("button", {type: "button", onclick: () => ask(t)}, t)), h("button", {type: "button", onclick: () => { input.value = "Correct this text: "; input.focus(); }}, "Correct a text"), h("button", {type: "button", onclick: () => { input.value = window.T ? T("Write an email to") + " " : "Write an email to "; input.focus(); }}, "Write an email")), S.spoken > 0 && before())); fresh = false;
}
/* A text that she wrote: to look at, to copy, to go on with. She sends nothing. */
function letter(d) {
  const all = `mailto:${encodeURIComponent(d.addr || "").replace("%40", "@")}?subject=${encodeURIComponent(d.title)}`, full = `${all}&body=${encodeURIComponent(d.text.replace(/\n/g, "\r\n"))}`, long = full.length > 1900, web = d.box && `https://mail.google.com/mail/u/${encodeURIComponent(d.box)}/?view=cm&fs=1&to=${encodeURIComponent(d.addr || "")}&su=${encodeURIComponent(d.title)}`, webfull = web && `${web}&body=${encodeURIComponent(d.text)}`, far = web && webfull.length > 6000;
  const copy = () => navigator.clipboard?.writeText(d.text).then(() => { said.textContent = "The text is copied."; }, () => {}), said = h("p", {class: "soft", role: "status"}), tell = () => { copy(); said.textContent = "The text is long, so it is copied: paste it into the mail with Ctrl+V."; };
  return h("div", {class: "wrote"}, d.addr && h("p", {class: "soft"}, "To: ", h("bdi", {class: "notr"}, d.who ? `${d.who} <${d.addr}>` : d.addr)), d.title && h("b", {class: "notr", dir: "auto"}, d.title), h("div", {class: "ltext notr", dir: "auto"}, d.text),
    h("div", {}, h("button", {class: "do main", onclick: () => { Aide.go("writing/" + d.id); if (innerWidth < 1700) close(); }}, "Check and change it"), h("button", {class: "do", onclick: copy}, "Copy"), d.mail && web && h("a", {class: "do", href: far ? web : webfull, target: "_blank", rel: "noopener noreferrer", onclick: () => far && tell()}, "Open in Gmail"), d.mail && h("a", {class: "do", href: long ? all : full, onclick: () => long && tell()}, "Open in my mail program")), said);
}
/* The conversation of today comes back as it was: after the window was closed, and on another page. */
async function again() {
  if (!S.spoken) return false; let d; try { d = await post({do: "said"}); } catch { return false; } const since = new Date(Date.now() - 24 * 3600_000).toISOString().slice(0, 10), rows = d.rows.filter(r => r.at.slice(0, 10) >= since).slice(-24); if (!rows.length) return false;
  for (const r of rows) { if (!r.me) { log.append(h("p", {class: "me", dir: "auto"}, r.t)); past.push({t: r.t}); continue; }
    const see = (r.see || []).map(([id, title, page]) => ({id, title, page})), p = h("p", {class: "notr", dir: "auto"}, r.t.split(/(\[\d\])/).map(x => { const f = /^\[\d\]$/.test(x) && see[x[1] - 1]; return f ? h("sup", {}, h("a", {href: link(f.id, f.page), title: `${f.title}, page ${f.page}`}, x[1])) : /^\[\d\]$/.test(x) ? "" : x; }));
    log.append(h("div", {class: "she"}, p, r.draft && h("button", {class: "do", onclick: () => Aide.go("writing/" + r.draft)}, "Open the text again"))); past.push({t: r.t, me: true}); }
  log.append(h("p", {class: "soft since"}, "So far. Go on, or begin a new conversation with “New”.")); return true;
}
/* What was said before, kept on this computer. */
function before() {
  const box2 = h("details", {}, h("summary", {}, "What we said before")); box2.addEventListener("toggle", async () => {
    if (!box2.open || box2.children[1]) return; let d; try { d = await post({do: "said"}); } catch (e) { return box2.append(h("p", {class: "soft"}, why(e))); }
    box2.append(h("p", {class: "soft"}, "It stays on this computer, so any mind can go on from it."), d.gist && h("p", {class: "notr", dir: "auto"}, d.gist), h("ul", {class: "books was"}, d.rows.slice(-8).map(r => h("li", {class: r.me ? "" : "mine", dir: "auto"}, h("bdi", {class: "notr"}, r.t.slice(0, 160))))), h("button", {class: "do", onclick: async () => { await post({do: "clear"}); S.spoken = 0; box2.replaceWith(h("p", {class: "soft"}, "It is forgotten.")); }}, "Forget it"));
  }); return box2;
}
const words = t => t.split(/(\s+)/);
function diff(a, b) {                                  /* word by word, short texts only */
  const x = words(a), y = words(b), n = x.length, m = y.length; if (n * m > 4e6) return [b]; const L = Array.from({length: n + 1}, () => new Uint16Array(m + 1)); for (let i = n; i--;) for (let j = m; j--;) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = []; let i = 0, j = 0; while (i < n || j < m) { if (i < n && j < m && x[i] === y[j]) { out.push(x[i]); i++; j++; } else if (i < n && (j === m || L[i + 1][j] >= L[i][j + 1])) out.push(h("del", {}, x[i++])); else out.push(h("ins", {}, y[j++])); } return out;
}
/* A day that stands in a mail: into the calendar, or as a reminder. */
const hint = x => { const at = `${x.day}${x.time ? " " + x.time : ""}`, e = h("div", {class: "kept"}, Icons.of("clock", 20), h("div", {}, h("b", {dir: "auto", class: "notr"}, x.say), h("p", {class: "soft"}, at)), h("button", {class: "do main", onclick: v => { v.target.disabled = true; Aide.ask("api/mail", {do: "hint", id: x.id, yes: true}).then(() => { e.replaceChildren(Icons.of("bell", 20), h("p", {class: "soft"}, "I remind you in time.")); }, y => { v.target.disabled = false; e.append(h("p", {class: "soft"}, why(y))); }); }}, "Remind me"), h("button", {class: "do", onclick: () => { e.remove(); Aide.ask("api/mail", {do: "hint", id: x.id, yes: false}).catch(() => {}); }}, "No")); return e; };
/* The answer came while her window was closed. */
const nudge = () => { if (bubble) return; talkTo("I have the answer. Shall I show it to you?", [["Show me", () => open()], ["Later", null]]); };
const list = rows => h("ul", {class: "books"}, rows.map(b => h("li", {}, h("a", {href: link(b.id, b.page > 1 ? b.page : 0), onclick: e => visit(e, b.id)}, b.title, h("small", {}, `${b.kind}, ${b.file.split("/").pop()}`)))));
/* In the room of shelves, the book comes out of its shelf. */
function visit(e, id) { if (!deep || !window.library) return; const b = library.all.find(x => x.id === id); if (!b || library.busy) return; e?.preventDefault(); library.bring(b); setTimeout(() => { if (!busy) close(); }, 1200); }
async function ask(t) {
  if (busy) return; busy = true; clearTimeout(doze); log.append(h("p", {class: "me", dir: "auto"}, t)); const out = h("div", {class: "she"}), p = h("p", {}); out.append(p); log.append(out); down(); pose("think"); let said = "", from = [], wait = h("span", {class: "soft"}, ""); p.append(wait);
  const draw = () => { p.classList.add("notr"); p.replaceChildren(...said.split(/(\[\d\](?:\s*\[\d\])*)/).flatMap(x => /^\[\d\]/.test(x) ? [...x.matchAll(/\d/g)].map(m => from[m[0] - 1] ? h("sup", {}, h("a", {href: link(from[m[0] - 1].id, from[m[0] - 1].page), title: `${from[m[0] - 1].title}, page ${from[m[0] - 1].page}`}, m[0])) : "") : x).filter(Boolean)); };
  const pages = l => h("ul", {class: "books"}, l.map((f, n) => h("li", {}, h("a", {href: link(f.id, f.page)}, `${l === from && l.length > 1 ? `${n + 1}. ` : ""}${f.title.slice(0, 80)}`, h("small", {}, `Page ${f.page}${f.text ? ": " + f.text.slice(0, 90) : ""}`)))));
  try {
    stop = new AbortController(); const r = await fetch("api/spirit", {method: "POST", signal: stop.signal, headers: {"Content-Type": "application/json"}, body: JSON.stringify({do: "ask", text: t, book: here(), at: location.hash})}); if (!r.ok || !r.body) throw "She did not hear you. Ask again.";
    const read = r.body.pipeThrough(new TextDecoderStream()).getReader(); let rest = "", end = false;
    while (!end) {
      const {value, done} = await read.read(); if (done) break; rest += value; const rows = rest.split("\n"); rest = rows.pop();
      for (const row of rows) { if (!row) continue; const e = JSON.parse(row);
        if (e.act === "waking") { wait.textContent = "Waking up…"; sub("waking"); } else if (e.act === "thinking") { wait.textContent = "Reading…"; sub("thinking"); }
        if (e.over) { said = ""; draw(); p.append(wait); wait.textContent = e.drop ? "…" : window.T ? T("Another mind takes over…") : "Another mind takes over…"; }
        if (e.from && e.act) from = e.from; else if (e.from?.length) out.append(pages(e.from));
        if (e.say) { said += e.say; pose("talk"); draw(); } if (e.books?.length) out.append(list(e.books));
        if (e.fixed != null) { p.replaceChildren(e.fixed === e.was ? "I see nothing to correct." : "Here it is, with what I changed:"); if (e.fixed !== e.was) out.append(h("div", {class: "fixed", dir: "auto"}, diff(e.was, e.fixed)), h("button", {class: "do", onclick: v => navigator.clipboard.writeText(e.fixed).then(() => { v.target.textContent = "Copied"; })}, "Copy the corrected text")); }
        if (e.file) { const f = e.file, i = h("input", {value: f.name, "aria-label": "New name", style: "width:100%"}), b = h("button", {class: "do main", onclick: async () => { b.disabled = true; try { await post({do: "rename", path: f.path, name: i.value.trim()}, "api/files"); b.replaceWith(h("p", {class: "soft"}, "Done. You can undo it in Files, History.")); } catch (x) { b.disabled = false; out.append(h("p", {class: "soft"}, why(x))); } }}, "Rename the file"); out.append(i, b, h("p", {class: "soft"}, `Now it is called ${f.was}.`)); }
        if (e.cards?.length) out.append(h("div", {class: "cards"}, e.cards.map(c => Aide.card(c))));
        if (e.reminder) out.append(h("div", {class: "kept"}, Icons.of("bell", 20), h("div", {}, h("b", {dir: "auto"}, e.reminder.say), h("p", {class: "soft"}, Aide.nice(e.reminder.at))), h("button", {class: "do", onclick: v => Aide.ask("api/reminders", {do: "drop", id: e.reminder.id}).then(() => v.target.closest(".kept").remove())}, "Undo"), h("button", {class: "do", onclick: () => Aide.remind(e.reminder)}, "Change")));
        if (e.days?.length) out.append(h("ul", {class: "books"}, e.days.map(d => h("li", {}, h("a", {href: `list.html#/calendar?day=${d.from}`, onclick: v => { v.preventDefault(); Aide.go(`calendar?day=${d.from}`); }}, h("bdi", {class: "notr"}, d.say), h("small", {}, Aide.span(d), d.group && [", ", h("bdi", {class: "notr"}, d.group)]))))));
        if (e.how) { const w = e.how; p.replaceChildren(w.say ? null : h("b", {}, w.name), w.say ? h("p", {dir: "auto", class: "notr"}, w.say) : null, w.app === "FlowCraft" && !w.say ? h("p", {class: "soft"}, "In FlowCraft:") : null, w.steps.length ? h("ol", {class: "how notr", dir: "auto"}, w.steps.map(s => h("li", {}, s))) : null); if (w.go) out.append(h("button", {class: "do main", onclick: () => Aide.go(w.go)}, "Take me there")); if (w.walk?.length && window.Guide?.walk) out.append(h("button", {class: "do" + (w.go ? "" : " main"), onclick: () => { close(); Guide.walk(w); }}, "Come with me, step by step")); out.append(h("a", {class: "do", href: `guide/guide.pdf#nameddest=${w.id}`, target: "_blank", rel: "noopener"}, "Read it in the guide")); }
        if (e.whole) out.append(h("button", {class: "do", onclick: () => Aide.go("calendar")}, "Open the calendar"));
        if (e.marked) out.append(h("div", {class: "kept"}, Icons.of("calendar", 20), h("div", {}, h("b", {dir: "auto", class: "notr"}, e.marked.say), h("p", {class: "soft"}, Aide.span(e.marked))), h("button", {class: "do", onclick: v => Aide.ask("api/calendar", {do: "drop", ids: [e.marked.id]}).then(() => v.target.closest(".kept").remove())}, "Undo")));
        if (e.when) { p.after(h("button", {class: "do main", onclick: () => Aide.remind({say: e.when, book: e.book})}, "Choose the day and the hour")); }
        if (e.share) Aide.share({books: [e.share]}, e.how);
        if (e.folk) out.append(h("ul", {class: "books"}, e.folk.filter(p => p.phones?.length || p.mails?.length).map(p => h("li", {}, h("a", {href: "list.html#/people/" + p.id, onclick: v => { v.preventDefault(); Aide.go("people/" + p.id); }}, h("bdi", {class: "notr"}, p.name)), [...p.phones.map(x => h("a", {class: "do notr", href: "tel:" + x.replace(/[^+\d]/g, ""), dir: "ltr"}, x)), ...p.phones.slice(0, 1).map(x => h("button", {class: "do", onclick: b => navigator.clipboard.writeText(x).then(() => { b.target.textContent = window.T ? T("Copied") : "Copied"; }, () => {})}, "Copy")), ...p.mails.map(x => h("a", {class: "do notr", href: "mailto:" + x, dir: "ltr"}, x))]))));
        if (e.page) out.append(h("button", {class: "do", onclick: () => Aide.go(e.page)}, /map/.test(e.page) ? "Open the map" : "Open the page"));
        if (e.draft) out.append(letter(e.draft)); if (e.mail?.read) out.append(h("div", {class: "mdo"}, h("button", {class: "do", onclick: () => Aide.go("mail/" + e.mail.id)}, "Open this mail"), h("button", {class: "do", onclick: () => ask(`${window.T ? T("Answer the mail from") : "Answer the mail from"} ${e.mail.name}`)}, "Answer it"), (e.hints || []).map(x => hint(x)))); else if (e.mail) out.append(h("p", {class: "soft"}, e.draft || !e.mail ? "It answers " : "This mail: ", h("a", {href: `list.html#/mail/${e.mail.id}`}, h("bdi", {class: "notr"}, e.mail.subj || e.mail.name))));
        if (e.note) out.append(h("p", {class: "soft"}, e.note)); if (e.own) out.append(h("p", {class: "soft"}, "From what I know, not from your books."));
        if (e.kept) out.append(h("p", {class: "soft"}, "You had asked this before, so nothing was sent.")); if (e.by) out.append(h("p", {class: "soft by"}, h("bdi", {class: "notr"}, e.by)));
        if (e.allow?.length) out.append(...e.allow.map(x => h("button", {class: "do", onclick: async v => { v.target.disabled = true; try { await post({do: "place", place: x.id, see: "books"}); busy = false; ask(t); } catch (y) { out.append(h("p", {class: "soft"}, why(y))); } }}, `Let ${x.name} see my books`)), h("button", {class: "do", onclick: () => minds()}, "Get a mind for this computer"));
        if (e.set?.lang && window.Lang && e.set.lang !== Lang.code) setTimeout(() => Lang.choose(e.set.lang), 1200);
        if (e.unsure) out.append(h("p", {class: "soft"}, "I am not sure of this. Look at the pages before you trust it."));
        if (e.drop) from = []; if (e.cited && from.length) out.append(h("details", {}, h("summary", {}, `The ${from.length} pages I read`), pages(from)));
        if (e.mind) out.append(h("button", {class: "do main", onclick: () => minds()}, "Give her a mind"));
        if (e.open) { if (deep) visit(null, e.open); else location.hash = `/paper/${e.open}`; } if (e.go != null && !e.shelf) setTimeout(() => /^templates\/sheet-/.test(e.go) ? Aide.ask("api/templates", {do: "sheet", id: e.go.slice(10)}).then(r => Aide.go("sheet/" + r.id)) : (Aide.go(e.go), /^writing\/./.test(e.go) && innerWidth < 1700 && setTimeout(() => { if (!busy) close(); }, 1500)), 700);
        if (e.shelf) document.dispatchEvent(new CustomEvent("magic", {detail: {type: "living"}})); if (e.error) { p.classList.remove("notr"); p.replaceChildren(e.error); } if (e.end) end = true; down(); }
    }
    if (/^\s*\[\d+\]/.test(said) && /[.!?؟](?:\s*\[\d+\])+\s*$/.test(said)) { said = said.replace(/(?:\s*\[\d+\])+\s*$/, ""); draw(); }      // a number that announces nothing
    if (!said && !out.children[1] && p.contains(wait)) { p.classList.remove("notr"); p.replaceChildren("I have no answer to this."); } Aide.speak(said); past.push({t}, {t: said.slice(0, 300), me: true});
  } catch (e) { if (e?.name !== "AbortError") { p.classList.remove("notr"); p.replaceChildren(why(e)); } } finally { busy = false; stop = null; if (box) { pose("up"); sub(S.ready ? "awake" : "without a mind yet"); down(); } else if (said) nudge(); nap(); }
}

/* ---------- her mind ---------- */
async function minds() {
  if (!box) await open(); let s; try { s = await state(true); } catch (e) { return; } const out = h("div", {class: "she"}), redo = () => { out.remove(); minds(); }, act = d => post(d).then(redo, e => out.append(h("p", {}, why(e))));
  const get = async (m, b) => { b.disabled = true; try { await post({do: "get", mind: m.id}); } catch (e) { b.disabled = false; return out.append(h("p", {}, why(e))); } const bar = h("progress", {max: 1}), say = h("p", {class: "soft"}, "Starting"); b.replaceWith(bar, say); const look = async () => { if (!say.isConnected) return; const w = await (await fetch("api/work", {cache: "no-store"})).json().catch(() => ({busy: true})); if (w.busy) { if (w.total) { bar.max = w.total; bar.value = w.done; say.textContent = `${w.done} of ${w.total} MB. You can close this and go on; it stops only when Papershelf is closed.`; } return setTimeout(look, 700); } if (w.ok) { sub("half asleep"); redo(); } else { bar.remove(); say.textContent = w.say || "It stopped."; } }; look(); };
  const name = h("input", {value: s.name, maxlength: 24, "aria-label": "Her name", style: "width:9rem"});
  out.append(...[h("p", {}, s.ready ? `She thinks with ${s.mind}.` : "Without a mind she can already find and open books, add up receipts and make shelves. With one she also answers from your pages, sums up, corrects, translates and suggests names."), h("p", {class: "soft"}, s.far ? "This mind lives with a service you connected: your questions and the passages they need go there. A mind below stays on this computer." : `A mind is a file that stays on this computer. It is loaded only while she is awake, and leaves the memory after five quiet minutes. Nothing you say goes to the internet. This computer has ${s.memory} GB of memory.`), h("p", {}, h("a", {href: "list.html#/minds"}, "Or a service with a key of your own")),
    !s.engine && h("p", {}, "This system needs Ollama for it."), s.engine && s.minds.map(m => h("div", {class: "mind"}, h("b", {}, m.name, m.used ? h("em", {}, "in use") : m.advised && h("em", {}, "advised")), h("span", {class: "soft"}, `${size(m.size)}. ${m.say}${m.fits ? "" : " It may be too heavy for this computer."}`), h("div", {}, m.here ? [!m.used && h("button", {class: "do main", onclick: () => act({do: "use", mind: m.id})}, "Use this one"), h("button", {class: "do", onclick: () => confirm("Delete this mind from the computer?") && act({do: "forget", mind: m.id})}, "Delete")] : (() => { const b = h("button", {class: "do main", onclick: () => get(m, b)}, `Get it (${size(m.size)})`); return b; })()))),
    s.ollama.length > 0 && h("div", {class: "mind"}, h("b", {}, "Ollama is running here", s.using && h("em", {}, "in use")), h("span", {class: "soft"}, "She can think with one of its models."), h("div", {}, (() => { const c = h("select", {"aria-label": "Model of Ollama"}, s.ollama.map(n => h("option", {selected: n === s.using}, n))); return [c, h("button", {class: "do", onclick: () => act({do: "use", ollama: c.value})}, "Use it")]; })())),
    h("div", {class: "mind"}, h("b", {}, "Her name"), h("div", {}, name, " ", h("button", {class: "do", onclick: async () => { if (name.value.trim()) { S = await post({do: "name", name: name.value}); box.querySelector("header b").firstChild.textContent = S.name; } }}, "Keep"), h("button", {class: "do", onclick: () => { keep({away: true}); close(); she.remove(); }}, "Hide her"))), h("p", {class: "soft"}, "If you hide her, she comes back from Spells, “The spirit of the library”.")].flat(2).filter(Boolean));
  log.append(out); down(); out.scrollIntoView({block: "start"});
}
let bubble = null; const unsay = quiet => { bubble?.remove(); bubble = null; if (!quiet) nap(); };
const free_ = read => !document.hidden && !box && !bubble && !busy && !tucked && !kept().away && !document.querySelector("dialog[open],#coach,.bellbox") && !(read ? /^#\/(writing|code|remake|sheet)\b/ : /^#\/(writing|code|read|remake|sheet)\b/).test(location.hash) && !document.activeElement?.closest?.("input,textarea,[contenteditable=true]");
const tr = t => window.T ? T(t) : t;
/* A few words from her, with one or two things to press. They go away by themselves when nobody wants them. */
function talkTo(text, acts, card) {
  unsay(true); bubble = h("div", {id: "wsay", role: "status"}, text && h("p", {dir: "auto"}, text), card, h("div", {class: "wmore"}, (acts || []).map(([t, f], n) => h("button", {class: n ? "do" : "do main", onclick: () => { unsay(); f?.(); }}, t)))); const own = bubble;
  bubble.addEventListener("click", e => { if (e.target.closest(".btn.main")) setTimeout(unsay, 100); }); document.body.append(seat(bubble)); pose("talk"); setTimeout(() => bubble === own && pose("up"), Math.min(5000, 900 + 45 * String(text || "").length)); if (text) Aide.speak(tr(text));
  /* Long enough to read it and to decide, then it goes by itself. Under the mouse it waits. */
  const read = Math.min(20_000, 15_000 + 25 * own.textContent.length), line = h("i", {class: "wleft", "aria-hidden": "true", style: {animationDuration: read + "ms"}}); own.append(line); let left = read, since = Date.now(), t = 0;
  const run = () => { since = Date.now(); clearTimeout(t); t = setTimeout(() => bubble === own && unsay(), left); own.classList.remove("held"); }, hold = () => { clearTimeout(t); left = Math.max(5000, left - (Date.now() - since)); own.classList.add("held"); };
  own.addEventListener("pointerenter", hold); own.addEventListener("pointerleave", () => own.matches(":focus-within") || run()); own.addEventListener("focusin", hold); own.addEventListener("focusout", () => own.matches(":hover") || run()); run();
}
/* Has it to be said now? What is due, once a day; a day that comes near, twice at most; everything else once. */
const fits_ = r => { const [n, day] = r.said || [0, ""], d = new Date(), today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; return r.kind === "mail" && r.n === 0 ? false : r.kind === "due" ? day !== today : r.kind === "date" ? n < 2 && day !== today : !n; };
const say_ = k => { told(k); Aide.ask("api/aide", {do: "said", key: k}).catch(() => {}); };
/* Once a day she says the things that matter most. */
async function wakeUp() {
  if (document.querySelector("dialog[open],#coach") || /^#\/(writing|code)\/./.test(location.hash)) return void setTimeout(wakeUp, 8000);      // not over a dialog, and not while somebody writes
  if (kept().away || document.hidden || box || kept().day === new Date().toDateString()) return; let b; try { b = await Aide.ask("api/aide"); } catch { return; } b.rows = b.rows.filter(fits_); if (!b.set.speak || !b.rows.length || box) return;
  keep({day: new Date().toDateString()}); const c = b.rows[0], hour = new Date().getHours(), hi = hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening."; say_(c.key); act("stretch", 1600); pose("up");
  talkTo(hi, [b.rows.length > 1 && [`${b.rows.length - 1} more`, () => open("What do I have to do?")], ["Later", null]].filter(Boolean), Aide.card(c, () => setTimeout(unsay, 200))); Aide.speak(`${tr(hi)} ${tr(c.say)}`);
}
/* What she has said already is not said again. */
const told = k => { const l = kept().told || []; if (k) keep({told: [...l.filter(x => x !== k), k].slice(-120)}); return l; };
/* While somebody is here she looks from time to time whether there is news: a mail, a day that comes near, new papers. */
let spoke = Date.now(), typed = 0; addEventListener("keydown", () => { typed = Date.now(); }, {passive: true, capture: true});
async function notice() {
  if (free_(true) && Date.now() - touched < 5 * 60_000 && Date.now() - typed > 5000 && kept().day === new Date().toDateString()) {
    let b = null; try { b = await Aide.ask("api/aide"); } catch { /* the library is closed */ } const known = told();
    if (b?.set.speak && free_(true)) {
      const reads = !free_(), id = here(), l = b.rows.filter(r => fits_(r) && !known.includes(r.key) && (!reads || r.kind === "cite" && r.book === id)), c = l.find(r => r.kind === "cite" && r.book === id) || l.find(r => ["mail", "due"].includes(r.kind)) || l.find(r => ["cite", "date", "agenda", "news"].includes(r.kind)), gap = Date.now() - spoke;
      if (c && gap > (["mail", "due"].includes(c.kind) || c.kind === "cite" && c.book === id ? 90_000 : life() === "lively" ? 10 * 60_000 : 40 * 60_000)) { spoke = Date.now(); say_(c.key); act("hop", 900); if (c.kind === "mail" && c.n) mailCame(c); else talkTo("", [["Later", null]], Aide.card(c, () => setTimeout(unsay, 200))); if (!(c.kind === "mail" && c.n)) Aide.speak(tr(c.say)); }
      else if (!c && life() === "lively" && gap > 50 * 60_000) { spoke = Date.now(); quip(Math.random() < .5 ? "work" : "play"); }
    }
  }
  setTimeout(notice, 45_000);
}
function mailCame(c) {
  const one = c.n === 1; talkTo(one ? `${c.who} sent you an email. Will you not have a look?` : `${c.n} new emails that matter are here. Shall I tell you what they want?`,
    [[one ? "What does it say?" : "Tell me", () => open(one ? `${tr("Sum up the last mail from")} ${c.who}` : tr("Sum up my new mails"))], ["Open it", () => Aide.go(c.go || c.act[1])], ["Later", null]], h("p", {class: "wq1 notr", dir: "auto"}, one ? c.one || "" : ""));
}
/* Small things to say, never twice in a row, and only when nobody is writing. */
const QUIPS = {back: ["You are back! I kept your place.", "There you are. I counted the books twice while you were away."], work: ["You have been at it for a while. A glass of water?", "Shall we stretch? I begin.", "If something can wait until tomorrow, tell me. I remind you."], play: ["I found a book that is older than me. It still smells of ink.", "Do you know that I can draw a circuit from one sentence? Try me.", "I tried to read upside down. Not recommended.", "Press me when you cannot find something. That is my favourite game."]};
function quip(kind) { if (!free_() || life() !== "lively") return; const l = QUIPS[kind].filter(t => t !== kept().quip), t = l[Math.floor(Math.random() * l.length)]; keep({quip: t}); if (kind === "work") act("stretch", 1600); else act("loop", 1500); spoke = Date.now(); talkTo(t); }

/* ---------- how she lives ---------- */
const still = matchMedia("(prefers-reduced-motion:reduce)"); function act(k, ms) { if (still.matches) return; she.classList.remove("loop", "hop", "wave", "look", "stretch"); void she.offsetWidth; she.classList.add(k); setTimeout(() => she.classList.remove(k), ms); }
/* She stands on no button: when something to press lies under her, she flies a little higher. */
let lift = 0; const covers = up => { const r = she.getBoundingClientRect(), now = lift; for (const [x, y] of [[.25, .3], [.75, .3], [.5, .55], [.25, .85], [.75, .85]]) { const X = r.left + x * r.width, Y = r.top + y * r.height + now - up; if (Y < 60) return true; for (const e of document.elementsFromPoint(X, Y)) { if (she.contains(e)) continue; if (e.closest("a[href],button,input,select,textarea,summary,[contenteditable=true]")) return true; if (e.closest("#wsay,#wq")) continue; break; } } return false; };
function place() { if (deep || !she.isConnected || box || bubble || !she.classList.contains("on")) { if (lift && !she.classList.contains("on")) { lift = 0; she.style.setProperty("--lift2", "0px"); } return; } const to = [0, 96, 190, 290, 400].find(v => v < innerHeight - 220 && !covers(v)) ?? 0; if (to !== lift) { lift = to; she.style.setProperty("--lift2", `${-to}px`); } }
const IDLE_ = [["look", 2600], ["look", 2600], ["hop", 900], ["wave", 1700], ["loop", 1500], ["stretch", 1600]];
function live() { if (life() === "lively" && she.classList.contains("on") && !busy && !document.hidden && !she.classList.contains("talk")) { const [k, ms] = IDLE_[Math.floor(Math.random() * IDLE_.length)]; act(k, ms); } settle(); setTimeout(live, 14_000 + Math.random() * 26_000); }
setTimeout(live, 9000); setInterval(place, 1500); setTimeout(notice, 20_000); setTimeout(settle, 300);
setTimeout(() => { let on = false; try { on = sessionStorage.getItem(OPEN) === "1"; } catch { /* closed */ } if (on && !kept().away && !document.querySelector("dialog[open],#coach")) open(undefined, true); }, deep ? 1800 : 500);      /* the talk goes on, on this page too */
setTimeout(wakeUp, deep ? 6500 : 3500);
she.addEventListener("click", () => { unsay(true); box ? close() : open(); });
const show = () => { keep({away: false}); if (!she.isConnected) document.body.append(she); };
if (!kept().away) document.body.append(she);
const figure = () => { const e = h("div", {class: "warqa2 on", "aria-hidden": "true"}); e.innerHTML = BODY.replace(/id="w([ghp])"/g, 'id="v$1"').replace(/url\(#w([ghp])\)/g, "url(#v$1)"); return e; };
window.Spirit = {figure, get life() { return life(); }, set life(v) { keep({life: v}); settle(); }, say: talkTo, quiet: () => { keep({day: new Date().toDateString()}); unsay(); }, get open_() { return !!box; }, wakeUp, open: t => { show(); return open(t); }, minds: () => { show(); return minds(); }, fix: async text => { const s = await state(); if (!s.ready) { show(); await minds(); throw "Correcting needs a mind for the spirit of the library."; } show(); pose("think"); try { return (await post({do: "fix", text})).text; } finally { settle(); } }, diff};
})();
