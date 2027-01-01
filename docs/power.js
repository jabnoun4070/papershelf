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
/* The graphics card: what it could take over, tried once on this very computer. */
function graphics() {
  const c = S.card, w = S.work, busy = w?.busy, m = c.mind, e = c.eyes, times = (a, b) => (b / a).toFixed(1).replace(".0", "");
  const row = (t, d, text) => h("li", {}, h("b", {}, t), " ", d?.use ? h("span", {class: "good"}, text) : text), say = [
    m && row("Warqa’s thinking:", m, m.card ? `${Math.round(m.cpu.writes)} words a second with the processor, ${Math.round(m.card.writes)} with the card.${m.use ? "" : " The processor keeps it."}` : m.failed ? "The card failed, so the processor does it again." : "It did not start on the card, so the processor does it."),
    e && row("Reading photos:", e, e.card ? !e.same ? "The card read other words than the processor, so it is not used for that." : `${e.cpu} seconds a page with the processor, ${e.card} with the card.${e.use ? "" : " The processor keeps it."}` : e.failed ? "The card failed, so the processor does it again." : "It did not start on the card, so the processor does it.")].filter(Boolean);
  const go = h("button", {class: "btn" + (c.at ? "" : " main"), disabled: busy, onclick: async () => { go.disabled = true; try { S = await ask({do: "card"}); draw(); } catch (x) { go.disabled = false; toast(typeof x === "string" ? x : "It could not be measured."); } }}, c.at ? "Try it again" : "Try it");
  const box = part("The graphics card", "It can think for Warqa and read photos, so that the processor stays cooler. PDFs, the search and everything else stay with the processor: a card cannot do them.", [["auto", "Automatic"], ["off", "Off"]], {choice: c.choice, say: `${c.name}, ${Math.round(c.memory)} GB.`}, c.choice === "off" ? "It is not used." : !c.at ? "It was not tried yet, so it is not used." : !c.plugged ? "On the battery it rests, because a card is the hungriest part of a laptop." : c.now.length ? "It works where it is quicker." : "The processor is as quick here, so it does everything.", async level => { S = await ask({part: "card", level}); });
  box.append(...[say.length > 0 && h("ul", {class: "own"}, say), !busy && w && !w.ok && w.say && h("p", {class: "bad", role: "alert"}, w.say), busy && h("p", {role: "status"}, h("progress", w.total ? {max: w.total, value: w.done} : {}), " ", w.say === "fetch" ? "The parts for the card are fetched." : "Both ways do the same work. It takes some minutes, and the fans may be heard."), h("div", {class: "acts"}, go), !c.at && !busy && h("p", {class: "note"}, `${c.size ? `About ${Math.round(c.size / 1e6)} MB are fetched once. ` : ""}Then the card and the processor do the same work, and each part goes to the one that is clearly quicker and reads the same words.`)].filter(Boolean));
  if (busy) setTimeout(async () => { if (!box.isConnected) return; try { S = await ask(); } catch { /* the next time */ } if (box.isConnected) draw(); }, 1500);
  return box;
}
function draw() {
  const out = [h("h1", {}, "Performance"), h("p", {class: "prose lead"}, "Papershelf looks at what this computer can do and decides for each part. Every function works at every level: only the speed changes, and what is left for your other programs.")];
  if (S) { const c = S.computer, b = c.battery, p = S.parts, set = part_ => async level => { S = await ask({part: part_, level}); }, r = p.reading, m = p.mind;
    out.push(h("section", {class: "sheet"}, h("h2", {}, "This computer"), h("dl", {class: "pc"}, [["Processor", plural(c.cores, "core")], ["Memory", `${Math.round(c.memory)} GB, ${c.free.toFixed(c.free < 10 ? 1 : 0)} free`], ["Speed", c.speed ? `${Math.round(c.speed)} pages a second` : "not measured"], ["Power", !b.has ? "no battery" : `${b.plugged ? "plugged in" : "on battery"}${b.left != null ? `, ${b.left}%` : ""}`]].map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v)))),
      !c.speed && h("div", {class: "acts"}, h("button", {class: "btn", onclick: async e => { e.target.disabled = true; try { S = await ask({do: "measure"}); draw(); } catch { e.target.disabled = false; toast("It could not be measured."); } }}, "Measure now"))));
    out.push(shelves(), part("Reading files", "How many new files are read at the same time. Your other programs always come first. A scan is read with the same care at every level.", Object.entries(LEVEL), {choice: r.choice, say: `Now ${LEVEL[r.level]}: ${r.jobs === 1 ? "one file at a time" : `up to ${r.jobs} files at once`}.`}, r.tight ? "Little memory is free at the moment, so fewer than usual." : r.why, set("reading")),
      part("The library spirit", "Which model suits this computer, and how many cores she thinks with. It counts only if you woke her.", Object.entries(LEVEL), {choice: m.choice, say: `Now ${LEVEL[m.level]}: the ${{light: "small", balanced: "middle", full: "largest"}[m.level]} model, ${plural(m.threads, "core")}.`}, m.why, set("mind")),
      b.has && part("On the battery", "Twelve new files or more, or a long scan, can wait until you plug the computer in.", [["auto", "Automatic"], ["wait", "Wait"], ["go", "Read at once"]], {choice: p.battery.choice, say: p.battery.level === "wait" ? "Now it waits." : "Now it reads at once."}, p.battery.why, set("battery")));
    if (S.card) out.splice(2, 0, graphics());
  } else out.push(shelves());
  out.push(h("p", {class: "note"}, "Papershelf never changes the settings of your browser or your graphics driver."));
  main.replaceChildren(...out.filter(Boolean));
}
async function view() { header("power"); S = null; if (A.save) try { S = await ask(); } catch { return main.replaceChildren(h("p", {class: "note"}, "The library server is not answering. Start it again.")); } draw(); }
Object.assign(window.Views ||= {}, {power: view});
document.querySelector("#foot").prepend(h("p", {}, h("a", {href: route("power")}, "Performance")));
if (/^#\/power/.test(location.hash)) A.start();
})();
