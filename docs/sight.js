/* Eyes for pictures: every figure and picture by what it shows, one sentence about it, those that look alike, and the page where the reader decides how much of it is done. */
"use strict";
(() => {
const A = window.App; if (!A?.save) return;
const {h, main, route, header, toast, plural, select} = A, fold = t => String(t || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u064b-\u065f]/g, ""), T_ = t => window.T ? T(t) : t;
const size = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`, why = e => typeof e === "string" ? e : "The library server is not answering. Start it again.";
let S = null, OF = new Map();
const ask = async b => { const r = await fetch("api/sight", b ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)} : {cache: "no-store"}), d = await r.json(); if (!r.ok) throw d.error; if (d.parts) S = {...S, ...d}; return d; };
const load = async () => { const r = await fetch("api/sight?pics=1", {cache: "no-store"}); S = await r.json(); OF = new Map((S.pics || []).map(([id, kind, sure, own, about, details, by, mark]) => [id, {id, kind, sure, own, about, details, by, mark}])); return S; };
const idOf = (p, i) => i ? `${p.id}/${i.file}` : p.id, named = r => r?.kind && (r.own || r.sure >= .4) ? r.kind : "", raw = t => h("bdi", {class: "notr"}, t);
const act = (b, d, then) => { b && (b.disabled = true); return ask(d).then(then || (() => {}), e => toast(why(e))).finally(() => b && (b.disabled = false)); };
const settled = () => S.work.now !== "tell" && !S.work.waiting;

/* Wait for descriptions that were asked for. */
let ticking = 0;
function follow(done) {
  clearInterval(ticking);
  ticking = setInterval(async () => { if (!main.querySelector("[data-sight]")) return clearInterval(ticking); try { await ask(); await load(); } catch { return; } done(); if (settled()) { clearInterval(ticking); if (S.work.say) toast(S.work.say); } }, 2500);
}

/* What is known about one picture, and what can be done with it. */
function words(id, again) {
  const box = h("div", {class: "seen", "data-sight": id});
  const draw = () => {
    const r = OF.get(id), k = named(r), can = S.with && !["identity", "empty"].includes(k), edit = h("div");
    const correct = () => { const t = h("textarea", {rows: 3, "aria-label": "What it shows"}, r.about), s = h("select", {"aria-label": "Kind of picture"}, Object.entries(S.kinds).map(([a, b]) => h("option", {value: a, selected: a === r.kind}, b)));
      edit.replaceChildren(h("form", {class: "seenform", onsubmit: async e => { e.preventDefault(); try { if (s.value !== r.kind) await ask({do: "kind", mark: r.mark, kind: s.value}); if (t.value.trim() !== r.about) await ask({do: "about", mark: r.mark, about: t.value}); await load(); draw(); toast("Saved"); } catch (x) { toast(why(x)); } }}, s, t, h("div", {class: "acts"}, h("button", {class: "btn main"}, "Save"), h("button", {class: "btn", type: "button", onclick: draw}, "Cancel")))); t.focus(); };
    box.replaceChildren(...[k && h("a", {class: "key", href: route("figures", {kind: k})}, S.kinds[k]),
      k === "identity" && h("p", {class: "note"}, "It is not described, because it looks like an identity paper."),
      r?.about && h("p", {class: "say", dir: "auto"}, raw(r.about)), r?.about && r.details.length > 0 && h("ul", {class: "say", dir: "auto"}, r.details.map(x => h("li", {}, raw(x)))),
      r?.about && r.by !== "you" && h("p", {class: "note"}, "Written by a small model. It can be wrong."),
      h("div", {class: "seenacts"}, can && h("button", {class: "link", onclick: e => { const b = e.currentTarget; act(b, {do: "tell", ids: [id]}, () => { b.replaceWith(h("span", {class: "note"}, "I am looking at it…")); follow(() => { draw(); again?.(); }); }); }}, r?.about ? "Describe it again" : "Describe it"),
        r && S.parts.glance.state === "ok" && h("a", {class: "link", href: route("figures", {like: id})}, "Those that look alike"), r && h("button", {class: "link", onclick: correct}, "Correct it")), edit].filter(Boolean));
  };
  draw(); return box;
}
const alone = p => h("figure", {class: "shot"}, h("a", {class: "open", href: route("paper/" + p.id), "aria-label": p.title}, h("img", {src: `papers/${p.id}/cover.webp`, alt: "", loading: "lazy"})), h("p", {class: "from"}, h("a", {href: route("paper/" + p.id)}, p.title)));

/* ---------- all pictures ---------- */
async function gallery(a, o) {
  header("figures"); const here = location.hash; if (!S) main.replaceChildren(h("p", {class: "note"}, "Opening the pictures…"));
  try { await load(); } catch { S = null; }
  if (location.hash !== here) return;
  if (!S) return main.replaceChildren(h("p", {class: "note"}, "The library server is not answering. Start it again."));
  const L = A.lib.papers, every = L.filter(p => !p.private && (!o.paper || p.id === o.paper)).flatMap(p => [...p.kind === "Picture" ? [[p, null]] : [], ...p.items.filter(i => i.kind === "figure" && (i.file || i.box)).map(i => [p, i])]);
  const q = fold(o.find).trim(), row = ([p, i]) => OF.get(idOf(p, i)), text = x => { const [p, i] = x, r = row(x); return fold([i ? i.caption : p.title, i?.text, !i && p.abstract, r?.about, ...(r?.details || []), named(r) && S.kinds[r.kind], named(r) && T_(S.kinds[r.kind])].filter(Boolean).join(" ")); };
  let list = every, say = "";
  if (o.kind) list = list.filter(x => named(row(x)) === o.kind);
  if (o.like || q) {
    let far = [];
    if (S.parts.glance.state === "ok") try { far = (await ask(o.like ? {do: "alike", mark: OF.get(o.like)?.mark || "-"} : {do: "find", text: o.find})).found; } catch { /* the words alone */ }
    if (location.hash !== here) return;
    const at = new Map(far.map(([m, s], n) => [m, n])), of = x => at.get(row(x)?.mark) ?? 1e9;
    if (o.like) { list = every.filter(x => of(x) < 1e9).sort((x, y) => of(x) - of(y)); say = list.length ? "These look most like it." : "Nothing here looks like it."; }
    else { const ws = q.split(/\s+/).filter(w => w.length > 1), hit = list.filter(x => { const t = text(x); return ws.every(w => t.includes(w)); }), set = new Set(hit), more = list.filter(x => !set.has(x) && of(x) < 1e9).sort((x, y) => of(x) - of(y)); list = [...hit, ...more]; if (more.length) say = hit.length ? "Those with these words come first. The others look like it." : "No picture has these words. These look like it."; }
  }
  const n = {}; for (const x of every) { const k = named(row(x)); if (k) n[k] = (n[k] || 0) + 1; }
  const wall = h("div", {class: "wall", "data-sight": ""}), figs = list.filter(x => x[1]).map(x => x[1]), own = new Map(list.map(([p, i]) => [i, p]));
  const more = A.paged(list, ([p, i]) => { const f = i ? A.shot(p, i, !!o.paper, figs, x => own.get(x)) : alone(p); if (!i || i.file) f.append(words(idOf(p, i))); return f; }, wall, 40);
  const lack = list.filter(x => (!x[1] || x[1].file) && !row(x)?.about && !["logo", "empty", "identity"].includes(row(x)?.kind)).slice(0, 40), about = {};
  main.replaceChildren(h("div", {class: "tools"},
      select("Paper", o.paper, [["", "All documents"], ...L.filter(p => p.kind === "Picture" || p.items.some(i => i.kind === "figure")).map(p => [p.id, p.title.slice(0, 70)])], v => location.replace(route("figures", {...o, paper: v}))),
      Object.keys(n).length > 0 && select("Kind of picture", o.kind, [["", "Every kind"], ...Object.entries(n).sort((x, y) => y[1] - x[1]).map(([k, c]) => [k, `${T_(S.kinds[k])} (${c})`])], v => location.replace(route("figures", {...o, like: "", kind: v}))),
      h("form", {class: "narrow", onsubmit: e => { e.preventDefault(); location.replace(route("figures", {...o, like: "", find: e.target.elements.f.value.trim()})); }}, h("input", {name: "f", type: "search", value: o.find || "", placeholder: S.parts.glance.state === "ok" ? "Say what it shows" : "Find a figure", "aria-label": "Find a figure"})),
      S.with && lack.length > 0 && (o.kind || o.find || o.paper || o.like) && h("button", {class: "btn", onclick: e => act(e.currentTarget, {do: "tell", ids: lack.map(([p, i]) => idOf(p, i))}, () => { toast("I look at them one after the other"); follow(() => redraw()); })}, `Describe these ${lack.length}`),
      h("a", {class: "btn", href: route("pictures")}, "Eyes for pictures")),
    h("p", {class: "note", style: {marginBottom: ".8rem"}}, say || (list.length ? "Press a picture to correct its borders, read the text inside, find it elsewhere or read values from a curve." : "")),
    list.length ? wall : A.empty("No figures found", o.find || o.kind ? "Try another word." : "You can cut one out yourself: open a document, read it, and press “Cut out”."), more);
  const redraw = () => { for (const e of wall.querySelectorAll("[data-sight]")) if (!e.querySelector("form")) e.replaceWith(words(e.dataset.sight)); };
}

/* ---------- how much of it is done ---------- */
function view() {
  header("settings"); const box = h("div", {"data-sight": ""}, h("progress")), say = h("p", {class: "note", role: "status"}); let timer = 0, sig = "";
  main.replaceChildren(h("div", {class: "pagehead"}, h("h1", {}, "Eyes for pictures")), h("p", {class: "prose lead"}, "Papershelf can look at the figures in your documents and at the photos that stand alone. Everything happens on this computer: no picture is sent anywhere."), box);
  const go = (b, d) => act(b, d, draw), bring = (i, main_) => { const p = S.parts[i]; return p.state === "ok" ? h("p", {class: "good"}, "It is here.") : p.state === "no" ? h("p", {class: "note"}, "It does not run on this system.") : p.wait ? h("p", {class: "note"}, p.now && p.at?.[1] ? `It is coming: ${p.at[0]} of ${p.at[1]} MB` : "It comes next") : h("div", {class: "acts"}, h("button", {class: main_ ? "btn main" : "btn", onclick: e => go(e.currentTarget, {do: "bring", ids: [i]})}, `Bring it, ${size(p.size)}`), p.say && h("p", {class: "bad"}, p.say)); };
  const levels = (name, options, now, choose) => h("div", {class: "levels", role: "group", "aria-label": name}, options.map(([k, t, off]) => h("button", {class: "level", disabled: !!off, "aria-pressed": String(k === now), onclick: e => go(e.currentTarget, choose(k))}, t)));
  function draw() {
    if (!box.isConnected) return; const g = S.parts.glance.state === "ok", t = S.test, d = S.with && t[S.with.id], w = S.work, busy = S.busy?.busy;
    sig = JSON.stringify([S.parts, S.work, S.busy, S.told, S.seen]);
    box.replaceChildren(...[
      h("section", {class: "sheet part"}, h("div", {}, h("h2", {}, "The glance"), h("p", {class: "prose"}, "Every picture is seen once, in a part of a second: is it a chart, a circuit, a triangle, a photo? You find it by what it shows, in your words, and see which ones look alike. Files that had no subject may get one from it. No file is moved.")), g ? levels("The glance", [["on", "On"], ["off", "Off"]], S.sort ? "on" : "off", k => ({do: "set", sort: k === "on"})) : h("span"),
        h("div", {class: "now"}, !g && bring("glance", true), h("p", {class: "note"}, S.all ? `${S.all} pictures, ${S.seen} seen, ${S.told} described.` : "No picture was looked at yet.", w.now === "sort" && ` I am looking: ${w.at[0]} of ${w.at[1]}.`), !g && h("p", {class: "note"}, "Without it, the kind is only known when the caption says it."), t.glance && t.glance.right < .8 && h("p", {class: "bad"}, `It got only ${Math.round(100 * t.glance.right)}% of the test right here, so it gives no subject to files.`))),
      h("section", {class: "sheet part"}, h("div", {}, h("h2", {}, "The description"), h("p", {class: "prose"}, "One sentence and up to three details about a picture, made from what is seen together with its caption and the words read on it. The search finds it then. A number that was not read on the picture is left out, people are not named, and identity papers are not described.")),
        levels("When", [["ask", "Only when I ask"], ["rest", "Also when the computer rests", !S.rest[0]]], S.tell, k => ({do: "set", tell: k})),
        h("div", {class: "now"}, h("p", {class: "note"}, S.rest[1], S.rest[0] && " When it rests means: plugged in, and untouched for three minutes. It stops when you come back."),
          (w.now === "tell" || w.waiting > 0) && h("div", {class: "acts"}, h("p", {}, `I am looking at picture ${w.at[0]} of ${w.at[1]}.`), h("button", {class: "btn", onclick: e => go(e.currentTarget, {do: "stop"})}, "Stop")), w.say && h("p", {class: "note"}, w.say))),
      h("section", {class: "sheet"}, h("h2", {}, "Who describes"), h("ul", {class: "own"}, [["mind", "sight", "Warqa's own mind, with eyes", "Qwen3.5. The mind she already has learns to see. It fits most computers."], ["mini", "mini", "MiniCPM-V 4.6", "A second model, made for pictures. It is a larger download and needs its own place in the memory. Try it if the first one makes mistakes with your pictures."]].map(([k, i, name, what]) => h("li", {}, h("div", {}, h("b", {}, name), h("p", {}, what), bring(i, k === "mind")), h("div", {class: "acts tight"}, S.parts[i].state === "ok" && (S.by === k ? h("span", {class: "good", style: {whiteSpace: "nowrap"}}, "In use") : h("button", {class: "btn", onclick: e => go(e.currentTarget, {do: "set", by: k})}, "Use this one")), S.parts[i].state === "ok" && S.by !== k && h("button", {class: "link", onclick: e => go(e.currentTarget, {do: "drop", id: k})}, "Remove its files")))))),
      h("section", {class: "sheet"}, h("h2", {}, "The test on this computer"), h("p", {class: "prose"}, "Sixteen invented pictures with known answers. It shows whether the eyes are right, and whether they are quick enough here. Only then may descriptions be written without your asking. It takes a few minutes."),
        t.glance && h("p", {}, h("b", {}, "The glance"), ": ", `${Math.round(100 * t.glance.right)}% right, ${t.glance.seconds.toFixed(1)} seconds for one picture`), d && h("p", {}, h("b", {}, raw(S.with.name)), ": ", d.seconds > 900 ? "it did not work here" : `${Math.round(100 * d.right)}% right, ${Math.round(d.seconds)} seconds for one picture`),
        h("div", {class: "acts"}, h("button", {class: "btn main", disabled: busy || !g && !S.with, onclick: e => go(e.currentTarget, {do: "test"})}, d || t.glance ? "Test again" : "Start the test")), busy ? h("p", {class: "note"}, S.busy.total ? `Picture ${S.busy.done} of ${S.busy.total}` : "It begins…") : S.busy?.say && /test|Sorting|Describing/.test(S.busy.say) && h("p", {class: S.busy.ok === false ? "bad" : "note"}, S.busy.say)),
      h("div", {class: "acts"}, h("a", {class: "btn", href: route("figures")}, "See all pictures"))].filter(Boolean));
  }
  ask().then(draw, e => box.replaceChildren(h("p", {class: "bad"}, why(e))));
  timer = setInterval(() => { if (!box.isConnected) return clearInterval(timer); if (!S || document.hidden) return; ask().then(() => { if (sig !== JSON.stringify([S.parts, S.work, S.busy, S.told, S.seen]) && !box.contains(document.activeElement?.closest("select"))) { const f = [...box.querySelectorAll("button")].indexOf(document.activeElement); draw(); f >= 0 && box.querySelectorAll("button")[f]?.focus({preventScroll: true}); } }, () => {}); }, 2000);
}

/* What a file is and what it tells, whatever its form. The reader can name it, and the next ones like it are known. */
function gist(p) {
  const s = h("section", {class: "sheet gist", hidden: true}), call = b => fetch("api/gist" + (b ? "" : "?id=" + p.id), b ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)} : {cache: "no-store"}).then(async r => { const d = await r.json(); if (!r.ok) throw d.error; return d; });
  const WAY = {phones: "Phone", mails: "E-mail", web: "Web", street: "Address", hours: "Hours", days: "Dates", money: "Amounts"}, link = (k, v) => k === "phones" ? h("a", {class: "notr", dir: "ltr", href: "tel:" + v.replace(/[^\d+]/g, "")}, v) : k === "mails" ? h("a", {class: "notr", dir: "ltr", href: "mailto:" + v}, v) : k === "web" ? h("a", {class: "notr", dir: "ltr", target: "_blank", rel: "noopener noreferrer", href: /^https?:/.test(v) ? v : "https://" + v}, v) : k === "days" ? h("time", {}, new Date(v + "T12:00").toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric"})) : raw(v);
  const draw = d => {
    const g = d.gist, edit = h("div"), all = {...d.sorts, ...Object.fromEntries(d.mine.map(k => [k, k]))}, name = g.k ? d.sorts[g.k] ? h("b", {}, d.sorts[g.k]) : raw(g.k) : h("b", {}, "I do not know what this is"); if (!g.words && !g.k) return;
    const said = new Set(Object.values(g.facts).flat().map(v => fold(v).replace(/\D/g, "") || fold(v))), two = g.pairs.filter(([, v]) => !said.has(fold(v).replace(/\D/g, "") || fold(v)));
    const open = () => { const pick = h("select", {"aria-label": "What it is"}, h("option", {value: ""}, "Another word"), Object.entries(all).map(([k, t]) => h("option", {value: k, selected: k === g.k}, t))), own = h("input", {type: "text", maxLength: 40, dir: "auto", placeholder: "Your own word", "aria-label": "Your own word", hidden: !!pick.value}); pick.onchange = () => { own.hidden = !!pick.value; if (!own.hidden) own.focus(); };
      edit.replaceChildren(h("form", {class: "tools", onsubmit: async e => { e.preventDefault(); const k = pick.value || own.value.trim(); if (!k) return own.focus(); try { const r = await call({do: "teach", id: p.id, k}); draw(r); toast(r.also > 0 ? `Learned. ${r.also} more like it` : "Learned. I know the next ones like it"); } catch (x) { toast(why(x)); } }}, pick, own, h("button", {class: "btn main"}, "Save"), h("button", {class: "btn", type: "button", onclick: () => edit.replaceChildren()}, "Cancel"))); };
    s.replaceChildren(h("h2", {}, "What it is"), h("p", {}, name, g.k && g.sure < .5 && h("span", {class: "note"}, " ", "perhaps"), g.own && h("span", {class: "note"}, " ", "you said so"), !g.own && g.like && h("a", {class: "note", href: route("paper/" + g.like)}, " ", "like one that you named"), " ", h("button", {class: "link", onclick: () => edit.childElementCount ? edit.replaceChildren() : open()}, g.k ? "Correct it" : "Name it")), edit,
      (Object.keys(g.facts).length > 0 || two.length > 0) && h("dl", {class: "ways"}, Object.keys(WAY).filter(k => g.facts[k]).map(k => [h("dt", {}, WAY[k]), h("dd", {}, g.facts[k].map(v => h("div", {}, link(k, v))))]), two.map(([l, v]) => [h("dt", {}, raw(l)), h("dd", {}, raw(v))]))); s.hidden = false;
  };
  call().then(d => d.gist && draw(d), () => {}); return s;
}

/* On the page of a picture that stands alone. */
function block(p) {
  const s = h("section", {class: "sheet", hidden: true}, h("h2", {}, "What it shows"));
  load().then(() => { if (!OF.has(p.id) && !S.with) return; s.append(words(p.id)); s.hidden = false; }, () => {}); return s;
}
Object.assign(window.Views ||= {}, {figures: gallery, pictures: view}); window.Sight = {block, gist};
document.querySelector("#foot").prepend(h("p", {}, h("a", {href: route("pictures")}, "Eyes for pictures")));
if (/^#\/(pictures|figures)/.test(location.hash)) A.start();
})();
