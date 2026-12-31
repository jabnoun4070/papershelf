/* Help: what people want to do, in their words, and the place where it is done. */
"use strict";
(() => {
const A = window.App; if (!A) return; const {h, main, route, header} = A, S = A.save, fold = t => t.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u064b-\u065f]/g, ""), T_ = t => window.T ? T(t) : t;
/* [what I want, how it is done, where: a page, "ask:" words for Warqa, or "spell:" a spell] */
const ALL = [
  ["Find and read", [
    ["Find a file when I only know a word inside it", "Type the word in the search at the top. It looks inside every document.", "focus:q"],
    ["Find a file whose name I forgot", "Warqa asks you a few questions and narrows it down.", "recall", 1],
    ["Find any file of this computer by its name", "Files, then Find.", "files?see=find", 1],
    ["See my files as pictures, or look inside without opening", "On Documents and Files, choose a view at the right. Rest the mouse on a file to look inside.", ""],
    ["Find a picture by what it shows", "Open “Inside them”, then Figures, and say it in your words: the circuit with two resistors.", "figures", 1],
    ["Get a sentence about a figure or a photo", "Press “Describe it” under the picture. “Eyes for pictures” shows what is needed and how much is done.", "pictures", 1],
    ["See all figures, tables and equations of my files", "“Inside them” collects them from every document.", "figures"],
    ["Ask a question and get the answer from my own files", "Wake Warqa and ask. She shows the pages she used.", "ask:", 1]]],
  ["Make and change", [
    ["Turn a file into Word, PDF, LaTeX, slides or text", "Quick tasks: put the file there and choose the format.", "quick?task=convert", 1],
    ["Turn a photo or a scan into real text", "Quick tasks, Rebuild a scan.", "quick?task=rebuild", 1],
    ["Get a clean new sheet from a photographed exam", "Rebuild the page. Under Version, “Written again, clean” sets it new, “Like the page” keeps its look.", "quick?task=rebuild", 1],
    ["Turn a photographed exercise sheet into a Word or LaTeX document", "Rebuild the page, then press Open at the writing desk and Make a file.", "quick?task=rebuild", 1],
    ["Take the tables of a file to Excel", "Quick tasks, Take out.", "quick?task=extract", 1],
    ["Correct the mistakes in a text", "The writing desk marks them in red, with the proposal in green.", "writing", 1],
    ["Write an email or a letter", "Tell Warqa what it must say. She writes it, and you send it.", "ask:Write an email to ", 1],
    ["Fill in a certificate, a request or an invoice", "Templates already hold your details.", "templates", 1],
    ["Make an exam or an exercise sheet from pictures", "An exercise sheet to edit and print, also as versions A and B.", "sheet", 1],
    ["Draw a circuit, logic gates, an automaton, a graph or a tree", "Say it in a few words. You get one figure for the students and one with the answers. FlowCraft has to be on this computer.", "figure", 1]]],
  ["Put my files in order", [
    ["Put a messy folder in order", "Open the folder in Files and press “Put in order”. Nothing moves before you agree.", "files", 1],
    ["Find files that I have twice", "Files, then More, Files I have twice.", "files?see=copies", 1],
    ["See what fills my disk", "Files, then Space.", "files?see=space", 1],
    ["Undo a move, a new name or a deletion", "Files, then History. Deleted files are also in the recycle bin.", "files?see=history", 1],
    ["Choose which folders are read", "Files, then Folders of the library.", "files?see=folders", 1]]],
  ["Days and mail", [
    ["Be reminded of something", "Reminders, or tell Warqa: remind me tomorrow at 9 to call the bank.", "reminders", 1],
    ["Mark the dates of a school or exam calendar", "Calendar shows the calendars found among your files.", "calendar", 1],
    ["Read my mail here", "Mail, Accounts. It is only read, never sent or deleted.", "mail/accounts", 1]]],
  ["Research and code", [
    ["Find papers, or all papers of a person", "Research asks several open sources at once.", "research", 1],
    ["Find the number or the address of somebody", "Inside them, then People. It fills itself from your mails and files. Or ask Warqa.", "people", 1],
    ["See what changed around you: posts, numbers, addresses", "Inside them, then People, then Worth knowing or Timeline.", "people", 1],
    ["Find out whose number or address it is", "Ask Warqa: whose number is …? She says it, too, when it comes from a trap.", "spirit", 1],
    ["See how people are linked", "Inside them, then People, then Relations. Every line names its reason.", "people/map", 1],
    ["See who wrote, supervised or examined a thesis", "Inside them, then People. The names come from the covers. On the page of a document you can correct them.", "people", 1],
    ["Find who cites whom, who wrote with whom, and who works on a subject", "Ask Warqa: who cites …? Who wrote with …? Who works on …? The page of a person says it, too.", "people", 1],
    ["Know who teaches what, in which semester", "Ask Warqa: who teaches … this year? What does … teach in semester 2? The page of a person shows it term by term.", "people", 1],
    ["Keep the whole library in Google Drive or on a USB disk", "Safety and updates: locked with a password, only what is new is sent, and it comes back whole on a new computer.", "care", 1],
    ["Ask what a mail says", "Ask Warqa: “What does the last mail of … say about the hours?” She finds the mail, answers from it and shows it.", "mail", 1],
    ["Gather an exam that students sent by mail", "Mail, then Handed in: who sent what and when, whose mark is missing, and one folder for each student.", "mail/handed", 1],
    ["Give an institute its logo", "Inside them, then People, then Places and posts. Open the place and press Give it a logo.", "people/places", 1],
    ["Check whether my references are real", "Research, Check references.", "research/check", 1],
    ["Run a notebook or a script", "Code. Unknown code runs in a closed room.", "code", 1]]],
  ["The app itself", [
    ["Change the language, the name or the look", "Settings, the gear at the right of the bar.", "settings"],
    ["Give Warqa a stronger mind, or see what is left of the free ones", "Minds for Warqa.", "minds", 1],
    ["See whether something is missing or stopped working", "“Is everything ready?” tests each part and each key.", "ready", 1],
    ["Put my FlowCraft drawings on the shelves", "They stand there as books, and open again in FlowCraft with one press.", "together", 1],
    ["Change a figure of a book", "Open the figure and press Change it in FlowCraft. Its boxes, curves and words become shapes.", "figures", 1],
    ["Put a drawing or a figure into a text", "Open your text at the writing desk and press Figure. Exercise sheets have Add a drawing.", "writing", 1],
    ["Install a new version", "Safety and updates, Update from a file.", "care", 1],
    ["Get my notes back, or make a copy of them", "Safety and updates keeps a copy of every day.", "care", 1],
    ["Report a problem", "Safety and updates makes a report with nothing private in it.", "care", 1],
    ["Be shown around once more", "A short walk on the real buttons.", "tour", 1]]]];
const KEYS = [["/", "To the search"], ["?", "This help"], ["← →", "Turn the pages of an open book"], ["Esc", "Close what is open"], ["Tab", "To the next button; Enter presses it"], ["Ctrl S", "Save on the writing desk"], ["Ctrl Alt P", "Quick tasks from anywhere in Windows"]];

function go(to) {
  if (to.startsWith("focus:")) return document.getElementById(to.slice(6))?.focus();
  if (to.startsWith("ask:")) { const t = T_(to.slice(4).trim()); window.Spirit?.open(); return setTimeout(() => { const i = document.querySelector("#wq textarea"); if (i) { i.value = to.length > 4 ? t + " " : ""; i.focus(); } }, 700); }
  if (window.Aide) return Aide.go(to); location.hash = "/" + to;
}
function view(a, o) {
  header("help"); const list = h("div"), q = h("input", {type: "search", value: o.q || "", placeholder: "What do you want to do?", "aria-label": "What do you want to do?", oninput: () => fill()}), none = h("div");
  const fill = () => {
    const ws = fold(q.value).split(/\s+/).filter(w => w.length > 1); let n = 0;
    list.replaceChildren(...ALL.map(([t, rows]) => { const l = rows.filter(r => (S || !r[3]) && (!ws.length || ws.every(w => fold(`${r[0]} ${r[1]} ${T_(r[0])} ${T_(r[1])}`).includes(w)))); n += l.length; return l.length ? h("section", {class: "sheet help1"}, h("h2", {}, t), h("ul", {}, l.map(r => h("li", {}, h("button", {onclick: () => go(r[2])}, h("b", {}, r[0]), h("span", {}, r[1])))))) : ""; }).filter(Boolean));
    none.replaceChildren(...n || !S ? [] : [h("p", {class: "note"}, "Nothing here fits. Ask Warqa in your own words: "), h("button", {class: "btn main", onclick: () => { const t = q.value.trim(); window.Spirit?.open(t); }}, "Ask Warqa")]);
  };
  main.replaceChildren(h("div", {class: "pagehead"}, h("h1", {}, "Help"), S && h("a", {class: "btn", href: "guide/guide.pdf", target: "_blank", rel: "noopener"}, "The guide, as a PDF")), h("div", {class: "bigask"}, q), none, list, h("section", {class: "sheet"}, h("h2", {}, "Keys"), h("dl", {class: "hkeys"}, KEYS.flatMap(([k, t]) => [h("dt", {}, h("kbd", {}, k)), h("dd", {}, t)]))));
  fill(); if (matchMedia("(hover:hover)").matches) q.focus({preventScroll: true});
}
Object.assign(window.Views ||= {}, {help: view});
addEventListener("keydown", e => { if ((e.key === "?" || e.key === "F1") && !e.ctrlKey && !e.metaKey && !e.altKey && (e.key === "F1" || !e.target.closest?.("input,textarea,select,[contenteditable]")) && !document.querySelector("dialog[open]")) { e.preventDefault(); location.hash = "/help"; } });
if (/^#\/help/.test(location.hash)) A.start();
})();
