/* FlowCraft, the drawing program beside this one: its drawings on the shelves, and back again. */
"use strict";
(() => {
const A = window.App; if (!A || !window.CAN_SAVE || window.DATA) return;
const {h, main, route, header, toast} = A, ask = b => Aide.ask("api/together", b), why = e => typeof e === "string" ? e : "It could not be done.", note = t => h("p", {class: "note"}, t);
const drawing = p => /\.flowcraft$/i.test(p.file) && !p.inside;
async function open(p) { try { await ask({do: "open", id: p.id}); toast("FlowCraft is opening it"); } catch (e) { toast(why(e)); } }
async function view() {
  header("together"); const here = location.hash; let s; try { s = await ask(); } catch (e) { return location.hash === here && main.replaceChildren(note(why(e))); } if (location.hash !== here) return;
  const act = (what, say, cls = "btn") => h("button", {class: cls, onclick: async e => { e.target.disabled = true; try { await ask({do: what}); toast(what === "join" ? "Your drawings come to the shelves" : "Your drawings are off the shelves. The files are where they were."); view(); } catch (x) { toast(why(x)); e.target.disabled = false; } }}, say);
  const mine = (window.LIBRARY?.papers || []).filter(drawing);
  main.replaceChildren(h("section", {class: "sheet"}, h("h1", {}, "FlowCraft"),
    h("p", {class: "prose"}, "A separate program for diagrams, posters, pictures and app screens, by the same author. It is free, and works without internet like this one."),
    !s.here && !s.opens ? [note("It is not on this computer."), h("a", {class: "btn main", href: s.site, target: "_blank", rel: "noopener"}, "See FlowCraft")]
      : !s.here ? note("It is on this computer, but in a version before 2.1, or it was not opened yet. Open it once, then come back.")
      : s.on ? [h("p", {}, "Your drawings stand on the shelves. After each change in FlowCraft their book is read again, and your notes stay."), h("p", {class: "note", style: {overflowWrap: "anywhere"}}, h("bdi", {class: "notr"}, s.folder)), h("div", {class: "acts"}, act("leave", "Take my drawings off the shelves"))]
      : [h("p", {}, "Its drawings can stand on your shelves as books: with their picture and their words, found by the search. The files stay where they are."), h("p", {class: "note", style: {overflowWrap: "anywhere"}}, h("bdi", {class: "notr"}, s.folder)), h("div", {class: "acts"}, act("join", "Put my drawings on the shelves", "btn main"))]),
    mine.length ? h("section", {class: "sheet"}, h("h2", {}, "Your drawings"), h("ul", {class: "drawn"}, mine.map(p => h("li", {}, h("a", {href: route("paper/" + p.id)}, h("bdi", {class: "notr"}, p.title)), h("span", {class: "note"}, " ", p.kind), h("button", {class: "link", onclick: () => open(p)}, "Open in FlowCraft"))))) : "");
}
window.Together = {drawing, open}; Object.assign(window.Views ||= {}, {together: view}); if (/^#\/together/.test(location.hash)) A.start();
})();
