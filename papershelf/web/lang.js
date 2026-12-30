/* The language of the pages. The texts are written in English; here each one is replaced by its translation as it appears, and a right-to-left language turns the page around.
   A language is a list {"English text": "translation"}. {} stands for a name or a number. "few|many|two" gives the Arabic forms after a number. */
"use strict";
window.Lang = (() => {
const L = window.LOOK || {}, stored = () => { try { return localStorage.getItem("papershelf-lang") || ""; } catch { return ""; } };
const BUILT = {en: "English", fr: "Français", ar: "العربية"}, own = window.OWNLANGS || {}, code = L.lang || (window.CAN_SAVE ? "" : stored()) || (window.FIRST && ["fr", "ar"].find(k => (navigator.language || "").toLowerCase().startsWith(k))) || "en";
const names = {...BUILT, ...Object.fromEntries(Object.entries(own).map(([k, v]) => [k, v.name || k]))}, rtl = code === "ar" || own[code]?.dir === "rtl", locale = code === "ar" ? "ar-TN" : code === "en" ? "en-GB" : code;
const exact = new Map(), begins = new Map(), loose = [], memo = new Map();
const flat = s => s.replace(/\s+/g, " ").trim();
function add(of) {
  for (const [en, to] of Object.entries(of)) {
    if (!to) continue; const k = flat(en); if (!k.includes("{}")) { exact.set(k, to); continue; }
    const p = {re: new RegExp("^" + k.split("{}").map(x => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).reduce((x, y) => x + (/(\p{L}|\\\.|\?\))$/u.test(x) ? "(.*?)" : "(.+?)") + y) + "$", "s"), to, size: k.replaceAll("{}", "").replace(/[^\p{L}]/gu, "").length, num: /^\{\} ([A-Za-z]+( [A-Za-z]+)?|of \{\})$/.test(k) && !/ (is|was|were|has|had|put|to|more|others?|light|sent|stayed|filled|ready|rebuilt|again)\b/.test(k), bits: k.split("{}").map(x => x.trim()).filter(Boolean).sort((a, b) => b.length - a.length)[0] || ""};
    if (p.size < 2) continue; const first = k.startsWith("{}") ? "" : k.slice(0, 2); if (first.length === 2 && !first.includes("{")) (begins.get(first) || begins.set(first, []).get(first)).push(p); else loose.push(p);
  }
  for (const l of [...begins.values(), loose]) l.sort((a, b) => b.size - a.size); memo.clear();
}
function forms(to, first) { const f = to.split("|"); if (f.length < 2) return to; const n = Math.abs(parseFloat(String(first).replace(/[^\d.-]/g, ""))), r = n % 100; return n === 2 && f[2] ? f[2] : r >= 3 && r <= 10 || Number.isNaN(n) ? f[0] : f[1]; }
function say(s, deep = 0) {
  if (code === "en" && !exact.size || !s || !/[A-Za-z]/.test(s)) return null; const k = flat(s); if (k.length > 700) return null; if (memo.has(k)) return memo.get(k);
  let out = exact.get(k) ?? null; if (out && !out.includes("{{")) out = out.split("|")[0];
  if (out === null && deep < 4) for (const p of [...(begins.get(k.slice(0, 2)) || []), ...loose]) {
    if (p.bits && !k.includes(p.bits) || p.size < 3 && k.length > 26) continue; const m = p.re.exec(k); if (!m || p.num && !/^[\d.,\s\u202f]+$/.test(m[1])) continue;
    let i = 0; out = forms(p.to, m[1]).replace(/\{(\d?)\}/g, (_, n) => { const v = m[n ? +n : ++i] ?? ""; if (v === "s" && code !== "en") return code === "fr" ? "s" : ""; return say(v, deep + 1) ?? v; }); break; }
  out ??= day(k) ?? parts(k, deep); if (memo.size > 4000) memo.clear(); memo.set(k, out); return out;
}
/* Days and months are written the way they are said here; a list or several sentences are read part by part, and only when every part is known. */
const M = {fr: ["janv.|janvier févr.|février mars|mars avr.|avril mai|mai juin|juin juil.|juillet août|août sept.|septembre oct.|octobre nov.|novembre déc.|décembre", "lun.|lundi mar.|mardi mer.|mercredi jeu.|jeudi ven.|vendredi sam.|samedi dim.|dimanche"], ar: ["جانفي فيفري مارس أفريل ماي جوان جويلية أوت سبتمبر أكتوبر نوفمبر ديسمبر", "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد"]}[code]?.map(x => x.split(" ").map(y => y.split("|")));
const EM = "jan feb mar apr may jun jul aug sep oct nov dec".split(" "), ED = "mon tue wed thu fri sat sun".split(" "), LONG = /^(january|february|march|april|may|june|july|august|september|october|november|december|(mon|tues|wednes|thurs|fri|satur|sun)day)$/i;
const nameOf = (w, from, to) => { const i = from.indexOf(w.slice(0, 3).toLowerCase()); return i < 0 || !(LONG.test(w) || w.length < 5) ? null : to[i][LONG.test(w) ? 1 : 0] || to[i][0]; };
function day(k) { const m = M && /^(?:([A-Z][a-z]{2,8}),? )?(\d{1,2}) ([A-Z][a-z]{2,8})( \d{4})?(,? \d\d:\d\d)?$/.exec(k) || M && /^()()([A-Z][a-z]{2,8})( \d{4})()$/.exec(k); if (!m) return null; const mo = nameOf(m[3], EM, M[0]), d = m[1] ? nameOf(m[1], ED, M[1]) : ""; return mo === null || d === null ? null : [d, m[2], mo].filter(Boolean).join(" ") + (m[4] || "") + (m[5] || "").replace(",", rtl ? "،" : ","); }
function parts(k, deep) {
  if (deep > 2 || !/[.!?:;,] /.test(k)) return null; const whole = (l, by) => { let n = 0; const o = l.map(x => { const t = say(x, deep + 1); if (t !== null) { n++; return t; } return /^[^A-Za-z]+$|^\S+\.\w{2,5}$/.test(x) ? x : null; }); return n && !o.includes(null) ? o.join(by) : null; };
  const h = k.indexOf(": ") + 1, a = h > 0 && exact.get(k.slice(0, h)); if (a) return a + " " + (say(k.slice(h + 1), deep + 1) ?? k.slice(h + 1));
  const l = k.split(/(?<=[.!?]) (?=[A-Z“\d])/); if (l.length > 1) { const t = whole(l, " "); if (t !== null) return t; } const c = k.replace(/\.$/, "").split(", "); return c.length > 1 && c.length < 6 ? (t => t === null ? null : t + (k.endsWith(".") ? "." : ""))(whole(c, rtl ? "، " : ", ")) : null;
}
const T = s => say(String(s)) ?? s;

/* ---------- the page ---------- */
const SKIP = "bdi,textarea,pre,code,script,style,kbd,.page,.rd-page,.abs,.quote,.notr,.sheetp,.letter,.rpage,.cleanp,a[href*='#/paper/'] bdi,a[href*='#/read/'],.paper h2,.hit h2,[contenteditable],.fdirs b,.crumbs a,.fplaces a,.planh h2 b,.lgrid b,.lstrip a[href*='shelf/'],.fnames a,.flist .n a,#top .name a:not(.shelves)", KNOWN = /^\s*(Page|Read page|Figure|Table|Equation|Exercise) [\d.]+(, page \d+)?\s*$|, page \d+$/, ATTR = ["placeholder", "aria-label", "title", "alt"], done = new WeakMap();
function text(n) { const v = n.data; if (done.get(n) === v || !/[A-Za-z]{2}/.test(v) || (e => e && !(e.matches("a[href*='#/read/']") && KNOWN.test(v)))(n.parentElement?.closest(SKIP))) return; const t = say(v); if (t === null) return; const w = v.match(/^\s*/)[0] + t + v.match(/\s*$/)[0]; done.set(n, w); if (w !== v) n.data = w; }
function attrs(e) { if (e.matches(".fplaces a,.crumbs a")) return; for (const a of ATTR) { const v = e.getAttribute(a); if (!v) continue; const k = done.get(e)?.[a]; if (k === v) continue; const t = say(v); if (t !== null && t !== v) { done.set(e, {...done.get(e), [a]: t}); e.setAttribute(a, t); } } }
function walk(root) {
  if (root.nodeType === 3) return text(root); if (root.nodeType !== 1 || /^(SCRIPT|STYLE)$/.test(root.tagName)) return; attrs(root);
  const w = document.createTreeWalker(root, 5); for (let n; (n = w.nextNode());) n.nodeType === 3 ? text(n) : attrs(n);
}
const watch = () => { walk(document.documentElement); new MutationObserver(l => { for (const m of l) if (m.type === "childList") m.addedNodes.forEach(walk); else if (m.type === "characterData") text(m.target); else attrs(m.target); }).observe(document.documentElement, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTR}); };

/* ---------- from right to left: left and right change places in every rule, except where a place on a page of a book is meant ---------- */
const STAY = /\.wh\b|\.wcol|\.wbox|\.wgrid|\.wpage|\.page\b|\.sheetp|\.rpage|\.cleanp|\.letter|\[dir=.?rtl|#scene|#shade|\.mark|\.rd-|#paper|\.pm|\.frame|#theatre|\.slice|\.qb|katex/, PAIR = [["left", "right"], ["margin-left", "margin-right"], ["padding-left", "padding-right"], ["border-left-width", "border-right-width"], ["border-left-style", "border-right-style"], ["border-left-color", "border-right-color"], ["border-top-left-radius", "border-top-right-radius"], ["border-bottom-left-radius", "border-bottom-right-radius"]], turned = new WeakSet();
function turn(rules) {
  for (const r of rules) { if (r.cssRules && !r.selectorText) { turn(r.cssRules); continue; } const s = r.style; if (!s || !r.selectorText || STAY.test(r.selectorText)) continue;
    const x = s.getPropertyValue("left") || s.getPropertyValue("right");
    for (const [a, b] of PAIR) { const v = s.getPropertyValue(a), w = s.getPropertyValue(b); if (v === w) continue; const p = s.getPropertyPriority(a), q = s.getPropertyPriority(b); v ? s.setProperty(b, v, p) : s.removeProperty(b); w ? s.setProperty(a, w, q) : s.removeProperty(a); }
    const t = s.textAlign; if (t === "left" || t === "right") s.textAlign = t === "left" ? "right" : "left"; const f = s.cssFloat; if (f === "left" || f === "right") s.cssFloat = f === "left" ? "right" : "left";
    if (x && /translate(X)?\(-?\d/.test(s.transform)) s.transform = s.transform.replace(/translate(X?)\((-?)([\d.]+)/, (_, a, m, n) => `translate${a}(${m ? "" : "-"}${n}`); }
}
const sheets = () => { for (const s of document.styleSheets) if (!turned.has(s)) try { const r = s.cssRules; turned.add(s); turn(r); } catch { /* not ready yet */ } };

async function choose(to) { try { localStorage.setItem("papershelf-lang", to); } catch { /* storage is off */ } if (window.CAN_SAVE) await fetch("api/look", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({change: {lang: to === "en" ? "" : to}})}); location.reload(); }
/* Once, a reader whose browser speaks another language is asked in that language. */
function offer() {
  const b = (navigator.language || "").slice(0, 2), ASK = {fr: ["Papershelf parle aussi français.", "Passer en français", "Rester en anglais"], ar: ["بيبرشيلف يتكلّم العربية أيضا.", "التحويل إلى العربية", "البقاء بالإنجليزية"]}[b]; let k; try { k = localStorage.getItem("papershelf-asked"); } catch { return; } if (!ASK || code !== "en" || k || L.lang === "en") return;
  const d = document.createElement("div"), y = document.createElement("button"), n = document.createElement("button"), said = () => { try { localStorage.setItem("papershelf-asked", "1"); } catch { /* storage is off */ } }; d.className = "tellbar"; d.lang = b; d.dir = b === "ar" ? "rtl" : "ltr"; y.textContent = ASK[1]; n.textContent = ASK[2]; y.onclick = () => { said(); choose(b); }; n.onclick = () => { said(); d.remove(); }; d.append(ASK[0] + " ", y, n); document.body.append(d);
}
if (own[code]) add(own[code].of || {});
if (code !== "en") {
  document.documentElement.lang = code; if (rtl) document.documentElement.dir = "rtl";
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", watch); else watch();
  if (rtl) { sheets(); addEventListener("DOMContentLoaded", sheets); addEventListener("load", sheets); new MutationObserver(l => { if (l.some(m => [...m.addedNodes].some(n => /^(LINK|STYLE)$/.test(n.nodeName)))) setTimeout(sheets, 60); }).observe(document.documentElement, {childList: true, subtree: true}); }
} else addEventListener("load", () => setTimeout(offer, 1200));
window.T = T; return {code, rtl, locale, names, T, known: () => exact.keys(), add, choose, built: Object.keys(BUILT)};
})();
if (Lang.built.includes(Lang.code) && Lang.code !== "en") document.write(`<script src="lang-${Lang.code}.js"><\/script>`);
