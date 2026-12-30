/* The card “Who is on the cover”: who wrote, supervised or examined a work, read on its cover and kept after a yes. The page of people is folk.js. */
"use strict";
(() => {
const A = window.App; if (!A?.save || window.DATA) return;
const {h, main, route, header, toast, plural} = A, why = e => typeof e === "string" ? e : "The library server is not answering. Start it again.", raw = (t, k = "bdi") => h(k, {class: "notr", dir: "auto"}, t), note = (...t) => h("p", {class: "note"}, t);
const ask = async b => { const r = await fetch("api/people", b ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)} : {cache: "no-store"}), d = await r.json(); if (!r.ok) throw d.error; return d; };
const fold = t => String(t || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u064b-\u065f]/g, ""), key = t => fold(t).split(/[^\p{L}]+/u).filter(w => w.length > 1).sort().join(" ");
const ROLES = [["author", "Author"], ["supervisor", "Supervisor"], ["cosupervisor", "Co-supervisor"], ["host", "Supervisor in the company"], ["president", "President of the jury"], ["reviewer", "Reviewer (rapporteur)"], ["examiner", "Examiner"], ["jury", "Member of the jury"], ["guest", "Guest of the jury"], ["cv", "CV of this person"], ["judged", "Author who is judged"]], NAME = Object.fromEntries(ROLES);

/* the card on the page of a book */
function block(p, force) {
  const flag = window.FACTS?.of?.[p.id]?.cover >= 2; if (p.private || !flag && !force) return null;
  const box = h("section", {class: "sheet people", "data-people": p.id, "aria-live": "polite"}); let S = null;
  const go = async (b, d, say) => { b && (b.disabled = true); try { S = await ask({id: p.id, ...d}); draw(); if (say) toast(say); return true; } catch (e) { toast(why(e)); if (b) b.disabled = false; return false; } };
  const next = () => S.next?.length ? [h("p", {}, h("a", {class: "btn", href: route("paper/" + S.next[0])}, "The next cover"), " ", h("span", {class: "note"}, S.next.length === 1 ? "One cover waits for you" : `${S.next.length} covers wait for you`))] : [];
  function kept() {
    const by = ROLES.map(([k]) => [k, S.rows.filter(r => r.role === k)]).filter(x => x[1].length);
    box.replaceChildren(h("h2", {}, "Who is on the cover"), ...next(), h("dl", {class: "who"}, by.map(([k, l]) => [h("dt", {}, NAME[k]), h("dd", {}, l.map((r, i) => [i > 0 && h("br"), h("a", {href: route("people/" + r.who)}, raw(r.name)), r.as && h("span", {class: "note"}, " ", raw(r.as))]))])),
      h("div", {class: "acts tight"}, h("button", {class: "link", onclick: e => go(e.currentTarget, {do: "book", again: true}).then(() => { S.state = "asks"; draw(); })}, "Change")));
  }
  function row(r) {
    const li = h("li", {}), name = h("input", {value: r.name, dir: "auto", class: "notr", "aria-label": "Name"}), pick = h("select", {"aria-label": "Role"}, ROLES.map(([k, t]) => h("option", {value: k, selected: k === r.role}, t))), yes = h("input", {type: "checkbox", checked: true, "aria-label": "Keep this name"}), more = h("div", {class: "same"});
    const same = () => { more.replaceChildren(...[r.known ? r.known.n > 0 && note(r.known.n === 1 ? "You know this name from one file." : `You know this name from ${r.known.n} files.`) : r.near?.length && !r.who && r.near.map(n => h("p", {class: "ask"}, "The same person as ", raw(n.name), "? ", h("button", {class: "link", type: "button", onclick: () => { r.who = n.id; r.is = n.name; same(); }}, "Yes, the same"), h("button", {class: "link", type: "button", onclick: () => { r.apart = [...r.apart || [], n.id]; r.near = r.near.filter(x => x !== n); same(); }}, "No, somebody else"))), r.who && r.is && note("Kept together with ", raw(r.is), ".")].flat().filter(Boolean)); };
    yes.addEventListener("change", () => li.classList.toggle("off", !yes.checked)); same();
    li.append(yes, h("div", {class: "line"}, name, pick, h("span", {class: "note"}, r.as && raw(r.as)), more));
    li.read = () => yes.checked && name.value.trim() ? {name: name.value, role: pick.value, as: r.as, p: r.p || S.p, who: r.who || r.known && key(r.known.name) && r.known.id || "", apart: r.apart} : null;
    return li;
  }
  function draw() {
    if (S.state === "kept") return kept();
    if (S.state === "no" && !force) return box.replaceChildren(h("h2", {}, "Who is on the cover"), note("You said that none of the names is right. "), h("div", {class: "acts tight"}, h("button", {class: "link", onclick: e => go(e.currentTarget, {do: "open"})}, "Look at them again")), ...next());
    const list = h("ul", {class: "names"}, S.rows.map(row)), title = h("textarea", {rows: 2, dir: "auto", class: "notr", "aria-label": "Title"}, S.title || p.title);
    const paper = S.rows.length > 0 && !["cv", "judged"].includes(S.work), wrote = () => [...list.children].map(l => l.read?.()).filter(r => r?.role === "author").map(r => r.name.trim());
    const other = paper && (S.title && fold(S.title) !== fold(p.title) || wrote().map(key).join() !== (p.authors || []).map(key).join()), use = h("input", {type: "checkbox", checked: true});
    const yes = async e => { const rows = [...list.children].map(l => l.read()).filter(Boolean), t = title.value.trim(), a = wrote(), b = e.currentTarget;
      if (!await go(b, {do: "keep", rows, title: paper ? t : "", place: S.place, when: S.when, work: S.work}, "Kept. Ask Warqa who did what")) return;
      const y = parseInt((/(\d{4})\D*$/.exec(/^\d{4}-\d\d-\d\d$/.test(S.when) ? S.when.slice(0, 4) : S.when || "") || [])[1]) || null;
      if (other && use.checked && window.App.change) await A.change(p, {...(t && fold(t) !== fold(p.title) ? {title: t} : {}), ...(a.length ? {authors: a} : {}), ...(y && !p.year ? {year: y} : {})}); };
    box.replaceChildren(...[h("h2", {}, "Who is on the cover"), S.rows.length ? note("Read on page ", String(S.p || 1), ". These names already stand in People. Correct a name, change a role or leave a line out, and what you say counts.") : note("I read no names with a role here. You can add them yourself."), list,
      other && h("div", {class: "fixt"}, h("label", {}, use, " ", h("span", {}, "Also correct the title and the author of this document")), title),
      h("div", {class: "acts"}, h("button", {class: "btn main", onclick: yes}, "Keep these names"), h("button", {class: "btn", onclick: () => { const r = row({name: "", role: "author"}); list.append(r); r.querySelector(".notr").focus(); }}, "Add a name"), S.rows.length > 0 && h("button", {class: "btn", onclick: e => { force = false; go(e.currentTarget, {do: "no"}); }}, "None of them"))].filter(Boolean));
  }
  box.append(h("h2", {}, "Who is on the cover"), note("I am reading the cover…"));
  ask({do: "book", id: p.id}).then(d => { S = d; if (d.private) return box.remove(); draw(); if (!d.rows.length && !force && d.state !== "no") box.remove(); }, e => box.replaceChildren(h("h2", {}, "Who is on the cover"), note(why(e))));
  return box;
}
/* who has to do with this document, for every document: from its cover, its authors, its list of references */
function folks(p) {
  if (p.private || p.kind === "Magic book") return null;
  const box = h("div"), to = (x, n) => h("a", {href: route("people/" + x.id)}, raw(x.name)), row = (t, l) => l.length > 0 && [h("dt", {}, t), h("dd", {}, l)], list = (l, most = 14) => [...l.slice(0, most).map((x, i) => [i > 0 && ", ", to(x)]), l.length > most && [" ", h("span", {class: "note"}, `and ${l.length - most} more`)]];
  ask({do: "doc", id: p.id}).then(d => {
    const as = k => d.who.filter(x => x.role === k), roles = ROLES.map(([k]) => [k, as(k)]).filter(x => x[1].length), named = as(""); if (!d.who.length && !d.cites.length) return;
    box.replaceChildren(h("section", {class: "sheet people folks"}, h("h2", {}, "People in this document"), d.places.some(x => x.logo) && h("p", {class: "logos1"}, d.places.filter(x => x.logo).map(x => h("a", {href: route("people/at", {n: x.name}), title: x.name}, h("img", {class: "hlogo", src: `logos/${x.logo}.png`, alt: x.name, onerror: e => e.target.closest("a").remove()})))),
      h("dl", {class: "who"}, roles.map(([k, l]) => row(NAME[k], list(l))), as("sent").length > 0 && row("Sent by", list(as("sent"))), named.length > 0 && row("Named in it", list(named)), d.cites.length > 0 && row("People you know, in its references", d.cites.slice(0, 12).map((x, i) => [i > 0 && ", ", to(x), x.n > 1 && h("span", {class: "note"}, ` (${x.n})`)])), d.places.length > 0 && row("Places", d.places.map((x, i) => [i > 0 && ", ", h("a", {href: route("people/at", {n: x.name})}, raw(x.short || x.name))])))));
  }, () => {});
  return box;
}
window.People = {block, folks, ask, key, ROLES, NAME};
for (const e of document.querySelectorAll("[data-names]")) { const p = A.byId.get(e.dataset.names), b = !e.firstChild && p && block(p); if (b) e.append(b); }        /* the page of a book was drawn before this file came */
})();
