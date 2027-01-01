/* The Spellbook: everything the library can do with your books. Both pages use it.
   The page around it listens to "magic" events on the document, for its own effects. */
"use strict";
(() => {
const SAVE = !!window.CAN_SAVE, ADD = !!window.CAN_ADD, LIB = () => window.LIBRARY || { papers: [] };
const h = (tag, props, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) { if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else e.setAttribute(k, v === true ? "" : v); }
  for (const k of kids.flat(4)) if (k != null && k !== false && k !== "") e.append(k); return e;
};
const fold = window.foldText, tell = (type, more) => document.dispatchEvent(new CustomEvent("magic", { detail: { type, ...more } }));
const title = p => window.USER?.[p.id]?.title || p.title, books = () => LIB().papers.filter(p => !p.edition_of), at = id => LIB().papers.find(p => p.id === id);
const post = async (url, d) => { let r; try { r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }); } catch { throw "The library server is not answering. Start it again."; } const v = await r.json().catch(() => ({})); if (!r.ok) throw v.error || "The library could not do this."; return v; };
const page = (p, n) => `list.html#/read/${p}/${n || 1}`;

/* what: the books a spell needs. fits: the books it works on. */
const TEXT = p => !p.private && !["Data", "Code", "Picture", "Archive", "Sound and video", "Unknown"].includes(p.kind), PDFLIKE = p => p.pages.length > 0, OPEN = p => !p.private, PHOTO = p => !p.private && (p.kind === "Picture" || p.scanned?.length > 0);
const SPELLS = [
  ["New books", [
    { id: "wish", name: "Wishing Book", say: "Write a subject. The book fills itself, and grows when files arrive.", fields: [["text", "What should the book be about?", "Everything about my car"]], button: "Write the book" },
    { id: "fuse", name: "Fusion", say: "Two books become one. Two tables are joined by what they share.", need: 2, fits: OPEN, button: "Join them" },
    { id: "sheet", name: "Exercise sheet", say: "Photos and screenshots of exercises become one sheet to edit and print.", custom: (s, ids) => { close(); location.href = `list.html#/sheet${ids?.[0] ? "/new?ids=" + ids.join() : ""}`; } },
    { id: "report", name: "Mixed report", say: "Charts, documents, slides and pictures bound in one PDF.", need: "many", fits: OPEN, fields: [["title", "Title", "My report"], ["intro", "Introduction (optional)", "", "area"]], ways: true, button: "Bind the report" },
    { id: "page", name: "One page", say: "A whole book on a single page.", need: 1, fits: OPEN, button: "Shrink it" },
    { id: "slides", name: "Slides", say: "One slide for each section, with its figures.", need: 1, fits: TEXT, button: "Make the slides" },
    { id: "yearbook", name: "Yearbook", say: "A year told by its files.", fields: [["year", "Year", String(new Date().getFullYear())]], button: "Write the yearbook" }]],
  ["Papers and money", [
    { id: "dossier", name: "Dossier", say: "Paste a list of required papers. It finds them and shows what is missing.", custom: dossier },
    { id: "total", name: "How much?", say: "A total from your receipts, with its calculation.", custom: total },
    { id: "form", name: "Fill in a form", say: "Your own details go into the empty places. You check them before a copy is made.", need: 1, fits: PDFLIKE, custom: forms },
    { id: "calendar", name: "Calendar", say: "The dates still to come in your files, for your phone.", button: "Make the calendar file" },
    { id: "duel", name: "Duel", say: "Where two books agree, and where they contradict each other.", need: 2, fits: OPEN, button: "Compare them", show: duel }]],
  ["Take things out", [
    { id: "harvest", name: "Harvest", say: "Every table or every picture of many books at once.", need: "any", fits: p => OPEN(p) && p.items.length > 0, fields: [["what", "What to collect", "", [["tables", "Tables, in one Excel file"], ["pictures", "Pictures, in one ZIP"]]]], button: "Collect" },
    { id: "deck", name: "Card deck", say: "Question cards to print and cut.", need: 1, fits: TEXT, button: "Make the cards" },
    { id: "template", name: "Template", say: "A document with blanks in place of dates, amounts and names.", need: 1, fits: p => OPEN(p) && /\.(docx|txt|md|html?|tex)$/i.test(p.file), button: "Make the template" },
    { id: "split", name: "Split", say: "One pile of scanned papers becomes separate books.", need: 1, fits: p => p.pages.length > 1, custom: split }]],
  ["Show it", [
    { id: "sorting", name: "The Great Sorting", say: "Watch your mess fly into place, and save it as a video.", custom: show3d },
    { id: "past", name: "Time travel", say: "The shelves as they were some months ago.", custom: show3d },
    { id: "museum", name: "Museum", say: "Chosen books become an exhibition to walk through, in one file.", need: "many", fits: OPEN, fields: [["title", "Name of the museum", "My museum"]], button: "Open the museum" },
    { id: "poster", name: "Poster", say: "One big page for a wall.", need: 1, fits: OPEN, button: "Make the poster" },
    { id: "site", name: "Project page", say: "A web page for a project, in one file.", project: true, fields: [["intro", "Introduction, in your words (optional)", "", "area"]], button: "Build the page" },
    { id: "readme", name: "README", say: "For a folder of code: what each file does and what it needs.", project: "code", button: "Write the README", show: (r, box) => box.append(h("pre", {}, r.text)) },
    { id: "booklet", name: "Booklet", say: "Pages arranged to print, fold and staple.", need: 1, fits: PDFLIKE, button: "Arrange the pages" },
    { id: "labels", name: "Labels", say: "For real binders, with a code your phone can read.", fields: [["by", "One label for each", "", [["subject", "Subject"], ["project", "Project"], ["kind", "Kind"]]]], button: "Make the labels" }]],
  ["Repair and protect", [
    { id: "remake", name: "Rebuild a page", say: "A photo of a page becomes a real page: text, pictures, frames and notes, each in its place.", need: 1, fits: PHOTO, custom: rebuild },
    { id: "restore", name: "Restore a scan", say: "Shadows and yellow paper disappear.", need: 1, fits: p => p.scanned.length > 0 || p.kind === "Picture", button: "Clean the pages" },
    { id: "repair", name: "Repair", say: "A damaged PDF, or a text with scrambled accents.", need: 1, fits: p => /\.(pdf|txt|csv|md|tsv|json|srt|html?)$/i.test(p.file), button: "Repair it" },
    { id: "ink", name: "Invisible ink", say: "A copy to share, with personal details painted over.", need: 1, fits: PDFLIKE, checks: [["mail", "Email addresses"], ["phone", "Phone numbers"], ["number", "Long numbers and bank accounts"], ["money", "Amounts"], ["date", "Dates"]], fields: [["words", "Names and other words, with commas", ""]], button: "Paint them over" },
    { id: "xray", name: "X-ray", say: "What a file says about you without showing it.", need: 1, button: "Look inside", show: xray },
    { id: "lock", name: "Lock", say: "A copy that opens only with a password.", need: 1, fits: PDFLIKE, fields: [["password", "Password, at least 6 characters", "", "secret"]], button: "Lock the copy" },
    { id: "keep", name: "Tidy copy, backup, health", say: "A clean second folder, a verified backup, a check for damage.", custom: keeper }]],
  ["Connect", [
    { id: "spirit", name: "The spirit of the library", say: "She sleeps in a corner. Wake her to find, answer, sum up, correct or translate.", custom: () => { close(); window.Spirit?.open(); } },
    { id: "phone", name: "From your phone", say: "Send photos to the shelf: as a sheet of exercises, one PDF, or a page in real text.", custom: () => { close(); location.href = "list.html#/phone"; } },
    { id: "links", name: "Browser, right-click, assistant", say: "Save web pages, send files from Windows, let Claude read the library.", custom: connect }]],
];
const ALL = new Map(SPELLS.flatMap(([, l]) => l).map(s => [s.id, s]));

/* ---------- the panel ---------- */
let box = null, last = null, body;
function open(spell, ids) {
  if (!box) { last = document.activeElement; box = h("aside", { id: "magic", role: "dialog", "aria-label": "Spellbook" }); document.body.append(box); }
  if (!SAVE) { frame("Spellbook"); body.append(h("p", {}, "This is a copy on the web, so the spells cannot run here. They work in the app on your computer."), list(null)); return; }
  spell ? cast(ALL.get(spell), ids || []) : contents(ids?.[0]);
}
function close() { if (!box) return; box.remove(); box = null; tell("close"); last?.focus?.(); }
function frame(name, back) {
  body = h("div", { class: "scroll" }); box.replaceChildren(h("header", {}, h("h2", {}, name), h("span", {}, back && h("button", { onclick: back }, "All spells"), " ", h("button", { onclick: close, id: "nomagic" }, "Close"))), body); body.scrollTop = 0;
}
function list(p) {
  return SPELLS.map(([g, l]) => { const mine = p ? l.filter(s => (s.need && (!s.fits || s.fits(p))) || s.project && p.project && (s.project !== "code" || p.kind === "Code")) : l; return mine.length > 0 && [h("h3", {}, g), h("ul", { class: "spells" }, mine.map(s => h("li", {}, h("button", { disabled: !SAVE, onclick: () => cast(s, p ? [p.id] : []) }, h("b", {}, s.name), h("span", {}, s.say)))))]; });
}
function forms(s, ids) {
  if (ids?.[0]) { close(); location.href = `list.html#/form/${ids[0]}`; return; } const l = Object.entries(window.FACTS?.of || {}).filter(([i, f]) => f.form && at(i)).sort((a, b) => b[1].form - a[1].form);
  body.append(h("p", {}, l.length ? "These books look like forms:" : "No book looks like an empty form. Open a book and choose “Fill in a form” there."), h("ul", { class: "spells" }, l.map(([i, f]) => h("li", {}, h("button", { onclick: () => forms(s, [i]) }, h("b", {}, title(at(i))), h("span", {}, `${f.form} empty places`))))));
}
function rebuild(s, ids) {
  if (ids?.[0]) { close(); location.href = `list.html#/remake/${ids[0]}`; return; } const pick = picker(s, []); body.append(h("form", { onsubmit: e => { e.preventDefault(); if (pick.chosen[0]) rebuild(s, pick.chosen); } }, pick.el, h("div", {}, h("button", { class: "main" }, "Open it"))));
}
function contents(id) { const p = id && at(id); frame(p ? "Spells for this book" : "Spellbook"); body.append(...[p ? h("p", {}, title(p)) : h("p", {}, "Spells never change your own files. New books land on the shelf, in the folders “Spellbook”, “Wishing books” and “Filled forms”."), list(p)].flat(4).filter(Boolean)); box.querySelector("#nomagic").focus({ preventScroll: true }); }

/* ---------- choosing books ---------- */
function picker(s, ids) {
  const max = s.need === 1 ? 1 : s.need === 2 ? 2 : 40, all = books().filter(p => !s.fits || s.fits(p)).sort((a, b) => fold(title(a)) < fold(title(b)) ? -1 : 1), chosen = ids.filter(i => all.some(p => p.id === i)).slice(0, max);
  const ul = h("ul", {}), note = h("p", { class: "chosen", "aria-live": "polite" }), q = h("input", { type: "search", placeholder: "Find a book", "aria-label": "Find a book" });
  const draw = () => {
    const w = fold(q.value).split(/\s+/).filter(Boolean), hit = all.filter(p => w.every(x => fold(`${title(p)} ${p.file} ${p.kind} ${p.subject} ${p.project || ""}`).includes(x))).sort((a, b) => chosen.includes(b.id) - chosen.includes(a.id)).slice(0, 80);
    ul.replaceChildren(...hit.map(p => h("li", {}, h("label", {}, h("input", { type: "checkbox", checked: chosen.includes(p.id), onchange: e => { if (e.target.checked) { if (max === 1) chosen.length = 0; else if (chosen.length >= max) chosen.shift(); chosen.push(p.id); } else chosen.splice(chosen.indexOf(p.id), 1); if (max < 3) draw(); say(); } }), h("span", {}, title(p), h("small", {}, `${p.kind}, ${p.file.split("/").pop()}`))))));
    if (!hit.length) ul.append(h("li", {}, h("p", {}, all.length ? "No book matches these words." : "No book of your library fits this spell.")));
  };
  const say = () => { note.textContent = s.need === "any" && !chosen.length ? "No choice means all books." : max === 1 ? chosen.length ? "Chosen: " + title(at(chosen[0])) : "Choose one book." : max === 2 ? chosen.length ? "Chosen: " + chosen.map(i => title(at(i)).slice(0, 50)).join(" + ") : "Choose two books." : `${chosen.length} chosen, in this order.`; note.dispatchEvent(new Event("change")); };
  q.oninput = draw; q.onkeydown = e => { if (e.key === "Enter") e.preventDefault(); }; draw(); say(); return { el: h("div", { class: "pick" }, q, ul, note), chosen, note };
}
function field([name, label, hint, kind]) {
  const e = Array.isArray(kind) ? h("select", { name }, kind.map(([v, t]) => h("option", { value: v }, t))) : kind === "area" ? h("textarea", { name, rows: 3 }) : h("input", { name, placeholder: hint || null, type: kind === "secret" ? "password" : "text", autocomplete: kind === "secret" ? "new-password" : "off" }); return h("label", { class: "f" }, h("span", {}, label), e);
}
function cast(s, ids) {
  frame(s.name, () => contents()); body.append(h("p", {}, s.say)); if (s.custom) return s.custom(s, ids);
  const pick = s.need && picker(s, ids), out = h("div", { "aria-live": "polite" }), go = h("button", { class: "main" }, s.button), ways = h("div", {});
  const projects = s.project && [...new Set(books().filter(p => p.project && (s.project !== "code" || p.kind === "Code")).map(p => p.project))].sort(), mine = ids[0] && at(ids[0])?.project;
  if (s.project && !projects.length) return body.append(h("p", { class: "bad" }, "No project was found in your folder. A project is a group of files that name each other or share a folder."));
  const how = {}; if (s.ways) { pick.note.addEventListener("change", () => ways.replaceChildren(...pick.chosen.map(i => { const p = at(i); how[i] ||= p.kind === "Data" || p.pages.length > 12 ? "short" : "whole"; return h("label", { class: "f" }, h("span", {}, title(p).slice(0, 90)), h("select", { onchange: e => { how[i] = e.target.value; }, value: how[i] }, h("option", { value: "whole", selected: how[i] === "whole" }, p.pages.length === 1 ? "The whole page" : `All ${p.pages.length} pages`), h("option", { value: "short", selected: how[i] === "short" }, p.kind === "Data" ? "Findings and charts" : "Main points and figures"))); }))); pick.note.dispatchEvent(new Event("change")); }
  const form = h("form", { onsubmit: async e => {
    e.preventDefault(); const d = Object.fromEntries(new FormData(form)); d.spell = s.id; if (pick) { if (s.need !== "any" && pick.chosen.length < (s.need === 2 ? 2 : 1)) return fail(out, s.need === 2 ? "Choose two books first." : "Choose a book first."); if (s.need === 1) d.id = pick.chosen[0]; else if (pick.chosen.length) d.ids = pick.chosen; } if (s.checks) d.hide = s.checks.map(c => c[0]).filter(k => form.elements["c-" + k].checked); if (s.ways) d.how = how;
    await run(d, go, out, s.show);
  } }, pick?.el, ways, projects && h("label", { class: "f" }, h("span", {}, "Project"), h("select", { name: "project" }, projects.map(p => h("option", { value: p, selected: p === mine }, p)))), s.checks?.map(([k, t]) => h("label", { class: "c" }, h("input", { type: "checkbox", name: "c-" + k, checked: k !== "date" && k !== "money" }), t)), s.fields?.map(field), h("div", {}, go), out);
  body.append(form); form.querySelector("input:not([type=checkbox]),select,textarea,button")?.focus({ preventScroll: true });
}
const fail = (out, t) => out.replaceChildren(h("p", { class: "bad", role: "alert" }, typeof t === "string" ? t : "Something went wrong. Your files are unchanged."));
let run = async function (d, go, out, show) {
  const name = go.textContent; go.disabled = true; go.textContent = "Working"; out.replaceChildren(); if (d.spell === "fuse") tell("fuse", { ids: d.ids });
  try {
    const r = await post("api/spell", d); if (!box) return r; const p = r.say && h("p", {}, r.say); const res = h("div", { class: "done" }, p, r.file && h("a", { class: "go", href: "made/" + encodeURIComponent(r.file), download: r.file }, `Download (${size(r.size)})`), r.shelf && h("p", {}, r.old ? "" : "It lands on the shelf in a few seconds.")); if (show) show(r, res); out.replaceChildren(res);
    if (r.shelf && !r.old) tell("shelf", { file: r.shelf, of: r.of || [], spell: d.spell }); else tell("failed", {}); return r;
  } catch (x) { tell("failed", {}); if (box) fail(out, x); } finally { go.disabled = false; go.textContent = name; }
}
const size = n => n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1000)) + " KB", money = (v, c) => `${v.toLocaleString("en", { minimumFractionDigits: 2, maximumFractionDigits: 3 })} ${c}`;

/* ---------- spells with their own forms ---------- */
function show3d(s) {
  const here = !!document.getElementById("scene"), go = r => { if (here) tell(s.id, { record: r }); else location.href = `index.html#${s.id}${r ? "-record" : ""}`; }; if (s.id === "past") return go();
  body.append(h("div", { style: "display:flex;gap:8px;flex-wrap:wrap;margin-top:14px" }, h("button", { class: "main", onclick: () => go(false) }, "Watch it"), h("button", { onclick: () => go(true) }, "Watch it and save the video")), h("p", { style: "margin-top:12px" }, "The titles of your books can be read in the video. Think of that before you share it."));
}
function dossier() {
  const t = h("textarea", { rows: 6, placeholder: "Passport\nDiploma\nProof of housing" }), go = h("button", { class: "main" }, "Find the papers"), out = h("div", {});
  const presets = { "Emergency binder": "Identity document\nInsurance\nBank details\nHousing contract\nMedical papers\nImportant contacts", "Travel": "Passport\nVisa\nTicket\nHousing\nInsurance\nInvitation letter", "Job application": "CV\nCover letter\nDiploma\nCertificate\nIdentity document" };
  body.append(h("form", { onsubmit: async e => {
    e.preventDefault(); go.disabled = true; try {
      const r = await post("api/spell", { spell: "match", text: t.value }), name = h("input", { value: "Dossier" }), bind = h("button", { class: "main", type: "button" }, "Bind the dossier"), res = h("div", { "aria-live": "polite" });
      const rows = r.rows.map(x => { const s = h("select", { "aria-label": x.line }, h("option", { value: "" }, "Missing"), x.options.map((o, i) => h("option", { value: o.id, selected: !i && x.sure }, `${o.title.slice(0, 60)}${o.private ? "" : ` (${o.file.split("/").pop().slice(0, 40)})`}`))); return { line: x.line, s, maybe: !x.sure && x.options.length > 0 }; });
      const lost = () => rows.filter(x => !x.s.value).length;
      bind.onclick = async () => { const d = { spell: "dossier", title: name.value, rows: rows.map(x => ({ line: x.line, id: x.s.value || null })) }; await run(d, bind, res); };
      out.replaceChildren(h("h3", {}, `${rows.length - lost()} of ${rows.length} papers found`), h("p", {}, "Check each choice. The names are only a guess."), h("div", { style: "display:grid;gap:12px;margin:12px 0" }, rows.map(x => h("label", { class: "f" }, h("span", {}, x.line, x.maybe ? ": nothing sure, but look at the choices" : ""), x.s)), h("label", { class: "f" }, h("span", {}, "Name of the dossier"), name)), bind, res);
    } catch (x) { fail(out, x); } go.disabled = false; } },
  h("label", { class: "f" }, h("span", {}, "One paper on each line"), t), h("div", { style: "display:flex;flex-wrap:wrap;gap:8px" }, Object.entries(presets).map(([n, v]) => h("button", { type: "button", onclick: () => { t.value = v; t.focus(); } }, n))), h("div", {}, go), out)); t.focus({ preventScroll: true });
}
function total(s, ids, q) {
  const t = h("input", { placeholder: "Total electricity 2026", value: q || "" }), go = h("button", { class: "main" }, "Calculate"), out = h("div", {}), file = h("button", { type: "button" }, "All receipts as a table"), res = h("div", {});
  file.onclick = () => run({ spell: "expense_file" }, file, res);
  const form = h("form", { onsubmit: async e => { e.preventDefault(); go.disabled = true; try {
    const r = await post("api/spell", { spell: "total", text: t.value }), sums = Object.entries(r.sums);
    out.replaceChildren(h("div", { class: "done" }, h("h2", {}, sums.length ? sums.map(([c, v]) => money(v, c)).join(" + ") : "No receipt matches"), r.rows.length > 0 && h("table", {}, r.rows.map(x => h("tr", {}, h("td", {}, h("a", { href: page(x.id, x.page) }, x.title), h("br"), h("small", {}, [x.day, x.twin ? "same reference as another file, not counted" : x.sure ? "" : "the largest amount, please check"].filter(Boolean).join(", "))), h("td", { class: "n" }, x.twin ? h("del", {}, money(x.value, x.cur)) : money(x.value, x.cur))))), h("p", {}, r.rows.length ? "Amounts are read automatically. Check them before you rely on them." : "Only receipts and invoices with a readable amount are counted.")));
  } catch (x) { fail(out, x); } go.disabled = false; } }, h("label", { class: "f" }, h("span", {}, "What, and when? Leave it empty for everything"), t), h("div", { style: "display:flex;gap:8px;flex-wrap:wrap" }, go, file), res, out); body.append(form); t.focus({ preventScroll: true }); if (q) form.requestSubmit();
}
function split(s, ids) {
  const pick = picker(s, ids), r = h("input", { placeholder: "1-3, 4-6" }), go = h("button", { class: "main" }, "Split the book"), out = h("div", {}), why = h("p", {}), look = async () => { if (!pick.chosen[0]) return; try { const v = await post("api/spell", { spell: "cuts", id: pick.chosen[0] }); r.value = v.ranges; why.textContent = v.why.length ? `Proposed cuts. ${v.why.join(". ")}.` : `No sign of separate papers was found in its ${v.pages} pages. Write the pages yourself.`; } catch (x) { fail(out, x); } };
  pick.note.addEventListener("change", look); body.append(h("form", { onsubmit: e => { e.preventDefault(); if (!pick.chosen[0]) return fail(out, "Choose a book first."); run({ spell: "split", id: pick.chosen[0], ranges: r.value }, go, out); } }, pick.el, why, h("label", { class: "f" }, h("span", {}, "Pages of each new book"), r), h("div", {}, go), out)); look();
}
function xray(r, out) {
  const id = [...box.querySelectorAll(".pick input:checked")][0]; out.append(r.rows.length ? h("table", {}, r.rows.map(([k, v]) => h("tr", {}, h("td", {}, k), h("td", {}, v)))) : h("p", {}, "The file holds no hidden details."), ...r.warn.map(w => h("p", { class: "bad", style: "margin:0;width:100%" }, w)));
  if (r.can && r.rows.length) { const b = h("button", { type: "button" }, "Make a copy without them"), res = h("div", {}), pid = lastId; b.onclick = () => run({ spell: "scrub", id: pid }, b, res); out.append(b, res); } void id;
}
let lastId = null; const post0 = post; async function remember(d) { if (d.id) lastId = d.id; }
function duel(r, out) {
  const a = title(at(r.a)), b = title(at(r.b)); const li = (t, l) => l?.length > 0 && [h("h3", { style: "margin-top:8px" }, t), h("ul", { style: "margin:0;padding-left:1.1em" }, l.map(x => h("li", {}, x)))];
  if (r.clash.length) out.append(h("h3", { style: "margin:0" }, "They contradict each other"), h("table", {}, h("tr", {}, h("th", {}), h("th", {}, a.slice(0, 44)), h("th", {}, b.slice(0, 44))), r.clash.map(x => h("tr", {}, h("td", {}, x[0]), h("td", {}, x[1]), h("td", {}, x[2])))));
  const c = r.rows; if (c?.changed) { out.append(...[c.changed.length > 0 && h("table", {}, c.changed.map(x => h("tr", {}, h("td", {}, h("del", {}, x[0])), h("td", {}, h("ins", {}, x[1]))))), li(`Only in “${b.slice(0, 50)}”`, c.added), li(`Only in “${a.slice(0, 50)}”`, c.removed)].flat(3).filter(Boolean)); }
  if (r.same != null) out.append(h("p", {}, `${r.same.toLocaleString("en")} rows are exactly the same.`)); out.append(...[li(`Only in “${a.slice(0, 50)}”`, !c?.changed && r.only[0]), li(`Only in “${b.slice(0, 50)}”`, !c?.changed && r.only[1]), li("In common", r.common)].flat(3).filter(Boolean));
}
async function keeper() {
  let p = {}; try { p = await (await fetch("api/places")).json(); } catch { return fail(body, "The library server is not answering."); }
  const bar = h("progress", { max: 1, value: 0, hidden: true }), say = h("p", { role: "status" }), to = h("input", { value: p.tidy || "" }), disk = h("input", { value: p.disks?.[0] || "", placeholder: "E:\\", list: "disks" }); const btns = [];
  const start = async d => { btns.forEach(b => b.disabled = true); say.textContent = "Starting"; try { const mine = (await post("api/keep", d)).run; bar.hidden = false; const look = async () => { const s = await (await fetch("api/work?run=" + mine)).json(); if (s.busy) { bar.max = s.total || 1; bar.value = s.done || 0; say.textContent = s.total ? `${s.done} of ${s.total}` : "Working"; return setTimeout(look, 400); } bar.hidden = true; say.textContent = s.say; say.className = s.ok ? "done" : "bad"; btns.forEach(b => b.disabled = false); }; look(); } catch (x) { say.textContent = typeof x === "string" ? x : "It could not start."; say.className = "bad"; btns.forEach(b => b.disabled = false); } };
  const b = (t, f) => { const e = h("button", { class: "main", type: "button", onclick: f }, t); btns.push(e); return e; };
  body.append(h("div", { style: "display:grid;gap:12px;justify-items:start;margin-top:12px" }, say, bar,
    h("h3", {}, "Tidy copy"), h("p", {}, "A second folder with clear names, sorted by subject, without duplicates. Your first folder stays as it is. A table says where each file came from."), h("label", { class: "f", style: "width:100%" }, h("span", {}, "New folder"), to), b("Make the tidy copy", () => start({ do: "tidy", path: to.value })),
    h("h3", {}, "Backup"), h("p", {}, "Copies what is new to another disk, then reads every copy again to be sure. Earlier versions are kept."), h("label", { class: "f", style: "width:100%" }, h("span", {}, p.disks?.length ? "Disk or folder" : "No other disk was found. Plug one in, or write a folder"), disk, h("datalist", { id: "disks" }, p.disks?.map(d => h("option", { value: d })))), b("Back up now", () => start({ do: "backup", path: disk.value })),
    h("p", {}, h("a", { href: "list.html#/care" }, "Your notes and corrections"), " are copied by themselves, every day you change something."), h("h3", {}, "Health"), h("p", {}, "Reads every file again and compares it with the first time. A silent change is the sign of a failing disk."), b("Check every file", () => start({ do: "check" }))));
}
function connect() {
  const clip = `javascript:(()=>{const w=open('${location.origin}/clip.html','papershelf','width=520,height=420');const d=document.cloneNode(true);d.querySelectorAll('script,style,noscript,iframe,svg,nav,form').forEach(e=>e.remove());const m={papershelf:1,title:document.title,url:location.href,html:(d.querySelector('article,main')||d.body).innerHTML.slice(0,4e6)};addEventListener('message',e=>{if(e.source===w&&e.data==='ready')w.postMessage(m,'${location.origin}')})})()`;
  const where = h("pre", {}, "Reading"); fetch("api/where").then(r => r.json()).then(r => { where.textContent = JSON.stringify({ mcpServers: { papershelf: { command: "papershelf", args: ["mcp", r.library] } } }, null, 2); });
  body.append(h("div", { style: "display:grid;gap:12px;justify-items:start" },
    h("h3", {}, "Save web pages"), h("p", {}, "Drag this button to the bookmarks bar of your browser. On any page, press it: the text goes to your shelf."), h("a", { class: "go", href: clip, onclick: e => e.preventDefault() }, "Shelve this page"), h("p", {}, "Some sites block such buttons. Then save the page as PDF and drop it here."),
    h("h3", {}, "Right-click in Windows"), h("p", {}, "Run this once in a console. Then right-click any file, Send to, Papershelf library."), h("pre", {}, "papershelf sendto"),
    h("h3", {}, "Ask Claude about your library"), h("p", {}, "The library speaks MCP, the language assistants use for tools. Add this to the settings of Claude Desktop. It can only read, and private files stay hidden. What it reads is sent to that assistant."), where));
}

/* Words in the search box that are really wishes. */
function hear(q) {
  if (!SAVE) return false; const f = fold(q).trim(); let m = f.match(/^(?:everything|all|tout|toutes?)(?: i (?:know|have))? (?:about|on|sur|concernant) (.{2,})/) || f.match(/^(?:write|make|create|ecris|fais|cree)(?: me| moi)? (?:a |un )?(?:book|livre) (?:about|on|sur) (.{2,})/);
  if (m) { open("wish"); const i = body.querySelector("input[name=text]"); i.value = q.trim(); body.querySelector("form").requestSubmit(); return true; }
  if (/^(total|how much|combien)\b/.test(f)) { open(); frame("How much?", () => contents()); total(null, [], q.trim()); return true; }
  return false;
}
addEventListener("keydown", e => { if (box && e.key === "Escape") { e.stopImmediatePropagation(); close(); } }, true);
const run0 = run; run = async (d, ...a) => { remember(d); return run0(d, ...a); };
window.Magic = { open, close, hear, post: post0, spells: ALL, get on() { return !!box; }, save: SAVE, add: ADD };
})();
