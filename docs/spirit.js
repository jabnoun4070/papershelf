/* Warqa, the spirit of the library. She sleeps on her pillow until she is called, and goes back to sleep by herself. */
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
<g><text class="z" x="86" y="52">z</text><text class="z" x="92" y="48">z</text><text class="z" x="98" y="45">z</text></g>
<g class="leaves"><g fill="#fffdf4" stroke="#cbb8dc"><path d="M74 6h13v17H74Z"/><path d="M132 92h13v17h-13Z"/><path d="M15 92h13v17H15Z"/></g><path d="M77 11h7M77 15h7M77 19h4M135 97h7M135 101h7M18 97h7M18 101h7" stroke="#8a6fb0" stroke-width="1.200"/></g>
<g class="up"><path d="M54 104C50 80 60 66 80 66s30 14 26 38c-2 7-10 3-14 7-4 4-8-3-12 0-4 3-8 3-11 0-5-4-13 0-15-7Z" fill="url(#wg)"/><path d="M59 84c-9 2-14 8-15 15M101 84c9 2 14 8 15 15" fill="none" stroke="#e8d8f7" stroke-width="6.500" stroke-linecap="round"/><circle cx="44" cy="100" r="3.600" fill="#fff3e6"/><circle cx="116" cy="100" r="3.600" fill="#fff3e6"/>
<path d="M52 52c-3-25 11-37 28-37s31 12 28 37c4 12 3 24-3 30-6-3-9-8-9-14H64c0 6-3 11-9 14-6-6-7-18-3-30Z" fill="url(#wh)"/><circle cx="80" cy="50" r="23" fill="#fff3e6"/><path d="M57 46c2-17 12-24 23-24s21 7 23 24c-9-2-15-7-18-13-5 8-15 13-28 13Z" fill="url(#wh)"/>
<g class="eyes"><ellipse cx="71" cy="53" rx="3.700" ry="4.700" fill="#3c2a5e"/><ellipse cx="90" cy="53" rx="3.700" ry="4.700" fill="#3c2a5e"/><circle cx="72.400" cy="51.200" r="1.300" fill="#fff"/><circle cx="91.400" cy="51.200" r="1.300" fill="#fff"/></g><g fill="#fff3e6"><rect class="lid" x="66" y="47.500" width="10" height="11"/><rect class="lid" x="85" y="47.500" width="10" height="11"/></g><circle cx="64" cy="60" r="3.600" fill="#f9b4b4" opacity=".75"/><circle cx="97" cy="60" r="3.600" fill="#f9b4b4" opacity=".75"/><ellipse class="mouth" cx="80.500" cy="62.500" rx="3" ry="1.500" fill="#a34b62"/><circle cx="80" cy="14" r="10" fill="url(#wh)"/><path d="M66 21 100 2c5-3 10-3 13-1-3 4-8 7-13 7L70 25Z" fill="#fff" stroke="#cbb8dc"/></g></svg>`;
const she = h("button", {id: "warqa", "aria-label": "Wake the spirit of the library", title: "Wake her"}); she.innerHTML = BODY; const high = deep && innerWidth < 1100; if (high) she.classList.add("high"); else if (deep) she.classList.add("room");
const pose = s => { she.classList.toggle("on", s !== "sleep"); she.classList.toggle("think", s === "think"); she.classList.toggle("talk", s === "talk"); };
const eyes = she.querySelector(".eyes"); addEventListener("pointermove", e => { if (!she.classList.contains("on")) return; const r = she.getBoundingClientRect(), x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.height / 3, d = Math.hypot(x, y) || 1; eyes.setAttribute("transform", `translate(${x / d * Math.min(3, d / 60)} ${y / d * Math.min(2.4, d / 60)})`); }, {passive: true});

/* ---------- her words ---------- */
let S = null, box = null, log, input, past = [], busy = false, doze = 0, stop = null;
const state = async wide => S = await (await fetch("api/spirit" + (wide ? "?wide=1" : ""), {cache: "no-store"})).json();
const nap = () => { clearTimeout(doze); doze = setTimeout(() => { if (!busy) { pose("sleep"); if (box) sub("asleep"); } }, 300_000); };
let small; const sub = t => { if (small) small.textContent = t; };
function here() { const m = location.hash.match(/^#\/(?:paper|read|remake|family|form)\/([0-9a-f]{12})/); if (m) return m[1]; const b = deep && window.library?.held; return b?.b?.id || b?.id || ""; }
const down = () => { log.scrollTop = log.scrollHeight; };
function close() { stop?.abort(); Aide.hush(); box?.remove(); box = null; she.setAttribute("aria-label", "Wake the spirit of the library"); she.focus({preventScroll: true}); if (!busy) nap(); }
async function open(say) {
  if (box) { if (say) ask(say); return; }
  try { await state(); } catch { return; }
  small = h("small", {}, S.ready ? S.state === "awake" ? "awake" : "half asleep" : "without a mind yet"); log = h("div", {class: "log", role: "log", "aria-live": "polite"}); input = h("textarea", {rows: 1, "aria-label": "What do you wish?", placeholder: "What do you wish?", dir: "auto"});
  const send = () => { const t = input.value.trim(); if (t && !busy) { input.value = ""; grow(); ask(t); } }, grow = () => { input.style.height = "auto"; input.style.height = Math.min(144, input.scrollHeight + 2) + "px"; }; input.addEventListener("input", grow); input.addEventListener("keydown", e => { e.stopPropagation(); if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  box = h("aside", {id: "wq", role: "dialog", "aria-label": S.name, class: high ? "high" : deep ? "room" : null, onkeydown: e => { if (e.key === "Escape") { e.stopPropagation(); close(); } }}, h("header", {}, h("b", {}, S.name, small), h("button", {onclick: e => { Aide.keepVoice({on: !Aide.voice.on}); if (!Aide.voice.on) Aide.hush(); else if (!Aide.speak(T("Yes?"))) sub("no voice installed"); e.currentTarget.replaceChildren(Icons.of(Aide.voice.on ? "voice" : "mute", 18)); }, title: "Her voice", "aria-label": "Her voice on or off"}, Icons.of(Aide.voice.on ? "voice" : "mute", 18)), h("button", {onclick: () => minds()}, "Mind"), h("button", {onclick: async () => { await post({do: "sleep"}).catch(() => 0); close(); pose("sleep"); }}, "Sleep"), h("button", {onclick: close}, "Close")), log, h("form", {onsubmit: e => { e.preventDefault(); send(); }}, input, h("button", {}, "Ask")));
  document.body.append(box); pose("up"); she.setAttribute("aria-label", "Close"); nap();
  if (say) return ask(say); greet(); if (matchMedia("(hover:hover)").matches) input.focus({preventScroll: true});
}
function greet() {
  const id = here(), b = id && bookOf(id), can = b ? ["Sum up this book", "Suggest a name for this file"] : ["What do I have to do?", "I do not remember the name of a file", "What can you do?"], more = b ? ["Convert this to Word", "Send this to my phone"] : ["Find my last invoices", "Write a letter of recommendation"];
  log.append(h("div", {class: "she"}, h("p", {}, b ? `You are holding “${b.title.slice(0, 70)}”. What shall I do with it?` : past.length ? "Yes?" : "Mm… you called me? I find files, answer from their pages, remind you, and write letters with your details."), h("div", {class: "chips"}, [...can, ...more].map(t => h("button", {type: "button", onclick: () => ask(t)}, t)), h("button", {type: "button", onclick: () => { input.value = "Correct this text: "; input.focus(); }}, "Correct a text"))));
}
const words = t => t.split(/(\s+)/);
function diff(a, b) {                                  /* word by word, short texts only */
  const x = words(a), y = words(b), n = x.length, m = y.length; if (n * m > 4e6) return [b]; const L = Array.from({length: n + 1}, () => new Uint16Array(m + 1)); for (let i = n; i--;) for (let j = m; j--;) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = []; let i = 0, j = 0; while (i < n || j < m) { if (i < n && j < m && x[i] === y[j]) { out.push(x[i]); i++; j++; } else if (i < n && (j === m || L[i + 1][j] >= L[i][j + 1])) out.push(h("del", {}, x[i++])); else out.push(h("ins", {}, y[j++])); } return out;
}
const list = rows => h("ul", {class: "books"}, rows.map(b => h("li", {}, h("a", {href: link(b.id, b.page > 1 ? b.page : 0), onclick: e => visit(e, b.id)}, b.title, h("small", {}, `${b.kind}, ${b.file.split("/").pop()}`)))));
/* In the room of shelves, the book comes out of its shelf. */
function visit(e, id) { if (!deep || !window.library) return; const b = library.all.find(x => x.id === id); if (!b || library.busy) return; e?.preventDefault(); library.bring(b); setTimeout(() => { if (!busy) close(); }, 1200); }
async function ask(t) {
  if (busy) return; busy = true; clearTimeout(doze); log.append(h("p", {class: "me", dir: "auto"}, t)); const out = h("div", {class: "she"}), p = h("p", {}); out.append(p); log.append(out); down(); pose("think"); let said = "", from = [], wait = h("span", {class: "soft"}, ""); p.append(wait);
  const draw = () => { p.replaceChildren(...said.split(/(\[\d\](?:\s*\[\d\])*)/).flatMap(x => /^\[\d\]/.test(x) ? [...x.matchAll(/\d/g)].map(m => from[m[0] - 1] ? h("sup", {}, h("a", {href: link(from[m[0] - 1].id, from[m[0] - 1].page), title: `${from[m[0] - 1].title}, page ${from[m[0] - 1].page}`}, m[0])) : "") : x).filter(Boolean)); };
  const pages = l => h("ul", {class: "books"}, l.map((f, n) => h("li", {}, h("a", {href: link(f.id, f.page)}, `${l === from && l.length > 1 ? `${n + 1}. ` : ""}${f.title.slice(0, 80)}`, h("small", {}, `Page ${f.page}${f.text ? ": " + f.text.slice(0, 90) : ""}`)))));
  try {
    stop = new AbortController(); const r = await fetch("api/spirit", {method: "POST", signal: stop.signal, headers: {"Content-Type": "application/json"}, body: JSON.stringify({do: "ask", text: t, book: here(), past: past.slice(-4)})}); if (!r.ok || !r.body) throw "She did not hear you. Ask again.";
    const read = r.body.pipeThrough(new TextDecoderStream()).getReader(); let rest = "", end = false;
    while (!end) {
      const {value, done} = await read.read(); if (done) break; rest += value; const rows = rest.split("\n"); rest = rows.pop();
      for (const row of rows) { if (!row) continue; const e = JSON.parse(row); if (!box) return;
        if (e.act === "waking") { wait.textContent = "Waking up…"; sub("waking"); } else if (e.act === "thinking") { wait.textContent = "Reading…"; sub("thinking"); }
        if (e.from && e.act) from = e.from; else if (e.from?.length) out.append(pages(e.from));
        if (e.say) { said += e.say; pose("talk"); draw(); } if (e.books?.length) out.append(list(e.books));
        if (e.fixed != null) { p.replaceChildren(e.fixed === e.was ? "I see nothing to correct." : "Here it is, with what I changed:"); if (e.fixed !== e.was) out.append(h("div", {class: "fixed", dir: "auto"}, diff(e.was, e.fixed)), h("button", {class: "do", onclick: v => navigator.clipboard.writeText(e.fixed).then(() => { v.target.textContent = "Copied"; })}, "Copy the corrected text")); }
        if (e.file) { const f = e.file, i = h("input", {value: f.name, "aria-label": "New name", style: "width:100%"}), b = h("button", {class: "do main", onclick: async () => { b.disabled = true; try { await post({do: "rename", path: f.path, name: i.value.trim()}, "api/files"); b.replaceWith(h("p", {class: "soft"}, "Done. You can undo it in Files, History.")); } catch (x) { b.disabled = false; out.append(h("p", {class: "soft"}, why(x))); } }}, "Rename the file"); out.append(i, b, h("p", {class: "soft"}, `Now it is called ${f.was}.`)); }
        if (e.cards?.length) out.append(h("div", {class: "cards"}, e.cards.map(c => Aide.card(c))));
        if (e.reminder) out.append(h("div", {class: "kept"}, Icons.of("bell", 20), h("div", {}, h("b", {dir: "auto"}, e.reminder.say), h("p", {class: "soft"}, Aide.nice(e.reminder.at))), h("button", {class: "do", onclick: v => Aide.ask("api/reminders", {do: "drop", id: e.reminder.id}).then(() => v.target.closest(".kept").remove())}, "Undo"), h("button", {class: "do", onclick: () => Aide.remind(e.reminder)}, "Change")));
        if (e.when) { p.after(h("button", {class: "do main", onclick: () => Aide.remind({say: e.when, book: e.book})}, "Choose the day and the hour")); }
        if (e.share) Aide.share({books: [e.share]}, e.how);
        if (e.unsure) out.append(h("p", {class: "soft"}, "I am not sure of this. Look at the pages before you trust it."));
        if (e.cited && from.length) out.append(h("details", {open: !e.cited.length}, h("summary", {}, `The ${from.length} pages I read`), pages(from)));
        if (e.mind) out.append(h("button", {class: "do main", onclick: () => minds()}, "Give her a mind"));
        if (e.open) { if (deep) visit(null, e.open); else location.hash = `/paper/${e.open}`; } if (e.go != null && !e.shelf) setTimeout(() => /^templates\/sheet-/.test(e.go) ? Aide.ask("api/templates", {do: "sheet", id: e.go.slice(10)}).then(r => Aide.go("sheet/" + r.id)) : Aide.go(e.go), 700);
        if (e.shelf) document.dispatchEvent(new CustomEvent("magic", {detail: {type: "living"}})); if (e.error) p.replaceChildren(e.error); if (e.end) end = true; down(); }
    }
    if (/^\s*\[\d+\]/.test(said) && /[.!?؟](?:\s*\[\d+\])+\s*$/.test(said)) { said = said.replace(/(?:\s*\[\d+\])+\s*$/, ""); draw(); }      // a number that announces nothing
    if (!said && !out.children[1] && p.contains(wait)) p.replaceChildren("I have no answer to this."); Aide.speak(said); past.push({t}, {t: said.slice(0, 300), me: true});
  } catch (e) { if (e?.name !== "AbortError") p.replaceChildren(why(e)); } finally { busy = false; stop = null; if (box) { pose("up"); sub(S.ready ? "awake" : "without a mind yet"); down(); } nap(); }
}

/* ---------- her mind ---------- */
async function minds() {
  if (!box) await open(); let s; try { s = await state(true); } catch (e) { return; } const out = h("div", {class: "she"}), redo = () => { out.remove(); minds(); }, act = d => post(d).then(redo, e => out.append(h("p", {}, why(e))));
  const get = async (m, b) => { b.disabled = true; try { await post({do: "get", mind: m.id}); } catch (e) { b.disabled = false; return out.append(h("p", {}, why(e))); } const bar = h("progress", {max: 1}), say = h("p", {class: "soft"}, "Starting"); b.replaceWith(bar, say); const look = async () => { if (!say.isConnected) return; const w = await (await fetch("api/work", {cache: "no-store"})).json().catch(() => ({busy: true})); if (w.busy) { if (w.total) { bar.max = w.total; bar.value = w.done; say.textContent = `${w.done} of ${w.total} MB. You can close this and go on; it stops only when Papershelf is closed.`; } return setTimeout(look, 700); } if (w.ok) { sub("half asleep"); redo(); } else { bar.remove(); say.textContent = w.say || "It stopped."; } }; look(); };
  const name = h("input", {value: s.name, maxlength: 24, "aria-label": "Her name", style: "width:9rem"});
  out.append(...[h("p", {}, s.ready ? `She thinks with ${s.mind}.` : "Without a mind she can already find and open books, add up receipts and make shelves. With one she also answers from your pages, sums up, corrects, translates and suggests names."), h("p", {class: "soft"}, `A mind is a file that stays on this computer. It is loaded only while she is awake, and leaves the memory after five quiet minutes. Nothing you say goes to the internet. This computer has ${s.memory} GB of memory.`),
    !s.engine && h("p", {}, "This system needs Ollama for it."), s.engine && s.minds.map(m => h("div", {class: "mind"}, h("b", {}, m.name, m.used ? h("em", {}, "in use") : m.advised && h("em", {}, "advised")), h("span", {class: "soft"}, `${size(m.size)}. ${m.say}${m.fits ? "" : " It may be too heavy for this computer."}`), h("div", {}, m.here ? [!m.used && h("button", {class: "do main", onclick: () => act({do: "use", mind: m.id})}, "Use this one"), h("button", {class: "do", onclick: () => confirm("Delete this mind from the computer?") && act({do: "forget", mind: m.id})}, "Delete")] : (() => { const b = h("button", {class: "do main", onclick: () => get(m, b)}, `Get it (${size(m.size)})`); return b; })()))),
    s.ollama.length > 0 && h("div", {class: "mind"}, h("b", {}, "Ollama is running here", s.using && h("em", {}, "in use")), h("span", {class: "soft"}, "She can think with one of its models."), h("div", {}, (() => { const c = h("select", {"aria-label": "Model of Ollama"}, s.ollama.map(n => h("option", {selected: n === s.using}, n))); return [c, h("button", {class: "do", onclick: () => act({do: "use", ollama: c.value})}, "Use it")]; })())),
    h("div", {class: "mind"}, h("b", {}, "Her name"), h("div", {}, name, " ", h("button", {class: "do", onclick: async () => { if (name.value.trim()) { S = await post({do: "name", name: name.value}); box.querySelector("header b").firstChild.textContent = S.name; } }}, "Keep"), h("button", {class: "do", onclick: () => { keep({away: true}); close(); she.remove(); }}, "Hide her"))), h("p", {class: "soft"}, "If you hide her, she comes back from Spells, “The spirit of the library”.")].flat(2).filter(Boolean));
  log.append(out); down(); out.scrollIntoView({block: "start"});
}
let bubble = null; const unsay = () => { bubble?.remove(); bubble = null; if (!box) pose("sleep"); };
/* Once a day she wakes up by herself, stretches, and says the one thing that matters most. */
async function wakeUp() {
  if (document.querySelector("dialog[open]")) return void setTimeout(wakeUp, 8000);
  if (kept().away || document.hidden || box || kept().day === new Date().toDateString()) return; let b; try { b = await Aide.ask("api/aide"); } catch { return; } if (!b.set.speak || !b.rows.length || box) return;
  keep({day: new Date().toDateString()}); const c = b.rows[0], hour = new Date().getHours(), hi = hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening."; she.classList.add("stretch"); pose("up"); setTimeout(() => she.classList.remove("stretch"), 1600);
  bubble = h("div", {id: "wsay", class: high ? "high" : deep ? "room" : null, role: "status"}, h("p", {}, hi), Aide.card(c, () => setTimeout(unsay, 200)), h("div", {class: "wmore"}, b.rows.length > 1 && h("button", {class: "do", onclick: () => { unsay(); open("What do I have to do?"); }}, `${b.rows.length - 1} more`), h("button", {class: "do", onclick: () => { unsay(); }}, "Sleep again")));
  bubble.addEventListener("click", e => { if (e.target.closest(".btn.main")) setTimeout(unsay, 100); }); document.body.append(bubble); pose("talk"); setTimeout(() => bubble && pose("up"), 2600); Aide.speak(`${window.T ? T(hi) : hi} ${window.T ? T(c.say) : c.say}`);
}
setTimeout(wakeUp, deep ? 6500 : 3500);
she.addEventListener("click", () => { unsay(); box ? close() : open(); });
const show = () => { keep({away: false}); if (!she.isConnected) document.body.append(she); };
if (!kept().away) document.body.append(she);
window.Spirit = {wakeUp, open: t => { show(); return open(t); }, minds: () => { show(); return minds(); }, fix: async text => { const s = await state(); if (!s.ready) { show(); await minds(); throw "Correcting needs a mind for the spirit of the library."; } show(); pose("think"); try { return (await post({do: "fix", text})).text; } finally { pose(box ? "up" : "sleep"); } }, diff};
})();
