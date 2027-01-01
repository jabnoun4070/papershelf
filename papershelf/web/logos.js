/* Logos and brands: what was found in the documents, cleaned and named, and kept as files in a folder of the reader. */
"use strict";
(() => {
const A = window.App; if (!A?.save || window.DATA) return;
const {h, main, route, header, toast} = A, why = e => typeof e === "string" ? e : "The library server is not answering. Start it again.", raw = (t, k = "bdi") => h(k, {class: "notr", dir: "auto"}, t), note = (...t) => h("p", {class: "note"}, t);
const ask = async b => { const r = await fetch("api/logos", b ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)} : {cache: "no-store"}), d = await r.json(); if (!r.ok) throw d.error; return d; };
const fold = t => String(t || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u064b-\u065f]/g, ""), pic = r => `logos/${r.id}.png?${r.w}x${r.h}`;
const K = Stay.of("logos", {dark: false, q: "", only: ""}); let S = null, {dark, q, only} = K;

async function view() {
  header("logos"); const box = h("div", {"data-logos": ""}, h("progress")); let timer = 0, sig = "", pickOnly = null; const cards = new Map();
  main.replaceChildren(h("div", {class: "pagehead"}, h("h1", {}, "Logos and brands")), box);
  const act = async (b, d, say) => { b && (b.disabled = true); try { S = await ask(d); if (say) toast(say); if (d.id) mend(); else draw(); } catch (e) { toast(why(e)); if (b) b.disabled = false; } };
  /* One answer changes one card, or a few like it: the others stay where they are, with what was written in them. */
  const names_ = () => [["", `Every logo (${S.rows.length})`], ["lack", `Without a name (${S.rows.filter(r => !r.name).length})`], ["doubt", `Names to check (${S.rows.filter(r => r.name && !r.sure).length})`]], sign = () => JSON.stringify([S.rows, S.on, S.waiting, S.work, S.study]);
  function mend() {
    if (!box.isConnected) return; const by = new Map(S.rows.map(r => [r.id, r]));
    for (const [id, [li, was]] of [...cards]) { const r = by.get(id), now = JSON.stringify(r); if (!r) { li.remove(); cards.delete(id); } else if (now !== was) li.replaceWith(card(r)); }
    names_().forEach(([, t], n) => { const o = pickOnly?.querySelectorAll("option")[n]; if (o) o.textContent = window.T ? T(t) : t; }); sig = sign(); if (!cards.size) draw();
  }
  function card(r) {
    const name = h("input", {value: r.name || (r.guess !== "?" ? r.guess : ""), placeholder: "Whose logo is it?", "aria-label": "Name of the logo", dir: "auto", class: "notr"}), more = h("div");
    const ask_ = !r.name || !r.sure, w = r.from[0], save = h("button", {class: "btn", hidden: !(ask_ && name.value)}, ask_ && name.value ? "Yes" : "Save"); name.addEventListener("input", () => { save.hidden = false; save.textContent = window.T ? T("Save") : "Save"; });
    const keep = e => { e.preventDefault(); act(null, {do: "name", id: r.id, name: name.value}, "Its file has this name now"); };
    const li = h("li", {class: "logo"}, h("a", {class: "pic" + (dark ? " dark" : ""), href: pic(r), download: r.file, title: "Save the picture", draggable: "true"}, h("img", {src: `logos/${r.id}.png?small=${r.w}x${r.h}${r.plain ? "p" : ""}`, alt: r.name || "Logo without a name", loading: "lazy"})),
      h("form", {class: "line", onsubmit: keep}, name, save), !r.name && r.guess && r.guess !== "?" && note("Warqa thinks it is this one. Is that right?"), r.name && !r.sure && note("Read on the logo. Is it right?"), !r.name && (!r.guess || r.guess === "?") && note("Nothing readable stands on it."),
      w && h("p", {class: "note"}, h("span", {}, w.gone ? "From a file that is not on the shelves any more" : "From"), " ", !w.gone && h("a", {href: route(w.page ? `read/${w.pid}/${w.page}` : "paper/" + w.pid)}, raw(w.title.slice(0, 60) || "a document")), r.from.length > 1 && [", ", h("span", {}, `and ${r.from.length - 1} more`)]),
      h("div", {class: "acts tight"}, r.plain != null && r.px && h("button", {class: "link", title: r.plain ? "Take the background away again, larger and sharper" : "The way it was in the document, with its background", onclick: e => act(e.currentTarget, {do: "plain", id: r.id, plain: !r.plain})}, r.plain ? "Clean it" : "As it was"), h("button", {class: "link", onclick: e => { const b = e.currentTarget; more.replaceChildren(h("p", {}, "Its file goes to the recycle bin, and it is not looked for again."), h("div", {class: "acts"}, h("button", {class: "btn", onclick: x => act(x.currentTarget, {do: "no", id: r.id}, "Taken away")}, "Take it away"), h("button", {class: "btn", onclick: () => more.replaceChildren()}, "Keep it"))); }}, "Not a logo")), more); cards.set(r.id, [li, JSON.stringify(r)]); return li;
  }
  function draw() {
    if (!box.isConnected) return; Object.assign(K, {dark, q, only});
    const w = S.work, busy = w.now === "logos", lack = S.rows.filter(r => !r.name).length, words = fold(q).split(/\s+/).filter(Boolean);
    const rows = S.rows.filter(r => (only !== "lack" || !r.name) && (only !== "doubt" || r.name && !r.sure) && words.every(x => fold(r.name + " " + r.guess + " " + r.from.map(f => f.title).join(" ")).includes(x)));
    sig = sign(); cards.clear();
    const list = h("ul", {class: "logos"}), more = A.paged(rows, card, list, 48);
    box.replaceChildren(...[
      h("p", {class: "prose"}, "Papershelf looks for logos in your pictures, PDFs, scans, Word and PowerPoint files. Each one is cut out, cleaned and kept once, as a picture without a background, in a folder of yours. FlowCraft shows the same folder."),
      h("p", {class: "note", style: {overflowWrap: "anywhere"}}, raw(S.folder)),
      h("div", {class: "acts"}, S.on ? h("button", {class: "btn", onclick: e => act(e.currentTarget, {do: "on", on: false})}, "Stop looking") : h("button", {class: "btn main", onclick: e => act(e.currentTarget, {do: "on", on: true})}, S.rows.length ? "Look for new ones" : "Look for logos"), h("button", {class: "btn", onclick: () => ask({do: "open"}).catch(e => toast(why(e)))}, "Open the folder"), S.eyes && lack > 0 && h("button", {class: "btn", disabled: S.study?.busy, title: "The small model that sees reads each logo, about 15 seconds for one. You confirm the names.", onclick: e => act(e.currentTarget, {do: "guess"})}, "Let Warqa propose names"), h("a", {class: "btn", href: route("figures")}, "All figures")),
      h("p", {class: "note", role: "status"}, busy ? `I am looking: file ${w.at[0]} of ${w.at[1]}. You can go on working.` : S.study?.busy && /name|logo/i.test(S.study.say || "name") && S.study.total ? `Name ${S.study.done} of ${S.study.total}` : S.on ? S.waiting ? `${S.waiting} files wait. I look when the library is quiet.` : "Every file was looked at. New files are looked at by themselves." : S.waiting ? `${S.waiting} files were not looked at yet.` : ""),
      S.rows.length > 0 && h("div", {class: "tools"}, h("input", {type: "search", value: q, placeholder: "Find a logo", "aria-label": "Find a logo", oninput: e => { q = e.target.value; clearTimeout(timer); timer = setTimeout(() => { draw(); const i = box.querySelector("input[type=search]"); i.focus(); i.setSelectionRange(q.length, q.length); }, 250); }}), (pickOnly = A.select("Show", only, names_(), v => { only = v; draw(); })), h("button", {class: "btn", "aria-pressed": String(dark), onclick: () => { dark = !dark; draw(); }}, "On a dark ground")),
      rows.length ? list : S.rows.length ? A.empty("No logo fits", "Try another word.") : !S.on && A.empty("No logos yet", "Press “Look for logos”. A file takes a few seconds."), rows.length > 0 && more,
      S.rows.length > 0 && note("Logos belong to their owners. Use them to name a company, a partner or a source, not to suggest that they approve your work. Small ones from a photo or a screenshot stay a little soft in large print.")].filter(Boolean));
  }
  try { S = await ask(); } catch (e) { return box.replaceChildren(note(why(e))); }
  draw();
  const go = setInterval(async () => { if (!box.isConnected) return clearInterval(go); if (document.hidden) return; try { const n = await ask(); if (JSON.stringify([n.rows, n.on, n.waiting, n.work, n.study]) !== sig && !box.contains(document.activeElement?.closest("input,form,select"))) { S = n; draw(); } } catch { /* the next time */ } }, 3000);
}
/* For the places where a figure is chosen. */
const rows = async () => (await ask()).rows.filter(r => r.here);
window.Logos = {rows, pic}; Object.assign(window.Views ||= {}, {logos: view}); if (/^#\/logos/.test(location.hash)) A.start();
})();
