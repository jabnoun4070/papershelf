/* People: the address book that fills itself from mails and files, and who wrote, supervised or examined what, read on covers and kept after a yes. */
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

/* the address book: everybody, every place, and one of them. What was read in mails and files comes by itself, and can be corrected. */
let q = "", see = "", shown = 60, twins = false;
const tr = t => window.T ? T(t) : t, digits = v => v.replace(/[^+\d]/g, ""), copy = (v, k) => h("button", {class: "link cp", title: "Copy", "aria-label": "Copy", onclick: e => { e.preventDefault(); navigator.clipboard.writeText(v).then(() => toast("Copied"), () => toast("It could not be copied")); }}, Icons.of("copy", 16));
const phone = v => h("a", {class: "notr", href: "tel:" + digits(v), dir: "ltr"}, v), letter = v => h("a", {class: "notr", href: "mailto:" + v, dir: "ltr"}, v), web = v => h("a", {class: "notr", href: /^https?:/.test(v) ? v : "https://" + v, target: "_blank", rel: "noopener noreferrer", dir: "ltr"}, v);
const from = s => route(s.id[0] === "m" ? "mail/" + s.id.slice(1) : `read/${s.id.slice(1)}/${s.p || 1}`), month = t => new Date(t * 1000).toLocaleDateString("en-GB", {month: "short", year: "numeric"});
const says = x => [x.post, x.unit, x.org].filter(Boolean), at = n => route("people/at", {n});
const WAYS = [["phones", "Phone", "phone", phone], ["fax", "Fax", "print", v => raw(v)], ["mails", "E-mail", "mail", letter], ["street", "Address", "pin", v => raw(v)], ["web", "Web", "globe", web]];
const ways = (c, src) => h("dl", {class: "who ways"}, WAYS.filter(([k]) => c[k]?.length).map(([k, t, , make]) => [h("dt", {}, t), h("dd", {}, c[k].map(x => h("div", {}, make(x.v), " ", copy(x.v), src(x.s))))]));

async function view(a, o = {}) {
  header("people"); const box = h("div", {"data-folk": ""}, h("progress")); let S = null, B = null, sig = "", timer = 0;
  main.replaceChildren(h("div", {class: "pagehead"}, h("h1", {}, "People")), box);
  const act = async (b, d, say) => { b && (b.disabled = true); try { S = await ask(d); B = S.book; if (say) toast(say); draw(); return true; } catch (e) { toast(why(e)); if (b) b.disabled = false; } };
  const card = (b, how, d, say) => act(b, {do: "contact", how, ...d}, say);
  const works = p => ROLES.map(([k]) => [k, p.rows.filter(r => r.role === k)]).filter(x => x[1].length), books = p => new Set(p.rows.map(r => r.book)).size, names = p => [p.name, ...p.also || []];
  const cover = c => S.who.find(p => names(p).some(n => names(c).some(m => key(m) === key(n)))), contact = p => B.cards.find(c => names(c).some(n => names(p).some(m => key(m) === key(n))));
  const source = c => { const by = new Map((c.src || []).map(s => [s.id, s])); return i => { const s = by.get(i); return s ? h("a", {class: "note at", href: from(s), title: s.t}, tr(s.id[0] === "m" ? "from a mail" : "from a file")) : null; }; };

  /* correcting, and adding by hand */
  function form(c, done) {
    const field = (n, v, kind = "input", more = {}) => h(kind, {value: v, dir: "auto", class: "notr", "aria-label": n, ...more}, kind === "textarea" ? v : null), top = c.posts?.[0] || {}, all = k => (c[k] || []).map(x => x.v).join("\n"), area = (n, k) => field(n, all(k), "textarea", {rows: Math.max(1, (c[k] || []).length)});
    const F = {name: field("Name", c.name || ""), post: field("Post", top.post || ""), unit: field("Service or laboratory", top.unit || ""), org: field("Institute or company", top.org || ""), phones: area("Phone", "phones"), fax: area("Fax", "fax"), mails: area("E-mail", "mails"), street: area("Address", "street"), note: field("Your note", c.note || "", "textarea", {rows: 2})};
    return h("form", {class: "sheet cform", onsubmit: e => { e.preventDefault(); card(e.submitter, "edit", {who: c.id || "", ...Object.fromEntries(Object.entries(F).map(([k, f]) => [k, f.value]))}, "Saved").then(ok => ok && done?.()); }}, h("h2", {}, c.id ? "Correct this person" : "Add a person"),
      Object.entries(F).map(([k, f]) => h("label", {}, h("span", {}, f.getAttribute("aria-label")), f)), h("p", {class: "note"}, "Several numbers or addresses: one on each line."), h("div", {class: "acts"}, h("button", {class: "btn main"}, "Save"), h("button", {class: "btn", type: "button", onclick: () => done ? done() : draw()}, "Cancel")));
  }
  function one(c, p) {
    const name = (c || p).name, src = c && source(c), edit = h("div"), rest = B.cards.filter(x => x !== c), other = h("select", {"aria-label": "The other spelling"}, rest.map(x => h("option", {value: x.id, class: "notr"}, x.name)));
    const mates = c && B.places.filter(x => x.who?.includes(c.id)), list = (t, l) => l?.length > 0 && [h("h3", {}, t), h("ul", {class: "did"}, l.slice(0, 40).map(x => h("li", {}, h("a", {href: from({id: x.s, p: x.p})}, raw(x.t)))))];
    box.replaceChildren(...[h("p", {style: {margin: "0 0 .8rem"}}, h("a", {href: route("people")}, "All people")),
      c && h("section", {class: "sheet"}, h("h2", {}, c.title && [raw(c.title), " "], raw(c.name), c.me && h("span", {class: "note"}, " ", "This is you")),
        c.also?.length > 0 && h("p", {class: "note"}, "Also written: ", c.also.map((n, i) => [i > 0 && ", ", raw(n), " ", h("button", {class: "link", onclick: e => card(e.currentTarget, "split", {who: c.id, name: n}, "Two people now")}, "Somebody else")])),
        c.posts?.length > 0 && h("ul", {class: "posts"}, c.posts.map(x => h("li", {class: x.old ? "old" : ""}, [x.post && h("b", {}, raw(x.post)), x.unit && raw(x.unit), x.org && h("a", {href: at(x.org)}, raw(x.org))].filter(Boolean).map((e, i) => [i > 0 && ", ", e]), " ", x.old ? h("span", {class: "note"}, `until ${month(x.at)}`) : src(x.s)))),
        ways(c, src), !c.phones && !c.mails && note("No phone number and no e-mail were found yet."), c.note && h("p", {class: "prose notr", dir: "auto"}, c.note),
        list("In charge of", c.does), list("Letters to this person", c.asked),
        h("details", {}, h("summary", {}, c.n === 1 ? "Read in one place" : `Read in ${c.n || 0} places`), h("ul", {class: "did"}, (c.src || []).map(s => h("li", {}, h("a", {href: from(s)}, raw(s.t || "…")), " ", h("span", {class: "note"}, month(s.at)))))),
        h("div", {class: "acts"}, h("button", {class: "btn", onclick: () => edit.childElementCount ? edit.replaceChildren() : (edit.replaceChildren(form(c, () => edit.replaceChildren())), edit.scrollIntoView({block: "nearest"}))}, "Correct this person"), c.mails && h("a", {class: "btn", href: route("mail", {addr: c.mails[0].v})}, "Their mails"), (c.phones || c.mails) && h("a", {class: "btn", href: "api/contacts.vcf?who=" + c.id, download: `${c.name}.vcf`}, "For my phone"),
          h("button", {class: "btn", onclick: () => edit.childElementCount ? edit.replaceChildren() : edit.replaceChildren(h("form", {class: "tools", onsubmit: e => { e.preventDefault(); card(null, "join", {who: c.id, with: other.value}, "One person now"); }}, h("span", {}, "The same person as"), other, h("button", {class: "btn"}, "Join them")))}, "Join with another"),
          h("button", {class: "btn", onclick: e => card(e.currentTarget, "forget", {who: c.id}, "Taken out. You find it below the list.").then(ok => { if (ok) location.hash = route("people").slice(1); })}, "Take off the list")), edit),
      mates?.length > 0 && mates.map(x => x.who.length > 1 && h("section", {class: "sheet"}, h("h2", {}, "Also at ", raw(x.short || x.name)), h("p", {class: "mates"}, x.who.filter(i => i !== c.id).slice(0, 24).map((i, n) => [n > 0 && ", ", h("a", {href: route("people/" + i)}, raw(B.cards.find(y => y.id === i)?.name || ""))]), x.who.length > 25 && [", ", h("a", {href: at(x.name)}, `and ${x.who.length - 25} more`)]))),
      p && did(p, name)].flat().filter(Boolean));
  }
  function did(p) {
    const all = names(p).map(key), mine = new Set(p.rows.map(r => r.book)), papers = A.lib.papers.filter(b => !b.private && !mine.has(b.id) && (b.authors || []).some(n => all.includes(key(n)))), edit = h("div");
    const name = h("input", {value: p.name, dir: "auto", class: "notr", "aria-label": "Name"}), rest = S.who.filter(x => x !== p), other = h("select", {"aria-label": "The other spelling"}, rest.map(x => h("option", {value: x.id, class: "notr"}, x.name)));
    return h("section", {class: "sheet"}, h("h2", {}, contact(p) ? "Theses and reports" : raw(p.name)), p.also?.length > 0 && note("Also written: ", raw(p.also.join(", "))),
      works(p).map(([k, l]) => [h("h3", {}, DID[k]), h("ul", {class: "did"}, l.map(r => h("li", {}, h("a", {href: route(`read/${r.book}/${r.p}`)}, raw(r.title)), " ", (r.when || r.as) && h("span", {class: "note"}, raw([r.when, r.as].filter(Boolean).join(", "))))))]),
      papers.length > 0 && [h("h3", {}, "Other files in your library with this name as author"), h("ul", {class: "did"}, papers.slice(0, 40).map(b => h("li", {}, h("a", {href: route("paper/" + b.id)}, raw(b.title)), " ", b.year && h("span", {class: "note"}, String(b.year)))))],
      h("div", {class: "acts"}, h("button", {class: "btn", onclick: () => edit.childElementCount ? edit.replaceChildren() : edit.replaceChildren(h("form", {class: "tools", onsubmit: e => { e.preventDefault(); act(null, {do: "name", who: p.id, name: name.value}, "Saved"); }}, name, h("button", {class: "btn main"}, "Save")), rest.length > 0 && h("form", {class: "tools", onsubmit: e => { e.preventDefault(); act(null, {do: "join", who: p.id, with: other.value}, "One person now"); }}, h("span", {}, "The same person as"), other, h("button", {class: "btn"}, "Join them")))}, "Another name or spelling"), h("a", {class: "btn", href: route("research", {q: p.name})}, "Look for their papers"),
        h("button", {class: "btn", onclick: e => { const b = e.currentTarget; if (b.dataset.sure) act(b, {do: "forget", who: p.id}, "Forgotten").then(() => { location.hash = route("people").slice(1); }); else { b.dataset.sure = 1; b.textContent = window.T ? T("Really forget this person?") : "Really forget this person?"; } }}, "Forget this person")), edit);
  }
  const row = (c, p) => { const x = c?.posts?.find(x => !x.old) || {}; return h("li", {}, h("a", {href: route("people/" + (c || p).id)}, raw((c || p).name)), h("span", {class: "note"}, c && says(x).length ? raw(says(x).join(", ")) : p ? works(p).map(([k, l], i) => [i > 0 && ", ", h("span", {}, NAME[k]), l.length > 1 && ` (${l.length})`]) : c?.does ? raw(c.does.map(d => d.t).slice(0, 3).join(", ")) : ""),
    c?.phones && h("span", {class: "way"}, Icons.of("phone", 16), phone(c.phones[0].v), copy(c.phones[0].v)), c?.mails && h("span", {class: "way"}, Icons.of("mail", 16), letter(c.mails[0].v), copy(c.mails[0].v))); };
  function place(n) {
    const x = B.places.find(x => [x.name, x.short, ...x.also || []].includes(n)) || B.places.find(x => fold(x.name) === fold(n)) || B.places.find(x => x.who?.some(i => B.cards.find(c => c.id === i)?.posts?.some(y => y.org === n))), src = x && source(x), by = new Map(B.cards.map(c => [c.id, c]));
    box.replaceChildren(...[h("p", {style: {margin: "0 0 .8rem"}}, h("a", {href: route("people")}, "All people")), !x ? note("This place is not known here.") : h("section", {class: "sheet"}, h("h2", {}, raw(x.name), x.short && [" (", raw(x.short), ")"]), x.also?.length > 0 && note("Also written: ", raw(x.also.join(", "))), ways(x, src)),
      x?.who && h("ul", {class: "folk"}, x.who.map(i => by.get(i)).filter(Boolean).map(c => row(c)))].filter(Boolean));
  }
  function draw() {
    if (!box.isConnected) return; const by = new Map(S.who.map(p => [p.id, p])), cards = new Map(B.cards.map(c => [c.id, c]));
    if (a[1] === "at") return place(o.n || "");
    if (a[1] && cards.has(a[1])) return one(cards.get(a[1]), cover(cards.get(a[1])));
    if (a[1] && by.has(a[1])) return one(contact(by.get(a[1])), by.get(a[1]));
    const w = S.work || {}, busy = w.busy && w.say === "covers", words = fold(q).split(/\s+/).filter(Boolean), used = new Set();
    let all = B.cards.map(c => { const p = cover(c); if (p) used.add(p.id); return [c, p]; }); all = [...all, ...S.who.filter(p => !used.has(p.id)).map(p => [null, p])];
    const has = ([c, p]) => { const t = fold([...names(c || p), ...(c?.posts || []).flatMap(says), ...(c?.phones || []).flatMap(x => [x.v, digits(x.v)]), ...(c?.mails || []).map(x => x.v), ...(c?.does || []).map(x => x.t), c?.note, ...(c ? B.places.filter(x => x.short && x.who?.includes(c.id)).map(x => x.short) : [])].join(" ")); return words.every(x => t.includes(x)); };
    const reach = all.filter(([c]) => c?.phones), rows = (see === "tel" ? reach : all).filter(x => has(x) && (words.length || !x[0]?.far)), spots = B.places.filter(x => words.every(y => fold([x.name, x.short, ...x.also || []].join(" ")).includes(y)));
    sig = JSON.stringify([S.who, S.waiting, S.pairs, w, B]);
    const chip = (k, t, n) => h("button", {class: "key" + (see === k ? " on" : ""), "aria-pressed": String(see === k), onclick: () => { see = k; shown = 60; draw(); }}, h("span", {}, t), " ", h("b", {}, String(n)));
    const wait = S.waiting.length > 0 && h("details", {class: "sheet"}, h("summary", {}, h("b", {}, "Covers that wait for you"), ` (${S.waiting.length})`), note("Open one, look at the names that I read, and say what is right."), h("ul", {class: "did"}, S.waiting.slice(0, 30).map(b => h("li", {}, h("a", {href: route("paper/" + b.id)}, raw(b.title)), " ", h("span", {class: "note"}, raw(b.file))))), S.waiting.length > 30 && note(`and ${S.waiting.length - 30} more`), !busy && h("div", {class: "acts"}, h("button", {class: "btn", title: "A photographed cover takes about ten seconds. You can go on working.", onclick: e => act(e.currentTarget, {do: "look"})}, "Read all covers now")));
    const ask2 = [...B.twins.map(([x, y]) => [cards.get(x), cards.get(y), (b, how, d, t) => card(b, how, d, t)]), ...S.pairs.map(([x, y]) => [by.get(x), by.get(y), (b, how, d, t) => act(b, {do: how, ...d}, t)])].filter(([x, y]) => x && y), hint = c => c.posts && says(c.posts[0]).length > 0 && h("span", {class: "note"}, " ", raw(says(c.posts[0]).join(", ")));
    const adding = h("div"), list = see === "at" ? h("ul", {class: "folk"}, spots.slice(0, shown).map(x => h("li", {}, h("a", {href: at(x.name)}, raw(x.name)), x.short && h("span", {class: "note"}, raw(x.short)), x.phones && h("span", {class: "way"}, Icons.of("phone", 16), phone(x.phones[0].v), copy(x.phones[0].v)), x.mails && h("span", {class: "way"}, Icons.of("mail", 16), letter(x.mails[0].v), copy(x.mails[0].v)), x.who && h("b", {title: "People"}, String(x.who.length))))) : h("ul", {class: "folk"}, rows.slice(0, shown).map(x => row(...x))), n = see === "at" ? spots.length : rows.length;
    box.replaceChildren(...[h("p", {class: "prose"}, "Your address book fills itself: names, posts, numbers and addresses from the signatures of your mails, and from letters, CVs and timetables in your library. Correct what is wrong, and it stays corrected."),
      busy && h("p", {class: "note", role: "status"}, `I am reading the covers: ${w.done} of ${w.total}`),
      all.length + B.places.length > 0 && h("div", {class: "tools pfind"}, h("input", {type: "search", value: q, placeholder: "A name, a post, a place, a number", "aria-label": "Find a person", oninput: e => { q = e.target.value; shown = 60; clearTimeout(timer); timer = setTimeout(() => { draw(); const i = box.querySelector("input[type=search]"); i.focus(); i.setSelectionRange(q.length, q.length); }, 250); }})),
      h("div", {class: "mchips"}, all.length > 0 && [chip("", "Everybody", all.filter(x => !x[0]?.far).length), chip("tel", "With a phone number", reach.length), chip("at", "Places", B.places.length)], h("button", {class: "btn", onclick: () => adding.childElementCount ? adding.replaceChildren() : adding.replaceChildren(form({}, () => adding.replaceChildren()))}, "Add a person"), all.length > 0 && h("a", {class: "btn", href: "api/contacts.vcf", download: "contacts.vcf", title: "One file with all contacts. Open it on your phone to have them there."}, "For my phone")), adding,
      B.mail && (B.mail.on ? B.mail.days < 365 && h("p", {class: "note"}, `I have read the mails of the last ${B.mail.days} days. `, h("button", {class: "link", onclick: async e => { const b = e.currentTarget; b.disabled = true; try { const r = await fetch("api/mail", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({do: "set", change: {days: 365}})}); if (!r.ok) throw 0; toast("I am reading the older mails. New names appear here by themselves."); B.mail.days = 365; draw(); } catch { b.disabled = false; toast("It could not be done."); } }}, "Read a whole year")) : h("p", {class: "note"}, "Most numbers stand in mails. ", h("a", {href: route("mail/accounts")}, "Connect your mail"))),
      ask2.length > 0 && h("details", {class: "sheet", open: twins, ontoggle: e => { twins = e.target.open; }}, h("summary", {}, h("b", {}, "One person or two?"), ` (${ask2.length})`), h("ul", {class: "did"}, ask2.map(([x, y, go]) => h("li", {}, raw(x.name), hint(x), " · ", raw(y.name), hint(y), " ", h("button", {class: "link", onclick: e => go(e.currentTarget, "join", {who: x.id, with: y.id}, "One person now")}, "The same person"), h("button", {class: "link", onclick: e => go(e.currentTarget, "apart", {who: x.id, with: y.id})}, "Two people"))))),
      n > 0 ? list : all.length > 0 && note("Nobody fits these words."), n > shown && h("button", {class: "btn more", onclick: () => { shown += 120; draw(); }}, "Show more"), wait,
      B.gone.length > 0 && h("details", {class: "sheet"}, h("summary", {}, "Taken out", ` (${B.gone.length})`), h("ul", {class: "did"}, B.gone.map(p => h("li", {}, raw(p.name), " ", h("button", {class: "link", onclick: e => card(e.currentTarget, "back", {who: p.id}, "It is back")}, "Put it back"))))),
      !all.length && !S.waiting.length && A.empty("Nobody yet", "Connect your mail, or add letters, theses and CVs. I read who is who, and how to reach them.")].flat().filter(Boolean));
  }
  try { S = await ask(); B = S.book; } catch (e) { return box.replaceChildren(note(why(e))); }
  draw();
  const tick = setInterval(async () => { if (!box.isConnected) return clearInterval(tick); if (document.hidden || a[1] || box.contains(document.activeElement?.closest("input,form,select,textarea"))) return; try { const n = await ask(); if (JSON.stringify([n.who, n.waiting, n.pairs, n.work, n.book]) !== sig) { S = n; B = n.book; draw(); } } catch { /* the next time */ } }, 5000);
}
window.People = {block}; Object.assign(window.Views ||= {}, {people: view}); if (/^#\/people/.test(location.hash)) A.start();
for (const e of document.querySelectorAll("[data-names]")) { const p = A.byId.get(e.dataset.names), b = !e.firstChild && p && block(p); if (b) e.append(b); }        /* the page of a book was drawn before this file came */
})();
