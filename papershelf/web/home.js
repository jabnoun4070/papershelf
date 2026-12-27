/* When the folder of the library was moved or deleted, or most of its files are gone at once: say it, and help to find it again. */
"use strict";
window.Home = (() => {
if (!window.CAN_SAVE || window.DATA || window.Panels?.inside) return null;
const h = (t, a, ...k) => { const e = document.createElement(t); for (const [n, v] of Object.entries(a || {})) if (v != null && v !== false) n.startsWith("on") ? e.addEventListener(n.slice(2), v) : e.setAttribute(n, v === true ? "" : v); e.append(...k.flat().filter(x => x != null && x !== false)); return e; };
const post = async b => { const r = await fetch("api/files", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)}), d = await r.json().catch(() => ({})); if (!r.ok) throw d.error || "It could not be done."; return d; }, own = t => h("bdi", {class: "notr"}, t);
let box = null, now = "", later = "";
const shut = () => { box?.remove(); box = null; };
function lost(was) {
  const name = was.split(/[\\/]/).pop(), found = h("div", {class: "hfound", role: "status"}), path = h("input", {placeholder: "C:\\Users\\…", "aria-label": "Where it is now", spellcheck: "false", class: "notr"}), err = h("p", {class: "herr", role: "alert"});
  const use = p => post({do: "home", path: p}).then(shut, e => { err.textContent = typeof e === "string" ? e : "It could not be done."; });
  const look = async () => { found.replaceChildren(h("span", {}, "I am looking for it…")); try { const {rows} = await post({do: "lost"}); found.replaceChildren(...(rows.length ? rows.map(r => h("p", {}, h("button", {class: "hmain", onclick: () => use(r.path)}, "It is here"), " ", own(r.path))) : [h("span", {}, "I did not find it in your folders. If it is on a disk that is not connected, connect it: everything comes back by itself. If you deleted it, take it back from the recycle bin.")])); } catch { found.replaceChildren(); } };
  box = h("aside", {id: "homeless", role: "region", "aria-label": "Your folder"}, h("b", {}, "The folder of your library is not where it was."), h("p", {}, own(was)), h("p", {}, "Your notes, corrections and calendar are safe. The books stay on their shelves, but their files cannot be opened until the folder is back."), found,
    h("form", {onsubmit: e => { e.preventDefault(); if (path.value.trim()) use(path.value.trim().replace(/^"|"$/g, "")); }}, path, h("button", {class: "hbtn"}, "Use this folder")), err, h("div", {class: "hacts"}, h("button", {class: "hbtn", onclick: look}, "Look again"), h("button", {class: "hbtn", onclick: () => { later = now; shut(); }}, "Later")));
  document.body.append(box); look(); return name;
}
function fewer([n, of]) {
  box = h("aside", {id: "homeless", role: "region", "aria-label": "Your folder"}, h("b", {}, `${n} of ${of} files are no longer in your folder.`), h("p", {}, "I left their books on the shelves, in case this was not meant. If the files come back, nothing is lost. If you moved or deleted them on purpose, I take the books away. Your notes about them are kept."),
    h("div", {class: "hacts"}, h("button", {class: "hmain", onclick: () => post({do: "fewer"}).then(shut, () => {})}, "Take the books away"), h("button", {class: "hbtn", onclick: () => { later = now; shut(); }}, "Wait")));
  document.body.append(box);
}
return {news(s) {
  const key = s?.lost ? "l" + s.lost : s?.fewer ? "f" + s.fewer : ""; if (key === now) return; now = key; shut();
  if (!key) later = ""; else if (key !== later) s.lost ? lost(s.lost) : fewer(s.fewer);
}};
})();
