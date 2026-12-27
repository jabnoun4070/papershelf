/* From your phone: the code to scan, the phones that were let in, and what they sent. */
"use strict";
(() => {
const A = window.App, { h, main, route, header, plural, toast } = A;
const post = async d => { let r; try { r = await fetch("api/phone", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(d) }); } catch { throw new Error("The library server is not answering. Start it again."); } const j = await r.json(); if (!r.ok) throw new Error(j.error); return j; };
const box = (...k) => h("section", { class: "sheet" }, k), day = t => new Date(t * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
let live = 0;
async function view() {
  header("phone"); if (!A.save) return main.replaceChildren(box(h("h1", {}, "From your phone"), h("p", { class: "prose" }, "This works in the full app, on your computer.")));
  const me = ++live, code = h("div", { class: "dcode" }), known = h("div"), came = h("div"), remember = h("input", { type: "checkbox", checked: true }); let s, shown = "";
  const ask = async b => { b.disabled = true; try { const r = await post({ do: "code", remember: remember.checked }); s = r; code.replaceChildren(h("img", { src: r.code, alt: "The code for your phone", width: 232, height: 232 }), h("div", {}, h("p", { class: "prose" }, "Point the camera of your phone at the code and open the address."), h("p", {}, "Or write it in its browser: ", h("b", {}, r.url)), h("p", { class: "note" }, `The code lets one phone in, and works for ${r.minutes} minutes.`), h("div", { class: "acts" }, h("button", { class: "btn", onclick: async () => { s = await post({ do: "stop" }).catch(() => s); fresh(); } }, "Close it")))); code.dataset.on = 1; draw(); } catch (e) { toast(e.message); b.disabled = false; } };
  const fresh = () => { delete code.dataset.on; const b = h("button", { class: "btn main", onclick: () => ask(b) }, s?.phones.length ? "Let another phone in" : "Show the code"); code.replaceChildren(h("div", {}, h("div", { class: "acts" }, b), h("label", { class: "wtick" }, remember, " Remember this phone, so the next time needs no code"))); };
  function draw() {
    const m = JSON.stringify(s); if (m === shown) return; shown = m;
    known.replaceChildren(...(s.phones.length ? [box(h("h2", {}, "Phones that may send"), h("ul", { class: "own" }, s.phones.map(p => h("li", {}, h("span", {}, p.name, h("small", {}, `Let in on ${day(p.since)}. ${p.sent ? plural(p.sent, "file") + " sent." : "Nothing sent yet."}`)), h("button", { class: "link", onclick: async () => { if (confirm(`Send “${p.name}” away? It needs a new code to come back.`)) { s = await post({ do: "forget", id: p.id }).catch(e => (toast(e.message), s)); draw(); } } }, "Send away")))),
      !s.network ? h("p", {}, "This computer is not on a network now, so the phone cannot reach it.") : !s.here ? h("div", {}, h("p", { class: "prose" }, "This is not the network where your phone was let in, so the door stays closed. Open it here only if you trust this network."), h("div", { class: "acts" }, h("button", { class: "btn", onclick: async () => { s = await post({ do: "here" }).catch(e => (toast(e.message), s)); draw(); } }, "Open it here"))) : s.on && s.url ? h("p", {}, "On your phone, open ", h("b", {}, s.url), ". In the menu of its browser, “Add to Home screen” makes an icon of it.") : null,
      h("label", { class: "wtick" }, h("input", { type: "checkbox", checked: s.on, onchange: async e => { s = await post({ do: "on", on: e.target.checked }).catch(x => (toast(x.message), s)); draw(); } }), " Let these phones send while the library is open"))] : []));
    came.replaceChildren(...(s.jobs.length ? [box(h("h2", {}, "What came in"), h("ul", { class: "own" }, s.jobs.map(j => h("li", {}, h("span", {}, j.title || j.say, j.title && h("small", {}, j.say)), h("span", {}, j.links.map(([t, u]) => h("a", { href: "#/" + u }, t)).flatMap((a, n) => n ? [", ", a] : [a]))))))] : []));
    if (code.dataset.on && !s.waiting) { fresh(); if (s.phones.length) toast("The phone is in. Send something from it."); }
  }
  main.replaceChildren(box(h("h1", {}, "From your phone"), h("p", { class: "prose" }, "Take photos with your phone and send them here. They become an exercise sheet, one PDF, or a page in real text, and the result comes back to the phone."), h("p", { class: "prose note" }, "Both must be on the same Wi-Fi. The phone can send files and open what was made from them. It never sees the rest of your library. Use it at home, not on a public network."), code), known, came,
    h("details", { class: "sheet" }, h("summary", {}, "The phone cannot open the address"), h("ul", { class: "dots" }, h("li", {}, "Windows asks once whether the program may use your network. Allow private networks."), h("li", {}, "In Windows, open Settings, Network and internet, your Wi-Fi, and choose “Private network”."), h("li", {}, "Turn off mobile data or a VPN on the phone for a moment."), h("li", {}, "The Wi-Fi of a school or a hotel often keeps devices apart. The hotspot of your phone works: connect the computer to it."), h("li", {}, "If your router gave the computer a new address, show the code again."))));
  try { s = await (await fetch("api/phone")).json(); } catch { return main.replaceChildren(box(h("p", {}, "The library server is not answering. Start it again."))); }
  fresh(); draw();
  const look = async () => { if (me !== live || !code.isConnected) return; try { s = await (await fetch("api/phone")).json(); draw(); } catch { /* the next look says more */ } setTimeout(look, 1500); }; setTimeout(look, 1500);
}
/* Whatever page is open, a finished job of the phone is said once. */
let last = Date.now() / 1000;
window.Door = { news: n => { if (!n || n.at <= last) return; last = n.at; const t = h("div", { class: "undo", role: "status" }, h("span", {}, `From your phone: ${n.say}`), n.links?.length > 0 && h("a", { class: "btn", href: "#/" + n.links[0][1], onclick: () => t.remove() }, "Open it"), h("button", { class: "link", "aria-label": "Close", onclick: () => t.remove() }, "✕")); document.body.append(t); setTimeout(() => t.remove(), 20000); } };
Object.assign(window.Views ||= {}, { phone: view });
if (/^#\/phone/.test(location.hash)) A.start();
})();
