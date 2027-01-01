/* Every page comes back as it was left: its filters, its search, how far it was read. The order of a list is a habit and stays for good; the rest stays as long as the window. */
"use strict";
window.Stay = (() => {
const KEY = "papershelf-stay", HABIT = "papershelf-habit", read = (s, k) => { try { return JSON.parse(s.getItem(k)) || {}; } catch { return {}; } }, write = (s, k, v) => { try { s.setItem(k, JSON.stringify(v)); } catch { /* storage is off: it stays until the page closes */ } };
let S = {}, H = {}; try { S = read(sessionStorage, KEY); H = read(localStorage, HABIT); } catch { /* the same */ }
S.q ||= {}; S.y ||= {}; S.p ||= {}; const save = () => write(sessionStorage, KEY, S), at = h => (h || "").replace(/^#\/?/, "").split("?");
/* A list or a tool, not one book, one mail or one text. */
const NONE = /^(?:search|paper|read|cards|versus|theatre|steps|sheet|remake|form|figure|phone|family|compare|settings|help|shelf|spirit)\b|(?:^|\/)(?=[0-9a-f]*\d)[0-9a-f]{1,}$/, list = p => !NONE.test(p);
let guest = "";      /* a page that was opened from elsewhere with a wish of its own; that wish does not become its habit */
function arrive(from, to) {
  const [p, q = ""] = at(to), [old, had = ""] = from == null ? [null] : at(from);
  if (old === p) { guest = ""; if (list(p)) { S.q[p] = q; save(); } return to; }
  if (old != null && list(old) && guest !== old) { S.q[old] = had; save(); }
  guest = ""; if (!list(p)) return to; if (q) { guest = p; return to; }
  return S.q[p] ? `#/${p}?${S.q[p]}` : to;
}
const put = (h, y, n) => { const o = S.y[h] || [0, 0]; delete S.y[h]; S.y[h] = [y ?? o[0], n ?? o[1]]; const k = Object.keys(S.y); if (k.length > 60) delete S.y[k[0]]; save(); };
/* Down to where the reader was. A page that is still being filled is waited for, unless the reader moves first. */
function down(h) {
  const y = S.y[h]?.[0]; if (!y) return; let end = Date.now() + 2500, stop = false; const no = () => { stop = true; }; for (const e of ["wheel", "touchstart", "keydown", "pointerdown"]) addEventListener(e, no, {once: true, passive: true, capture: true});
  const go = () => { if (stop || location.hash !== h) return; if (document.documentElement.scrollHeight >= y + innerHeight || Date.now() > end) return void scrollTo(0, y); requestAnimationFrame(go); }; go();
}
addEventListener("pagehide", () => { put(location.hash, scrollY); const [p, q = ""] = at(location.hash); if (list(p) && guest !== p) { S.q[p] = q; save(); } });
return {arrive, down, list, at: h => at(h)[0], keep: put, many: h => S.y[h]?.[1] || 0,
  /* What a page holds by itself, not in its address: Stay.of("logos", {q: ""}) */
  of: (name, first) => { const v = S.p[name] = {...first, ...S.p[name]}; return new Proxy(v, {set: (o, k, x) => { o[k] = x; save(); return true; }}); },
  /* A habit: the order of a list. Without a value it is only asked for. */
  habit: (k, v) => { if (v !== undefined) { if (v === "" || v == null) delete H[k]; else H[k] = v; write(localStorage, HABIT, H); } return H[k] ?? ""; }};
})();
