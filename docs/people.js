/* People: who wrote, supervised or examined what, read on covers and kept only after a yes. */
"use strict";
(() => {
const A = window.App; if (!A?.save || window.DATA) return;
const {h, main, route, header, toast, plural} = A, why = e => typeof e === "string" ? e : "The library server is not answering. Start it again.", raw = (t, k = "bdi") => h(k, {class: "notr", dir: "auto"}, t), note = (...t) => h("p", {class: "note"}, t);
const ask = async b => { const r = await fetch("api/people", b ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(b)} : {cache: "no-store"}), d = await r.json(); if (!r.ok) throw d.error; return d; };
const fold = t => String(t || "").toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f\u064b-\u065f]/g, ""), key = t => fold(t).split(/[^\p{L}]+/u).filter(w => w.length > 1).sort().join(" ");
const ROLES = [["author", "Author"], ["supervisor", "Supervisor"], ["cosupervisor", "Co-supervisor"], ["host", "Supervisor in the company"], ["president", "President of the jury"], ["reviewer", "Reviewer (rapporteur)"], ["examiner", "Examiner"], ["jury", "Member of the jury"], ["guest", "Guest of the jury"], ["cv", "CV of this person"], ["judged", "Author who is judged"]], NAME = Object.fromEntries(ROLES);
const DID = {author: "Wrote", supervisor: "Supervised", cosupervisor: "Co-supervised", host: "Supervised in the company", president: "Chaired the jury of", reviewer: "Reviewed", examiner: "Examined", jury: "In the jury of", guest: "Guest in the jury of", cv: "CV", judged: "Is judged in"};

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
    box.replaceChildren(...[h("h2", {}, "Who is on the cover"), S.rows.length ? note("Read on page ", String(S.p || 1), ". Nothing is kept before you say yes: correct a name, change a role, or leave a line out.") : note("I read no names with a role here. You can add them yourself."), list,
      other && h("div", {class: "fixt"}, h("label", {}, use, " ", h("span", {}, "Also correct the title and the author of this document")), title),
      h("div", {class: "acts"}, h("button", {class: "btn main", onclick: yes}, "Keep these names"), h("button", {class: "btn", onclick: () => { const r = row({name: "", role: "author"}); list.append(r); r.querySelector(".notr").focus(); }}, "Add a name"), S.rows.length > 0 && h("button", {class: "btn", onclick: e => { force = false; go(e.currentTarget, {do: "no"}); }}, "None of them"))].filter(Boolean));
  }
  box.append(h("h2", {}, "Who is on the cover"), note("I am reading the cover…"));
  ask({do: "book", id: p.id}).then(d => { S = d; if (d.private) return box.remove(); draw(); if (!d.rows.length && !force && d.state !== "no") box.remove(); }, e => box.replaceChildren(h("h2", {}, "Who is on the cover"), note(why(e))));
  return box;
}

/* the page of all people, and of one */
let q = "";
async function view(a) {
  header("people"); const box = h("div", {"data-folk": ""}, h("progress")); let S = null, sig = "", timer = 0;
  main.replaceChildren(h("div", {class: "pagehead"}, h("h1", {}, "People")), box);
  const act = async (b, d, say) => { b && (b.disabled = true); try { S = await ask(d); if (say) toast(say); draw(); } catch (e) { toast(why(e)); if (b) b.disabled = false; } };
  const works = p => ROLES.map(([k]) => [k, p.rows.filter(r => r.role === k)]).filter(x => x[1].length), books = p => new Set(p.rows.map(r => r.book)).size;
  function one(p) {
    const all = [p.name, ...p.also || []].map(key), mine = new Set(p.rows.map(r => r.book)), papers = A.lib.papers.filter(b => !b.private && !mine.has(b.id) && (b.authors || []).some(n => all.includes(key(n)))), edit = h("div");
    const name = h("input", {value: p.name, dir: "auto", class: "notr", "aria-label": "Name"}), rest = S.who.filter(x => x !== p), other = h("select", {"aria-label": "The other spelling"}, rest.map(x => h("option", {value: x.id, class: "notr"}, x.name)));
    box.replaceChildren(...[h("p", {style: {margin: "0 0 .8rem"}}, h("a", {href: route("people")}, "All people")), h("section", {class: "sheet"}, h("h2", {}, raw(p.name)), p.also?.length > 0 && note("Also written: ", raw(p.also.join(", "))),
      works(p).map(([k, l]) => [h("h3", {}, DID[k]), h("ul", {class: "did"}, l.map(r => h("li", {}, h("a", {href: route(`read/${r.book}/${r.p}`)}, raw(r.title)), " ", (r.when || r.as) && h("span", {class: "note"}, raw([r.when, r.as].filter(Boolean).join(", "))))))]),
      papers.length > 0 && [h("h3", {}, "Other files in your library with this name as author"), h("ul", {class: "did"}, papers.slice(0, 40).map(b => h("li", {}, h("a", {href: route("paper/" + b.id)}, raw(b.title)), " ", b.year && h("span", {class: "note"}, String(b.year)))))],
      h("div", {class: "acts"}, h("button", {class: "btn", onclick: () => edit.childElementCount ? edit.replaceChildren() : edit.replaceChildren(h("form", {class: "tools", onsubmit: e => { e.preventDefault(); act(null, {do: "name", who: p.id, name: name.value}, "Saved"); }}, name, h("button", {class: "btn main"}, "Save")), rest.length > 0 && h("form", {class: "tools", onsubmit: e => { e.preventDefault(); act(null, {do: "join", who: p.id, with: other.value}, "One person now"); }}, h("span", {}, "The same person as"), other, h("button", {class: "btn"}, "Join them")))}, "Another name or spelling"), h("a", {class: "btn", href: route("research", {q: p.name})}, "Look for their papers"),
        h("button", {class: "btn", onclick: e => { const b = e.currentTarget; if (b.dataset.sure) act(b, {do: "forget", who: p.id}, "Forgotten").then(() => { location.hash = route("people").slice(1); }); else { b.dataset.sure = 1; b.textContent = window.T ? T("Really forget this person?") : "Really forget this person?"; } }}, "Forget this person")), edit)].filter(Boolean));
  }
  function draw() {
    if (!box.isConnected) return; const by = new Map(S.who.map(p => [p.id, p]));
    if (a[1] && by.has(a[1])) return one(by.get(a[1]));
    const w = S.work || {}, busy = w.busy && w.say === "covers", words = fold(q).split(/\s+/).filter(Boolean), rows = S.who.filter(p => words.every(x => fold([p.name, ...p.also || []].join(" ")).includes(x)));
    sig = JSON.stringify([S.who, S.waiting, S.pairs, w]);
    const wait = S.waiting.length > 0 && h("section", {class: "sheet"}, h("h2", {}, "Covers that wait for you"), note("Open one, look at the names that I read, and say what is right."), h("ul", {class: "did"}, S.waiting.slice(0, 30).map(b => h("li", {}, h("a", {href: route("paper/" + b.id)}, raw(b.title)), " ", h("span", {class: "note"}, raw(b.file))))), S.waiting.length > 30 && note(`and ${S.waiting.length - 30} more`));
    const twins = S.pairs.map(([x, y]) => [by.get(x), by.get(y)]).filter(([x, y]) => x && y);
    box.replaceChildren(...[h("p", {class: "prose"}, "Who wrote, supervised or examined what: read on the covers of your theses, reports and CVs. Only names that you confirmed stand here, and they never leave this computer."),
      busy && h("p", {class: "note", role: "status"}, `I am reading the covers: ${w.done} of ${w.total}`), S.waiting.length > 0 && !busy && h("div", {class: "acts", style: {marginBottom: "1rem"}}, h("button", {class: "btn", title: "A photographed cover takes about ten seconds. You can go on working.", onclick: e => act(e.currentTarget, {do: "look"})}, "Read all covers now")), wait,
      twins.length > 0 && h("section", {class: "sheet"}, h("h2", {}, "One person or two?"), h("ul", {class: "did"}, twins.map(([x, y]) => h("li", {}, raw(x.name), " · ", raw(y.name), " ", h("button", {class: "link", onclick: e => act(e.currentTarget, {do: "join", who: x.id, with: y.id}, "One person now")}, "The same person"), h("button", {class: "link", onclick: e => act(e.currentTarget, {do: "apart", who: x.id, with: y.id})}, "Two people"))))),
      S.who.length > 0 && h("div", {class: "tools"}, h("input", {type: "search", value: q, placeholder: "Find a person", "aria-label": "Find a person", oninput: e => { q = e.target.value; clearTimeout(timer); timer = setTimeout(() => { draw(); const i = box.querySelector("input[type=search]"); i.focus(); i.setSelectionRange(q.length, q.length); }, 250); }})),
      S.who.length > 0 && h("ul", {class: "folk"}, rows.map(p => h("li", {}, h("a", {href: route("people/" + p.id)}, raw(p.name)), h("span", {class: "note"}, works(p).map(([k, l], i) => [i > 0 && ", ", h("span", {}, NAME[k]), l.length > 1 && ` (${l.length})`])), h("b", {title: "Files"}, String(books(p)))))),
      !S.who.length && !S.waiting.length && A.empty("Nobody yet", "Add a thesis, a report or a CV. When its cover names people, I ask you here.")].filter(Boolean));
  }
  try { S = await ask(); } catch (e) { return box.replaceChildren(note(why(e))); }
  draw();
  const tick = setInterval(async () => { if (!box.isConnected) return clearInterval(tick); if (document.hidden || a[1]) return; try { const n = await ask(); if (JSON.stringify([n.who, n.waiting, n.pairs, n.work]) !== sig && !box.contains(document.activeElement?.closest("input,form,select"))) { S = n; draw(); } } catch { /* the next time */ } }, 3000);
}
window.People = {block}; Object.assign(window.Views ||= {}, {people: view}); if (/^#\/people/.test(location.hash)) A.start();
for (const e of document.querySelectorAll("[data-names]")) { const p = A.byId.get(e.dataset.names), b = !e.firstChild && p && block(p); if (b) e.append(b); }        /* the page of a book was drawn before this file came */
})();
