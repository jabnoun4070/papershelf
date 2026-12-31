/* The quick panel: files on a tray, tasks to choose, and what came out with its receipt. In the plain list and in the small window. */
"use strict";
(() => {
const A = window.App, own = !A, LIB = window.LIBRARY;
const h = A?.h || ((t, a = {}, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) { if (v == null || v === false) continue; if (n.startsWith("on")) e.addEventListener(n.slice(2), v); else if (n === "value") e.value = v; else if (n === "style") Object.assign(e.style, v); else e.setAttribute(n, v === true ? "" : v); } e.append(...k.flat(9).filter(x => x != null && x !== false)); return e; });
const get = async u => { const r = await fetch(u, {cache: "no-store"}), d = await r.json().catch(() => ({})); if (!r.ok) throw d.error || "It could not be done."; return d; };
const post = async d => { let r; try { r = await fetch("api/quick", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(d)}); } catch { throw "The library server is not answering. Start it again."; } const v = await r.json().catch(() => ({})); if (!r.ok) throw v.error || "It could not be done."; return v; };
const why = e => typeof e === "string" ? e : "It could not be done.", size = n => n < 1e3 ? `${n} B` : n < 1e6 ? `${Math.round(n / 1e3)} KB` : `${(n / 1e6).toFixed(1)} MB`;
const load = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, keep = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* storage is off */ } };

const EXTRACT = {tables: "Tables", figures: "Figures", pictures: "Pictures stored in the file", equations: "Equations", references: "References", text: "Plain text", code: "Programs", links: "Links", outline: "Outline", pages: "Pages as pictures"};
const TABLES = {xlsx: "Excel", csv: "CSV", tex: "LaTeX", docx: "Word", md: "Markdown", json: "JSON", html: "Web page", png: "Picture"}, REFS = {bib: "BibTeX", ris: "RIS", json: "CSL-JSON", txt: "Text"};
const FIELDS = {title: "Title", authors: "Authors", year: "Year", doi: "DOI", arxiv: "arXiv number", kind: "Kind", subject: "Subject", language: "Language", keywords: "Keywords", abstract: "Abstract", introduction: "Introduction", method: "Method", data: "Data", results: "Results", discussion: "Discussion", limitations: "Limitations", conclusion: "Conclusion", sections: "All sections", paragraphs: "Paragraphs", sentences: "Sentences", tables: "Tables", figures: "Figures", equations: "Equations", code: "Programs", references: "References", citations: "Citations and their sentences", links: "Links", numbers: "Numbers and their sentences"};
const TASKS = [
  ["convert", "Convert", "Word, PDF, LaTeX, slides and more"], ["translate", "Translate", "Another language, the same look"], ["extract", "Take out", "Tables, figures, equations, references"], ["analyse", "Analyse", "Counts, balance, things to check"], ["summarise", "Summarise", "Its own main sentences, with pages"],
  ["annotate", "To JSON", "The fields you choose, for data work"], ["compare", "Compare two", "What changed between two versions"], ["pdf", "Work on a PDF", "Join, choose pages, make smaller, lock"], ["rebuild", "Rebuild a scan", "Real text from a photo or a scan"]];
const COUNT = {words: "words", tables: "tables", figures: "figures", equations: "equations", references: "references", links: "links", code: "programs"};
const TONGUES = {en: "English", fr: "French", ar: "Arabic", es: "Spanish", de: "German", it: "Italian"};
const start = {on: ["convert"], to: ["docx"], lang: "", look: "same", into: "fr", as: ["same"], what: ["tables", "references"], tables: ["xlsx"], refs: ["bib"], analyse: [], size: "middle", summary: [], fields: ["title", "authors", "year", "keywords", "abstract", "sections", "tables", "references"], own: "", places: false, pictures: false, one: false, pdf: "smaller", pages: "", each: 1, word: "", rebuild: "readable"};
let S = null, box = null, tray = [], set = {...start, ...load("papershelf-quick", {})}, open = new Set(), going = new Map(), told = "", kept = 0;
const save = () => { keep("papershelf-quick", {...set, word: "", pages: ""}); keep("papershelf-tray", tray); };

/* ---------- the tray ---------- */
const same = (a, b) => a.file ? a.file === b.file : a.book === b.book;
function put(list) { for (const x of list) if (!x.gone && !tray.some(y => same(x, y))) tray.push(x); told = ""; save(); draw(); }
async function send(files) {
  const all = [...files]; let n = 0; const bar = box.querySelector(".qdrop p");
  for (const f of all) { if (bar) bar.textContent = all.length > 1 ? `Taking file ${++n} of ${all.length}` : "Taking the file";
    try { const r = await fetch("api/quick/take", {method: "POST", headers: {"Content-Type": "application/x-papershelf", "X-Name": encodeURIComponent(f.name)}, body: f}), d = await r.json(); if (!r.ok) throw d.error; put([d]); } catch (e) { told = typeof e === "string" ? e : `${f.name} could not be taken. A folder cannot be dropped here: choose its files.`; } }
  draw();
}
function finder() {
  const out = h("ul", {class: "qfound"}), q = h("input", {type: "search", id: "qbook", placeholder: "A word of the title", autocomplete: "off", dir: "auto", oninput: look, onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); out.querySelector("button")?.click(); } }});
  const flat = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  function look() { const w = flat(q.value).split(/\s+/).filter(Boolean); out.replaceChildren(...(w.length ? LIB.papers.filter(p => !p.private && !p.edition_of && w.every(x => flat(p.title + " " + p.authors.join(" ") + " " + (p.year || "")).includes(x))).slice(0, 6) : []).map(p => h("li", {}, h("button", {type: "button", onclick: () => { put([{book: p.id, name: p.title, what: p.what || p.kind}]); document.getElementById("qbook")?.focus(); }}, h("bdi", {}, p.title), h("small", {}, h("bdi", {}, [p.authors[0], p.year].filter(Boolean).join(", ") || p.kind)))))); }
  return h("div", {class: "qbooks"}, h("label", {for: "qbook"}, "Or a book of your library"), q, out);
}
function top() {
  const pick = h("input", {type: "file", multiple: true, hidden: true, onchange: e => { send(e.target.files); e.target.value = ""; }});
  const drop = h("div", {class: "qdrop"}, h("p", {}, tray.length ? "Drop more files here" : "Drop files here. They are only read, and they do not enter your library."), h("button", {class: "btn", type: "button", onclick: () => pick.click()}, "Choose files"), pick);
  const chips = tray.length > 0 && h("ul", {class: "qtray", "aria-label": "Files on the tray"}, tray.slice(0, 40).map(x => h("li", {}, h("bdi", {}, x.name), h("small", {}, x.book ? "from the library" : x.what), h("button", {type: "button", "aria-label": `Take ${x.name} off the tray`, onclick: () => { tray = tray.filter(y => y !== x); save(); draw(); }}, "×"))), tray.length > 40 && h("li", {}, `and ${tray.length - 40} more`));
  return h("section", {class: "sheet qtop"}, h("div", {class: tray.length ? "qin some" : "qin"}, drop, finder()), chips, tray.length > 1 && h("button", {class: "link", type: "button", onclick: () => { tray = []; save(); draw(); }}, "Empty the tray"));
}

/* ---------- the tasks ---------- */
const flip = (l, k) => l.includes(k) ? l.filter(x => x !== k) : [...l, k];
function ticks(name, all, key, some) { return h("fieldset", {class: "qset"}, h("legend", {}, name), h("div", {}, Object.entries(all).filter(([k]) => !some || some.includes(k)).map(([k, t]) => h("label", {class: "qtick"}, h("input", {type: "checkbox", checked: set[key].includes(k), onchange: () => { set[key] = flip(set[key], k); save(); redo(); }}), h("span", {}, t))))); }
function ones(name, all, key) { return h("fieldset", {class: "qset"}, h("legend", {}, name), h("div", {}, Object.entries(all).map(([k, t]) => h("label", {class: "qtick"}, h("input", {type: "radio", name: "q-" + key, checked: set[key] === k, onchange: () => { set[key] = k; save(); redo(); }}), h("span", {}, t))))); }
const line = (label, key, more = {}) => h("label", {class: "qline"}, h("span", {}, label), h("input", {value: set[key], autocomplete: "off", ...more, oninput: e => { set[key] = e.target.value; save(); ready(); }}));
const yes = (label, key) => h("label", {class: "qtick"}, h("input", {type: "checkbox", checked: set[key], onchange: e => { set[key] = e.target.checked; save(); }}), h("span", {}, label));
const report = {html: "Web page", pdf: "PDF", docx: "Word", md: "Markdown", json: "JSON"}, text = {docx: "Word", pdf: "PDF", md: "Markdown", txt: "Text", tex: "LaTeX", html: "Web page"};
function options(k) {
  if (k === "translate") return [ones("Into", TONGUES, "into"), ticks("As", {same: "The same file, with its look", docx: "Word", pdf: "PDF"}, "as"), h("p", {class: "note"}, "In a Word file, slides, a workbook, a web page or a text, only the words change: styles, pictures, tables and margins stay. A PDF becomes a Word file with the look of its pages. A photo is rebuilt from its words."), h("p", {class: "note"}, "Warqa's mind translates. When she uses a service on the internet, the text goes to that service.")];
  if (k === "convert") return [ticks("Into", S.formats, "to"), h("label", {class: "qline"}, h("span", {}, "Language"), h("select", {onchange: e => { set.lang = e.target.value; save(); }}, h("option", {value: ""}, "As it is"), Object.entries(TONGUES).map(([v, t]) => h("option", {value: v, selected: set.lang === v}, t)))), set.to.includes("docx") && [ones("As Word", {same: "Looks like the original", clean: "Clean text, to go on writing"}, "look"), h("p", {class: "note"}, set.look === "clean" ? "Headings, paragraphs, tables and references in one plain style." : "Every page keeps its fonts, tables, colours, logos, stamps, headers and footers, and its text can be edited. This is for a PDF or a photo; a photographed page takes about a minute.")], set.to.includes("pptx") && h("p", {class: "note"}, "Slides show the main sentences, figures and tables of each section. The whole text goes to the notes."), (set.to.includes("xlsx") || set.to.includes("csv")) && h("p", {class: "note"}, "Excel and CSV take the tables only.")];
  if (k === "extract") return [ticks("What", EXTRACT, "what"), set.what.includes("tables") && ticks("Tables as", TABLES, "tables"), set.what.includes("references") && ticks("References as", REFS, "refs")];
  if (k === "analyse") return [h("p", {class: "note"}, "The result is shown here. Every number is counted in the file, and the list to check points at facts, not opinions."), ticks("Also as a file", report, "analyse")];
  if (k === "summarise") return [ones("Length", {short: "Short", middle: "Middle", long: "Long"}, "size"), h("p", {class: "note"}, "Nothing is rewritten: these are the sentences of the text that say most."), ticks("Also as a file", text, "summary")];
  if (k === "annotate") return [ticks("Fields", FIELDS, "fields"), line("Fields of your own, with commas", "own", {placeholder: "learning rate, number of speakers", dir: "auto"}), h("p", {class: "note"}, "For your own fields, the best matching sentences are given with their page. Check them before you use them."), h("div", {class: "qset"}, h("div", {}, yes("Add the place on the page", "places"), yes("Add the pictures", "pictures"), tray.length > 1 && yes("One line for each file, in one JSONL file", "one")))];
  if (k === "compare") return [h("p", {class: "note"}, "Put two files on the tray: first the old version, then the new one. They can have different formats. You get a page with every change, and a list of the numbers that changed.")];
  if (k === "pdf") return [ones("What", {smaller: "Make it smaller", join: "Join all files in one PDF", pages: "Keep some pages", split: "Split it", lock: "Lock it with a password", clean: "Remove hidden details"}, "pdf"), set.pdf === "pages" && line("Pages", "pages", {placeholder: "1-3, 7, 12-", inputmode: "text"}), set.pdf === "split" && line("Pages in each part", "each", {type: "number", min: 1, max: 1000}), set.pdf === "lock" && line("Password, at least 6 characters", "word", {type: "password", autocomplete: "new-password"}), set.pdf === "lock" && h("p", {class: "note"}, "Nobody can recover it for you."), set.pdf === "clean" && h("p", {class: "note"}, "Your name, the program, dates and the place of a photo are taken out. This also works on Word, PowerPoint, Excel and pictures.")];
  return [ones("How", {readable: "Same look, with text that can be searched and copied", redraw: "Draw the page again with real letters and lines"}, "rebuild"), set.rebuild === "redraw" && h("p", {class: "note"}, S.eyes ? "This is slow: about a minute for a page. It takes 12 pages at most." : "The eyes of the library are needed for this. They are not on this computer yet: open a photo in the library and press “Rebuild this page” to get them.")];
}
function steps() {
  const s = [];
  for (const k of set.on) {
    if (k === "translate") s.push({do: k, lang: set.into, to: set.as}); if (k === "convert") s.push({do: k, to: set.to, ...(set.look === "clean" ? {look: "clean"} : {}), ...(set.lang ? {lang: set.lang} : {})}); if (k === "extract") s.push({do: k, what: set.what, tables: set.tables, refs: set.refs}); if (k === "analyse") s.push({do: k, to: set.analyse}); if (k === "summarise") s.push({do: k, size: set.size, to: set.summary});
    if (k === "annotate") s.push({do: k, fields: set.fields, own: set.own.split(/[,;،]/).map(x => x.trim()).filter(Boolean), places: set.places, pictures: set.pictures, one: set.one && tray.length > 1}); if (k === "compare") s.push({do: k});
    if (k === "pdf") s.push({do: set.pdf, ...(set.pdf === "pages" ? {pages: set.pages} : set.pdf === "split" ? {each: +set.each || 1} : set.pdf === "lock" ? {word: set.word} : {})}); if (k === "rebuild") s.push({do: set.rebuild});
  }
  return s;
}
function from(list) {                           // a recipe shows its choices, so they can be changed before it runs
  const on = []; for (const s of list) { const k = {smaller: "pdf", join: "pdf", pages: "pdf", split: "pdf", clean: "pdf", readable: "rebuild", redraw: "rebuild"}[s.do] || s.do; if (!on.includes(k)) on.push(k);
    if (s.do === "translate") Object.assign(set, {into: s.lang, as: [...s.to]}); if (s.do === "convert") Object.assign(set, {to: [...s.to], lang: s.lang || "", look: s.look || "same"}); if (s.do === "extract") Object.assign(set, {what: [...s.what], tables: s.tables?.length ? [...s.tables] : set.tables, refs: s.refs?.length ? [...s.refs] : set.refs}); if (s.do === "analyse") set.analyse = [...(s.to || [])]; if (s.do === "summarise") Object.assign(set, {size: s.size || "middle", summary: [...(s.to || [])]});
    if (s.do === "annotate") Object.assign(set, {fields: [...s.fields], own: (s.own || []).join(", "), places: !!s.places, pictures: !!s.pictures, one: !!s.one}); if (k === "pdf") Object.assign(set, {pdf: s.do, pages: s.pages || "", each: s.each || 1}); if (k === "rebuild") set.rebuild = s.do; }
  set.on = on; save(); draw(); box.querySelector(".qgo")?.focus({preventScroll: true});
}
const missing = () => !tray.length ? "Put a file on the tray first." : !set.on.length ? "Choose a task." : set.on.includes("compare") && tray.length !== 2 ? "Comparing needs exactly two files." : set.on.includes("pdf") && set.pdf === "join" && tray.length < 2 ? "Joining needs at least two files." : set.on.includes("convert") && !set.to.length ? "Choose a format." : set.on.includes("translate") && !set.as.length ? "Choose a format." : set.on.includes("extract") && !set.what.length ? "Choose what to take out." : set.on.includes("annotate") && !set.fields.length && !set.own.trim() ? "Choose at least one field." : set.on.includes("pdf") && set.pdf === "pages" && !set.pages.trim() ? "Write the pages you want." : set.on.includes("pdf") && set.pdf === "lock" && set.word.length < 6 ? "Choose a password with at least 6 characters." : "";
function ready() { const b = box?.querySelector(".qgo"), p = box?.querySelector(".qwhy"); if (b) { const m = missing(); b.disabled = !!m; p.textContent = told || m; p.classList.toggle("bad", !!told); } }
function redo() { const old = document.activeElement, at = old && box.contains(old) ? [...box.querySelectorAll("input,button")].indexOf(old) : -1; box.querySelector(".qdo").replaceWith(middle()); if (at >= 0) box.querySelectorAll("input,button")[at]?.focus({preventScroll: true}); ready(); }
function middle() {
  const tiles = h("div", {class: "qtiles"}, TASKS.map(([k, t, d]) => h("button", {type: "button", class: "qtile", "aria-pressed": String(set.on.includes(k)), onclick: () => { set.on = k === "translate" && set.on.join() === "convert" ? [k] : flip(set.on, k); save(); redo(); }}, h("b", {}, t), h("span", {}, d))));
  const mine = S.recipes, name = h("input", {id: "qname", maxlength: 60, placeholder: "Name of the recipe", "aria-label": "Name of the recipe", dir: "auto"});
  const go = async e => { e.target.disabled = true; told = ""; try { const j = await post({do: "start", inputs: tray.map(x => x.file ? {file: x.file} : {book: x.book, name: x.name}), steps: steps()}); S.jobs.unshift(j); open.clear(); open.add(j.id); set.word = ""; results(); follow(j.id); box.querySelector(".qout").scrollIntoView({block: "nearest", behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth"}); } catch (x) { told = why(x); } ready(); };
  return h("section", {class: "sheet qdo"}, h("h2", {}, "What to do"), h("div", {class: "qready"}, [...S.ready, ...mine].map(r => h("span", {class: "qrec"}, h("button", {type: "button", onclick: () => from(r.steps)}, mine.includes(r) ? h("bdi", {}, r.name) : r.name), mine.includes(r) && h("button", {type: "button", class: "x", "aria-label": `Forget the recipe ${r.name}`, onclick: async () => { S.recipes = (await post({do: "forget", id: r.id})).recipes; redo(); }}, "×")))),
    tiles, set.on.length > 0 && h("div", {class: "qopts"}, TASKS.filter(([k]) => set.on.includes(k)).map(([k, t]) => h("div", {class: "qopt"}, set.on.length > 1 && h("h3", {}, t), options(k)))),
    h("div", {class: "qrun"}, h("button", {type: "button", class: "btn main qgo", onclick: go}, tray.length > 1 ? `Do it with ${tray.length} files` : "Do it"), h("p", {class: "qwhy", role: "status"})),
    set.on.length > 0 && h("details", {class: "qkeep"}, h("summary", {}, "Keep these choices as a recipe"), h("div", {}, name, h("button", {type: "button", class: "btn", onclick: async () => { try { S.recipes = (await post({do: "keep", name: name.value, steps: steps()})).recipes; redo(); } catch (x) { told = why(x); ready(); } }}, "Keep it"))));
}

/* ---------- what came out ---------- */
async function follow(id) {
  if (going.has(id)) return; going.set(id, 1);
  for (;;) { await new Promise(r => setTimeout(r, 450)); let j; try { j = await get("api/quick/" + id); } catch { break; } const i = S.jobs.findIndex(x => x.id === id); if (i < 0) break; const more = S.jobs[i].items.length !== j.items.length || S.jobs[i].state !== j.state; S.jobs[i] = j; if (!box?.isConnected) break;
    const b = box.querySelector(`[data-job="${id}"]`); if (more || !b) results(); else { const p = b.querySelector("progress"), t = b.querySelector(".qnow"); if (p) { p.max = j.total; p.value = j.done; } if (t) t.textContent = j.now; }
    if (!["waiting", "busy"].includes(j.state)) break; }
  going.delete(id);
}
const percent = ([a, b]) => b ? (a === b ? "100" : Math.min(99.9, Math.floor(1000 * a / b) / 10).toFixed(1)) : "100";
function receipt(r) {
  const rows = Object.keys(COUNT).filter(k => r[k]).map(k => h("li", {class: r[k][0] < r[k][1] ? "less" : ""}, k === "words" ? h("b", {}, `${percent(r[k])}%`) : h("b", {}, `${r[k][0]} / ${r[k][1]}`), " ", COUNT[k]));
  const pics = r.equations && r.formulas != null && r.formulas < r.equations[1] ? r.equations[1] - r.formulas : 0;
  return h("div", {class: "qrec-t"}, h("p", {}, "Kept in ", h("b", {}, r.title), ":"), h("ul", {class: "qnums"}, rows), pics > 0 && h("p", {class: "note"}, `${pics} of the equations are pictures, because the file holds no formula for them. Read them on the workbench to have the formula.`), r.missing?.length > 0 && r.words[0] < r.words[1] && h("p", {class: "note"}, "Words not found again: ", h("bdi", {}, r.missing.join(", "))), r.notes.map(n => h("p", {class: "note"}, n)));
}
function file(j, i, k) {
  const f = j.items[i].files[k], u = `quick/${j.id}/${i}/${k}`, ends = f.name.split(".").pop().toLowerCase(), say = h("span", {class: "note", role: "status"});
  const act = (t, d, ok) => h("button", {type: "button", class: "link", onclick: async e => { e.target.disabled = true; try { const r = await post({do: d, id: j.id, item: i, k}); await ok?.(r); } catch (x) { say.textContent = why(x); } e.target.disabled = false; }}, t);
  return h("li", {}, h("a", {href: u, download: f.name}, h("bdi", {}, f.path.includes("/") && j.items[i].files.length > 1 ? f.path.split("/").slice(-2).join("/") : f.name)), h("small", {}, size(f.size)), h("span", {class: "qacts"}, act("Open", "open"), ["bib", "ris", "txt", "md", "json", "csv", "tex"].includes(ends) && act("Copy", "text", async r => { await navigator.clipboard.writeText(r.text); say.textContent = "Copied"; }), act("Put on the shelf", "shelve", r => { say.textContent = r.say; }), act("Use it next", "again", r => { tray = []; put(r.files); scrollTo({top: 0}); })), say);
}
const LANGS = {en: "English", fr: "French", ar: "Arabic", es: "Spanish", de: "German", it: "Italian"};
const ease = v => v < 10 ? "very hard" : v < 30 ? "hard, for specialists" : v < 50 ? "for students" : v < 60 ? "fairly hard" : v < 70 ? "plain" : "easy";
function analysis(a) {
  const n = [["pages", "pages"], ["words", "words"], ["sentences", "sentences"], ["words in a sentence", "words in a sentence"], ["minutes to read", "minutes to read"], ["tables", "tables"], ["figures", "figures"], ["equations", "equations"], ["references", "references"]].filter(([k]) => a[k]), most = Math.max(1, ...(a.sections || []).map(s => s.words)), years = Object.entries(a["years of the references"] || {});
  return h("div", {class: "qan"}, h("p", {}, [a.kind, a.subject, LANGS[a.language], a.year].filter(Boolean).map((x, i) => [i ? ", " : "", h("span", {}, String(x))])), h("dl", {class: "qdl"}, n.map(([k, t]) => h("div", {}, h("dd", {}, a[k].toLocaleString("en")), h("dt", {}, t)))),
    a["reading ease"] != null && h("p", {}, "Reading ease: ", h("b", {}, `${a["reading ease"]} / 100`), ", ", h("span", {}, ease(a["reading ease"]))),
    a["to check"] && [h("h4", {}, "Worth a look"), h("ul", {class: "qcheck"}, a["to check"].map(x => h("li", {}, h("span", {}, x.say), x.where && [" ", h("small", {}, `page ${x.where[0]}`)])))],
    a.sections?.length > 1 && h("details", {}, h("summary", {}, "Sections and their weight"), h("ul", {class: "qbars"}, a.sections.map(s => h("li", {}, h("bdi", {}, s.title), h("span", {}, h("i", {style: {width: `${Math.max(1, 100 * s.words / most)}%`}})), h("small", {}, s.words.toLocaleString("en")))))),
    a["main words"] && h("p", {class: "qwords"}, h("span", {}, "Main words:"), " ", h("bdi", {}, Object.entries(a["main words"]).map(([k, v]) => `${k} (${v})`).join(", "))),
    years.length > 1 && h("p", {}, `${a["references of the last five years"]}% of the references are from the last five years. The oldest is from ${years[0][0]}.`));
}
const NONE = {tables: "No table was found.", figures: "No figure was found.", pictures: "No stored picture was found.", equations: "No equation was found.", references: "No reference list was found.", code: "No program was found.", links: "No link was found.", outline: "No heading was found.", pages: "This file has no pages.", png: "These tables have no picture."};
function item(j, i) {
  const x = j.items[i], many = j.inputs.length > 1; if (!x.files.length && !x.error && !x.say?.length && !x.analysis && !x.summary) return null;
  return h("div", {class: "qitem"}, many && h("h4", {}, x.group ? "All files" : h("bdi", {}, x.name)), x.error && h("p", {class: "bad"}, x.error), x.files.length > 0 && h("ul", {class: "qfiles"}, x.files.slice(0, 30).map((_, k) => file(j, i, k)), x.files.length > 30 && h("li", {}, `and ${x.files.length - 30} more. Take them all as a zip.`)),
    (x.say || []).map(s => h("p", {class: s.bad ? "bad" : "note"}, s.bad || s.say || NONE[s.none] || (s.fields ? ["Fields: ", h("bdi", {}, Object.entries(s.fields).map(([k, n]) => n > 1 ? `${k} (${n})` : n ? k : `${k}: –`).join(", "))] : ""))),
    (x.say || []).filter(s => s.check?.length).map(s => h("details", {class: "qcheck2"}, h("summary", {}, s.check.length === 1 ? "1 line where a number differs" : `${s.check.length} lines where a number differs`), h("ul", {class: "qcheck"}, s.check.map(([a, b]) => h("li", {}, h("bdi", {dir: "auto"}, a), h("br"), h("bdi", {dir: "auto"}, b)))))),
    x.analysis && analysis(x.analysis), x.summary && h("div", {class: "qsum"}, x.summary.map(s => s.h ? h("h4", {}, h("bdi", {}, s.t)) : h("p", {dir: "auto"}, s.t))), (x.receipts || []).map(receipt));
}
function job(j) {
  const busy = ["waiting", "busy"].includes(j.state), first = j.inputs[0].name, d = new Date(j.at * 1000), many = j.items.reduce((n, x) => n + x.files.length, 0), wrong = j.items.filter(x => x.error).length, shown = open.has(j.id) || busy;
  const does = [...new Set(j.steps.map(s => ({convert: "Convert", extract: "Take out", analyse: "Analyse", annotate: "To JSON", summarise: "Summarise", readable: "Searchable scan", redraw: "Drawn again", pages: "Some pages", split: "Split", smaller: "Smaller", lock: "Locked", clean: "Cleaned", join: "Joined", compare: "Compared"}[s.do])))];
  return h("article", {class: "qjob", "data-job": j.id}, h("header", {}, h("button", {type: "button", class: "qname", "aria-expanded": String(shown), onclick: () => { open.has(j.id) ? open.delete(j.id) : open.add(j.id); results(); }}, h("b", {}, h("bdi", {}, first), j.inputs.length > 1 && h("span", {}, ` and ${j.inputs.length - 1} more`)), h("small", {}, does.map((x, i) => [i ? ", " : "", h("span", {}, x)]), ", ", h("time", {}, d.toLocaleString(window.Lang?.locale || "en-GB", {weekday: "short", hour: "2-digit", minute: "2-digit"})))),
      busy ? h("button", {type: "button", class: "link", onclick: () => post({do: "stop", id: j.id}).catch(() => {})}, "Stop") : h("span", {class: "qacts"}, many > 1 && h("a", {class: "link", href: `quick/${j.id}/all`, download: ""}, "All as a zip"), many > 0 && h("button", {type: "button", class: "link", onclick: e => hand(j, e.currentTarget)}, own ? "Copy the files" : "Share"), many > 0 && h("button", {type: "button", class: "link", onclick: () => post({do: "folder", id: j.id}).catch(() => {})}, "Show in folder"), h("button", {type: "button", class: "link", onclick: async () => { S.jobs = (await post({do: "drop", id: j.id})).jobs; results(); }}, "Delete"))),
    busy && h("div", {class: "qbusy"}, h("progress", {max: j.total || 1, value: j.done}), h("p", {class: "qnow", role: "status"}, j.now || "Waiting")), j.state === "stopped" && h("p", {class: "note"}, "This was stopped. What was ready is here."), j.error && h("p", {class: "bad"}, j.error), !shown && wrong > 0 && h("p", {class: "bad"}, `${wrong} of ${j.inputs.length} could not be done.`), shown && j.items.map((_, i) => item(j, i)));
}
async function hand(j, b) {
  const results = j.items.flatMap((x, item) => x.files.map((_, k) => ({job: j.id, item, k}))).slice(0, 50), title = j.inputs[0].name; if (!own) return window.Aide.share({results, title});
  try { const r = await fetch("api/share", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({results, title, how: "copy"})}), v = await r.json(); b.textContent = r.ok ? "Copied. Press Ctrl+V where they should go." : v.error; } catch { b.textContent = "It could not be done."; }
}
function results() { const o = box.querySelector(".qout"); if (o) o.replaceChildren(...(S.jobs.length ? [h("h2", {}, "Results"), ...S.jobs.slice(0, 25).map(job), h("p", {class: "note"}, "Results stay here for 14 days. Your own files are never changed.")] : [])); }
function draw() {
  if (!box) return; const y = scrollY, menu = S.menu != null && h("label", {class: "qtick"}, h("input", {type: "checkbox", checked: S.menu, onchange: async e => { try { S.menu = (await post({do: "menu", on: e.target.checked})).menu; } catch (x) { told = why(x); } draw(); }}), h("span", {}, "Show the quick tasks under “Send to” when I right-click a file"));
  box.replaceChildren(...[!own && h("div", {class: "qhead"}, h("h1", {}, "Quick tasks"), h("p", {class: "prose"}, "Put files on the tray, choose what to do, and take the results. For every conversion, the new file is read again and you see what was kept.")), top(), middle(), h("section", {class: "qout"}), (menu || S.key) && h("section", {class: "sheet qway"}, h("h2", {}, "A faster way here"), S.key && h("p", {}, "From any program: press ", h("kbd", {}, S.key), ", then Tab."), menu)].filter(Boolean));
  results(); ready(); scrollTo(0, y);
}
function hear(el) {
  el.addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); e.stopPropagation(); el.classList.add("qover"); } }); el.addEventListener("dragleave", e => { if (!el.contains(e.relatedTarget)) el.classList.remove("qover"); });
  el.addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); e.stopPropagation(); el.classList.remove("qover"); send(e.dataTransfer.files); } });
}
async function mount(el, first = []) {
  box = h("div", {class: "quick"}); el.replaceChildren(box); hear(box);
  try { S = await get("api/quick"); } catch (e) { box.append(h("p", {class: "note"}, why(e))); return; }
  if (first.length) tray = first; else { tray = load("papershelf-tray", []); const ids = tray.filter(x => x.file).map(x => x.file); if (ids.length) try { const ok = new Map((await post({do: "about", files: ids})).files.map(x => [x.file, x])); tray = tray.filter(x => x.book || !ok.get(x.file)?.gone); } catch { tray = tray.filter(x => x.book); } }
  tray = tray.filter(x => !x.book || LIB.papers.some(p => p.id === x.book)); if (S.jobs[0] && Date.now() / 1000 - S.jobs[0].at < 3600) open.add(S.jobs[0].id);
  draw(); save(); S.jobs.filter(j => ["waiting", "busy"].includes(j.state)).forEach(j => follow(j.id));
}
window.Quick = {mount, take: async ids => (await post({do: "about", files: ids})).files, point: async paths => (await post({do: "point", paths})).files, put};
if (A) {
  Object.assign(window.Views ||= {}, {quick: async (a, ...a_) => { A.header("quick"); if (!A.save) return A.main.replaceChildren(h("section", {class: "sheet"}, h("h1", {}, "Quick tasks"), h("p", {class: "prose"}, "In the full app, on your computer, this page converts files between Word, PDF, LaTeX, Markdown, slides and web pages, takes tables and references out, analyses, summarises and compares. Every conversion comes with a receipt of what was kept."))); const o = a_[0] || {}, p = a[1] && A.byId.get(a[1]); if (o.to) { set.on = ["convert"]; set.to = [o.to]; } if (TASKS.some(t => t[0] === o.task)) set.on = [o.task]; await mount(A.main, p ? [{book: p.id, name: p.title, what: p.what || p.kind}] : []); }});
  if (/^#\/quick/.test(location.hash)) A.start();
}
})();
