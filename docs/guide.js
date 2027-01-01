/* Warqa's guide: she gets everything ready at the first start, walks through the app on its real buttons, says what is new after an update, and shows at any time whether everything is ready. */
"use strict";
(() => {
if (!window.CAN_SAVE || window.DATA) return;
const deep = !!document.getElementById("scene"), A = window.App, IN = window.Panels?.inside, wait = ms => new Promise(ok => setTimeout(ok, ms));
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n.startsWith("on") ? e.addEventListener(n.slice(2), v) : n === "value" ? e.value = v : n === "checked" ? e.checked = !!v : e.setAttribute(n, v === true ? "" : v); e.append(...k.flat(4).filter(x => x != null && x !== false && x !== "")); return t === "button" || /\bbtn\b/.test(a?.class || "") ? Icons.deco(e) : e; };
const ask = b => Aide.ask("api/ready", b), why = e => typeof e === "string" ? e : "It could not be done.", note = (t, c) => h("p", {class: c || "note"}, t), raw = t => h("bdi", {class: "notr"}, t), toast = t => A ? A.toast(t) : (document.getElementById("say").textContent = window.T ? T(t) : t);
const size = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`;
let S = null; const load = async () => S = await ask();

/* ---------- what each version brought: [version, icon, what, why, where] ---------- */
const NEWS = [
  [2.28, "search", "Found by what it means", "Ask with your own words, in English, French or Arabic: I also find what says the same with other words, or in another language. It needs one part, fetched once.", "ready"],
  [2.28, "lamp", "Your graphics card can help", "I let your card and your processor do the same work, and each part goes to the quicker one. Press “Try it” once, under Performance.", "power"],
  [2.27, "eye", "Photos are really read", "A diploma lying on its side, a contract in Arabic, a timetable: I read them with my better eyes, upright and in both scripts, and call them by what they are.", "?kind=Administrative"],
  [2.27, "calendar", "Your page among a hundred letters", "When a file holds one letter for each person, I look for your name and offer only your days for the calendar.", "calendar"],
  [2.27, "folder", "What the library reads", "A new folder brings documents and pictures only, unless you say otherwise. What lies in OneDrive is known by name. When a file is gone, what I read from it stays.", "files?see=setup"],
  [2.26, "shield", "An update that cannot be shut out", "When the version before hangs, the new one closes it and takes over. Faults are remembered under Safety and updates, so a repair begins with the cause.", "care"],
  [2.26, "clock", "One list for all long work", "Whatever runs is shown on every page, waits for its turn, can be stopped, and goes on after a restart. A page that breaks its reader no longer takes the library with it.", "quick"],
  [2.26, "wand", "Crooked, dark and bent pages", "Before I read a photo I turn it upright, lay it flat, and take out shadow and grain, in Arabic too. Then I try some lines, and tell you honestly what to expect.", "quick?task=rebuild"],
  [2.25, "money", "Your shop, understood", "Addresses, names and products are put in order. A map shows where your orders go, and the overview says what comes back, who comes again and what to do about it.", "business"],
  [2.25, "clock", "Nothing gets lost while I work", "At work now shows what is running, with a way to stop it. A check of references goes on after an update.", "research/check"],
  [2.25, "globe", "Translate any document", "The button is on the page of every document. A small model made only for translating can be fetched, and you can test it here.", "quick"],
  [2.25, "wand", "Forms with stamps, rebuilt", "I say first whether a photo is worth it. Tables are drawn again, print becomes letters, and the page goes on to Word or a quick task.", "quick?task=rebuild"],
  [2.24, "convert", "A PDF as Word that looks like the original", "Fonts, tables, columns, logos, stamps, headers and footers stay in their place, and formulas become real equations. Quick tasks, Convert, Word.", "quick"],
  [2.24, "pen", "I propose what you wrote before", "When you correct a person or add an order, posts, institutes, products and couriers that I know come up while you type.", "people"],
  [2.23, "money", "Your shop", "Orders, client cards, products and numbers from the Excel files that you keep. Type a phone number, and I say who it is and whether their orders come back.", "business"],
  [2.23, "shield", "A backup that notices another account", "Every form has a way out. When another account is signed in, or the folder was moved, I send nothing and ask you first.", "care"],
  [2.23, "chat", "I speak with my notice, and softly", "The sound comes together with the words, I say your name first, and I read in one language.", "spirit"],
  [2.22, "convert", "The same page, in another language", "Quick tasks, Translate: a Word file, slides or a workbook keeps its look, and only the words change. In Convert you can change the language on the way.", "quick"],
  [2.22, "eye", "I read any picture", "A contact, a shop, a poster, a bill: I say what it is, take the numbers out and put them where they belong. What I do not know, you name once.", ""],
  [2.21, "shield", "Your library in a second place", "In Google Drive or on a USB disk, locked with your password, and whole again on a new computer.", "care"],
  [2.18, "people", "Theses, papers and people belong together", "Juries, supervisors and co-authors stand in People, institutes have their logos, and somebody with two posts stands in both. Ask me: who cites …? Who wrote with …? Who works on …?", "people/places"],
  [2.16, "people", "Your people, with what changed", "New posts, numbers and addresses find you, and the old ones are kept with their dates. There is a map of relations and a timeline. Ask me: who was the director before? Whose number is this? How do I know …?", "people"],
  [2.15, "people", "Your address book fills itself", "I read who is who in the signatures of your mails and in your files: post, institute, phone, e-mail. Ask me: what is the number of …? Who is the director of …?", "people"],
  [2.14, "people", "Who wrote it, who supervised it", "I read the names on the covers of your theses, reports and CVs, and ask you what is right. Then ask me: who was in the jury?", "people"],
  [2.13, "chat", "I keep you company", "I stay awake while you are here, I remember our talk, I answer more than questions about your files, and I tell you when something comes. In my settings you choose how lively I am.", "spirit"],
  [2.13, "check", "Citations that need a second look", "I check the references of the papers you open: what was retracted, and what nobody knows.", "research/check"],
  [2.13, "wand", "Arabic in letters", "A rebuilt Arabic page can be searched and copied, and set in letters that you can change.", "quick?task=rebuild"],
  [2.12, "star", "Logos and brands", "I find the logos in your pictures, PDFs and slides, clean them and keep them in a folder. Put them into a text here, or into a poster in FlowCraft.", "logos"],
  [2.12, "voice", "A natural voice", "I can speak with a smooth human voice, in English, French and Arabic, without internet. Bring it once.", "spirit"],
  [2.11, "compass", "The way back", "Back stands at the top of every page, with the last places and “What can I do here?”. Diagrams and single figures can be rebuilt too.", "figures"],
  [2.10, "book", "A guide, and answers to “How do I …”", "Help has a PDF with one page for each thing you can do. You can also ask Warqa how something is done: she shows the steps and takes you there.", "help"],
  [2.09, "figure", "Figures for your exams", "Say “a circuit with a 12 V battery and R1 = 4 Ω in series with …”, “an automaton for the words that end with ab”, or “a search tree with 50 30 70”. One figure is for the students, one has the answers, worked out. FlowCraft draws them here.", "figure"],
  [2.08, "eye", "I can look at pictures", "Figures and photos are sorted by what they show. Say “the circuit with two resistors” and find it, or let me write a sentence about one. Try me first with the test, on your computer.", "pictures"],
  [2.07, "wand", "A photographed sheet, written again", "An exam or an exercise sheet comes back as a new, clean page: headings, numbers, choices, formulas, tables and figures in place. “Like the page” is one choice away.", "quick?task=rebuild"],
  [2.06, "wand", "From a photo to a document", "Formulas come typeset, tables have real cells, figures move in one piece, and handwriting is hidden, not deleted. What was hard to read is shown beside the photo.", "quick?task=rebuild"],
  [2.05, "figure", "Figures travel", "Open a figure of a book in FlowCraft as shapes you can change, and put your drawings into texts and exercise sheets. They follow when you change them.", "writing"],
  [2.04, "pen", "Your drawings from FlowCraft", "The diagrams and posters you make there stand on the shelves as books, and open there again with one press.", "together"],
  [2.04, "book", "Your notes stay with a file you edit", "Until now they were lost from sight when the file was saved again.", "today"],
  [2.03, "help", "Help, in your words", "Press ? on any page, say what you want to do, and one press takes you there.", "help"],
  [2.02, "lamp", "I no longer stop when a service is full", "The next one goes on, with what we said before. You see what is left of each, and choose which may see your books.", "minds"],
  [2.02, "pen", "Tell me what to do", "“Write an email to Ada about the meeting”, “make it shorter”, “translate this page”, “a quiz from this course”. I write, and you send.", "writing"],
  [2.01, "calendar", "I know calendars", "A school year or an exam plan in a file, also a scanned one: I offer to mark its dates, or only the lines with your name.", "calendar"],
  [2.01, "eye", "See your files as you like", "Large or small icons, a list, details. Rest the mouse on a file to look inside, or keep the preview open at the side.", "files"],
  [2.01, "people", "The papers of a person", "Type a name in Research, yours too, and see what this person wrote.", "research"],
  [2.0, "check", "I get everything ready with you", "At any time you see what is there, what is missing, and which key stopped working.", "ready"],
  [1.11, "code", "Run code, safely", "Notebooks in a closed room or with your own Python, and programs and data from GitHub and Hugging Face.", "code"],
  [1.10, "pen", "A writing desk that corrects", "Mistakes in red, what is right in green, in English, French and Arabic. Also inside Word files.", "writing"],
  [1.09, "mail", "Your mail in one place", "I read it, only here, and tell you what matters, what has a last day, and who waits for you.", "mail"],
  [1.08, "globe", "Research", "Papers from open sources, a check of your references, and a table that compares papers.", "research"],
  [1.07, "bell", "Reminders and templates", "I remind you, and write letters, certificates and exams with your details.", "reminders"],
  [1.06, "convert", "Quick tasks", "Any file in, any format out, and a list of what was kept.", "quick"]];
const num = v => { const [a, b] = String(v || "0").split(".").map(Number); return a + (b || 0) / 100; };

/* ---------- the window she speaks in ---------- */
function room(cls) {
  const body = h("div", {class: "gbody"}), bar = h("div", {class: "gbar"}), box = h("dialog", {class: "ask guide " + (cls || ""), "aria-label": "Warqa's guide"}, h("div", {class: "gside"}, window.Spirit?.figure?.(), bar), body);
  box.addEventListener("cancel", e => e.preventDefault()); document.body.append(box); box.showModal();
  return {box, body, bar, shut: () => { box.close(); box.remove(); }};
}
const USES = [["study", "exam", "Courses and exams", "Exercises, sheets, lessons"], ["research", "globe", "Research", "Papers and references"], ["office", "folder", "Papers and letters", "Bills, contracts, requests"], ["mail", "mail", "Mail", "What matters in it, and its files"], ["code", "code", "Code", "Notebooks, programs, data"], ["photos", "camera", "Photos and scans", "Pages that become text"]];

/* The first steps: what for, what to fetch, which keys, and a walk. */
async function guide(at = 0) {
  if (IN || document.querySelector("dialog.guide")) return; try { await load(); } catch (e) { return toast(why(e)); }
  window.Spirit?.quiet(); const g = room(), uses = new Set(S.uses), steps = [hello, parts, keys, last], go = n => { at = n; g.body.replaceChildren(...steps[n]().filter(Boolean)); g.bar.replaceChildren(...steps.map((_, i) => h("i", {class: i <= n ? "on" : null}))); g.box.scrollTop = 0; g.body.querySelector("h2")?.focus(); }, title = t => h("h2", {tabindex: -1}, t), speech = () => { if (window.Lang && window.Look && !Look.now.lang) Look.keep({lang: Lang.code}).catch(() => {}); }, later = () => { speech(); g.shut(); ask({do: "done"}).catch(() => {}); pill(); };
  function hello() {
    const L = window.Lang;
    return [title("Hello, I am Warqa. I look after this library."), h("p", {class: "prose"}, "Three small steps, and everything is ready. What will you use it for? Choose as many as you like."),
      h("div", {class: "uses", role: "group", "aria-label": "What you use it for"}, USES.map(([k, i, t, d]) => { const b = h("button", {type: "button", class: "use1", "aria-pressed": String(uses.has(k)), onclick: () => { uses.has(k) ? uses.delete(k) : uses.add(k); b.setAttribute("aria-pressed", String(uses.has(k))); }}, Icons.of(i, 26), h("b", {}, t), h("span", {}, d)); return b; })),
      note("What you do not choose stays in the app. It only leaves the bar at the top; you find it under “Explore”."),
      h("div", {class: "acts"}, h("button", {class: "btn main", onclick: async e => { e.currentTarget.disabled = true; try { speech(); S = await ask({do: "uses", uses: [...uses], tabs: true}); window.LESS = S.less; dispatchEvent(new Event("hashchange")); go(1); } catch (x) { toast(why(x)); } }}, "Continue"), h("button", {class: "btn", onclick: later}, "Not now"), h("span", {class: "glang"}, L && Object.entries(L.names).map(([k, n]) => k !== L.code && h("button", {type: "button", class: "link notr", lang: k, onclick: () => { try { sessionStorage.setItem("papershelf-again", "1"); } catch { /* it starts again next time */ } L.choose(k); }}, n))))];
  }
  function parts() {
    const l = S.rows.filter(r => r.part), lack = l.filter(r => ["get", "old"].includes(r.state)), on = new Set(lack.filter(r => r.wanted).map(r => r.id)), sum = h("p", {class: "gsum"}); let mind = l.find(r => r.minds)?.minds.find(m => m.advised)?.id;
    const big = r => r.minds && r.state === "get" ? r.size - l.find(x => x.minds).minds.find(m => m.advised).size + l.find(x => x.minds).minds.find(m => m.id === mind).size : r.size;
    const need = () => lack.filter(r => on.has(r.id)).reduce((n, r) => n + big(r), 0), bring = h("button", {class: "btn main"}), draw = () => { const n = need(); bring.textContent = window.T ? T(n ? `Bring them, ${size(n)}` : "Continue") : ""; Icons.deco(bring); sum.replaceChildren(h("span", {}, `Free on this disk: ${size(S.free)}.`), ...(n > 4e8 ? [" ", h("span", {}, "On a slow line this takes a while. You can work meanwhile, and it goes on where it stopped.")] : [])); };
    bring.onclick = async () => { bring.disabled = true; if (!on.size) return go(2); try { S = await ask({do: "bring", ids: [...on], mind}); pill(); go(2); } catch (e) { bring.disabled = false; sum.replaceChildren(h("b", {class: "bad"}, why(e))); } };
    const row = r => { const can = lack.includes(r), c = h("input", {type: "checkbox", checked: can && on.has(r.id), disabled: !can, "aria-label": r.name, onchange: e => { e.target.checked ? on.add(r.id) : on.delete(r.id); draw(); }}), s = h("small", {}, can ? size(big(r)) : "");
      return h("li", {}, can ? c : Icons.of(r.state === "ok" ? "check" : r.state === "no" ? "close" : "clock", 22), h("div", {}, h("b", {}, r.name), " ", s, h("p", {}, r.why), r.minds && r.state === "get" && h("select", {"aria-label": "Which mind", onchange: e => { mind = e.target.value; s.textContent = size(big(r)); on.add(r.id); c.checked = true; draw(); }}, r.minds.map(m => h("option", {value: m.id, selected: m.id === mind}, `${m.id === "small" ? "Small and quick" : m.id === "medium" ? "Medium" : "Large and slow"}, ${size(m.size)}${m.advised ? ", advised for this computer" : m.fits ? "" : ", too heavy here"}`))), r.state === "ok" ? h("span", {class: "good"}, "It is here.") : r.state === "no" ? note("Not for this system.") : !can && note("It is on its way.")));
    }; draw();
    return [title("These parts are fetched once"), h("p", {class: "prose"}, "I chose what fits your use. Everything runs on your computer; nothing of yours is sent."), h("ul", {class: "gparts"}, l.map(row)), sum, h("div", {class: "acts"}, bring, lack.length > 0 && h("button", {class: "btn", onclick: () => go(2)}, "Without them for now"), h("button", {class: "link", onclick: () => go(0)}, "Back"))];
  }
  function keys() {
    const l = [["mail", "Connect my mail", "One key for each account. I show you where to press, and it is tried at once."], ["github", "Connect GitHub", "Optional. Your notebooks then open in Colab in one step."], ["keys", "A stronger mind", "Optional. With a key of Gemini, Groq or others I answer better. What you ask then goes there."], ["phone", "Connect my phone", "Photos come from it to the shelves. Scan one code."]].map(([k, t, d]) => [k, t, d, S.rows.find(r => r.id === k)]).filter(([k, , , r]) => k === "keys" || r.wanted || r.state === "ok" || r.state === "bad");
    return [title("Doors to the outside"), h("p", {class: "prose"}, "Each one is optional, and I go through it with you. Type a key only in Papershelf, never in a chat or a mail."), h("ul", {class: "gparts"}, l.map(([k, t, d, r]) => h("li", {}, Icons.of(r.icon, 24), h("div", {}, h("b", {}, t), h("p", {}, d), r.state === "ok" ? h("span", {class: "good"}, "Connected") : h("button", {class: "btn", onclick: () => { g.shut(); coach(k, 0); }}, "Do it with me"))))),
      h("div", {class: "acts"}, h("button", {class: "btn main", onclick: () => go(3)}, l.some(x => x[3].state !== "ok") ? "Later" : "Continue"), h("button", {class: "link", onclick: () => go(1)}, "Back"))];
  }
  function last() {
    ask({do: "done"}).then(s => { S = s; }, () => {}); const n = S.get.want.length;
    return [title("Shall I show you around?"), h("p", {class: "prose"}, "Two minutes, on your own files. You press the real buttons, and I stand beside them."), n > 0 && note("The parts are still coming. You see how far they are at the bottom, and you can already use everything else."),
      h("div", {class: "acts"}, h("button", {class: "btn main", onclick: () => { g.shut(); tour(); }}, "Show me around"), h("button", {class: "btn", onclick: () => { g.shut(); pill(); }}, "I look around myself"))];
  }
  go(at);
}

/* After an update: what is new since the version that was here, and whether everything still works. */
async function news(forced) {
  if (IN || document.querySelector("dialog.guide")) return; try { await load(); } catch { return; }
  const from = num(S.before), l = NEWS.filter(n => forced || n[0] > from), _ = window.Spirit?.quiet(), g = room("gnews"), state = h("div", {class: "gcheck"}, h("progress"), note("I look whether everything still works.")), end = () => { g.shut(); ask({do: "done"}).catch(() => {}); fetch("api/care", {method: "POST", headers: {"Content-Type": "application/json"}, body: '{"do":"read"}'}).catch(() => {}); pill(); };
  const first = !S.set && from < 2;
  g.body.append(...[h("h2", {tabindex: -1}, `This is version ${S.version.replace(/\.0$/, "")}`), l.length > 0 && h("p", {class: "prose"}, S.before && !forced ? h("span", {}, `You had ${S.before.replace(/\.0$/, "")}. This is new since then:`) : "What the last versions brought:"),
    state, h("ul", {class: "gparts"}, l.slice(0, 7).map(([, i, t, d, to]) => h("li", {}, Icons.of(i, 24), h("div", {}, h("b", {}, t), h("p", {}, d), h("button", {class: "link", onclick: () => { end(); Aide.go(to); }}, "Show me"))))),
    h("div", {class: "acts"}, first ? [h("button", {class: "btn main", onclick: () => { g.shut(); guide(0); }}, "Get everything ready"), h("button", {class: "btn", onclick: () => { end(); tour(); }}, "Show me around"), h("button", {class: "link", onclick: end}, "Close")] : [h("button", {class: "btn main", onclick: end}, "Good"), h("button", {class: "btn", onclick: () => { end(); tour(); }}, "Show me around")])].filter(Boolean)); g.body.querySelector("h2").focus();
  try { await check(); } catch { /* the list below says what is known */ } state.replaceChildren(...verdict());
}
async function check() { try { S = await ask({do: "check"}); } catch (e) { if (!/still running/.test(why(e))) throw e; } for (let n = 0; n < 200; n++) { await wait(500); const s = await Aide.ask("api/ready?check=1"); S = s; if (!s.work?.busy) return s.work?.say || ""; } return ""; }
/* In one line when all is well, otherwise what to do. */
function verdict() {
  const bad = S.rows.filter(r => r.state === "bad" || r.state === "old"), old = bad.filter(r => r.state === "old");
  if (!bad.length) return [h("p", {class: "good"}, Icons.of("check", 20), " ", h("span", {}, "I looked at everything, and it works.")), missing()].filter(Boolean);
  return [h("ul", {class: "gparts"}, bad.map(r => h("li", {class: "bad"}, Icons.of("warn", 22), h("div", {}, h("b", {}, r.name), h("p", {}, r.say || (r.state === "old" ? `This version needs a newer one, ${size(r.size)}.` : "It does not work any more.")), r.state !== "old" && r.act && h("button", {class: "link", onclick: () => { document.querySelector("dialog.guide")?.remove(); ask({do: "done"}).catch(() => {}); Aide.go(r.go); }}, r.act))))), old.length > 0 && h("button", {class: "btn main", onclick: async e => { e.currentTarget.disabled = true; try { S = await ask({do: "bring", ids: old.map(r => r.id)}); pill(); toast("It comes while you go on"); } catch (x) { toast(why(x)); } }}, `Bring them, ${size(old.reduce((n, r) => n + r.size, 0))}`), missing()].filter(Boolean);
}
/* What is not here yet: parts, keys and permissions. First what fits the use the reader chose, the rest folded. What was refused is not proposed again. */
function missing() {
  const no = new Set(S.no), all = S.rows.filter(r => (r.state === "get" || r.state === "add" && r.act) && !no.has(r.id)), extra = r => r.wanted === false || r.id === "keys", first = all.filter(r => !extra(r)), rest = all.filter(extra); if (!all.length) return null;
  const line = r => { const li = h("li", {}, Icons.of(r.icon, 22), h("div", {}, h("b", {}, r.name), h("p", {}, r.why), h("div", {class: "acts tight"},
    r.state === "get" ? h("button", {class: "btn", onclick: async e => { const b = e.currentTarget; b.disabled = true; try { S = await ask({do: "bring", ids: [r.id]}); pill(); b.replaceWith(note("It comes while you go on")); } catch (x) { b.disabled = false; toast(why(x)); } }}, `Bring it, ${size(r.size)}`)
      : h("button", {class: "btn", onclick: () => { document.querySelector("dialog.guide")?.remove(); ask({do: "done"}).catch(() => {}); Aide.go(r.go); }}, r.act),
    h("button", {class: "link", onclick: async () => { try { S = await ask({do: "no", id: r.id}); li.remove(); } catch (x) { toast(why(x)); } }}, "Do not suggest it again")))); return li; };
  return h("div", {class: "gmiss"}, h("h3", {}, first.length ? "Not here yet, and useful for you" : "You could also add"), first.length > 0 && h("ul", {class: "gparts"}, first.map(line)), rest.length > 0 && (first.length ? h("details", {}, h("summary", {}, "You could also add"), h("ul", {class: "gparts"}, rest.map(line))) : h("ul", {class: "gparts"}, rest.map(line))), note("Nothing is fetched or switched on before you press."));
}

/* ---------- beside the real buttons ---------- */
const KEY = "papershelf-coach", at = () => { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; } }, keep = v => { try { v ? sessionStorage.setItem(KEY, JSON.stringify(v)) : sessionStorage.removeItem(KEY); } catch { /* it ends with this page */ } };
const q = s => { for (const e of document.querySelectorAll(s)) if (e.getClientRects().length) return e; return null; }, byText = (sel, t) => () => { const say = window.T ? T(t) : t; return [...document.querySelectorAll(sel)].find(e => e.getClientRects().length && [t, say].includes(e.textContent.trim())) || null; }, ready = id => async () => { const s = await load().catch(() => null); return s?.rows.find(r => r.id === id)?.state === "ok"; };
const WALKS = {
  tour: () => { const books = (window.LIBRARY?.papers || []).length, use = S?.uses || [], has = k => !use.length || use.includes(k); return [
    books ? {at: "shelves", say: "These are your files. Each one is a book.", what: "Press any book.", until: () => !!window.library?.held} : {at: "shelves", find: "#add", say: "The shelves are still empty.", what: "Put files into your folder, or press “Add files”. I notice them by myself.", until: () => (window.LIBRARY?.papers || []).length > 0},
    books && {at: "shelves", find: "#zoom", say: "It is in your hands. “Read” opens its pages, and “Put back” returns it.", what: "Read a little, or put it back.", until: () => !window.library?.held || !!q(".rd")},
    books && {at: "shelves", find: "#ask", say: "You need not know where a file is.", what: "Type a word from inside it and press Enter.", on: ["submit", "#ask"]},
    {at: "shelves", find: "#rack", say: "Each of these opens beside the books: quick tasks, writing, reminders, your files."},
    {find: "#warqa", say: "This is me. I sleep here.", what: "Press me and ask: What do I have to do?", until: () => !!q("#wq")},
    {at: "list", go: "files", find: byText("#main button", "Put in order"), say: "These are your real folders. I can propose a place for every loose file. Nothing moves before you agree, and “History” takes it back."},
    {at: "list", go: "quick", find: ".qdrop", say: "Any file in, any format out: Word, PDF, LaTeX, slides, or only its text."},
    has("study") || has("research") || has("office") ? {at: "list", go: "writing", find: ".penways", say: "Write or paste a text here. Mistakes turn red, and what is right stands beside them in green."} : null,
    has("research") && {at: "list", go: "research", find: "#main form", say: "Papers from open sources, by subject. “Check references” finds the ones that do not exist."},
    has("mail") && {at: "list", go: "mail", say: "Your mail, sorted, with the reason. I tell you what has a last day, and who waits for an answer."},
    has("code") && {at: "list", go: "code", find: ".penways", say: "Python with tables and figures. Code you do not know runs in a closed room."},
    {at: "list", go: "ready", find: ".gtop", say: "Here you see whether everything is ready. Come back when something does not work. That was all.", end: "Good"}].filter(Boolean); },
  mail: () => [{at: "list", go: "mail/accounts", find: '#main input[type="email"]', say: "First your address.", what: "Type it here.", until: () => /\S+@\S+\.\w+/.test(q('#main input[type="email"]')?.value || "")},
    {at: "list", find: byText("#main a", "Get my key"), say: "This opens the page of your mail service. Sign in there, give the key the name Papershelf, and copy the sixteen letters.", what: "Then come back here."},
    {at: "list", find: byText("#main button", "Paste"), say: "Now press “Paste”. I try the key at once.", until: ready("mail"), then: "It works. Your mail is being read.", back: true}],
  keys: () => [{at: "list", go: "minds", find: '#main .mind1 details', say: "Choose a service. Gemini and Groq can be used without paying, within limits.", what: "Open “Connect it”.", until: () => !!q("#main .mind1 details[open]")},
    {at: "list", find: "#main .mind1 details[open] a.btn", say: "“Get my key” opens the page where the key is made. Copy it.", what: "Then come back here."},
    {at: "list", find: '#main .mind1 details[open] form', say: "Press “Paste”. I try it at once.", until: ready("keys"), then: "It works. I think better now.", back: true}],
  github: () => [{at: "list", go: "code/github", find: "#main details.sheet", say: "Open this line.", until: () => !!q("#main details.sheet[open]")},
    {at: "list", find: byText("#main a", "Get my key"), say: "The page of GitHub is already filled in. Press the green button at its end, and copy the key.", what: "Then come back here."},
    {at: "list", find: byText("#main button", "Paste"), say: "Now press “Paste”.", until: ready("github"), then: "It works.", back: true}],
  phone: () => [{at: "list", go: "phone", say: "Switch the door on, and scan the code with the camera of your phone. Both must be on the same Wi-Fi.", until: ready("phone"), then: "Your phone is connected.", back: true}]};
/* Any card of the guide, beside the real buttons: the names of buttons stand in its steps, in their order. */
const CARD = "papershelf-walk", card = () => { try { return JSON.parse(sessionStorage.getItem(CARD)) || null; } catch { return null; } }, pressed = new Set();
const PRESS = "button,a[href],summary,label,[role=button],[role=tab],select,input,.btn", nameOf = e => (e.tagName === "INPUT" || e.tagName === "SELECT" ? e.getAttribute("aria-label") || e.placeholder || "" : e.innerText || e.getAttribute("aria-label") || e.title || "").replace(/\s+/g, " ").trim();
function named(step) {                       /* the visible things whose name the step says, in the order in which it says them */
  const got = new Map(), say = window.T || (x => x); for (const e of document.querySelectorAll(PRESS)) { if (e.closest("#coach,#wq,#wsay") || !e.getClientRects().length || e.matches("nav [aria-current]")) continue; const t = nameOf(e); if (t.length < 3 || t.length > 60) continue; if (!got.has(t)) got.set(t, e); }
  const out = [], hit = (label, e) => { const at = step.search(new RegExp(`(^|[^\\p{L}])${label.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}])`, "u")); if (at >= 0) out.push({at, label, e}); };
  if (!window.Lang || Lang.code === "en") for (const [t, e] of got) hit(t, e); else for (const k of Lang.known()) if (k.length > 2 && k.length < 60 && step.includes(k)) { const e = got.get(say(k)); if (e) hit(k, e); }
  if (/\bon her\b/.test(step) && q("#warqa")) out.push({at: 0, label: "her", e: q("#warqa")});
  out.sort((a, b) => a.at - b.at || b.label.length - a.label.length); return out.filter((o, n) => !out.some((p, m) => m !== n && p.label.length > o.label.length && p.at <= o.at && p.at + p.label.length + 1 >= o.at + o.label.length));
}
document.addEventListener("click", e => { const t = live?.card && e.target.closest?.(PRESS); if (t && !t.closest("#coach")) { const n = nameOf(t), own = live.want; if (own && (own.e === t || own.e.contains(t) || t.contains(own.e) || nameOf(own.e) === n)) { pressed.add(`${live.step}|${own.label}`); live.last = Date.now(); } } }, true);
WALKS.card = () => { const w = card(); if (!w) return []; const intro = !!w.say;
  return w.steps.map((t, n) => { const find = () => { const l = named(t), o = l.find(o => !pressed.has(`${n}|${o.label}`)); if (live) { live.want = o; live.step = n; } return o?.e || null; };
    return {...(n === 0 && w.go ? {at: "list", go: w.go} : n === 0 && deep ? {at: "list", go: "today"} : {}), find, say: !intro ? t : n === 0 ? w.say : (l => l.length ? `${T("Now this one:")} ${T(l[0].label)}` : null)(named(t)), raw: true, card: true, until: () => live?.last && Date.now() - live.last > 1400 && !named(t).some(o => !pressed.has(`${n}|${o.label}`)), end: n === w.steps.length - 1 ? "Good" : "Next"}; }); };
const walk = w => { if (!w?.walk?.length) return; pressed.clear(); try { sessionStorage.setItem(CARD, JSON.stringify({steps: w.walk, go: w.go, say: w.say})); } catch { return; } coach("card", 0); };
let live = null;
async function coach(what, n = 0) {
  if (IN || !WALKS[what]) return; live?.end(true); if (!S) await load().catch(() => {}); const l = WALKS[what](), s = l[n]; if (!s) { keep(null); if (what === "tour") ask({do: "tour"}).catch(() => {}); return pill(); } if (s.say === null) return coach(what, n + 1); keep({what, n});
  if (s.at === "shelves" && !deep) return void (location.href = "index.html"); if (s.at === "list" && deep) return void (location.href = "list.html#/" + (s.go || "")); if (s.go && !location.hash.startsWith("#/" + s.go)) { location.hash = "/" + s.go; await wait(500); }
  const me = {over: false}, ring = h("div", {id: "gring", hidden: true}), next = () => { me.end(true); s.back ? (keep(null), guide(2)) : coach(what, n + 1); }, quit = () => { me.end(true); keep(null); if (what === "tour") ask({do: "tour"}).catch(() => {}); else if (what !== "card") guide(2); pill(); };
  const say = h("p", {class: "gsay" + (s.raw ? " notr" : ""), dir: s.raw ? "auto" : null}, s.say), todo = s.what && h("p", {class: "gwhat"}, s.what), wander = /tour|card/.test(what);
  const box = h("aside", {id: "coach", class: deep ? "wood" : null, role: "dialog", "aria-label": "Warqa shows you around"}, window.Spirit?.figure?.(), h("div", {}, say, todo, h("div", {class: "acts"}, h("button", {class: "btn main", onclick: next}, s.end || (s.until || s.on ? "Skip this" : "Continue")), n > 0 && h("button", {class: "link", onclick: () => coach(what, n - 1)}, "Back"), n < l.length - 1 || !wander ? h("button", {class: "link", onclick: quit}, wander ? "End the walk" : "Not now") : "", h("small", {}, `${n + 1} of ${l.length}`))));
  document.body.append(ring, box); document.documentElement.classList.add("coached"); Aide.speak(`${window.T ? T(s.say) : s.say} ${s.what ? window.T ? T(s.what) : s.what : ""}`); let seen = null;
  const place = () => {
    if (me.over) return; const t = typeof s.find === "function" ? s.find() : s.find ? q(s.find) : null; ring.hidden = !t; document.documentElement.classList.toggle("herself", t?.id === "warqa"); const W = innerWidth, H = innerHeight, b = box.getBoundingClientRect(), phone = W < 720;
    if (t) { if (t !== seen) { seen = t; const r = t.getBoundingClientRect(); if (r.top < 60 || r.bottom > H - 60) t.scrollIntoView({block: "center"}); }
      const r = t.getBoundingClientRect(), p = 7, low = Math.min(r.bottom, H * .6); Object.assign(ring.style, {left: r.left - p + "px", top: r.top - p + "px", width: r.width + 2 * p + "px", height: Math.min(r.height, H - r.top - 12) + 2 * p + "px"});
      if (phone) { const up = r.top > H / 2; Object.assign(box.style, {left: "10px", top: up ? "10px" : "auto", bottom: up ? "auto" : "10px"}); }
      else { let x = r.left + Math.min(r.width, 200) / 2 - b.width / 2, y = r.bottom + 20; if (r.height > H * .5) { y = Math.max(70, r.top + 40); x = r.right + b.width + 30 < W ? r.right + 22 : r.left - b.width - 22; } else if (y + b.height > H - 10) y = r.top - b.height - 20; if (y < 10) { y = Math.max(10, Math.min(H - b.height - 10, low)); x = r.left > W / 2 ? r.left - b.width - 22 : r.right + 22; } Object.assign(box.style, {left: Math.max(12, Math.min(W - b.width - 12, x)) + "px", top: Math.max(10, Math.min(H - b.height - 10, y)) + "px", bottom: "auto"}); } }
    else Object.assign(box.style, phone ? {left: "10px", top: "auto", bottom: "10px"} : {left: (W - b.width) / 2 + "px", top: "auto", bottom: "34px"});
  };
  const beat = setInterval(place, 160); place(); box.classList.add("in");
  const well = async () => { if (me.over || me.good) return; me.good = true; box.classList.add("good"); say.textContent = window.T ? T(s.then || "Yes, like this.") : ""; todo?.remove(); await wait(s.then ? 1800 : 1100); if (!me.over) next(); };
  const hear = e => { if (s.on && e.target.matches?.(s.on[1])) setTimeout(well, 1600); }; s.on && document.addEventListener(s.on[0], hear, true);
  (async () => { while (s.until && !me.over && !me.good) { let ok = false; try { ok = await s.until(); } catch { /* the page is changing */ } if (ok) return well(); await wait(s.until.length || /ready/.test(String(s.until)) || s.back ? 1500 : 300); } })();
  me.end = () => { me.over = true; clearInterval(beat); s.on && document.removeEventListener(s.on[0], hear, true); ring.remove(); box.remove(); document.documentElement.classList.remove("coached"); live = null; Aide.hush(); }; live = me; me.card = s.card; me.step = n;
}
const tour = async () => { await load().catch(() => {}); coach("tour", 0); };

/* ---------- what is on its way, small at the bottom ---------- */
const NAMES = {photos: "Reading photos and formulas", mind: "Warqa's mind", pen: "The checkers for writing", room: "The closed room for code"}; let tick = 0, had = 0;
async function pill() {
  if (IN) return; clearTimeout(tick); try { S = await ask(); } catch { return; } let p = document.getElementById("gpill"); const w = S.get.want; if (!w.length) { p?.remove(); if (had) { had = 0; const bad = S.rows.filter(r => r.part && r.say); toast(bad.length ? "A part could not be fetched. Look under “Is everything ready?”" : "All parts are here"); if (/^#\/ready/.test(location.hash)) view(); } return; }
  had = w.length; const [n, m] = S.get.at, t = m ? Math.min(99, Math.floor(100 * n / m)) : 0; if (!p) document.body.append(p = h("a", {id: "gpill", href: deep ? "list.html#/ready" : "#/ready", class: deep ? "wood" : null}, Icons.of("down", 18), h("span"), h("small"), h("i")));
  const [a, b, c] = p.querySelectorAll("span,small,i"); a.textContent = window.T ? T(NAMES[S.get.now] || NAMES[w[0]]) : ""; b.textContent = `${t}%` + (w.length > 1 ? ` (${window.T ? T(`${w.length - 1} more`) : ""})` : ""); c.style.width = t + "%"; tick = setTimeout(pill, 1500);
}

/* ---------- is everything ready? ---------- */
const STATE = {ok: ["It is ready", "check", "good"], get: ["Not here yet", "down", ""], old: ["Needs the newer one", "down", "warn"], busy: ["It is coming", "clock", ""], wait: ["It comes next", "clock", ""], bad: ["Does not work", "warn", "warn"], add: ["Not connected", "plus", ""], no: ["Not for this system", "close", ""]};
function view() {
  const {header, main, route} = A; header("settings"); const box = h("div", {class: "gready"}, h("progress")), say = h("p", {class: "note", role: "status"}); main.replaceChildren(h("div", {class: "pagehead"}, h("h1", {}, "Is everything ready?")), box); let mind = "";
  const act = async (b, d) => { b && (b.disabled = true); try { S = await ask(d); draw(); pill(); } catch (e) { say.className = "bad"; say.textContent = why(e); b && (b.disabled = false); } };
  const bring = r => { const c = r.minds && r.state === "get" && h("select", {"aria-label": "Which mind", onchange: e => { mind = e.target.value; }}, r.minds.map(m => h("option", {value: m.id, selected: m.advised}, `${size(m.size)}${m.advised ? ", advised for this computer" : m.fits ? "" : ", too heavy here"}`))); return [c, h("button", {class: "btn main", onclick: e => act(e.currentTarget, {do: "bring", ids: [r.id], mind})}, c ? "Bring it" : `Bring it, ${size(r.size)}`)]; };
  const line = r => { const [t, i, k] = STATE[r.state]; return h("li", {class: "g-" + r.state}, Icons.of(i, 24), h("div", {}, h("b", {}, r.name), h("p", {}, r.id === "folder" && r.why ? raw(r.why) : r.why), r.say && h("p", {class: "bad"}, r.say), r.used && note([h("span", {}, "In use"), ": ", raw(r.used)])), h("span", {class: "gstate " + k}, t), h("div", {class: "acts tight"}, ["get", "old"].includes(r.state) ? bring(r) : r.act && h("a", {class: r.state === "bad" ? "btn main" : "btn", href: route(r.go)}, r.act))); };
  function draw() {
    if (!box.isConnected) return; const lack = S.rows.filter(r => ["get", "old"].includes(r.state) && (r.wanted || r.state === "old")), bad = S.rows.filter(r => r.state === "bad"), sum = lack.reduce((n, r) => n + r.size, 0), less = new Set(S.less);
    box.replaceChildren(h("section", {class: "sheet gtop " + (bad.length ? "warn" : lack.length ? "" : "fine")}, window.Spirit?.figure?.(), h("div", {}, h("h2", {}, bad.length ? bad.length === 1 ? "One thing needs you" : `${bad.length} things need you` : S.get.want.length ? "The parts are coming" : lack.length ? lack.length === 1 ? "One part is missing" : `${lack.length} parts are missing` : "Everything is ready"),
        h("div", {class: "acts"}, lack.length > 0 && h("button", {class: "btn main", onclick: e => act(e.currentTarget, {do: "bring", ids: lack.map(r => r.id)})}, `Bring what is missing, ${size(sum)}`), S.get.want.length > 0 && h("button", {class: "btn", onclick: e => act(e.currentTarget, {do: "stop"})}, "Stop the downloads"), h("button", {class: "btn", onclick: async e => { const b = e.currentTarget; b.disabled = true; say.className = "note"; say.textContent = window.T ? T("I try each key once") : ""; try { const t = await check(); draw(); say.textContent = window.T ? T(t) : t; } catch (x) { say.textContent = why(x); } b.disabled = false; }}, "Check the keys")), say)),
      h("ul", {class: "gparts glist"}, S.rows.map(line)),
      h("section", {class: "sheet"}, h("h2", {}, "What stands in the bar at the top"), h("div", {class: "acts"}, [["research", "Research"], ["code", "Code"], ["mail", "Mail"]].map(([k, t]) => h("label", {class: "lkone"}, h("input", {type: "checkbox", checked: !less.has(k), onchange: async e => { e.target.checked ? less.delete(k) : less.add(k); try { S = await ask({do: "less", less: [...less]}); window.LESS = S.less; header("settings"); } catch (x) { toast(why(x)); } }}), h("span", {}, t)))), note("What is not in the bar stays under “Explore”.")),
      h("section", {class: "sheet"}, h("h2", {}, "Again from the start"), h("div", {class: "acts"}, h("button", {class: "btn", onclick: () => guide(0)}, "The first steps"), h("button", {class: "btn", onclick: tour}, "Show me around"), h("button", {class: "btn", onclick: () => news(true)}, "What is new"), h("button", {class: "btn", onclick: () => ask({do: "again"}).then(() => toast("The hints come back")).catch(() => {})}, "Show the hints again"))));
  }
  load().then(draw, e => box.replaceChildren(note(why(e), "bad"))); const live = setInterval(() => { if (!box.isConnected) return clearInterval(live); if (S?.get.want.length) { const n = S.rows.map(r => r.state).join(); load().then(() => n !== S.rows.map(r => r.state).join() && draw(), () => {}); } }, 2500);
}

/* ---------- one hint for each page, the first time ---------- */
const TIPS = {business: "Type a phone number under “New order”: when the client is known, the name and the address come by themselves.", files: "Tick files with the box beside them to move, rename or share many at once.", quick: "Press Ctrl+Alt+P anywhere in Windows to get this in a small window.", writing: "Mark a few words and open “Help”: I make them shorter, clearer or more formal.", research: "Press “Follow” on a subject, and I tell you about new papers once a week.", code: "Give a notebook a table from your shelves with “Give it a file”.", mail: "Is a mail in the wrong place? Correct it once, and I remember it for this sender.", reminders: "You can also just tell me: remind me tomorrow at 9 to send the report.", figures: "Press a figure to read its values, cut it anew, or find where else it stands.", tables: "A table opens as a sheet: change cells, make a chart, take it as Excel.", references: "The work that your papers all cite and you do not have stands at the top.", explore: "The palace shows every folder as a building. Places are easier to remember than names.", search: "Put words in quotes to find them exactly. Without quotes I also find what means the same.", paper: "“Share” prints this file, sends it to your phone, or copies it.", read: "Mark a passage with the mouse to keep it, explain it or translate it.", templates: "Give your name and address once, and every letter has them.", palace: "Press a door to go in, and Escape to come out."};
let shown = "";
async function hint() {
  document.getElementById("gtip")?.remove(); if (deep || document.querySelector("dialog[open],#coach") || at()) return; const k = (location.hash.slice(2) || "").split(/[/?]/)[0]; if (!TIPS[k] || shown === k) return; if (!S) await load().catch(() => {}); if (!S?.set || S.tips.includes(k) || k !== (location.hash.slice(2) || "").split(/[/?]/)[0]) return; shown = k;
  const e = h("aside", {id: "gtip"}, Icons.of("lamp", 20), h("p", {}, TIPS[k]), h("button", {class: "link", onclick: () => { e.remove(); S.tips.push(k); ask({do: "tip", tip: k}).catch(() => {}); }}, "Got it")); document.getElementById("main").before(e);
}
if (A) { Object.assign(window.Views ||= {}, {ready: view}); document.querySelector("#foot")?.prepend(h("p", {}, h("a", {href: A.route("ready")}, "Is everything ready?"))); if (/^#\/ready/.test(location.hash)) A.start(); addEventListener("hashchange", () => setTimeout(hint, 250)); setTimeout(hint, 900); }
window.Guide = {guide: () => guide(0), tour, walk, news: () => news(true), check, get state() { return S; }};
if (IN) return;

/* ---------- the start ---------- */
addEventListener("agreed", async () => {
  const c = at(); if (c && WALKS[c.what]) { await wait(deep ? 1200 : 300); return coach(c.what, c.n); } let again = false; try { again = !!sessionStorage.getItem("papershelf-again"); sessionStorage.removeItem("papershelf-again"); } catch { /* as the first time */ }
  if (location.hash.length > 2 && !again) return void pill(); try { await load(); } catch { return; } if (again || S.first) return guide(0); if (S.new) return news(); pill();
});
})();
