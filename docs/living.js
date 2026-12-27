/* Shelves that fill themselves: say what belongs there, and every new file that fits comes by itself. */
"use strict";
(() => {
const A = window.App, { h, main, route, header, plural, docLink, toast, empty } = A, kept = {list: null};
const get = async say => { const r = await fetch("api/shelves" + (say ? "?say=" + encodeURIComponent(say) : ""), {cache: "no-store"}); if (!r.ok) throw r.status; return r.json(); };
const post = async b => { const r = await fetch("api/shelves", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)}); if (!r.ok) throw r.status; return kept.list = (await r.json()).shelves; };
const all = async () => kept.list = (await get()).shelves, lost = () => toast("The library server is not answering. Start it again.");
const chips = c => h("p", {class: "lchips"}, c.map(x => h("span", {}, x)));
const books = l => h("ul", {class: "lbooks"}, l.map(b => h("li", {}, docLink(b.id), h("span", {class: "note"}, [A.byId.get(b.id)?.kind, b.why].filter(Boolean).join(", ")))));
const TRY = ["Invoices of 2026", "Contracts over 1000 DT", "Exams in Arabic", "Papers from 2020 to 2023 about speech", "Excel files", "Last 7 days"];
const keep = async (say, name) => { try { const l = await post({do: "keep", say, name}); toast("The shelf is kept. New files that fit will come by themselves."); return l.find(s => s.say === say); } catch { lost(); } };

async function view(a) {
  header(""); if (!A.save) return main.replaceChildren(empty("Only in the full app", "These shelves need the library server."));
  let l; try { l = await all(); } catch { return main.replaceChildren(empty("The shelves could not be loaded", "Start the library again.")); }
  const one = l.find(s => s.id === a[1]); if (one) return main.replaceChildren(h("section", {class: "sheet"}, h("h1", {}, one.name), chips(one.chips), h("p", {class: "note"}, `${plural(one.books.length, "book")} now. The shelf looks again each time a file comes in.`),
    h("div", {class: "acts"}, h("a", {class: "btn", href: route("shelf")}, "All shelves of this sort"), window.Magic && one.books.length > 0 && h("button", {class: "btn", onclick: () => Magic.open(null, one.books.map(b => b.id))}, "Spells"), h("button", {class: "btn", onclick: async () => { try { await post({do: "drop", id: one.id}); location.hash = route("shelf"); toast("The shelf is gone. Its books are still in the library."); } catch { lost(); } }}, "Remove this shelf"))), one.books.length ? h("section", {class: "sheet"}, books(one.books)) : h("p", {class: "note"}, "Nothing fits yet."));
  const input = h("input", {type: "search", placeholder: "Invoices of 2026 over 500 DT", "aria-label": "What the shelf should hold", dir: "auto"}), out = h("div"); let n = 0;
  const run = async () => { const mine = ++n, q = input.value.trim(); if (!q) return out.replaceChildren(); await new Promise(r => setTimeout(r, 220)); if (mine !== n) return; let r; try { r = await get(q); } catch { return lost(); } if (mine !== n) return; out.replaceChildren(chips(r.rule.chips), h("p", {class: "note"}, `${plural(r.books.length, "book")} would stand here now.`), h("div", {class: "acts"}, h("button", {class: "btn main", onclick: async () => { const s = await keep(q); if (s) location.hash = route("shelf/" + s.id); }}, "Keep this shelf")), books(r.books.slice(0, 12))); };
  input.addEventListener("input", run);
  main.replaceChildren(h("section", {class: "sheet"}, h("h1", {}, "Shelves that fill themselves"), h("p", {class: "prose"}, "Say in one line what belongs together: what it is, when, how much, in which language, about what. English, French and Arabic all work."), h("div", {class: "bigfind"}, input), h("p", {class: "note"}, "Try ", TRY.map((t, i) => [i ? ", " : "", h("button", {class: "link", onclick: () => { input.value = t; run(); }}, t)])), out),
    h("div", {class: "lgrid"}, l.map(s => h("a", {href: route("shelf/" + s.id)}, h("b", {}, s.name), h("span", {}, plural(s.books.length, "book")), h("small", {}, s.books.slice(0, 3).map(b => A.byId.get(b.id)?.title).filter(Boolean).map(t => h("i", {dir: "auto"}, t)))))));
  input.focus();
}
/* A line of shelves above the list of documents. */
function strip() {
  const box = h("div", {class: "lstrip"}); if (!A.save) return ""; const draw = l => box.replaceChildren(...l.map(s => h("a", {href: route("shelf/" + s.id)}, s.name, h("span", {}, s.books.length))), h("a", {class: "new", href: route("shelf")}, l.length ? "New shelf" : "Make a shelf that fills itself"));
  draw(kept.list || []); all().then(draw, () => {}); return box;
}
/* A question that names a sort, a date or an amount is answered as a shelf. */
async function answer(q) {
  if (!A.save || q.includes('"')) return null; const r = await get(q).catch(() => null); if (!r) return null; const u = r.rule, hard = ["low", "high", "since", "until", "types", "lang", "folder"].filter(k => u[k] != null).length; if (!hard && !(u.sorts || u.kinds) || !hard && u.words || !r.books.length) return null;
  return h("section", {class: "sheet"}, h("h2", {}, r.books.length === 1 ? "One book fits exactly" : `${r.books.length} books fit exactly`), chips(u.chips), books(r.books.slice(0, 8)), h("div", {class: "acts"}, h("button", {class: "btn", onclick: async () => { const s = await keep(q); if (s) location.hash = route("shelf/" + s.id); }}, r.books.length > 8 ? `Keep as a shelf and see all ${r.books.length}` : "Keep as a shelf")));
}
window.Views.shelf = view; window.Living = {strip, answer, all, get};
if (/^#\/shelf/.test(location.hash)) A.start();
})();
