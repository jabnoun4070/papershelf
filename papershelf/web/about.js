/* About Papershelf: what it is, which version, who made it, under which licence. */
"use strict";
(() => {
const A = window.App, {h, main, route, header} = A, VERSION = "2.12.1", HOME = "https://github.com/jabnoun4070/papershelf";
const sheet = (...k) => h("section", {class: "sheet"}, k), out = (href, t, main) => h("a", {class: main ? "btn main" : "btn", href, target: "_blank", rel: "noopener"}, t), DOES = [
  ["book", "Reads", "PDF, Word, slides, tables, pictures, scans, code and more, each as a book on the shelves."],
  ["search", "Finds", "One search in English, French and Arabic, by words and by meaning, with the page."],
  ["convert", "Works", "Converts, takes out tables and formulas, rebuilds photographed pages, writes letters and exams."],
  ["bell", "Remembers", "Warqa tells you what is due, and helps when you have forgotten a name."]];
async function view() {
  header("settings"); let v = VERSION, where = ""; if (A.save) try { const w = await (await fetch("api/where", {cache: "no-store"})).json(); v = w.version || v; where = w.library || ""; } catch { /* the number of these pages is shown */ }
  const row = (k, ...x) => [h("dt", {}, k), h("dd", {}, x)], n = A.lib.papers.length;
  main.replaceChildren(h("div", {class: "abouthead"}, h("img", {src: "icon.png", alt: "", width: 84, height: 84}), h("div", {}, h("h1", {}, "About Papershelf"), h("p", {class: "prose"}, "A magic library for your own files: it turns any messy folder into shelves, on your computer and for you alone."))),
    h("ul", {class: "does"}, DOES.map(([i, t, d]) => h("li", {}, Icons.of(i, 26), h("b", {}, t), h("p", {}, d)))),
    sheet(h("h2", {}, "Details"), h("dl", {class: "facts2"}, row("Version", h("bdi", {}, v), " ", h("a", {href: "legal/CHANGES.txt", target: "_blank", rel: "noopener"}, "What changed")), row("Made by", h("a", {href: "https://github.com/jabnoun4070", target: "_blank", rel: "noopener"}, h("bdi", {}, "Jihed Jabnoun"))),
      row("Licence", h("span", {}, "MIT: free to use, change and share, without warranty")), row("Languages", h("span", {}, "English, French, Arabic")), row("On your shelves", h("span", {}, n === 1 ? "1 book" : `${n} books`)), where && row("Its folder", h("bdi", {class: "notr"}, where))),
      h("div", {class: "acts"}, A.save && h("a", {class: "btn main", href: route("care")}, "Look for a new version"), out(HOME, "The project on GitHub"), A.save && h("a", {class: "btn", href: route("care")}, "Report a problem"))),
    sheet(h("h2", {}, "Licence and privacy"), h("p", {class: "prose"}, "Your files stay on this computer. The program is open source, and stands on the work of many others."), h("div", {class: "acts"}, h("a", {class: "btn", href: route("legal")}, "Legal, in plain words"), [["LICENSE", "The licence"], ["TERMS", "Terms of use"], ["PRIVACY", "Privacy"], ["NOTICE", "The work of others"]].map(([f, t]) => out(`legal/${f}.txt`, t)))),
    h("p", {class: "note"}, "Copyright 2026 Jihed Jabnoun"));
}
Object.assign(window.Views ||= {}, {about: view});
document.querySelector("#foot").prepend(h("p", {}, h("a", {href: route("about")}, "About Papershelf")));
if (location.hash.startsWith("#/about")) A.start();
})();
