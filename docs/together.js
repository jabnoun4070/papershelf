/* FlowCraft, the drawing program beside this one: its drawings on the shelves, and back again. */
"use strict";
(() => {
const A = window.App; if (!A || !window.CAN_SAVE || window.DATA) return;
const {h, main, route, header, toast} = A, ask = b => Aide.ask("api/together", b), why = e => typeof e === "string" ? e : "It could not be done.", note = t => h("p", {class: "note"}, t);
const drawing = p => /\.flowcraft$/i.test(p.file) && !p.inside;
async function open(p) { try { await ask({do: "open", id: p.id}); toast("FlowCraft is opening it"); } catch (e) { toast(why(e)); } }
/* A figure of a book becomes a drawing that can be changed: FlowCraft takes its shapes and words out of the file. */
async function send(p, i) { try { await ask({do: "send", id: p.id, page: i.page, box: i.box, turn: i.turn || 0, name: i.caption ? i.caption.slice(0, 100) : `${p.title.slice(0, 70)}, ${i.num ? "figure " + i.num : "page " + i.page}`}); toast("FlowCraft is opening it"); } catch (e) { toast(why(e)); } }
const CODE = /\.(py|ipynb|java|c|h|cpp|cc|cxx|hpp|cs|js|mjs|jsx|ts|tsx|sql)$/i, program = p => CODE.test(p.file) && !p.inside;
async function code(p) { try { await ask({do: "code", id: p.id}); toast("FlowCraft is opening it"); } catch (e) { toast(why(e)); } }
const edit = async ref => { try { await ask({do: "edit", ref}); toast("FlowCraft is opening it"); } catch (e) { toast(why(e)); } };
const thumb = ref => "together/" + ref.split(":")[1] + ".png?" + Math.floor(Date.now() / 5000);

/* One window to choose a figure from: the drawings of FlowCraft, and the figures of the books. then({ref, title, by}) */
function pick(then) {
  let tab = "own", q = "", seq = 0; const list = h("div", {class: "figpick"}), say = h("p", {class: "note", role: "status"}), find = h("input", {type: "search", placeholder: "Search", "aria-label": "Search", oninput: () => { q = find.value; clearTimeout(find.t); find.t = setTimeout(fill, 220); }});
  const box = h("dialog", {class: "sheet pendone figbox", "aria-label": "Choose a figure"}), tabs = h("nav", {class: "ftabs", "aria-label": "Where from"}), bar = h("div", {class: "acts"});
  const one = (src, title, small, ref, by) => h("button", {class: "figone", type: "button", onclick: () => { box.close(); then({ref, title, by}); }}, src ? h("img", {src, alt: "", loading: "lazy"}) : h("span", {class: "figno"}, "No picture yet"), h("b", {class: "notr", dir: "auto"}, title), h("span", {class: "note"}, small));
  async function fill() {
    const mine = ++seq; tabs.replaceChildren(...[["own", "My drawings"], ["books", "Figures of my books"], ["logos", "Logos"]].map(([k, t]) => h("button", {type: "button", "aria-current": k === tab ? "page" : null, onclick: () => { tab = k; fill(); }}, t)));
    bar.replaceChildren(tab === "own" ? h("button", {class: "btn", type: "button", onclick: async () => { try { await ask({do: "new"}); toast("FlowCraft is opening. Save your drawing there, then come back."); } catch (e) { toast(why(e)); } }}, "Make a new one in FlowCraft") : "", tab === "own" ? h("button", {class: "btn", type: "button", onclick: fill}, "Look again") : "", h("button", {class: "btn", type: "button", onclick: () => box.close()}, "Close"));
    if (tab === "own") {
      try { const r = await ask({do: "drawings", q}); if (mine !== seq) return; say.replaceChildren(!r.here ? "FlowCraft was not found on this computer. Open it once, then try again." : !r.all ? "There are no drawings yet." : !r.rows.length ? "No drawing has this name." : "The newest first. A drawing that you change later is renewed here too."); list.replaceChildren(...r.rows.map(x => one(x.seen ? thumb(x.ref) : "", x.title || "Untitled", x.at.slice(0, 10), x.ref, x.from?.title ? x.from : null))); } catch (e) { say.textContent = why(e); }
      return;
    }
    if (tab === "logos") {
      const f = t => String(t || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
      try { const r = (await window.Logos.rows()).filter(x => f(x.name || x.file).includes(f(q.trim()))); if (mine !== seq) return; say.replaceChildren(r.length ? plural(r.length, "logo") : "No logo here. Look for them on the page “Logos”."); list.replaceChildren(...r.slice(0, 200).map(x => one(window.Logos.pic(x), x.name || "Without a name", "", "logo:" + x.id, {logo: true}))); } catch (e) { say.textContent = why(e); }
      return;
    }
    const w = q.toLowerCase().split(/\s+/).filter(Boolean), all = []; for (const p of window.LIBRARY?.papers || []) if (!p.private && p.pages?.length) for (const i of p.items || []) if (i.kind === "figure" && i.box && i.file && w.every(x => `${i.caption} ${p.title}`.toLowerCase().includes(x))) all.push([p, i]);
    say.replaceChildren(all.length ? `${Math.min(all.length, 80)} / ${all.length}` : "No figure was found."); list.replaceChildren(...all.slice(0, 80).map(([p, i]) => one(`papers/${p.id}/${i.file}`, i.caption ? i.caption.slice(0, 90) : p.title.slice(0, 90), `${p.title.slice(0, 60)}, ${i.page}`, `book:${p.id}/${i.page}/${i.box.map(v => +Math.max(0, v).toFixed(1)).join(",")}`, {title: p.title, page: i.page, caption: i.caption})));
  }
  box.replaceChildren(h("h2", {}, "Choose a figure"), tabs, find, say, list, bar); box.addEventListener("close", () => box.remove()); document.body.append(box); box.showModal(); fill();
}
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
window.Together = {drawing, open, send, program, code, edit, pick, thumb, ask}; Object.assign(window.Views ||= {}, {together: view}); if (/^#\/together/.test(location.hash)) A.start();
})();
