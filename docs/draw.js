/* A small drawing board for the figures of exercises: points, lines, circles, right angles. It starts from what the text says. */
"use strict";
(() => {
const { h, toast } = window.App, NS = "http://www.w3.org/2000/svg", W = 560, H = 420, INK = "#111";
const s = (t, a, ...k) => { const e = document.createElementNS(NS, t); for (const [n, v] of Object.entries(a || {})) if (v != null) e.setAttribute(n, v); e.append(...k); return e; };
const near = (p, q) => Math.hypot(p[0] - q[0], p[1] - q[1]), round = v => Math.round(v * 10) / 10;

/* What the server proposes is in the units of the text, with y going up. */
function fit(m) {
  const X = [], Y = []; for (const [x, y] of Object.values(m.pts)) { X.push(x); Y.push(y); } for (const [x, y, r] of m.circles) { X.push(x - r, x + r); Y.push(y - r, y + r); }
  const x0 = Math.min(...X), x1 = Math.max(...X), y0 = Math.min(...Y), y1 = Math.max(...Y), k = Math.min((W - 130) / Math.max(.01, x1 - x0), (H - 110) / Math.max(.01, y1 - y0), 200), f = ([x, y]) => [round((x - (x0 + x1) / 2) * k + W / 2), round((y0 + y1) / 2 * k - y * k + H / 2)];
  return {pts: Object.fromEntries(Object.entries(m.pts).map(([n, p]) => [n, f(p)])), segs: m.segs.map(x => [...x]), circles: m.circles.map(([x, y, r]) => [...f([x, y]), round(r * k)]), right: m.right.map(x => [...x]), texts: []};
}
const blank = () => ({pts: {}, segs: [], circles: [], right: [], texts: []});
/* The name of a point stands where the fewest lines are. */
function side(S, n) {
  const p = S.pts[n], ways = []; for (const [a, b, look] of S.segs) { if (a === n || b === n) { const q = S.pts[a === n ? b : a]; ways.push(Math.atan2(q[1] - p[1], q[0] - p[0])); if (look === "line") ways.push(Math.atan2(p[1] - q[1], p[0] - q[0])); } else { const A = S.pts[a], B = S.pts[b], d = near(A, B); if (d && Math.abs(near(A, p) + near(p, B) - d) < .6) ways.push(Math.atan2(A[1] - p[1], A[0] - p[0]), Math.atan2(B[1] - p[1], B[0] - p[0])); } }
  let best = [-1, -Math.PI / 2]; for (let k = 0; k < 24; k++) { const t = -Math.PI / 2 + k * Math.PI / 12, free = Math.min(Math.PI, ...ways.map(w => Math.abs(Math.atan2(Math.sin(w - t), Math.cos(w - t))))); if (free > best[0] + .02) best = [free, t]; } return [p[0] + Math.cos(best[1]) * 17, p[1] + Math.sin(best[1]) * 16];
}
/* When a point is dragged, the points that stood on its lines stay on them: a midpoint stays the middle, the foot of a right angle stays the foot. */
function follow(was, S, v) {
  for (const [n, p] of Object.entries(was.pts)) {
    if (n === v || S.segs.some(x => (x[0] === n || x[1] === n) && x.includes(v))) continue;
    for (const [a, b] of was.segs) {
      if (a === n || b === n || (a !== v && b !== v)) continue;
      const A = was.pts[a], B = was.pts[b], d = near(A, B); if (!d || Math.abs(near(A, p) + near(p, B) - d) > .8) continue;
      const P = S.pts[a], Q = S.pts[b], foot = was.right.find(x => x[1] === n), o = foot && [foot[0], foot[2]].find(x => x !== a && x !== b), l = near(P, Q) || 1;
      const t = o ? ((S.pts[o][0] - P[0]) * (Q[0] - P[0]) + (S.pts[o][1] - P[1]) * (Q[1] - P[1])) / l / l : near(A, p) / d; S.pts[n] = [round(P[0] + (Q[0] - P[0]) * t), round(P[1] + (Q[1] - P[1]) * t)]; break;
    }
  }
}
/* A corner that is not square any more loses its little square. */
const square = (S, [a, c, b]) => { const C = S.pts[c], u = S.pts[a], w = S.pts[b]; return Math.abs(((u[0] - C[0]) * (w[0] - C[0]) + (u[1] - C[1]) * (w[1] - C[1])) / (near(u, C) * near(w, C) || 1)) < .12; };
function paint(S, chosen) {
  const g = s("g", {}), on = k => chosen === k ? "#0b7285" : INK;
  for (const [k, [a, b, look]] of S.segs.entries()) { let p = S.pts[a], q = S.pts[b]; if (look === "line") { const d = near(p, q) || 1, u = [(q[0] - p[0]) / d * 28, (q[1] - p[1]) / d * 28]; p = [p[0] - u[0], p[1] - u[1]]; q = [q[0] + u[0], q[1] + u[1]]; } g.append(s("line", {x1: p[0], y1: p[1], x2: q[0], y2: q[1], stroke: on("s" + k), "stroke-width": 1.7, "stroke-dasharray": look === "dash" ? "6 4" : null, "stroke-linecap": "round"})); }
  for (const [k, [x, y, r]] of S.circles.entries()) g.append(s("circle", {cx: x, cy: y, r, fill: "none", stroke: on("c" + k), "stroke-width": 1.7}));
  for (const [k, [a, c, b]] of S.right.entries()) { if (!square(S, [a, c, b])) continue; const C = S.pts[c], u = [a, b].map(n => { const q = S.pts[n], d = near(q, C) || 1; return [(q[0] - C[0]) / d * 13, (q[1] - C[1]) / d * 13]; }); g.append(s("path", {d: `M${C[0] + u[0][0]} ${C[1] + u[0][1]}l${u[1][0]} ${u[1][1]}l${-u[0][0]} ${-u[0][1]}`, fill: "none", stroke: on("r" + k), "stroke-width": 1.4})); }
  for (const [n, p] of Object.entries(S.pts)) { const [x, y] = side(S, n); g.append(s("circle", {cx: p[0], cy: p[1], r: 2.6, fill: on("p" + n)}), s("text", {x, y: y + 6, "text-anchor": "middle", "font-family": "Arial, Helvetica, sans-serif", "font-size": 18, fill: on("p" + n)}, n)); }
  for (const [k, [x, y, t]] of S.texts.entries()) g.append(s("text", {x, y, "text-anchor": "middle", "font-family": "Arial, Helvetica, sans-serif", "font-size": 16, fill: on("t" + k)}, t));
  return g;
}
/* The finished drawing: sharp lines for the PDF, and a picture for LaTeX. */
async function finish(S) {
  const g = paint(S), probe = s("svg", {width: W, height: H, style: "position:absolute;left:-9999px"}, g); document.body.append(probe); const b = g.getBBox(); probe.remove(); const m = 8, w = Math.ceil(b.width + 2 * m), t = Math.ceil(b.height + 2 * m);
  const svg = s("svg", {xmlns: NS, viewBox: `${round(b.x - m)} ${round(b.y - m)} ${w} ${t}`, width: w, height: t}, g), src = "data:image/svg+xml;base64," + btoa(String.fromCharCode(...new TextEncoder().encode(new XMLSerializer().serializeToString(svg)))), im = new Image(); im.src = src; await im.decode();
  const c = h("canvas", {width: w * 3, height: t * 3}), x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(im, 0, 0, c.width, c.height); return {src, png: c.toDataURL("image/png"), w, h: t, draw: S};
}
const TOOLS = [["move", "Move", "Drag a point. Press a line, a circle or a text to change or erase it."], ["point", "Point", "Press where the point goes."], ["seg", "Segment", "Press the two ends. A free place makes a new point."], ["line", "Line", "Press two points. The line goes past them."], ["circle", "Circle", "Press the centre and pull."], ["right", "Right angle", "Press the corner."], ["text", "Text", "Press where the length or the text goes."]];

/* open({text, piece, draw, ask}) gives the finished figure, or null. ask(whole) fetches what the text says. */
function open({text, piece, draw, ask}) {
  return new Promise(done => {
    let S = draw ? structuredClone(draw) : blank(), tool = "move", chosen = "", first = null, past = [], drag = null, given = null, all = null;
    const svg = s("svg", {viewBox: `0 0 ${W} ${H}`, class: "board", role: "img", "aria-label": "The figure"}), tip = h("p", {class: "note"}), said = h("p", {class: "note"}), acts = h("div", {class: "acts tight"}), more = h("div"), bar = h("div", {class: "dtools", role: "group", "aria-label": "Tools"}, TOOLS.map(([k, t]) => h("button", {type: "button", class: "btn", "data-k": k, onclick: () => pickTool(k)}, t)));
    const keep = () => { past.push(structuredClone(S)); if (past.length > 80) past.shift(); }, back = () => { if (past.length) { S = past.pop(); chosen = ""; first = null; render(); } };
    const pickTool = k => { tool = k; first = null; chosen = ""; render(); };
    const free = () => [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"].find(n => !S.pts[n]) || "P" + Object.keys(S.pts).length;
    const at = e => { const r = svg.getBoundingClientRect(); return [round((e.clientX - r.left) / r.width * W), round((e.clientY - r.top) / r.height * H)]; };
    const snap = (q, not) => { for (const [n, p] of Object.entries(S.pts)) if (n !== not) { if (Math.abs(p[0] - q[0]) < 5) q[0] = p[0]; if (Math.abs(p[1] - q[1]) < 5) q[1] = p[1]; } return q; };
    const point = (q, r = 15) => Object.entries(S.pts).map(([n, p]) => [n, near(p, q)]).filter(x => x[1] < r).sort((a, b) => a[1] - b[1])[0]?.[0];
    const thing = q => { const p = point(q); if (p) return "p" + p; const t = S.texts.findIndex(([x, y, z]) => Math.abs(q[0] - x) < 6 + z.length * 5 && Math.abs(q[1] - y + 6) < 13); if (t >= 0) return "t" + t; const r = S.right.findIndex(([, c]) => near(S.pts[c], q) < 22); const g = S.segs.findIndex(([a, b]) => { const A = S.pts[a], B = S.pts[b], d = near(A, B) || 1, k = ((q[0] - A[0]) * (B[0] - A[0]) + (q[1] - A[1]) * (B[1] - A[1])) / d / d; return k > -.08 && k < 1.08 && Math.abs((q[0] - A[0]) * (B[1] - A[1]) - (q[1] - A[1]) * (B[0] - A[0])) / d < 7; }); if (g >= 0) return "s" + g; if (r >= 0) return "r" + r; const c = S.circles.findIndex(([x, y, z]) => Math.abs(near([x, y], q) - z) < 8); return c >= 0 ? "c" + c : ""; };
    const wipe = () => { const k = chosen[0], v = chosen.slice(1); if (!k) return; keep(); if (k === "p") { delete S.pts[v]; S.segs = S.segs.filter(x => x[0] !== v && x[1] !== v); S.right = S.right.filter(x => !x.includes(v)); } else ({s: S.segs, c: S.circles, r: S.right, t: S.texts})[k].splice(+v, 1); chosen = ""; render(); };
    function render() {
      svg.replaceChildren(s("rect", {width: W, height: H, fill: "#fff"}), paint(S, chosen)); if (first && S.pts[first]) svg.append(s("circle", {cx: S.pts[first][0], cy: S.pts[first][1], r: 9, fill: "none", stroke: "#0b7285", "stroke-width": 2}));
      bar.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.k === tool)); tip.textContent = TOOLS.find(t => t[0] === tool)[2]; undo.disabled = !past.length; const k = chosen[0], v = chosen.slice(1);
      acts.replaceChildren(...[k === "p" && (() => { const i = h("input", {maxlength: 3, "aria-label": "Name of the point", class: "dname"}); i.value = v; i.addEventListener("change", () => { const n = i.value.trim(); if (!n || S.pts[n]) return i.value = v; keep(); S.pts = Object.fromEntries(Object.entries(S.pts).map(([a, b]) => [a === v ? n : a, b])); S.segs = S.segs.map(([a, b, l]) => [a === v ? n : a, b === v ? n : b, l]); S.right = S.right.map(x => x.map(a => a === v ? n : a)); chosen = "p" + n; render(); }); return h("label", {class: "sf row"}, h("span", {}, "Name"), i); })(),
        k === "s" && ["", "dash", "line"].map((l, n) => h("button", {type: "button", class: "btn", "aria-pressed": (S.segs[v][2] || "") === l, onclick: () => { keep(); S.segs[v][2] = l; render(); }}, ["Segment", "Dashed", "Whole line"][n])), k === "t" && h("button", {type: "button", class: "btn", onclick: () => write(+v)}, "Change the text"), k && h("button", {type: "button", class: "btn", onclick: wipe}, "Erase it")].flat().filter(Boolean));
    }
    const write = (n, q) => { const t = prompt("Text or length", n != null ? S.texts[n][2] : ""); if (t == null || !t.trim()) return; keep(); if (n != null) S.texts[n][2] = t.trim(); else S.texts.push([...q, t.trim()]); render(); };
    svg.addEventListener("pointerdown", e => {
      e.preventDefault(); svg.setPointerCapture(e.pointerId); const q = at(e), n = point(q);
      if (tool === "move") { chosen = thing(q); drag = chosen ? {q, was: structuredClone(S), moved: false} : null; return render(); }
      if (tool === "text") return write(null, q); if (tool === "circle") { keep(); const c = n ? [...S.pts[n]] : q; S.circles.push([...c, 1]); drag = {circle: S.circles.length - 1}; return render(); }
      if (tool === "right") { if (!n) return toast("Press the corner, on a point."); const ends = S.segs.filter(x => x[0] === n || x[1] === n).map(x => x[0] === n ? x[1] : x[0]), through = S.segs.filter(([a, b]) => a !== n && b !== n && Math.abs(near(S.pts[a], S.pts[n]) + near(S.pts[n], S.pts[b]) - near(S.pts[a], S.pts[b])) < 1).flatMap(x => [x[0], x[1]]); let best = null; const l = [...ends, ...through]; l.forEach((a, i) => l.slice(i + 1).forEach(b => { const C = S.pts[n], u = S.pts[a], w = S.pts[b], c = Math.abs(((u[0] - C[0]) * (w[0] - C[0]) + (u[1] - C[1]) * (w[1] - C[1])) / (near(u, C) * near(w, C) || 1)); if (!best || c < best[0]) best = [c, a, b]; })); if (!best) return toast("Two lines must meet at this point first."); if (best[0] > .12) return toast("These lines do not meet at a right angle. Move a point first."); keep(); S.right.push([best[1], n, best[2]]); return render(); }
      keep(); let m = n; if (!m) { m = free(); S.pts[m] = snap(q, m); } else if (tool === "point") past.pop(); if (tool === "point") { chosen = "p" + m; return render(); }
      if (!first) first = m; else if (first !== m) { if (!S.segs.some(x => x.includes(first) && x.includes(m))) S.segs.push([first, m, tool === "line" ? "line" : ""]); first = tool === "seg" && !n ? m : null; } render();
    });
    svg.addEventListener("pointermove", e => { if (!drag) return; const q = at(e); if (drag.circle != null) { const c = S.circles[drag.circle]; c[2] = Math.max(4, round(near(c, q))); return render(); } if (!drag.moved && near(q, drag.q) < 3) return; if (!drag.moved) { past.push(drag.was); drag.moved = true; } const k = chosen[0], v = chosen.slice(1), d = [q[0] - drag.q[0], q[1] - drag.q[1]]; if (k === "p") { S.pts[v] = snap(q, v); follow(drag.was, S, v); } else if (k === "t" || k === "c") { const o = (k === "t" ? S.texts : S.circles)[v]; o[0] = round(o[0] + d[0]); o[1] = round(o[1] + d[1]); drag.q = q; } render(); });
    const up = () => { drag = null; }; svg.addEventListener("pointerup", up); svg.addEventListener("pointercancel", up);
    const undo = h("button", {type: "button", class: "btn", onclick: back}, "Undo"), dlg = h("dialog", {class: "ask drawer"}), end = f => { dlg.close(); dlg.remove(); done(f); };
    const use = m => { keep(); S = fit(m); chosen = ""; first = null; said.textContent = `Drawn from the text: ${m.said.join("; ")}. Check it before you use it.`; render(); };
    dlg.append(h("h2", {}, "The figure"), bar, h("div", {class: "dwork"}, svg, h("div", {class: "dside"}, tip, acts, said, more, piece && h("figure", {}, h("img", {src: piece, alt: "What is left of the figure in the photo"}), h("figcaption", {class: "note"}, "What the photo still shows")), h("details", {open: innerWidth > 900}, h("summary", {}, "Text of the exercise"), h("p", {class: "dtext"}, window.Paper.maths(text.replace(/\n/g, " \n")))))), h("div", {class: "acts dfoot"}, h("button", {type: "button", class: "btn main", onclick: async () => { if (!Object.keys(S.pts).length && !S.circles.length) return toast("Nothing is drawn yet."); end(await finish(S)); }}, "Use this figure"), undo, h("button", {type: "button", class: "btn", onclick: () => { keep(); S = blank(); chosen = ""; render(); }}, "Empty the board"), h("button", {type: "button", class: "btn", onclick: () => end(null)}, "Cancel")));
    dlg.addEventListener("cancel", e => { e.preventDefault(); end(null); }); dlg.addEventListener("keydown", e => { if (e.target.tagName === "INPUT") return; if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); wipe(); } else if ((e.ctrlKey || e.metaKey) && e.key === "z") { e.preventDefault(); back(); } });
    document.body.append(dlg); dlg.showModal(); render();
    Promise.all([ask(false), ask(true)]).then(([a, b]) => { given = a; all = b; if (!given && !all) { if (!draw) said.textContent = "The text does not say enough to start the figure, so the board is empty."; return; } const extra = Object.keys(all?.pts || {}).filter(n => !given?.pts[n]);
      more.replaceChildren(h("div", {class: "acts tight"}, given && h("button", {type: "button", class: "btn", onclick: () => use(given)}, extra.length ? "What is given" : "Draw from the text"), extra.length > 0 && h("button", {type: "button", class: "btn", onclick: () => use(all)}, `With the questions (${extra.join(", ")})`))); if (!draw) { use(given || all); past = []; render(); } }).catch(() => { said.textContent = "The text could not be read. You can draw by hand."; });
  });
}
window.Draw = {open, fit, finish};
})();
