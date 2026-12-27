/* Settings: the language, the name and the look of the library. */
"use strict";
(() => {
const A = window.App, { h, main, route, header, toast } = A;
const why = e => typeof e === "string" ? e : "It could not be saved.";
let now = {...Look.now};
async function set(change, say) { try { await Look.keep(change); Object.assign(now, change); Look.pages(now); if (say !== false) toast(say || "Saved"); return true; } catch (e) { toast(why(e)); return false; } }
const redraw = () => { const id = document.activeElement?.id; draw(); if (id) document.getElementById(id)?.focus({preventScroll: true}); };

/* A small bookcase drawn with the chosen wood, books, metal and light. */
function shelf(l) {
  const c = h("canvas", {width: 1120, height: 380, class: "preview", role: "img", "aria-label": "How the shelves will look"}), g = c.getContext("2d"), w = Look.WOODS[l.wood] || Look.WOODS.walnut, m = Look.METALS[l.metal] || Look.METALS.gold, t = Look.LIGHTS[l.light] || Look.LIGHTS.clock;
  const tones = (Look.BOOKS[l.books] || {}).tones || ["#6b2a20", "#285a4c", "#1f3558", "#4a2f52", "#8a5a26", "#41592c", "#c9b58c", "#6b2f3f", "#25505c"], r = (s => () => (s = Math.imul(s ^ s >>> 15, 2246822519) + 0x9e3779b9 | 0, (s >>> 0) / 4294967296))(7);
  const grain = (x, y, W, H, base) => { g.save(); g.beginPath(); g.rect(x, y, W, H); g.clip(); g.fillStyle = base; g.fillRect(x, y, W, H); for (let i = 0; i < H / 2.4; i++) { const v = y + r() * H, a = r() * 5; g.strokeStyle = r() < .6 ? `rgba(18,7,2,${(.06 + r() * .24) * (w.soft || 1)})` : `rgba(230,170,110,${r() * .12 * (w.soft || 1)})`; g.lineWidth = .6 + r() * 1.8; g.beginPath(); for (let u = x; u <= x + W; u += 24) g.lineTo(u, v + Math.sin(u / 160 + a) * a); g.stroke(); } g.restore(); };
  grain(0, 0, 1120, 380, w.b); grain(0, 316, 1120, 64, w.a); grain(0, 0, 40, 380, w.a); grain(1080, 0, 40, 380, w.a);
  let x = 70, k = 0; while (x < 1040) { const W = 28 + r() * 30, H = 180 + r() * 82, y = 316 - H, tone = tones[Math.floor(k / 5) % tones.length]; if (k % 13 === 12) { x += 46; k++; continue; } g.fillStyle = tone; g.fillRect(x, y, W, H); const s = g.createLinearGradient(x, 0, x + W, 0); s.addColorStop(0, "#0008"); s.addColorStop(.3, "#ffffff26"); s.addColorStop(.7, "#0000"); s.addColorStop(1, "#0008"); g.fillStyle = s; g.fillRect(x, y, W, H);
    g.fillStyle = m.ink; for (const q of [14, 20, H - 26, H - 20]) g.fillRect(x + 3, y + q, W - 6, 2.5); g.fillRect(x + W / 2 - 3, y + H * .28, 6, H * .36); x += W + 1.5; k++; }
  for (const [px, pw] of [[90, 190], [560, 230]]) { const q = g.createLinearGradient(0, 326, 0, 362); m.plate.forEach((v, i) => q.addColorStop(i / 2, v)); g.fillStyle = q; g.fillRect(px, 326, pw, 36); g.strokeStyle = m.edge; g.lineWidth = 1.5; g.strokeRect(px + 4, 330, pw - 8, 28); }
  const d = t.day ?? .4, glow = g.createRadialGradient(560, 40, 30, 560, 190, 680), warm = t.warm || [1, .79, .58]; g.globalCompositeOperation = "multiply"; const f = v => `rgb(${warm.map(q => Math.round(255 * Math.min(1, q * v + (1 - q) * v * .55)))})`; glow.addColorStop(0, f(1)); glow.addColorStop(.55, f(.72 + .24 * d)); glow.addColorStop(1, f(.26 + .5 * d)); g.fillStyle = glow; g.fillRect(0, 0, 1120, 380); g.globalCompositeOperation = "source-over"; return c;
}
function pick(name, all, key, look) {
  return h("fieldset", {class: "lk"}, h("legend", {}, name), h("div", {}, Object.entries(all).map(([k, v]) => h("label", {class: "lkone"}, h("input", {type: "radio", name: "lk-" + key, id: `lk-${key}-${k}`, checked: String(now[key]) === k, onchange: async () => { if (await set({[key]: k}, false)) redraw(); }}), look && h("i", {style: look(v)}), h("span", {}, v.name)))));
}
function language() {
  const mine = window.OWNLANGS || {}, file = h("input", {type: "file", accept: ".json,application/json", hidden: true, onchange: async e => { const f = e.target.files[0]; e.target.value = ""; if (!f) return; try { const d = JSON.parse(await f.text()); const r = await fetch("api/look", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({language: d})}), v = await r.json(); if (!r.ok) throw v.error; await Lang.choose(v.code); } catch (x) { toast(typeof x === "string" ? x : "This is not a language file."); } }});
  return h("section", {class: "sheet"}, h("h2", {}, "Language"), h("div", {class: "acts lkl"}, Object.entries(Lang.names).map(([k, n]) => h("button", {class: k === Lang.code ? "btn main" : "btn", lang: k, "aria-pressed": String(k === Lang.code), onclick: () => Lang.choose(k)}, h("bdi", {}, n)))),
    h("p", {class: "note"}, "The texts of your own files stay as they are. Books that Papershelf writes itself, such as reports about a table, are in English for now."),
    A.save && h("details", {}, h("summary", {}, "Another language"), h("p", {class: "prose"}, "Take the list of texts, write the translations beside them in any text program, and bring the file back. Texts without a translation stay in English."), h("div", {class: "acts"}, h("button", {class: "btn", onclick: async () => { const r = await fetch("lang-fr.js"), t = await r.text(), of = JSON.parse(t.slice(t.indexOf("{"), t.lastIndexOf("}") + 1)); window.Work.save(JSON.stringify({code: "es", name: "Español", dir: "ltr", of: Object.fromEntries(Object.keys(of).map(k => [k, ""]))}, null, 1), "papershelf-language.json"); }}, "Take the list of texts"), h("button", {class: "btn", onclick: () => file.click()}, "Bring a language file"), file, Object.keys(mine).map(k => h("button", {class: "link", onclick: async () => { await fetch("api/look", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({forget: k})}); Lang.choose("en"); }}, `Remove ${mine[k].name || k}`)))));
}
function draw() {
  const y = scrollY, name = h("input", {id: "lkname", value: now.name || "", maxlength: 60, placeholder: LIBRARY.name || "Papershelf", dir: "auto", "aria-label": "Name of the library"}), solid = c => ({background: c});
  main.replaceChildren(h("h1", {class: "lkh"}, "Settings"), language(),
    h("section", {class: "sheet"}, h("h2", {}, "Name of the library"), h("form", {class: "lkname", onsubmit: async e => { e.preventDefault(); if (await set({name: name.value.trim()})) { if (name.value.trim()) LIBRARY.name = name.value.trim(); header("settings"); } }}, name, h("button", {class: "btn main"}, "Keep"))),
    h("section", {class: "sheet"}, h("h2", {}, "The shelves"), shelf(now), pick("Wood", Look.WOODS, "wood", v => ({background: `linear-gradient(${v.a} 55%,${v.b} 55%)`})), pick("Light", Look.LIGHTS, "light"), pick("Books", Look.BOOKS, "books", v => { const t = v.tones || ["#6b2a20", "#285a4c", "#1f3558", "#8a5a26"]; return {background: `linear-gradient(90deg,${t.slice(0, 4).map((c, i) => `${c} ${i * 25}% ${i * 25 + 25}%`).join(",")})`}; }), pick("Metal", Look.METALS, "metal", v => ({background: `linear-gradient(${v.plate.join(",")})`})),
      h("p", {class: "note"}, "Papers in vellum, code, data and pictures keep their own bindings, so you still recognise them."), h("div", {class: "acts"}, h("a", {class: "btn main", href: "index.html"}, "See the shelves"))),
    h("section", {class: "sheet"}, h("h2", {}, "The plain pages"), pick("Colour", Look.COLOURS, "colour", v => solid(v.deep)), pick("Brightness", {"": {name: "As the computer"}, light: {name: "Light"}, dark: {name: "Dark"}}, "scheme"), pick("Letters", {1: {name: "Normal"}, 1.12: {name: "Larger"}, 1.25: {name: "Largest"}}, "size"),
      h("label", {class: "lkone"}, h("input", {type: "checkbox", id: "lk-spirit", checked: now.spirit !== false, onchange: async e => { if (await set({spirit: e.target.checked}, false)) document.documentElement.classList.toggle("nospirit", !e.target.checked); }}), h("span", {}, "Show the spirit of the library in the corner"))),
    h("div", {class: "acts"}, h("button", {class: "btn", onclick: async () => { if (await set({...Look.START}, "Everything looks as at the beginning")) redraw(); }}, "Back to the first look")), h("p", {class: "note"}, A.save && [h("a", {class: "btn main", href: route("ready")}, "Is everything ready?"), " "], h("a", {class: "btn", href: route("power")}, "Performance"), " ", A.save && [h("a", {class: "btn", href: route("spirit")}, "The spirit of the library"), " ", h("a", {class: "btn", href: route("care")}, "Safety and updates"), " "], h("a", {class: "btn", href: route("legal")}, "Legal"), " ", h("a", {class: "btn", href: route("about")}, "About Papershelf")));
  scrollTo(0, y);
}
Object.assign(window.Views ||= {}, {settings: () => { header("settings"); draw(); }});
document.querySelector("#foot").prepend(h("p", {}, h("a", {href: route("settings")}, "Settings")));
if (/^#\/settings/.test(location.hash)) A.start();
})();
