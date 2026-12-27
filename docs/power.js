/* Performance: what this computer can do, what was chosen for each part, and the reader's own choice. */
"use strict";
(() => {
const A = window.App, { h, main, route, header, toast, plural } = A;
const LEVEL = {auto: "Automatic", light: "Light", balanced: "Balanced", full: "Full"}, DRAWN = ["Rich", "Balanced", "Light", "Lightest"];
const local = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* storage is off */ } return null; };
const ask = async b => { const r = await fetch("api/power", b ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)} : {cache: "no-store"}), d = await r.json(); if (!r.ok) throw d.error; return d; };
let S = null;

function part(name, does, options, now, why, choose) {
  const id = "p-" + name.replace(/\W/g, ""), g = h("div", {class: "levels", role: "group", "aria-labelledby": id}, options.map(([k, t]) => h("button", {class: "level", "aria-pressed": String(k === now.choice), onclick: async e => { try { await choose(k); draw(); main.querySelector(`[aria-labelledby="${id}"] [aria-pressed="true"]`)?.focus(); } catch (x) { toast(typeof x === "string" ? x : "It could not be changed."); } }}, t)));
  return h("section", {class: "sheet part"}, h("div", {}, h("h2", {id}, name), h("p", {class: "prose"}, does)), g, h("p", {class: "now"}, h("b", {}, now.say), " " + why));
}
function shelves() {
  const wish = local("papershelf-graphics") || "auto"; let l = null; try { l = JSON.parse(local("papershelf-grade")); } catch { /* unknown */ }
  const none = /swiftshader|llvmpipe|softpipe|basic render|software/i.test(l?.chip || ""), g = wish === "auto" ? l?.grade : +wish;
  const why = wish !== "auto" ? "You chose this." : !l ? "It is measured when you open the shelves." : none ? "The browser draws without a graphics chip here, so the processor does it." : l.ms?.length ? `Measured on your graphics chip: ${l.ms[g] ?? l.ms.at(-1)} thousandths of a second for one picture.` : "The pictures came too slowly at a higher level.";
  return part("The shelves", "Shadows, reflections and candlelight on a strong computer. On a simple one, the light is worked out once and only the book that moves is drawn again.", [["auto", "Automatic"], ...DRAWN.map((t, i) => [String(i), t]).reverse()], {choice: wish, say: l || wish !== "auto" ? `Now ${DRAWN[g] || "automatic"}.` : "Not measured yet."}, why, k => { local("papershelf-graphics", k); if (k === "auto") local("papershelf-grade", null); });
}
function draw() {
  const out = [h("h1", {}, "Performance"), h("p", {class: "prose lead"}, "Papershelf looks at what this computer can do and decides for each part. Every function works at every level: only the speed changes, and what is left for your other programs.")];
  if (S) { const c = S.computer, b = c.battery, p = S.parts, set = part_ => async level => { S = await ask({part: part_, level}); }, r = p.reading, m = p.mind;
    out.push(h("section", {class: "sheet"}, h("h2", {}, "This computer"), h("dl", {class: "pc"}, [["Processor", plural(c.cores, "core")], ["Memory", `${Math.round(c.memory)} GB, ${c.free.toFixed(c.free < 10 ? 1 : 0)} free`], ["Speed", c.speed ? `${Math.round(c.speed)} pages a second` : "not measured"], ["Power", !b.has ? "no battery" : `${b.plugged ? "plugged in" : "on battery"}${b.left != null ? `, ${b.left}%` : ""}`]].map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
      !c.speed && h("div", {class: "acts"}, h("button", {class: "btn", onclick: async e => { e.target.disabled = true; try { S = await ask({do: "measure"}); draw(); } catch { e.target.disabled = false; toast("It could not be measured."); } }}, "Measure now"))));
    out.push(shelves(), part("Reading files", "How many new files are read at the same time. Your other programs always come first. A scan is read with the same care at every level.", Object.entries(LEVEL), {choice: r.choice, say: `Now ${LEVEL[r.level]}: ${r.jobs === 1 ? "one file at a time" : `up to ${r.jobs} files at once`}.`}, r.tight ? "Little memory is free at the moment, so fewer than usual." : r.why, set("reading")),
      part("The library spirit", "Which model suits this computer, and how many cores she thinks with. It counts only if you woke her.", Object.entries(LEVEL), {choice: m.choice, say: `Now ${LEVEL[m.level]}: the ${{light: "small", balanced: "middle", full: "largest"}[m.level]} model, ${plural(m.threads, "core")}.`}, m.why, set("mind")),
      b.has && part("On the battery", "Twelve new files or more, or a long scan, can wait until you plug the computer in.", [["auto", "Automatic"], ["wait", "Wait"], ["go", "Read at once"]], {choice: p.battery.choice, say: p.battery.level === "wait" ? "Now it waits." : "Now it reads at once."}, p.battery.why, set("battery")));
  } else out.push(shelves());
  out.push(h("p", {class: "note"}, "Papershelf never changes the settings of your browser or your graphics driver."));
  main.replaceChildren(...out.filter(Boolean));
}
async function view() { header("power"); S = null; if (A.save) try { S = await ask(); } catch { return main.replaceChildren(h("p", {class: "note"}, "The library server is not answering. Start it again.")); } draw(); }
Object.assign(window.Views ||= {}, {power: view});
document.querySelector("#foot").prepend(h("p", {}, h("a", {href: route("power")}, "Performance")));
if (/^#\/power/.test(location.hash)) A.start();
})();
