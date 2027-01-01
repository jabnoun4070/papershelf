import * as THREE from "three";
import { motion } from "./motion.js";

const $ = id => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const V = (x, y, z) => new THREE.Vector3(x, y, z);

/* ---------- small helpers ---------- */
const fold = window.foldText;
const words = s => fold(s).match(/[\p{L}\p{N}]+/gu) || [];
const stem = w => w.length > 4 && w.endsWith("ies") ? w.slice(0, -3) + "y" : w.length > 3 && w.endsWith("s") && !/(ss|us|is)$/.test(w) ? w.slice(0, -1) : w;
const year = y => y ? String(y) : "no date";
function rng(text) {
  let h = 2166136261;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => { h = h + 0x6d2b79f5 | 0; let r = Math.imul(h ^ h >>> 15, h | 1); r ^= r + Math.imul(r ^ r >>> 7, r | 61); return ((r ^ r >>> 14) >>> 0) / 4294967296; };
}
const canvas = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };

/* ---------- the books ---------- */
const SAVE = !!window.CAN_SAVE, ADD = !!window.CAN_ADD, MAX = 186;       // books in one room, 62 on each sheet of bindings
const LEATHER = [["#5a1a1a", "#6b2a20", "#481620"], ["#1f4a43", "#285a4c", "#173c3b"], ["#1f3558", "#2a4468", "#1b2a4a"], ["#4a2f52", "#3c2947", "#583a57"],
  ["#7a4d1e", "#8a5a26", "#653d18"], ["#2f4a26", "#41592c", "#26401f"], ["#3b3a3a", "#4a4642", "#2f3034"], ["#6b2f3f", "#572636", "#7a3b45"], ["#25505c", "#1d424d", "#30606b"]];
let LIB = window.LIBRARY || { papers: [], name: "" }, user = window.USER || {}, all = [], books = [];
if (!SAVE) try { user = { ...user, ...JSON.parse(localStorage.getItem("papershelf") || "{}") }; } catch { /* storage is off */ }
/* Files that are not documents have bindings of their own. */
const SPECIAL = { Data: "ledger", Code: "code", Picture: "album", Archive: "chest", "Web page": "web", "Magic book": "magic", Unknown: "plainbox", "Sound and video": "album" };
const SKIN = { ledger: ["#23483a", "#1f4033", "#2a5244"], code: ["#15181c", "#1b1f26", "#121519"], album: ["#5b4a3a", "#4d3e33"], chest: ["#6b4420", "#5d3a1a"], web: ["#33465c", "#2b3d52"], magic: ["#1c2350", "#221c4a", "#182a56"], plainbox: ["#6a6558", "#5f5b50"], sealed: ["#1d1412"] };
const fixed = () => { for (const p of LIB.papers) if (window.FIXED?.[p.id]) p.items = window.FIXED[p.id]; }; fixed();
const light = c => { const n = parseInt(c.slice(1), 16); return (.3 * (n >> 16) + .59 * (n >> 8 & 255) + .11 * (n & 255)) / 255; };
function readLibrary() {
  const names = [...new Set(LIB.papers.map(p => user[p.id]?.subject || p.subject))].sort();
  all = LIB.papers.filter(p => !p.edition_of).map(p => {
    const u = user[p.id] || {}, r = rng(p.id), b = { id: p.id, t: u.title || p.title, by: u.authors || p.authors, y: u.year || p.year, p: p.pages.length, size: p.pages[0], s: u.subject || p.subject, k: u.kind || p.kind, proj: p.project || "", what: p.what || "PDF", made: !!p.made, sealed: !!p.private,
      folder: p.folder || "", tags: u.tags || [], cover: p.color, scanned: p.scanned.length > 0, opened: u.opens || 0, dusty: SAVE && !(u.opens || u.status) && Date.now() - Date.parse(p.added || 0) > 45 * 864e5 };
    b.a = b.by.length > 2 ? `${b.by[0]} and others` : b.by.join(" and "); const n = (b.by[0] || "").split(/\s+/); b.sort = /^(Ibn|Al-|El-)/i.test(b.by[0] || "") ? b.by[0] : n[n.length - 1];
    b.paper = b.k === "Research paper" && !b.cover && r() < .3;  // some papers in pale vellum, the others in the colour of their subject
     b.h = b.paper ? 2.5 + r() * .15 : 2.05 + r() * .72; b.d = b.h * Math.min(.85, Math.max(.62, b.size[0] / b.size[1])); b.w = .25 + Math.min(b.p, 900) / 1650;
    const own = Look.books.tones; b.tone = own && !b.paper ? "#" + new THREE.Color(own[Math.max(0, names.indexOf(b.s)) % own.length]).offsetHSL(0, 0, (r() - .5) * .07).getHexString() : b.cover || (b.paper ? ["#c9b58c", "#bfa979", "#d3c29c"][Math.floor(r() * 3)] : LEATHER[names.indexOf(b.s) % LEATHER.length][Math.floor(r() * 3)]);
    const sp = b.sealed ? "sealed" : SPECIAL[b.k]; if (sp) { b.special = sp; b.tone = SKIN[sp][Math.floor(r() * SKIN[sp].length)]; }
    b.dark = light(b.tone) > .5; b.style = sp ? 4 : b.paper ? 3 : Math.floor(r() * 3);
    b.bag = words([b.t, b.t, b.by.join(" "), b.s, b.k, b.y || "", b.tags.join(" "), (p.keywords || []).join(" "), (p.suggested || []).join(" "), p.abstract].join(" ")).map(stem); return b;
  });
}
readLibrary();

/* ---------- painting the bindings ----------
   All spines share one picture. A second picture says where the gold is, so
   that only the gold shines when light moves over it. */
const COLS = 16, ROWS = 4, CW = 128, CH = 512, SHEET = 62;
let P, M, sheets = [];
function gold(draw) {
  P.fillStyle = P.strokeStyle = Look.metal.ink; draw(P);
  M.fillStyle = M.strokeStyle = "rgb(0,84,255)"; draw(M);
}
function fit(ctx, text, max, size, font, min = 11) {
  do ctx.font = `${font} ${size}px Alegreya, serif`; while (ctx.measureText(text).width > max && --size > min);
  return size;
}
function lines(ctx, text, max) {
  const out = []; let l = "";
  for (const w of text.split(" ")) { const n = l ? l + " " + w : w; if (l && ctx.measureText(n).width > max) { out.push(l); l = w; } else l = n; }
  return l ? [...out, l] : out;
}
function leather(g, x, y, w, h, tone, r, amount = 900) {
  g.fillStyle = tone; g.fillRect(x, y, w, h);
  g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip();
  for (let i = 0; i < amount; i++) {
    g.fillStyle = r() < .55 ? `rgba(0,0,0,${r() * .12})` : `rgba(255,220,170,${r() * .06})`;
    const s = 1 + r() * r() * 16; g.beginPath(); g.ellipse(x + r() * w, y + r() * h, s, s * (.4 + r()), r() * 3, 0, 7); g.fill();
  }
  g.restore();
}
function paintSpine(b) {
  const n = b.i % SHEET, r = rng(b.id + "x"), x = n % COLS * CW, y = Math.floor(n / COLS) * CH, g = P, pale = b.dark;
  // Letters keep their shape although every spine has its own thickness.
  const sx = (b.w * 1.12 / CW) / (b.h / CH);
  leather(g, x, y, CW, CH, b.tone, r);
  const shade = g.createLinearGradient(x, 0, x + CW, 0);
  shade.addColorStop(0, "#0007"); shade.addColorStop(.3, "#ffffff14"); shade.addColorStop(.62, "#0000"); shade.addColorStop(1, "#0007");
  g.fillStyle = shade; g.fillRect(x, y, CW, CH);
  const ink = pale ? c => { P.fillStyle = P.strokeStyle = "#33170f"; c(P); } : gold, bar = (yy, t) => ink(c => c.fillRect(x + 5, y + yy, CW - 10, t));
  let top = 92, bottom = 408;
  if (b.style === 0 && !pale) {
    for (const yy of [70, 168, 344, 436]) {
      const k = g.createLinearGradient(0, y + yy - 9, 0, y + yy + 11);
      k.addColorStop(0, "#0000"); k.addColorStop(.2, "#ffffff30"); k.addColorStop(.5, "#0000"); k.addColorStop(.8, "#0009"); k.addColorStop(1, "#0000");
      g.fillStyle = k; g.fillRect(x, y + yy - 9, CW, 20); bar(yy - 13, 2); bar(yy + 13, 2);
    }
    gold(c => { for (const yy of [120, 390, 474]) { c.save(); c.translate(x + 64, y + yy); c.scale(1 / Math.max(sx, .5) * .5, 1); c.beginPath(); for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4, q = i % 2 ? 6 : 15; c.lineTo(Math.cos(a) * q, Math.sin(a) * q); } c.closePath(); c.fill(); c.restore(); } });
    g.fillStyle = "#120a06b0"; g.fillRect(x + 5, y + 186, CW - 10, 140); M.fillStyle = "rgb(0,150,0)"; top = 188; bottom = 324;
  } else if (b.style === 1 || b.style === 0) {
    for (const yy of [22, 30, 474, 482]) bar(yy, 3); bar(78, 2); bar(426, 2);
  } else if (b.style === 4) {
    top = b.special === "code" ? 60 : 96; bottom = b.special === "sealed" ? 330 : 416;
  } else if (b.style === 2) {
    bar(26, 10); bar(42, 2); bar(462, 2); bar(470, 10);
    ink(c => { c.lineWidth = 2; c.strokeRect(x + 12, y + 60, CW - 24, 384); });
  } else {
    g.fillStyle = "#5c1f1a"; g.fillRect(x, y + 34, CW, 14); g.fillRect(x, y + 458, CW, 14);
  }
  if (b.special) dress(b, g, x, y, sx, bar, ink);
  if (b.opened > 2) { const n = Math.min(26, 6 + b.opened * 2); for (let i = 0; i < n; i++) { const side = r() < .5 ? r() * 9 : CW - r() * 9, yy = r() < .45 ? (r() < .5 ? r() * 34 : CH - r() * 34) : r() * CH; g.fillStyle = `rgba(236,205,160,${.1 + r() * .2})`; g.beginPath(); g.ellipse(x + side, y + yy, 1 + r() * 3, 4 + r() * 16, 0, 0, 7); g.fill(); } }   // corners rubbed by use
  if (b.dusty) { const k = g.createLinearGradient(0, y, 0, y + CH); k.addColorStop(0, "#cfc4b2a8"); k.addColorStop(.16, "#b9ad9a55"); k.addColorStop(1, "#b9ad9a26"); g.fillStyle = k; g.fillRect(x, y, CW, CH); }
  const span = bottom - top - 14, wide = CW * sx * .84;
  const put = c => {
    c.save(); c.translate(x + 64, y + (top + bottom) / 2); c.scale(1 / sx, 1); c.rotate(Math.PI / 2); c.textAlign = "center"; c.textBaseline = "middle";
    let short = b.special === "album" ? b.t.replace(/^(Screenshot|Picture): /, "") : b.special === "sealed" ? b.t.replace(/^Private: an? /, "Private: ") : b.t.length > 34 ? b.t.split(/[:,.]\s| [-–] /)[0] : b.t; if (short.length > 64) short = short.slice(0, 62).replace(/\s\S*$/, "") + "…";
    let size = fit(c, short, span, Math.min(wide * .66, 46), 700, 12), rowsOf = [short];
    if (size < 21 && short.includes(" ")) {
      size = Math.min(wide * .4, 26);
      do { c.font = `700 ${size}px Alegreya, serif`; rowsOf = lines(c, short, span); } while ((rowsOf.length * size * 1.02 > wide || rowsOf.some(l => c.measureText(l).width > span)) && --size > 11);
    }
    rowsOf.forEach((l, i) => c.fillText(l, 0, (i - (rowsOf.length - 1) / 2) * size * 1.02 + size * .05));
    c.restore();
  };
  if (b.inked) { P.fillStyle = b.inked; put(P); } else if (pale) { P.fillStyle = "#33170f"; put(P); } else gold(put);
  if (b.style && b.style !== 4 && b.sort) {
    const who = c => { c.save(); c.translate(x + 64, y + (b.style === 3 ? 434 : 452)); if (b.style === 2) c.translate(0, -26); c.scale(1 / sx, 1); c.textAlign = "center"; c.textBaseline = "middle"; if (fit(c, b.sort, wide, 21, 500, 9) > 9) c.fillText(b.sort, 0, 0); c.restore(); };
    if (pale) { P.fillStyle = "#33170f"; who(P); } else gold(who);
  }
}
function dress(b, g, x, y, sx, bar, ink) {
  const s = b.special, flatM = (yy, h, rough = 200) => { M.fillStyle = `rgb(0,${rough},0)`; M.fillRect(x, y + yy, CW, h); };
  if (s === "ledger") {                 // cloth, leather corners and the ruled label of an account book
    g.fillStyle = "#7a2e1c"; g.fillRect(x, y, CW, 58); g.fillRect(x, y + CH - 58, CW, 58); bar(58, 2); bar(452, 2);
    g.fillStyle = "#e9dcb9"; g.fillRect(x + 14, y + 84, CW - 28, 344); flatM(84, 344, 225); g.strokeStyle = "#8fb3a466"; g.lineWidth = 1; for (let k = 96; k < 424; k += 12) { g.beginPath(); g.moveTo(x + 14, y + k); g.lineTo(x + CW - 14, y + k); g.stroke(); } g.fillStyle = "#b8432f66"; g.fillRect(x + 30, y + 84, 2, 344); b.inked = "#1d3a2f";
  } else if (s === "code") {            // black, with green lines of a screen
    g.fillStyle = "#3fd08a"; const r = rng(b.id + "c"); for (let k = 0; k < 5; k++) { const w = (18 + r() * 50); g.globalAlpha = .75 - k * .12; g.fillRect(x + 16 + (k % 3) * 9, y + 446 + k * 9, w, 3); } g.globalAlpha = 1; g.fillStyle = "#3fd08a22"; g.fillRect(x, y + 436, CW, 1); g.fillRect(x, y + 34, CW, 1); b.inked = "#bff3d8"; flatM(0, CH, 120);
  } else if (s === "album") {
    for (const yy of [40, 462]) { g.fillStyle = "#20180f"; g.fillRect(x, y + yy, CW, 12); } g.fillStyle = "#f3ead6"; g.fillRect(x + 18, y + 74, CW - 36, 362); flatM(74, 362, 225); g.fillStyle = "#20180f"; for (const [cx, cy, a, c] of [[18, 74, 1, 1], [CW - 18, 74, -1, 1], [18, 436, 1, -1], [CW - 18, 436, -1, -1]]) { g.beginPath(); g.moveTo(x + cx, y + cy); g.lineTo(x + cx + a * 26, y + cy); g.lineTo(x + cx, y + cy + c * 22); g.fill(); } b.inked = "#33261a";
  } else if (s === "chest") {           // boards and iron bands
    for (let k = 0; k < CW; k += 32) { g.fillStyle = "#0006"; g.fillRect(x + k, y, 2, CH); } for (const yy of [36, 440]) { g.fillStyle = "#24211f"; g.fillRect(x, y + yy, CW, 34); M.fillStyle = "rgb(0,110,200)"; M.fillRect(x, y + yy, CW, 34); g.fillStyle = "#8a857c"; for (const q of [18, 64, 110]) { g.beginPath(); g.ellipse(x + q, y + yy + 17, 5, 5 * sx, 0, 0, 7); g.fill(); } }
  } else if (s === "magic") {           // midnight blue with gold stars
    const r = rng(b.id + "m"); bar(40, 3); bar(470, 3); bar(47, 1); bar(465, 1); gold(c => { for (let k = 0; k < 9; k++) { const q = rng(b.id + k), a = x + 12 + q() * (CW - 24), e = y + (k < 5 ? 54 + q() * 34 : 424 + q() * 34), z = 3 + q() * 5; c.beginPath(); for (let i = 0; i < 8; i++) { const w = i * Math.PI / 4, l = i % 2 ? z * .35 : z; c.lineTo(a + Math.cos(w) * l, e + Math.sin(w) * l * sx); } c.closePath(); c.fill(); } }); void r;
  } else if (s === "sealed") {          // chained, with red wax
    ink(c => { c.lineWidth = 4; for (const yy of [60, 452]) for (let k = 0; k < 5; k++) { c.beginPath(); c.ellipse(x + 14 + k * 25, y + yy, 14, 7, 0, 0, 7); c.stroke(); } });
    g.fillStyle = "#8c1c12"; g.beginPath(); g.ellipse(x + 64, y + 384, 44, 44 * sx, 0, 0, 7); g.fill(); g.strokeStyle = "#5a0f09"; g.lineWidth = 5; g.beginPath(); g.ellipse(x + 64, y + 384, 31, 31 * sx, 0, 0, 7); g.stroke(); M.fillStyle = "rgb(0,70,0)"; M.fillRect(x + 20, y + 384 - 44 * sx, 88, 88 * sx);
  } else { bar(40, 3); bar(470, 3); }
}
function sheet62(list) {
  const paint = canvas(2048, 2048), metal = canvas(2048, 2048); P = paint.getContext("2d"); M = metal.getContext("2d"); M.fillStyle = "rgb(0,176,0)"; M.fillRect(0, 0, 2048, 2048);
  list.forEach(paintSpine); pageCell(); const small = canvas(1024, 1024); small.getContext("2d").drawImage(metal, 0, 0, 1024, 1024);
  const mm = tex(small); return new THREE.MeshStandardMaterial({ map: tex(paint, true), metalnessMap: mm, roughnessMap: mm, metalness: 1, roughness: 1 });
}
const near = t => { t.anisotropy = grade === 3 ? 1 : 8; t.minFilter = grade === 3 ? THREE.LinearMipmapNearestFilter : THREE.LinearMipmapLinearFilter; return t; };
const tex = (c, srgb) => { const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; return near(t); };
function pageCell() {
  const x = 15 * CW, y = 3 * CH;
  P.fillStyle = "#e6d5ab"; P.fillRect(x, y, CW, CH);
  for (let i = 0; i < CW; i += 2) { P.fillStyle = `rgba(90,55,20,${Math.random() * .3})`; P.fillRect(x + i, y, 1, CH); }
  M.fillStyle = "rgb(0,235,0)"; M.fillRect(x, y, CW, CH);
}

/* ---------- one book as a single shape ---------- */
function bookShape(b) {
  const pos = [], uv = [], idx = [], { w, h, d } = b, c = b.i % SHEET % COLS, row = Math.floor(b.i % SHEET / COLS);
  const U = (u, cc = c) => (cc + .02 + u * .96) / COLS, W = (v, rr = row) => 1 - (rr + 1 - (.01 + v * .98)) / ROWS;
  const quad = (a, b1, c1, d1, ua, ub, uc, ud) => { const n = pos.length / 3; pos.push(...a, ...b1, ...c1, ...d1); uv.push(...ua, ...ub, ...uc, ...ud); idx.push(n, n + 1, n + 2, n, n + 2, n + 3); };
  const N = 8, arc = i => { const a = (i / N - .5) * 2; return [a * w / 2, (1 - a * a) * w * .13]; };
  for (let i = 0; i < N; i++) {
    const [x0, z0] = arc(i), [x1, z1] = arc(i + 1), u0 = i / N, u1 = (i + 1) / N;
    quad([x0, 0, z0], [x1, 0, z1], [x1, h, z1], [x0, h, z0], [U(u0), W(0)], [U(u1), W(0)], [U(u1), W(1)], [U(u0), W(1)]);
  }
  const bare = b.special === "ledger" ? .135 : b.special === "album" ? .122 : .17, cover = [[U(.42), W(bare)], [U(.58), W(bare)], [U(.58), W(bare + .008)], [U(.42), W(bare + .008)]], T = .035, x = w / 2;
  quad([x, 0, 0], [x, 0, -d], [x, h, -d], [x, h, 0], ...cover); quad([-x, 0, -d], [-x, 0, 0], [-x, h, 0], [-x, h, -d], ...cover);
  for (const s of [-1, 1]) { const a = s < 0 ? -x : x - T, e = a + T; quad([a, h, 0], [e, h, 0], [e, h, -d], [a, h, -d], ...cover); quad([e, 0, -d], [a, 0, -d], [a, h, -d], [e, h, -d], ...cover); }
  const pg = [[U(0, 15), W(0, 3)], [U(1, 15), W(0, 3)], [U(1, 15), W(1, 3)], [U(0, 15), W(1, 3)]], y = h - .05, q = x - T, back = -d + .06;
  quad([-q, y, 0], [q, y, 0], [q, y, back], [-q, y, back], ...pg); quad([q, .04, back], [-q, .04, back], [-q, y, back], [q, y, back], ...pg);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}

/* ---------- the room ---------- */
/* How much the graphics chip is asked to do: 0 rich, 1 balanced, 2 light, 3 lightest. "auto" measures it at the first
   start and steps down when the pictures come too slowly. At 3 the processor can do it alone: the light is worked out for
   the corners of things only, and what stands still is not drawn again when a book moves. */
const GRADES = [{ sharp: 1.75, shadow: 1, map: 1536 }, { sharp: 1.25, shadow: 2, map: 1024 }, { sharp: 1.25, shadow: 5, map: 768 }, { sharp: 1.25, shadow: 0, map: 256 }];
let wish = "auto", grade = 0, learned = null;
try { wish = localStorage.getItem("papershelf-graphics") || "auto"; learned = JSON.parse(localStorage.getItem("papershelf-grade")); } catch { /* storage is off */ }
{
  let chip = ""; try { const g = document.createElement("canvas").getContext("webgl2"), x = g.getExtension("WEBGL_debug_renderer_info"); chip = String(g.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : g.RENDERER)); g.getExtension("WEBGL_lose_context")?.loseContext(); } catch { /* unknown */ }
  const none = /swiftshader|llvmpipe|softpipe|basic render|software/i.test(chip), known = learned?.chip === chip && learned.tried;
  grade = wish !== "auto" ? Math.min(3, +wish || 0) : none ? 3 : known ? learned.grade : 0; learned = { chip, grade, pinch: wish === "auto" && known ? learned.pinch || 1 : 1, tried: known || (none ? Date.now() : 0) };
}
const keeps = grade === 3, renderer = new THREE.WebGLRenderer({ canvas: $("scene"), antialias: grade < 2, powerPreference: "high-performance", preserveDrawingBuffer: keeps });
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.08;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = grade ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap; renderer.shadowMap.autoUpdate = false;
let reflection = null; const scene = new THREE.Scene(); scene.background = new THREE.Color(Look.wood.room); scene.fog = new THREE.Fog(Look.wood.room, 15, 30);
const FOV = 32, camera = new THREE.PerspectiveCamera(FOV, 1, .1, 60), TAN = Math.tan(FOV * Math.PI / 360);

{ // what the gold reflects: a dark room with a few warm lamps and a window
  const s = new THREE.Scene(), put = (c, k, x, y, z, w, h) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
  s.background = new THREE.Color("#2a1a10"); put("#ffc26b", 14, -4, 5, 5, 3, 1.4); put("#ffb055", 11, 5, 3, 5, 1.4, 3); put("#7fa3d8", 5, -7, 0, 2, 2, 5); put("#ffcf8a", 5, 0, -2, 7, 6, .6);
  const g = new THREE.PMREMGenerator(renderer); scene.environment = g.fromScene(s, .035).texture; scene.environmentIntensity = .55; reflection = scene.environment;
}
function woodTexture(w, h, base, seed) {
  const c = canvas(w, h), g = c.getContext("2d"), r = rng(seed); g.fillStyle = base; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 170; i++) {
    const y = r() * h, a = r() * 9, f = 1 + r() * 3, p = r() * 6; g.strokeStyle = r() < .6 ? `rgba(18,7,2,${(.08 + r() * .3) * (Look.wood.soft || 1)})` : `rgba(210,130,70,${r() * .13 * (Look.wood.soft || 1)})`; g.lineWidth = .5 + r() * 2.4;
    g.beginPath(); for (let x = 0; x <= w; x += 16) g.lineTo(x, y + Math.sin(x / w * f * 6.283 + p) * a); g.stroke();
  }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; return near(t);
}
const woodA = woodTexture(1024, 256, Look.wood.a, "shelf"), woodB = woodTexture(1024, 512, Look.wood.b, "back");
const wood = new THREE.MeshStandardMaterial({ map: woodA, roughness: .5, bumpMap: woodA, bumpScale: 1.2 });
const dark = new THREE.MeshStandardMaterial({ map: woodB, roughness: .72 });
const brass = new THREE.MeshStandardMaterial({ color: Look.metal.rod, metalness: 1, roughness: .3 });
const hall = new THREE.Group(); scene.add(hall);
const lamp = new THREE.SpotLight(Look.light.lamp || "#ffd29a", 330, 30, .82, .75, 1.7); lamp.castShadow = true; lamp.shadow.mapSize.setScalar(innerWidth < 700 ? 1024 : 1536); lamp.shadow.bias = -.0006; lamp.shadow.normalBias = .02; lamp.shadow.radius = 5;
const moon = new THREE.DirectionalLight("#86a8e0", .55), glow = new THREE.HemisphereLight("#ffdcae", "#2a140a", .75);
scene.add(lamp, lamp.target, moon, moon.target, glow);

/* ---------- shelves ---------- */
const STEP = 3.45, TOP = 2.95;
let W = 10, rowsN = 6, mode = "Subject", places = new Map(), plates = [], camMin = 0, camMax = 0, camZ = 12;
const byYear = y => !y ? "No date" : y < 1950 ? "Before 1950" : y < 2000 ? "1950 to 1999" : y < 2010 ? "2000 to 2009" : y < 2015 ? "2010 to 2014" : y < 2020 ? "2015 to 2019" : String(y);
const byLetter = s => { const c = (bare(s)[0] || "").toUpperCase(); return !c ? "No author" : !/[A-Z]/.test(c) ? /\d/.test(c) ? "0 to 9" : "Other letters" : c < "E" ? "A to D" : c < "J" ? "E to I" : c < "N" ? "J to M" : c < "S" ? "N to R" : "S to Z"; };
const bare = t => fold(t || "").replace(/^(the|a|an|le|la|les|l'|un|une) ?(?=.)/, "").trim();
const text = (a, b) => a === b ? 0 : !a ? 1 : !b ? -1 : a.localeCompare(b, "en", { numeric: true }), title = (a, b) => text(bare(a.t), bare(b.t)), last = v => v === "Unsorted" || v === "Document" ? 1 : 0;
const MODES = {
  Subject: [b => b.s, (a, b) => last(a.s) - last(b.s) || text(a.s, b.s) || title(a, b)],
  Kind: [b => b.k, (a, b) => last(a.k) - last(b.k) || text(a.k, b.k) || title(a, b)],
  Project: [b => b.proj || "On their own", (a, b) => !a.proj - !b.proj || text(a.proj, b.proj) || title(a, b)],
  Title: [b => byLetter(b.t), title],
  Author: [b => byLetter(b.sort), (a, b) => text(bare(a.sort), bare(b.sort)) || (a.y || 0) - (b.y || 0)],
  Year: [b => byYear(b.y), (a, b) => (b.y || 0) - (a.y || 0) || title(a, b)],
  Format: [b => b.what, (a, b) => text(a.what, b.what) || title(a, b)],
  Folder: [b => b.folder || "Main folder", (a, b) => text(a.folder, b.folder) || title(a, b)],
  Tags: [b => b.tags[0] || "No tag", (a, b) => text(a.tags[0] || "", b.tags[0] || "") || title(a, b)],
};
let TOPICS = window.TOPICS || { groups: [], of: {} };
/* Each group of a topic pack is one more way to arrange the shelves. */
function topicModes() {
  for (const m of Object.keys(MODES)) if (MODES[m][2]) delete MODES[m];
  for (const g of TOPICS.groups.filter(g => new Set(Object.keys(TOPICS.of).filter(i => TOPICS.of[i][g.name])).size > 2).slice(0, 4)) { const f = b => TOPICS.of[b.id]?.[g.name]?.[0] || "Other books", o = b => f(b) === "Other books" ? 1 : 0; const name = MODES[g.name] ? g.name + " (topic)" : g.name; MODES[name] = [f, (a, b) => o(a) - o(b) || text(f(a), f(b)) || title(a, b), true]; }
  if (LIVE.length) { const of = b => LIVE.find(s => s.books.some(x => x.id === b.id)), at = b => { const i = LIVE.indexOf(of(b)); return i < 0 ? 999 : i; }; MODES["My shelves"] = [b => of(b)?.name || "Other books", (a, b) => at(a) - at(b) || title(a, b), true]; }
  if (!MODES[mode]) mode = "Subject";
}
/* The shelves that fill themselves, made in the plain list. */
let LIVE = [];
async function liveShelves() { if (!SAVE) return; try { const l = (await (await fetch("api/shelves", { cache: "no-store" })).json()).shelves.filter(s => s.books.length); if (JSON.stringify(l) !== JSON.stringify(LIVE)) { LIVE = l; topicModes(); showSort(); const go = () => busy || held ? setTimeout(go, 600) : MODES["My shelves"] && rooms.length < 2 && arrange("My shelves").rows > rowsN ? resize(true) : mode === "My shelves" && rearrange(mode); go(); } } catch { /* the other orders stay */ } }
topicModes();
const modesNow = () => Object.keys(MODES).filter(m => m === "Folder" ? all.some(b => b.folder) : m === "Tags" ? all.some(b => b.tags.length) : m === "Project" ? all.some(b => b.proj) : m === "Format" ? all.some(b => b.made) : true);
/* Rooms: more books than one bookcase can show are divided by the current order. */
let rooms = [], room = 0;
function makeRooms() {
  const [group, order] = MODES[mode], list = [...all].sort(order); if (list.length <= MAX) return rooms = [{ name: "", list }];
  const groups = []; for (const b of list) { const g = group(b), p = groups[groups.length - 1]; if (p && p.name === g) p.list.push(b); else groups.push({ name: g, list: [b] }); }
  // A group that is too big gets several rooms of equal size. Small neighbours share one.
  const out = groups.flatMap(g => { const n = Math.ceil(g.list.length / MAX), k = Math.ceil(g.list.length / n); return Array.from({ length: n }, (_, i) => ({ name: g.name, list: g.list.slice(i * k, i * k + k), whole: n === 1 })); });
  rooms = []; for (const x of out) { const p = rooms[rooms.length - 1], sum = p ? p.list.length + x.list.length : 0; if (p && x.whole && p.whole && sum <= MAX && (sum <= 110 || x.list.length < 45 || p.list.length < 45)) { p.list.push(...x.list); p.to = x.name; } else rooms.push({ ...x }); }
  const seen = {}; rooms.forEach(x => { x.name = x.to ? `${x.name} – ${x.to}` : x.name; seen[x.name] = (seen[x.name] || 0) + 1; x.n = seen[x.name]; }); rooms.forEach(x => { if (seen[x.name] > 1) x.name += `, part ${x.n}`; }); return rooms;
}
const roomOf = b => rooms.findIndex(r => r.list.includes(b));
function arrange(m) { return [.5, .34, .2].map(gap => shelve(m, gap)).reduce((a, b) => b.rows < a.rows ? b : a); }
function shelve(m, gap) {
  const [group, order] = MODES[m], list = [...books].sort(order), out = new Map(), signs = [];
  let row = 0, x = .12, last = null, prev = null;
  const wide = t => Math.min(2.9, Math.max(1.75, .55 + t.length * .083)); let sign = null; const lean = () => { // the last book of a half-empty shelf rests on its neighbour
    if (!prev || W - x < .9 || !out.get(prev)) return; const p = out.get(prev), a = .13 + (prev.i % 3) * .03; p.rz = a; p.x += Math.sin(a) * prev.h * .97 + .02;
  };
  for (const b of list) {
    const g = group(b), fresh = g !== last;
    if (fresh && last !== null) { x += gap; if (sign && sign.row === row) x = Math.max(x, sign.x + sign.w + .06); }
    if (x + b.w > W - .12 || fresh && x > .2 && W - x < wide(g) + .15) { lean(); row++; x = .12; }
    if (fresh) { signs.push(sign = { text: g, row, x, w: wide(g) }); last = g; }
    out.set(b, { row, x: x + b.w / 2, rz: 0, z: -.12 - (b.i * 37 % 10) / 90 }); x += b.w + .012; prev = b;
  }
  lean(); return { out, signs, rows: Math.max(row + 1, 2), free: { row, x: x + .3 } };
}
const rowY = r => -r * STEP;
const spot = b => { const p = places.get(b) || { x: 0, row: 0, z: 0, rz: 0 }; return { x: p.x - W / 2, y: rowY(p.row) + .002, z: p.z, rz: p.rz }; };

function buildRoom() {
  hall.traverse(o => o.geometry && o.geometry.dispose()); hall.clear();
  const box = (w, h, d, x, y, z, m, rep) => { const g = new THREE.BoxGeometry(w, h, d, Math.min(26, Math.ceil(w)), Math.ceil(h / 2)); if (rep) { const u = g.attributes.uv; for (let i = 0; i < u.count; i++) u.setXY(i, u.getX(i) * rep[0], u.getY(i) * rep[1] + y * .37); } const o = new THREE.Mesh(g, m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; hall.add(o); return o; };
  const H = rowsN * STEP + .8, mid = TOP - H / 2 + .55;
  box(W + 40, H + 16, .1, 0, mid, -2.35, dark, [6, 4]);
  for (let r = 0; r <= rowsN; r++) { box(W, .16, 2.35, 0, rowY(r) - .08 + (r === rowsN ? 0 : 0), -1.02, wood, [W / 7, .3]); box(W + .1, .24, .1, 0, rowY(r) - .1, .2, wood, [W / 7, .16]); }
  box(W, .3, 2.4, 0, TOP + .55, -1, wood, [W / 7, .2]); box(W + 1.4, .34, 2.8, 0, TOP + .86, -.9, wood, [W / 7, .2]); box(W + 1.1, .12, 2.62, 0, TOP + .63, -.94, brass);
  for (const s of [-1, 1]) { const p = box(.42, H, 2.55, s * (W / 2 + .21), mid, -.98, wood, [.5, 1]); p.rotation.y = 0; for (const k of [-.1, .1]) box(.035, H, .03, s * (W / 2 + .21) + k, mid, .305, brass); }
  box(W + 40, .1, 14, 0, rowY(rowsN - 1) - STEP - .15, 4, dark, [6, 2]);
  box(W + .8, STEP - .3, .3, 0, rowY(rowsN) + STEP / 2 - .1 - STEP, 0, wood, [W / 7, 1]).visible = false;
}
function plateTexture(text, w) {
  const n = Math.round(w / 1.75 * 512), c = canvas(n, 96), g = c.getContext("2d"), k = g.createLinearGradient(0, 0, 0, 96); k.addColorStop(0, Look.metal.plate[0]); k.addColorStop(.5, Look.metal.plate[1]); k.addColorStop(1, Look.metal.plate[2]); text = T(text);
  g.fillStyle = k; g.fillRect(0, 0, n, 96); g.strokeStyle = Look.metal.edge; g.lineWidth = 3; g.strokeRect(8, 8, n - 16, 80);
  g.fillStyle = Look.metal.word; g.textAlign = "center"; g.textBaseline = "middle"; fit(g, text, n - 72, 54, 700); g.fillText(text, n / 2, 51);
  for (const x of [22, n - 22]) { g.beginPath(); g.arc(x, 48, 5, 0, 7); g.fill(); }
  return tex(c, true);
}
function setPlates(signs, quick) {
  lightWicks();
  const old = plates; plates = signs.map((s, i) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(s.w, .33, .03), new THREE.MeshStandardMaterial({ map: plateTexture(s.text, s.w), metalness: .2, roughness: .62 }));
    m.position.set(Math.min(s.x + s.w / 2 + .07, W - s.w / 2 - .1) - W / 2, rowY(s.row) - .1, .275); scene.add(m);
    if (!quick) { m.rotation.x = -Math.PI / 2; m.visible = false; motion.to(m.rotation, { x: 0, duration: .5, delay: .75 + i * .05, ease: "back.out(1.6)", onStart: () => m.visible = true }); }
    return m;
  });
  const drop = m => { scene.remove(m); m.geometry.dispose(); m.material.map.dispose(); m.material.dispose(); };
  old.forEach(m => quick ? drop(m) : motion.to(m.rotation, { x: Math.PI / 2, duration: .3, ease: "power2.in", onComplete: drop, onCompleteParams: [m] }));
}

/* ---------- dust, and the gold that follows a book ---------- */
const spark = (() => { const c = canvas(64, 64), g = c.getContext("2d"), k = g.createRadialGradient(32, 32, 0, 32, 32, 32); k.addColorStop(0, "#fff"); k.addColorStop(.2, "#ffdf9c"); k.addColorStop(.5, "#ff9d3040"); k.addColorStop(1, "#0000"); g.fillStyle = k; g.fillRect(0, 0, 64, 64); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; })();
function cloud(n, size) {
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3).fill(999), 3)); g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const p = new THREE.Points(g, new THREE.PointsMaterial({ map: spark, size, vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false })); p.frustumCulled = false; scene.add(p); return p;
}
const motes = cloud(90, .05), trail = cloud(420, .15), moteData = [], live = Array.from({ length: 420 }, () => ({ life: 0 })); let nextSpark = 0;
trail.renderOrder = 6;
for (let i = 0; i < 90; i++) moteData.push([Math.random(), Math.random(), Math.random(), Math.random() * 6]);
function shed(at, n, spread = .4, speed = .7) {
  if (still) return;
  for (let i = 0; i < n; i++) { const s = live[nextSpark = (nextSpark + 1) % live.length]; s.life = s.max = .5 + Math.random() * 1.1; s.p = at.clone().add(V((Math.random() - .5) * spread, Math.random() * spread * 2, (Math.random() - .5) * spread)); s.v = V((Math.random() - .5) * speed, (Math.random() - .3) * speed, (Math.random() - .2) * speed); }
}

/* A candle in the empty end of the last shelf. */
const candle = new THREE.Group(), flame = new THREE.Sprite(new THREE.SpriteMaterial({ map: spark, color: "#ffb45a", blending: THREE.AdditiveBlending, depthWrite: false, fog: false })), candleLight = new THREE.PointLight("#ff9a3c", 9, 6, 1.6);
{
  const add = (g, m, y) => { const o = new THREE.Mesh(g, m); o.position.y = y; o.castShadow = o.receiveShadow = true; candle.add(o); return o; }, wax = new THREE.MeshStandardMaterial({ color: "#efdcb4", roughness: .5, emissive: "#ff9a40", emissiveIntensity: .12 });
  add(new THREE.LatheGeometry([[0, 0], [.38, 0], [.42, .06], [.36, .05], [.1, .07], [.08, .22], [.15, .28], [.15, .34], [0, .34]].map(a => new THREE.Vector2(...a)), 40), brass, 0); add(new THREE.CylinderGeometry(.115, .125, .95, 24), wax, .78);
  const core = new THREE.Mesh(new THREE.SphereGeometry(.05, 12, 12), new THREE.MeshBasicMaterial({ color: "#fff0c0", toneMapped: false })); core.scale.y = 2.3; core.position.y = 1.4; candle.add(core); flame.position.y = 1.42; flame.scale.setScalar(1.5); candleLight.position.set(0, 1.5, .35); candle.add(flame, candleLight); scene.add(candle);
}
function placeCandle(free, quick) { const room = W - free.x > 1; candle.visible = true; const x = (room ? free.x + .35 : W - .6) - W / 2, y = rowY(room ? free.row : rowsN - 1); candle.visible = room; if (quick) candle.position.set(x, y, -.75); else motion.to(candle.position, { x, y, z: -.75, duration: .9, ease: "power2.inOut" }); }

/* ---------- making the books ---------- */
await Promise.race([Promise.all(["500 20px Alegreya", "700 20px Alegreya", "400 20px 'Alegreya Sans'"].map(f => document.fonts.load(f, "Aéčłكتاب"))), new Promise(r => setTimeout(r, 4000))]);
let shelfBooks = [];
/* Bind the books of a room. The ones already standing keep their place. */
function bindRoom(fresh = new Set()) {
  const old = new Map(books.map(b => [b.id, b.mesh])); books = rooms[room]?.list || []; books.forEach((b, i) => b.i = i); sheets.forEach(m => { m.map.dispose(); (plain3d.get(m)?.metalnessMap || m.metalnessMap)?.dispose(); m.dispose(); }); sheets = [];      // the light mode takes the gold map off
  for (let i = 0; i < books.length; i += SHEET) sheets.push(sheet62(books.slice(i, i + SHEET)));
  shelfBooks = books.map((b, i) => { const was = old.get(b.id), m = b.mesh = new THREE.Mesh(bookShape(b), sheets[Math.floor(i / SHEET)]); m.castShadow = m.receiveShadow = true; m.userData.book = b; m.rotation.order = "YXZ"; scene.add(m); b.from = was && !fresh.has(b.id) ? { p: was.position.clone(), r: was.rotation.clone() } : null; return m; });
  old.forEach(m => { scene.remove(m); m.geometry.dispose(); });
}

/* ---------- moving the books ---------- */
let busy = 0;
const settle = b => { const s = spot(b); b.mesh.position.set(s.x, s.y, s.z); b.mesh.rotation.set(0, 0, s.rz); };
function setMode(m) { mode = m; showSort(); makeRooms(); enter(0); }
/* Walk into a room: the light dims, the shelves are filled, the light returns. */
function enter(n) {
  room = Math.min(n, rooms.length - 1); showRooms(); if (rooms.length === 1 && books.length === all.length && books.every(b => all.includes(b))) return rearrange(mode);
  $("scene").style.opacity = 0; busy++; setTimeout(() => { bindRoom(); places = new Map(); cam.y = 99; resize(); $("scene").style.opacity = 1; busy--; if (!$("list").hidden) fillList(); }, still ? 0 : 320);
}
function rearrange(m) {
  unthread(); mode = m; const { out, signs, free } = arrange(m); places = out; setPlates(signs); placeCandle(free); say(""); picks([]);
  if (!$("list").hidden) fillList();
  if (still) return books.forEach(settle), dirty();
  motion.killTweensOf(books.map(b => b.mesh.position)); motion.killTweensOf(books.map(b => b.mesh.rotation)); busy++;
  motion.killTweensOf(cam); motion.to(cam, { y: camMax, duration: .5, ease: "power2.out" }); const view = camMax, near = b => Math.min(Math.abs(b.mesh.position.y - view), Math.abs(b.mesh.position.y - cam.y), Math.abs(spot(b).y - view)) < camZ * TAN + 3;
  const t = motion.timeline({ onComplete: () => { busy--; dirty(); } });
  [...books].sort((a, b) => spot(a).x - spot(b).x).forEach((b, i) => {
    if (!near(b)) return t.call(settle, [b], .5);
    const p = b.mesh.position, q = b.mesh.rotation, s = spot(b), at = .28 * i / books.length + Math.random() * .16, out2 = 1.5 + Math.random() * 1.9, bend = (Math.random() - .5) * 2.4;
    t.to(p, { z: out2, duration: .34, ease: "power2.out" }, at)
      .to(p, { x: s.x, duration: .78, ease: "power2.inOut" }, at + .2).to(p, { y: s.y + .06, duration: .78, ease: "sine.inOut" }, at + .2)
      .to(q, { y: bend, z: (Math.random() - .5) * .7, duration: .4, ease: "sine.out" }, at + .16).to(q, { y: 0, z: s.rz, duration: .46, ease: "sine.inOut" }, at + .56)
      .to(p, { z: s.z, y: s.y, duration: .3, ease: "power3.in" }, at + 1);
    if (i % 4 === 0) t.call(() => shed(p, 5), [], at + .4);
  });
}
function lean(b, on) { if (b !== held?.b && b.mesh && books.includes(b)) motion.to(b.mesh.position, { z: spot(b).z + (on ? .42 : 0), duration: .28, ease: "power2.out", onUpdate: () => { if (grade < 3) dirty(); } }); }

/* ---------- the open book ---------- */
const veil = new THREE.Mesh(new THREE.PlaneGeometry(200, 200), new THREE.MeshBasicMaterial({ color: "#0a0503", transparent: true, opacity: 0, depthWrite: false, fog: false })); veil.visible = false; veil.renderOrder = 2; scene.add(veil);
const reading = new THREE.PointLight("#ffd9a0", 0, 14, 1.4); scene.add(reading);
const paperMat = (map, vertexColors = false) => new THREE.MeshBasicMaterial({ map, vertexColors, toneMapped: false, color: "#fbf4e6", fog: false }); // plain light keeps small print readable
let held = null;
function sheet(w, h, draw) { const c = canvas(1024, Math.round(1024 * h / w)); draw(c.getContext("2d"), c.width, c.height); const t = tex(c, true); return t; }
function parchment(g, w, h, r = rng("page")) { g.fillStyle = "#f7eed8"; g.fillRect(0, 0, w, h); for (let i = 0; i < 240; i++) { g.fillStyle = `rgba(150,100,40,${r() * .022})`; g.beginPath(); g.arc(r() * w, r() * h, r() * 60, 0, 7); g.fill(); } const k = g.createRadialGradient(w / 2, h / 2, h * .3, w / 2, h / 2, h * .75); k.addColorStop(0, "#0000"); k.addColorStop(1, "#9a6a2a30"); g.fillStyle = k; g.fillRect(0, 0, w, h); }
function block(g, text, x, y, max, size, font, gap = 1.22) { g.font = `${font} ${size}px Alegreya, serif`; for (const l of lines(g, text, max)) { g.fillText(l, x, y); y += size * gap; } return y; }
async function coverPicture(b) {
  if (b.cover) try { const im = new Image(); im.src = `papers/${b.id}/cover.webp`; await im.decode(); return sheet(b.d, b.h, (g, w, h) => g.drawImage(im, 0, 0, w, h)); } catch { /* fall back to a drawn cover */ }
  return sheet(b.d, b.h, (g, w, h) => {
    const r = rng(b.id + "c"); leather(g, 0, 0, w, h, b.tone, r, 2600); const ink = b.dark ? "#4a1c14" : "#e0b05a"; g.strokeStyle = g.fillStyle = ink;
    g.lineWidth = 9; g.strokeRect(60, 60, w - 120, h - 120); g.lineWidth = 3; g.strokeRect(84, 84, w - 168, h - 168);
    for (const [x, y] of [[84, 84], [w - 84, 84], [84, h - 84], [w - 84, h - 84]]) for (const q of [34, 58, 82]) { g.beginPath(); g.arc(x, y, q, 0, 7); g.stroke(); }
    g.textAlign = "center"; g.textBaseline = "alphabetic"; const short = b.t.split(": ")[0].slice(0, 120), n = short.length > 60 ? 62 : short.length > 24 ? 88 : 118;
    let y = block(g, short, w / 2, h * .33, w - 290, n, 700, 1.05); const cy = Math.min(h * .7, y + 170); g.lineWidth = 4;
    const k = 6 + Math.floor(r() * 7), R = 118; g.beginPath(); for (let i = 0; i <= 220; i++) { const a = i / 220 * 6.2832, q = R * (.66 + .34 * Math.cos(k * a)); g.lineTo(w / 2 + Math.cos(a) * q, cy + Math.sin(a) * q); } g.stroke(); g.beginPath(); g.arc(w / 2, cy, R * .27, 0, 7); g.stroke(); g.beginPath(); g.arc(w / 2, cy, R * 1.1, 0, 7); g.stroke();
    fit(g, b.a, w - 260, 52, 500); g.fillText(b.a, w / 2, h - 170);
  });
}
function cardPicture(b, found) {
  return sheet(b.d, b.h, (g, w, h) => {
    parchment(g, w, h); g.fillStyle = "#33190d"; g.textBaseline = "alphabetic"; g.textAlign = "left"; const x = 110, m = w - 220;
    let y = block(g, b.t.slice(0, 200), x, 210, m, b.t.length > 60 ? 62 : 80, 700, 1.08) + 26; if (b.a) y = block(g, b.a, x, y, m, 48, 500) + 20;
    for (const l of [b.k, b.s, `${b.p} ${b.p === 1 ? "page" : "pages"}${b.y ? ", " + b.y : ""}`]) y = block(g, l, x, y, m, 42, 500);
    g.fillStyle = "#6b3a1e"; g.fillRect(x, y + 6, 130, 4); y += 84; g.fillStyle = "#33190d";
    block(g, found?.p ? `Found on page ${found.p}. The passage is marked.` : b.scanned ? "Read from a scan." : "", x, y, m, 44, 500, 1.3);
  });
}
function titlePicture(b) {
  return sheet(b.d, b.h, (g, w, h) => {
    parchment(g, w, h); g.fillStyle = "#2a130a"; g.textAlign = "center"; g.textBaseline = "alphabetic"; const y = block(g, b.t, w / 2, h * .3, w - 220, b.t.length > 26 ? 92 : 122, 700, 1.08);
    g.fillStyle = "#7a2219"; g.fillRect(w / 2 - 70, y - 10, 140, 5); g.fillStyle = "#2a130a"; block(g, b.a, w / 2, y + 90, w - 220, 60, 500); g.font = "500 50px Alegreya, serif"; g.fillText(year(b.y), w / 2, h - 190);
  });
}
const pen = canvas(4, 4).getContext("2d");
function marksOf(b, n, found) {
  if (!found) return []; pen.font = "20px 'Times New Roman',Times,serif"; const out = [];
  (texts.get(b.id) || []).forEach((t, i) => { if (t.p !== n) return; for (const [x0, y0, x1, y1, s] of t.l) { const k = (x1 - x0) / (pen.measureText(s).width || 1);
    for (const m of s.matchAll(/[\p{L}\p{N}\p{M}]+/gu)) if (found.terms.includes(stem(fold(m[0])))) { const a = x0 + pen.measureText(s.slice(0, m.index)).width * k; out.push([a - 1, y0 - 1, pen.measureText(m[0]).width * k + 2, y1 - y0 + 2, i === found.i]); } } });
  return out;
}
const pageCache = new Map(), texts = new Map();
function script(src) { return new Promise((ok, bad) => { const e = document.createElement("script"); e.src = src; e.onload = ok; e.onerror = bad; document.head.append(e); }); }
let copied; const wholeText = () => copied ||= window.PASSAGES ? Promise.resolve() : script("data/passages.js");
async function needText(id) { if (texts.has(id)) return; if (SAVE) { const r = await fetch(`papers/${id}/text.json`); texts.set(id, r.ok ? await r.json() : []); } else { await wholeText(); texts.set(id, window.PASSAGES[id] || []); } }
async function pageCanvas(b, n, found) {
  if (found) await needText(b.id).catch(() => {}); const im = new Image(); im.src = `papers/${b.id}/pages/${n}.webp`; await im.decode();
  const c = canvas(im.width, im.height), g = c.getContext("2d"); g.drawImage(im, 0, 0); g.globalCompositeOperation = "multiply"; const k = im.width / b.size[0];
  for (const [x, y, w, h, main] of marksOf(b, n, found)) { g.fillStyle = main ? "#ffd84a" : "#fff0a8"; g.fillRect(x * k, y * k, w * k, h * k); }
  return c;
}
async function pagePicture(b, n, found) {
  if (n > b.p) return null;
  const key = b.id + n + (found ? found.terms.join() + found.i : ""); if (!pageCache.has(key)) { if (pageCache.size > 14) { const [k, v] = pageCache.entries().next().value; pageCache.delete(k); v.then(t => t.dispose()); } pageCache.set(key, pageCanvas(b, n, found).then(c => tex(c, true))); }
  return pageCache.get(key);
}
const gutter = (() => { const c = canvas(256, 4), g = c.getContext("2d"), k = g.createLinearGradient(0, 0, 256, 0); k.addColorStop(0, "#40200a00"); k.addColorStop(.42, "#40200a30"); k.addColorStop(.5, "#1a0a02b0"); k.addColorStop(.58, "#40200a30"); k.addColorStop(1, "#40200a00"); g.fillStyle = k; g.fillRect(0, 0, 256, 4); return tex(c, true); })();
/* A leaf that bends while it turns. a goes from 0 (right side) to 1 (left side). */
const SEG = 18;
function leaf(w, h, front, back) {
  const g = new THREE.PlaneGeometry(w, h, SEG, 1), tint = new THREE.BufferAttribute(new Float32Array((SEG + 1) * 6), 3), group = new THREE.Group(), f = new THREE.Mesh(g, paperMat(front, true)), k = new THREE.Mesh(g, paperMat(back, true)); k.material.side = THREE.BackSide;
  if (back) { k.material.map = back.clone(); k.material.map.wrapS = THREE.RepeatWrapping; k.material.map.repeat.x = -1; k.material.map.offset.x = 1; k.material.map.needsUpdate = true; }
  g.setAttribute("color", tint); group.add(f, k); group.userData.bend = a => {
    const p = g.attributes.position, th = a * Math.PI, curl = Math.sin(a * Math.PI) * 1.15; let x = 0, z = 0;
    for (let i = 0; i <= SEG; i++) { const s = i / SEG, q = th + curl * (.45 - s); if (i) { x += Math.cos(q) * w / SEG; z += Math.sin(q) * w / SEG; } const lit = .58 + .42 * Math.abs(Math.cos(q)); for (const j of [i, i + SEG + 1]) { tint.setXYZ(j, lit, lit * .98, lit * .94); p.setX(j, x); p.setZ(j, Math.max(z, .002)); } }
    p.needsUpdate = tint.needsUpdate = true;
  }; group.userData.bend(0); return group;
}
function rig(b, right, card, art = held.art) {
  const g = new THREE.Group(), T = .035, w = b.d, h = b.h, half = Math.max(b.w - T * 2, .06), hide = new THREE.MeshStandardMaterial({ color: new THREE.Color(b.tone), roughness: .7 }), edge = new THREE.MeshStandardMaterial({ color: "#d9c69a", roughness: .95 });
  const box = (bw, bh, bd, m, x, y, z, parent = g) => { const o = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), m); o.position.set(x, y, z); parent.add(o); return o; };
  box(w, h, T, hide, w / 2, 0, -b.w / 2 + T / 2); const spine = box(T, h, b.w, hide, 0, 0, 0);
  const pages = box(w - .05, h - .09, half, edge, (w - .05) / 2, 0, 0); const front = new THREE.Group(); front.position.set(0, 0, b.w / 2 - T / 2); g.add(front);
  const face = new THREE.MeshStandardMaterial({ map: art, roughness: .55, metalness: .12 }); box(w, h, T, [hide, hide, hide, hide, face, hide], w / 2, 0, 0, front);
  const pw = w - .1, ph = h - .14, z = half / 2 + .004;
  const R = new THREE.Mesh(new THREE.PlaneGeometry(pw, ph), paperMat(right)); R.position.set(pw / 2, 0, z); const L = new THREE.Mesh(new THREE.PlaneGeometry(pw, ph), paperMat(card)); L.position.set(-pw / 2, 0, z); L.visible = false; g.add(R, L);
  const fold = new THREE.Mesh(new THREE.PlaneGeometry(pw * .5, ph), new THREE.MeshBasicMaterial({ map: gutter, transparent: true, depthWrite: false, toneMapped: false, fog: false })); fold.position.set(0, 0, z + .012); fold.visible = false; g.add(fold);
  g.traverse(o => { o.renderOrder = 4; }); fold.renderOrder = 5; g.userData = { front, R, L, pw, ph, z, spine, pages, fold }; return g;
}
const portrait = () => camera.aspect < .95;
/* Where a book is held so that it fills the view: closed, or open on one or two pages. */
function pose(b, open) {
  const wide = !open ? b.d * 1.5 : portrait() ? b.d * 1.06 : b.d * 2.12, tall = b.h * (open ? 1.3 : 1.75), dist = Math.max(wide / (2 * TAN * camera.aspect), tall / (2 * TAN)) + b.w;
  return V(camera.position.x + (open ? portrait() ? -b.d / 2 : 0 : -b.d / 2), camera.position.y + dist * TAN * .1, camera.position.z - dist);
}
const visit = b => new Promise(ok => { enter(roomOf(b)); setTimeout(ok, still ? 60 : 900); });
async function bring(b, found) {
  if (busy) return; if (!books.includes(b)) { shrinkList(); await visit(b); } if (held) { if (held.b === b && !found) return; await putBack(); }
  busy++; picks([]); unthread(); shrinkList(); used(b); const target = spot(b), wantY = THREE.MathUtils.clamp(target.y + b.h / 2, camMin, camMax);
  held = { b, found, page: found ? found.p : Math.min(user[b.id]?.page || 1, b.p) }; say(b.t); ui(true); hover(null);
  const cover = coverPicture(b), first = pagePicture(b, held.page, found), m = b.mesh, p = m.position, q = m.rotation; veil.visible = true; lift(m, true);
  await motion.to(cam, { y: wantY, duration: Math.min(.7, Math.abs(cam.y - wantY) * .12), ease: "power2.inOut" }); parallax = 0; frameCamera();
  // The decorated cover travels with the book, so nothing changes when it opens.
  const art = held.art = await cover, face = new THREE.Mesh(new THREE.PlaneGeometry(b.d, b.h), new THREE.MeshStandardMaterial({ map: art, roughness: .55, metalness: .12, fog: false, transparent: true })); face.position.set(b.w / 2 + .004, b.h / 2, -b.d / 2); face.rotation.y = Math.PI / 2; face.renderOrder = 4; m.add(face); held.face = face;
  const end = pose(b, false), t = motion.timeline({ onUpdate: () => shed(V(p.x, p.y + b.h * .5, p.z - .2), 3, .7, .8) }), dz = b.w / 2;
  veil.position.set(0, cam.y, 1.4); const body = end.clone().add(V(0, -b.h / 2, 0));
  // Turned to face us, the hinge is on the left: x and z trade places.
  t.to(p, { z: .55, duration: .34, ease: "power2.out" }).to(q, { z: 0, duration: .3 }, 0).to(p, { z: 2.6, y: target.y + .25, duration: .34, ease: "power2.in" })
    .to(veil.material, { opacity: .74, duration: .8 }, .25).to(reading, { intensity: 12, duration: .9 }, .4)
    .to(q, { y: -Math.PI / 2 - Math.PI * 2, duration: 1, ease: "power2.inOut" }, .5)
    .to(p, { x: body.x, duration: .85, ease: "power2.inOut" }, .62).to(p, { y: body.y, duration: .85, ease: "back.out(1.2)" }, .62).to(p, { z: body.z, duration: .85, ease: "power2.inOut" }, .62);
  reading.position.set(end.x + b.d * .3, end.y + 2.4, end.z + 3.6);
  const [right] = await Promise.all([first.catch(() => null), t]);
  const g = held.rig = rig(b, right || titlePicture(b), cardPicture(b, found)); g.position.copy(end); scene.add(g); m.visible = false; q.y = -Math.PI / 2;
  const u = g.userData, o = pose(b, true), flips = [], blank = sheet(1, 1.4, parchment); if (!still) for (let i = 0; i < 4; i++) { const f = leaf(u.pw, u.ph, blank, blank); f.position.set(0, 0, u.z + .004 + i * .002); f.traverse(k => k.renderOrder = 4); f.visible = false; g.add(f); flips.push(f); }
  shed(end.clone().add(V(b.d / 2, 0, .3)), 90, 1.6, 1.6);
  const s = motion.timeline(); held.wide = o;
  s.to(u.front.rotation, { y: -Math.PI, duration: .95, ease: "power2.inOut" }).to(u.front.position, { z: -b.w / 2 + .02, duration: .95, ease: "power1.inOut" }, 0).to(u.spine.rotation, { y: -Math.PI / 2, duration: .8, ease: "power1.inOut" }, 0).to(u.spine.position, { z: -b.w / 2 - .02, duration: .8, ease: "power1.inOut" }, 0).to(g.position, { x: o.x, y: o.y, z: o.z, duration: 1, ease: "power2.inOut" }, .05);
  flips.forEach((f, i) => { const a = { v: 0 }; s.call(() => f.visible = true, [], .5 + i * .09).to(a, { v: 1, duration: .6, ease: "sine.inOut", onUpdate: () => f.userData.bend(a.v) }, .5 + i * .09); });
  s.call(() => { u.L.visible = u.fold.visible = true; flips.forEach(f => { g.remove(f); f.children[0].geometry.dispose(); }); blank.dispose(); }); if (still) s.progress(1); await s;
  busy--; pageUi(); $("zoom").focus({ preventScroll: true }); const pops = popsOf(b).length > 0; $("popup").hidden = !pops; $("nextpop").hidden = true; if (pops && !found) await popUp();
}
/* The travelling book is drawn above the dark veil. */
function lift(m, on) { m.renderOrder = on ? 4 : 0; if (on) { m.material = m.material.clone(); m.material.fog = false; m.material.transparent = true; m.castShadow = false; } else { m.material.dispose(); m.material = sheets[Math.floor(m.userData.book.i / SHEET)]; m.castShadow = true; } }
async function putBack() {
  if (!held || !held.rig || held.leaving) return; if (held.pop) await foldPop(); const { b, rig: g } = held, u = g.userData, m = b.mesh, p = m.position; held.leaving = true; busy++; ui(false); say("");
  const c = pose(b, false), s = motion.timeline(); u.L.visible = u.fold.visible = false; s.to(u.spine.rotation, { y: 0, duration: .5 }, 0).to(u.spine.position, { z: 0, duration: .5 }, 0).to(u.front.rotation, { y: 0, duration: .5, ease: "power2.inOut" }, 0).to(u.front.position, { z: b.w / 2 - .018, duration: .5 }, 0).to(g.position, { x: c.x, y: c.y, z: c.z, duration: .5, ease: "power2.inOut" }, 0); if (still) s.progress(1); await s;
  scene.remove(g); g.traverse(o => { if (o.geometry) o.geometry.dispose(); }); m.visible = true; p.copy(c).add(V(0, -b.h / 2, 0)); const h = spot(b);
  const t = motion.timeline({ onUpdate: () => shed(V(p.x, p.y + b.h / 2, p.z), 1, .5, .4) }); t.to(p, { x: h.x, y: h.y + .05, duration: .6, ease: "power2.inOut" }).to(p, { z: 1.5, duration: .6, ease: "power2.inOut" }, 0).to(m.rotation, { y: 0, duration: .55, ease: "power2.inOut" }, .05)
    .to(veil.material, { opacity: 0, duration: .6 }, .1).to(reading, { intensity: 0, duration: .5 }, 0).to(p, { z: h.z, y: h.y, duration: .3, ease: "power3.in" }).to(m.rotation, { z: h.rz, duration: .2 }); if (still) t.progress(1); await t;
  m.remove(held.face); held.face.geometry.dispose(); held.face.material.dispose(); held.art.dispose(); lift(m, false); veil.visible = false; held = null; busy--; dirty(); $("q").placeholder = "Ask for another book"; if (later) { const f = later; later = null; f(); }
}
async function turn(way) {
  if (!held?.rig || busy) return; if (held.pop) await foldPop(); if (!held?.rig || busy) return; const { b, rig: g, found } = held, u = g.userData, n = held.page + way; if (n < 1 || n > b.p) return; busy++; keepPage(b, n);
  const pic = await pagePicture(b, n, found).catch(() => null); if (!pic) { busy--; return say("This page could not be opened."); }
  const before = n > 1 ? await pagePicture(b, n - 1, found) : cardPicture(b, found), a = { v: way > 0 ? 0 : 1 };
  const f = way > 0 ? leaf(u.pw, u.ph, u.R.material.map, before) : leaf(u.pw, u.ph, pic, u.L.material.map); f.position.set(0, 0, u.z + .006); f.traverse(k => k.renderOrder = 4); f.userData.bend(a.v); g.add(f);
  const set = (mesh, t) => { mesh.material.map = t; mesh.material.needsUpdate = true; }; way > 0 ? set(u.R, pic) : set(u.L, before);
  const t = motion.to(a, { v: way > 0 ? 1 : 0, duration: still ? .01 : .75, ease: "sine.inOut", onUpdate: () => f.userData.bend(a.v) }); await t; way > 0 ? set(u.L, before) : set(u.R, pic);
  g.remove(f); f.children[0].geometry.dispose(); held.page = n; busy--; pageUi();
}

/* ---------- asking ---------- */
const IGNORE = new Set("a an the of in on at to for from by with and or is are was be that this it as i me my want need find bring give show get please book books pdf paper papers one some something anything about where which who what how when written wrote talks explains can you le la les un une des du de et en dans sur pour par je veux cherche livre qui parle quoi".split(" "));
const plain = q => words(q).map(stem).filter(w => !IGNORE.has(w));
/* On your computer the library server searches. A copy on the web searches here. */
async function search(q) {
  const terms = [...new Set(plain(q))]; if (!terms.length) return null; const map = new Map(all.map(b => [b.id, b])), out = new Map();
  if (SAVE) {
    const r = await fetch("api/search?q=" + encodeURIComponent(terms.join(" "))); if (!r.ok) throw r.status;
    for (const h of await r.json()) { const b = map.get(h.id); if (!b) continue; let o = out.get(b); if (!o) out.set(b, o = { b, s: 0, some: h.some, mean: h.mean, note: h.why?.length ? h.why.map(([a, c]) => `${a} is ${c}`).join(", ") : "" }); o.s = Math.max(o.s, h.score); if (h.kind !== "paper" && !o.found) o.found = { p: h.page, i: h.kind === "text" ? h.i : -1, terms: h.mean && h.terms?.length ? h.terms.flatMap(words).map(stem) : terms }; }
    for (const o of out.values()) { const n = words(o.b.t).map(stem), k = terms.filter(t => n.some(w => w.startsWith(t))).length / terms.length; o.s *= 1 + 1.5 * k; if (k === 1) o.found = null; }
    return [...out.values()].sort((a, b) => !!a.mean - !!b.mean || b.s - a.s);
  }
  await wholeText(); const df = new Map(); all.forEach(b => new Set(b.bag).forEach(w => df.set(w, (df.get(w) || 0) + 1)));
  for (const b of all) {
    let s = 0, n = 0; for (const t of terms) { const hit = b.bag.find(w => w === t) || t.length > 3 && b.bag.find(w => w.startsWith(t)); if (hit) { s += Math.log(1 + all.length / df.get(hit)) * (hit === t ? 1 : .7); n++; } }
    let best = null; (window.PASSAGES[b.id] || []).forEach((t, i) => { if (t.r) return; const w = words(t.l.map(l => l[4]).join(" ")).map(stem); let v = 0, k = 0; for (const x of terms) { const c = w.filter(y => y.startsWith(x)).length; if (c) { k++; v += 1 + Math.log(c); } } v *= (k / terms.length) ** 2 * 60 / (60 + w.length); if (k >= Math.min(2, terms.length) && v > (best?.v || 0)) best = { v, i, p: t.p, terms }; });
    const v = s * (n / terms.length) ** 1.5 + (best ? 1.2 * best.v : 0); if (v > 0) out.set(b, { b, s: v, found: best });
  }
  return [...out.values()].sort((a, b) => b.s - a.s);
}
let leaning = [];
async function ask(q) {
  if (busy) return; if (window.Magic?.hear(q)) { if (held) putBack(); return; } const dim = recall(q); if (dim) { if (held) await putBack(); leaning.forEach(b => lean(b, false)); leaning = dim.filter(b => books.includes(b)); if (leaning.length) motion.to(cam, { y: THREE.MathUtils.clamp(spot(leaning[0]).y + 1.2, camMin, camMax), duration: .7, ease: "power2.inOut" }); leaning.forEach((b, i) => motion.delayedCall(.25 + i * .07, () => { if (!books.includes(b)) return; lean(b, true); shed(b.mesh.position.clone().add(V(0, 1, .5)), 14, .5, .5); })); say(`${dim.length} ${dim.length === 1 ? "book fits" : "books fit"} this memory`); return picks(dim.map(b => ({ b }))); } if (window.Bench?.isWish(q)) { if (held) await putBack(); return Bench.open(q); } const live = SAVE && !q.includes('"') && await fetch("api/shelves?say=" + encodeURIComponent(q)).then(r => r.ok ? r.json() : null).catch(() => null), rule = live?.rule, hard = rule && ["low", "high", "since", "until", "types", "lang", "folder"].some(k => rule[k] != null);
  if (busy) return; if (live?.books?.length && (hard && (rule.sorts || rule.kinds || rule.types || !rule.words) || !rule.words && (rule.sorts || rule.kinds))) { const m = new Map(all.map(b => [b.id, b])), l = live.books.map(x => ({ b: m.get(x.id), note: x.why || " " })).filter(x => x.b).slice(0, 12); if (l.length) { if (held) await putBack(); leaning.forEach(b => lean(b, false)); if (roomOf(l[0].b) !== room) await visit(l[0].b); leaning = l.map(x => x.b).filter(b => books.includes(b)); motion.to(cam, { y: THREE.MathUtils.clamp(spot(leaning[0]).y + 1.2, camMin, camMax), duration: .7, ease: "power2.inOut" }); leaning.forEach((b, i) => motion.delayedCall(.25 + i * .07, () => { if (!books.includes(b)) return; lean(b, true); shed(b.mesh.position.clone().add(V(0, 1, .5)), 14, .5, .5); })); say(`${live.books.length} ${live.books.length === 1 ? "book fits" : "books fit"}: ${rule.chips.join(", ")}`); return picks(l); } }
  let r; try { r = await search(q); } catch { return say("The library server is not answering. Start it again."); } if (busy) return; if (!r) return say("Tell me a title, an author, a subject or an idea.");
  if (held) await putBack(); leaning.forEach(b => lean(b, false)); leaning = []; picks([]);
  if (!r.length) return say(`Nothing on these shelves about “${q.trim()}”. Try other words.`);
  const sure = r.filter(x => !x.mean), close = [...sure.filter(x => x.s > sure[0].s * .82).slice(0, 12), ...r.filter(x => x.mean).slice(0, sure.length ? 4 : 8)]; if (close.length < 2) return bring(r[0].b, r[0].found);
  if (sure.length && q.trim().split(/\s+/).length > 1 && (sure.length < 2 || sure[1].s < sure[0].s * .6)) return bring(sure[0].b, sure[0].found);      // several words and one book that has them: it comes by itself
  if (roomOf(close[0].b) !== room) await visit(close[0].b); leaning = close.map(x => x.b).filter(b => books.includes(b)); const y = spot(close[0].b).y + 1.2; motion.to(cam, { y: THREE.MathUtils.clamp(y, camMin, camMax), duration: .7, ease: "power2.inOut" });
  leaning.forEach((b, i) => motion.delayedCall(.25 + i * .07, () => { if (!books.includes(b)) return; lean(b, true); shed(b.mesh.position.clone().add(V(0, 1, .5)), 14, .5, .5); }));
  say(close[0].mean ? `${close.length} books say it with other words. Choose one.` : close[0].some ? "No book has all these words. These have some of them." : `${close.length} books answer. Choose one.`); picks(close);
}
function picks(list) { $("picks").replaceChildren(...list.map(x => { const e = document.createElement("button"); e.textContent = x.note ? x.b.t : x.b.t.split(": ")[0].length > 9 || x.b.t.length > 60 ? x.b.t.split(": ")[0] : x.b.t; if (x.note) { const n = document.createElement("small"); n.textContent = x.note; e.append(n); } e.onclick = () => { leaning.forEach(b => lean(b, false)); leaning = []; bring(x.b, x.found); }; return e; })); }
let first = true;
function say(t) { $("say").textContent = t; }
function ui(open) { $("ask").hidden = open; $("sort").hidden = open; $("side").hidden = open; $("open").hidden = true; if (open) { $("say").hidden = true; } else $("say").hidden = false; }
function pageUi() { const { b, page } = held; $("open").hidden = false; $("page").value = page; $("where").textContent = `of ${b.p}`; $("details").href = `list.html#/paper/${b.id}`; $("prev").disabled = page < 2; $("next").disabled = page >= b.p; for (const k of ["prev", "next"]) $(k).style.opacity = $(k).disabled ? .35 : 1; }
const shrinkList = () => { $("list").hidden = true; $("listbtn").setAttribute("aria-expanded", "false"); };
function fillList() {
  const [group, order] = MODES[mode], out = []; let last;
  for (const b of [...all].sort(order)) { const g = group(b); if (g !== last) { const e = document.createElement("h2"); e.textContent = last = g; out.push(e); } const e = document.createElement("button"), s = document.createElement("small"); e.textContent = b.t; s.textContent = [b.a || b.k, b.y].filter(Boolean).join(", "); e.append(s); e.onclick = () => bring(b); out.push(e); }
  $("list").replaceChildren(...out);
}
function showSort() {
  $("sort").replaceChildren(...modesNow().map(m => { const e = document.createElement("button"); e.textContent = m; e.setAttribute("aria-pressed", m === mode); e.onclick = () => { if (!busy && m !== mode) { leaning.forEach(b => lean(b, false)); leaning = []; setMode(m); } }; return e; }));
  $("sort").querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "nearest" });
}
/* The words that arrange the shelves take the room between the name and the buttons: in the middle when they fit, and never cut while there is place. */
const edge = () => { const s = $("sort"), at = Math.abs(s.scrollLeft); s.style.setProperty("--l", at > 4 ? "#0002" : "#000"); s.style.setProperty("--r", at + s.clientWidth < s.scrollWidth - 4 ? "#0002" : "#000"); };
function bar() {
  const s = $("sort"); s.style.cssText = ""; s.classList.remove("cut"); if (innerWidth <= 900 || s.hidden) return;
  const n = document.querySelector("h1").getBoundingClientRect(), b = $("side").getBoundingClientRect(), a = Math.min(n.right, b.right) + 18, z = Math.max(n.left, b.left) - 14; s.style.cssText = "max-width:none;width:max-content;transform:none;left:0";
  const w = Math.ceil(s.getBoundingClientRect().width), fits = w <= z - a; s.style.width = Math.min(w, z - a) + "px"; s.style.left = (fits ? Math.min(Math.max((innerWidth - w) / 2, a), z - w) : a) + "px"; s.classList.toggle("cut", !fits); if (!fits) { const p = s.querySelector("[aria-pressed=true]"); if (p) s.scrollLeft = p.offsetLeft - (z - a - p.offsetWidth) / 2; edge(); }
}
{ const o = new ResizeObserver(() => requestAnimationFrame(bar)); o.observe($("side")); o.observe(document.querySelector("h1")); new MutationObserver(() => requestAnimationFrame(bar)).observe($("sort"), {childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ["hidden"]}); addEventListener("resize", bar); document.fonts?.ready.then(bar); $("sort").addEventListener("scroll", edge, {passive: true}); $("sort").addEventListener("wheel", e => { if (!e.deltaX) $("sort").scrollLeft += e.deltaY; }, {passive: true}); }
function showRooms() { $("room").hidden = rooms.length < 2; $("room").replaceChildren(...rooms.map((r, i) => new Option(`${r.name} (${r.list.length})`, i, false, i === room))); }
$("room").onchange = e => !busy && enter(+e.target.value);
$("listbtn").onclick = () => { const on = $("list").hidden; $("list").hidden = !on; $("listbtn").setAttribute("aria-expanded", on); if (on) fillList(); };
$("ask").onsubmit = e => { e.preventDefault(); $("q").blur(); ask($("q").value); };
$("close").onclick = () => !busy && putBack(); $("next").onclick = () => turn(1); $("prev").onclick = () => turn(-1);
$("zoom").onclick = async () => {
  const { b, page, found } = held, p = LIB.papers.find(x => x.id === b.id), text = found && found.i >= 0 && page === found.p ? (await wholeOf(b.id))[found.i] : null;
  const boxes = text ? text.l.filter(l => { const w = words(l[4]).map(stem); return found.terms.some(t => w.some(x => x.startsWith(t))); }).map(l => l.slice(0, 4)) : null;
  Reader.open({ id: b.id, title: b.t, pages: p.pages, sections: p.sections, items: p.items, doubt: p.doubt, work: window.Work?.forReader(p, { byId: new Map(LIB.papers.map(x => [x.id, x])) }), still: !SAVE, rtl: /[\u0590-\u08ff]/.test(b.t), page: n => keepPage(b, n), shut: n => { if (held?.b === b && n !== held.page) { $("page").value = n; $("page").onchange(); } } }, page, { boxes });
};
const wholeOf = async id => window.PASSAGES?.[id] || fetch(`papers/${id}/text.json`).then(r => r.json()).catch(() => []);
/* The page where the reader stopped is kept with the book. */
function keepPage(b, n) { const u = user[b.id] = { ...(user[b.id] || {}), page: n }; if (SAVE) fetch("api/user", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: b.id, change: { page: n > 1 ? n : null } }) }).catch(() => {}); else try { localStorage.setItem("papershelf", JSON.stringify(user)); } catch { /* not kept */ } return u; }
$("page").onchange = async () => { const n = Math.round(+$("page").value); if (!held?.rig || busy || !(n >= 1 && n <= held.b.p)) return pageUi(); if (n === held.page) return; const way = n > held.page ? 1 : -1; const was = held.page; held.page = n - way; await turn(way); if (held && held.page !== n) { held.page = was; pageUi(); } };

/* ---------- moving a book to another subject ---------- */
let later = null;
$("moveit").onclick = () => { if (busy) return; const now = held.b.s; $("subjects").replaceChildren(...[...new Set(all.map(b => b.s))].sort().filter(s => s !== now).map(s => { const e = document.createElement("button"); e.type = "button"; e.textContent = s; e.onclick = () => move(s); return e; })); $("newsubject").value = ""; $("move").hidden = false; $("newsubject").focus({ preventScroll: true }); };
$("nomove").onclick = () => { $("move").hidden = true; $("moveit").focus(); };
$("move").onsubmit = e => { e.preventDefault(); const v = $("newsubject").value.trim(); if (v) move(v); };
async function move(subject) {
  const b = held.b, own = LIB.papers.find(p => p.id === b.id).subject, value = subject === own ? null : subject; $("move").hidden = true;
  const u = { ...(user[b.id] || {}) }; if (value) u.subject = value; else delete u.subject;
  if (SAVE) { try { const r = await fetch("api/user", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: b.id, change: { subject: value } }) }); if (!r.ok) throw 0; } catch { $("say").hidden = false; return say("Not saved: the library server is not running."); } }
  user[b.id] = u; if (!SAVE) try { localStorage.setItem("papershelf", JSON.stringify(user)); } catch { /* kept until the page closes */ }
  later = () => { refresh(new Set()); say(`Moved to ${subject}`); }; await putBack();
}
/* Show a changed library: standing books glide to their new places and new ones arrive from above. */
function refresh(fresh) {
  const first = rooms.length > 1 && fresh.size ? null : room; readLibrary(); makeRooms(); showSort(); if (first == null || room >= rooms.length) room = Math.min(room, rooms.length - 1); showRooms(); bindRoom(fresh);
  const a = arrange(mode); places = a.out; rowsN = Math.max(rowsN, a.rows); resize(true); setPlates(a.signs, true);
  books.forEach(b => { const s = spot(b), p = b.mesh.position, q = b.mesh.rotation; if (still || !b.from && !fresh.has(b.id)) return; busy++; if (b.from) { p.copy(b.from.p); q.copy(b.from.r); } else { p.set(s.x + (Math.random() - .5) * 3, s.y + 7, 4); q.set(0, Math.random() * 6, .4); }
    const t = motion.timeline({ delay: b.from ? 0 : .3 + Math.random() * .6, onComplete: () => { busy--; dirty(); } }); if (!b.from) t.call(() => shed(p, 20)); t.to(p, { x: s.x, y: s.y, z: b.from ? s.z : 1.4, duration: b.from ? .7 : 1.1, ease: "power2.inOut" }).to(q, { y: 0, z: s.rz, duration: b.from ? .7 : 1.1, ease: "power2.inOut" }, 0); if (!b.from) t.to(p, { z: s.z, duration: .3, ease: "power3.in" }); });
}

/* ---------- the Bindery ---------- */
/* A blank book lies open beside the workbench. Chosen exercises fly out of their books into it. */
const roomy = () => innerWidth > 900; let desk = null;
const free = () => roomy() ? 1 - Math.min(560, innerWidth) / innerWidth : 1;
function deskPose(b, open) { const f = free(), wide = b.d * (open ? 2.3 : 1.3), dist = Math.max(wide / (2 * TAN * camera.aspect * f), b.h * 1.32 / (2 * TAN)) + b.w, cx = -dist * TAN * camera.aspect * (1 - f); return V(camera.position.x + cx - (open ? 0 : b.d / 2), camera.position.y, camera.position.z - dist); }
function contents(b) {
  return sheet(b.d, b.h, (g, w, h) => { parchment(g, w, h); g.fillStyle = "#33190d"; g.textBaseline = "alphabetic"; const x = 110, m = w - 220; let y = block(g, Bench.draft.head.title || "New book", x, 200, m, 74, 700, 1.06) + 30; const seen = new Set();
    for (const i of Bench.draft.items) { const e = Bench.data.items.find(e => e.id === i.id), d = e && all.find(b => b.id === e.doc); if (y > h - 180) break; g.fillStyle = "#33190d"; y = block(g, i.t || (e ? Bench.name(e) : "Written by you"), x, y, m, 44, 700, 1.1); g.fillStyle = "#7a5230"; if (d) y = block(g, `from ${d.t}`, x, y, m, 36, 500, 1.1); y += 20; }
    if (!Bench.draft.items.length) { g.fillStyle = "#7a5230"; block(g, "The pages are still blank.", x, y, m, 44, 500); } });
}
async function openDesk() {
  if (held) await putBack(); if (!roomy() || desk) return; unthread(); parallax = 0; frameCamera(); const b = { id: "desk", t: "", d: 1.95, h: 2.76, w: .34, tone: "#5a1a1a", p: 0 }, art = sheet(b.d, b.h, (g, w, h) => { leather(g, 0, 0, w, h, "#5a1a1a", rng("desk"), 2600); g.strokeStyle = "#e0b05a"; g.lineWidth = 9; g.strokeRect(60, 60, w - 120, h - 120); g.lineWidth = 3; g.strokeRect(84, 84, w - 168, h - 168); }), blank = sheet(b.d, b.h, parchment);
  const g = rig(b, blank, contents(b), art), u = g.userData, a = deskPose(b, false), o = deskPose(b, true); desk = { b, g, art, blank, k: 0 }; g.position.copy(a).add(V(0, -5, 1)); scene.add(g); veil.position.set(0, cam.y, 1.4); veil.visible = true; reading.position.set(o.x, o.y + 2.2, o.z + 3.4);
  const t = motion.timeline(); t.to(veil.material, { opacity: .62, duration: .7 }, 0).to(reading, { intensity: 11, duration: .8 }, .2).to(g.position, { x: a.x, y: a.y, z: a.z, duration: .8, ease: "back.out(1.1)", onUpdate: () => shed(g.position.clone().add(V(b.d / 2, 0, .2)), 2, 1.4, .5) }, 0)
    .to(u.front.rotation, { y: -Math.PI, duration: .85, ease: "power2.inOut" }, .6).to(u.front.position, { z: -b.w / 2 + .02, duration: .85 }, .6).to(u.spine.rotation, { y: -Math.PI / 2, duration: .7 }, .6).to(u.spine.position, { z: -b.w / 2 - .02, duration: .7 }, .6).to(g.position, { x: o.x, y: o.y, z: o.z, duration: .85, ease: "power2.inOut" }, .6).call(() => { u.L.visible = u.fold.visible = true; });
  if (still) t.progress(1); desk.ready = t;
}
function closeDesk(bound) {
  if (!desk) return; const { b, g, art } = desk, u = g.userData, me = desk; desk = null; me.gone = true; me.ready?.kill(); u.L.visible = u.fold.visible = false; const a = deskPose(b, false), t = motion.timeline({ onComplete: () => { scene.remove(g); g.traverse(o => o.geometry?.dispose()); art.dispose(); if (!held) veil.visible = false; dirty(); } });
  t.to(u.spine.rotation, { y: 0, duration: .45 }, 0).to(u.spine.position, { z: 0, duration: .45 }, 0).to(u.front.rotation, { y: 0, duration: .45, ease: "power2.inOut" }, 0).to(u.front.position, { z: b.w / 2 - .018, duration: .45 }, 0).to(g.position, { x: a.x, y: a.y, z: a.z, duration: .45 }, 0);
  if (bound) t.call(() => shed(g.position.clone().add(V(b.d / 2, 0, .3)), 160, 2, 2.2)).to(g.position, { y: a.y + 7, duration: .9, ease: "power2.in", onUpdate: () => shed(g.position.clone().add(V(b.d / 2, -1, .2)), 5, 1.2, .8) }, "+=.25"); else t.to(g.position, { y: a.y - 6, duration: .5, ease: "power2.in" });
  t.to(veil.material, { opacity: 0, duration: .5 }, "-=.45").to(reading, { intensity: 0, duration: .4 }, "<"); if (still) t.progress(1);
}
const loadPicture = async src => { const im = new Image(); im.src = src; await im.decode(); const c = canvas(im.width, im.height); c.getContext("2d").drawImage(im, 0, 0); return tex(c, true); };
async function deskPages(list) {
  if (!desk) return; const me = desk, k = ++me.k, u = me.g.userData; let R, L; try { R = list[0] ? await loadPicture(list[0]) : null; } catch { return; } if (me.gone || k !== me.k) return R?.dispose();
  L = contents(me.b); const set = (m, t) => { const old = m.material.map; m.material.map = t; m.material.needsUpdate = true; if (old !== me.blank && old !== t) old.dispose(); }; set(u.L, L); set(u.R, R || me.blank); dirty();
}
/* One exercise leaves its book as a glowing sheet. */
async function flySheet(id, doc) {
  if (!desk || still) return; const me = desk, b = books.find(b => b.id === doc), e = Bench.data.items.find(e => e.id === id); let map; try { map = await loadPicture(Bench.strip(e)); } catch { return; } if (me.gone) return map.dispose();
  const ratio = Math.min(1.5, map.image.height / map.image.width), w = 1.5, m = new THREE.Mesh(new THREE.PlaneGeometry(w, w * ratio), new THREE.MeshBasicMaterial({ map, transparent: true, side: THREE.DoubleSide, toneMapped: false, fog: false, depthTest: false })); map.repeat.y = Math.min(1, ratio * map.image.width / map.image.height); map.offset.y = 1 - map.repeat.y; m.renderOrder = 6;
  const from = b ? b.mesh.position.clone().add(V(0, b.h * .6, .5)) : V(0, cam.y + 6, 2), u = me.g.userData, to = me.g.position.clone().add(V(u.pw / 2, u.ph * .18, u.z + .12)); m.position.copy(from); m.scale.setScalar(.15); scene.add(m); if (b) { lean(b, true); motion.delayedCall(.9, () => lean(b, false)); }
  const a = { v: 0 }, mid = from.clone().lerp(to, .5).add(V((Math.random() - .5) * 2, 1.3, 1.6)), at = V(0, 0, 0);
  motion.to(a, { v: 1, duration: 1.15, ease: "power2.inOut", onUpdate: () => { const v = a.v, q = 1 - v; at.set(0, 0, 0).addScaledVector(from, q * q).addScaledVector(mid, 2 * q * v).addScaledVector(to, v * v); m.position.copy(at); m.scale.setScalar(.15 + .85 * Math.sin(Math.min(1, v * 1.25) * Math.PI / 2)); m.rotation.set(Math.sin(v * 6) * .25 * q, q * 5, Math.sin(v * 9) * .2 * q); shed(at, 3, .5, .5); }, onComplete: () => { motion.to(m.material, { opacity: 0, duration: .45, onComplete: () => { scene.remove(m); m.geometry.dispose(); map.dispose(); m.material.dispose(); dirty(); } }); shed(to, 24, 1, .7); } });
}
let awaited = null;
document.addEventListener("bench", e => { const d = e.detail; if (d.type === "open") { shrinkList(); picks([]); say(""); openDesk(); } else if (d.type === "add") { const wait = desk?.ready ? Math.max(0, 1.5 - desk.ready.time()) : 0, n = desk ? desk.fly = (desk.fly || 0) + 1 : 0; motion.delayedCall(wait + (wait ? n * .22 : 0), () => flySheet(d.id, d.doc)); } else if (d.type === "pages") deskPages(d.pages); else if (d.type === "bound") { awaited = d.file; say("The new book is on its way to the shelf"); } else if (d.type === "close") closeDesk(d.bound); });

/* ---------- threads ---------- */
/* Gold threads between a book and the books that share something with it. */
let web = null, LINKS = null;
function unthread() { if (!web) return; for (const m of web.lines) { motion.killTweensOf(m.userData); scene.remove(m); m.geometry.dispose(); } web.mat.dispose(); web.books.forEach(b => b.mesh && lean(b, false)); web = null; if ($("threads-note")) $("threads-note").remove(); picks([]); dirty(); }
async function kin(b) {
  if (!LINKS) try { await script("data/links.js?" + Date.now()); LINKS = window.LINKS; } catch { LINKS = { works: [], refs: {} }; }
  const out = new Map(), D = window.Bench?.data, add = (id, why, n) => { const o = all.find(x => x.id === id); if (o && o !== b && !(out.get(o)?.n >= n)) out.set(o, { why, n }); }; if (D) {
    (D.bound[b.id] || []).forEach(i => add(i, "gave an exercise to this book", 5)); for (const [k, v] of Object.entries(D.bound)) if (v.includes(b.id)) add(k, "was bound from this book", 5);
    for (const e of D.items) if (e.doc === b.id) for (const [o, kind] of D.near[e.id] || []) add(o.split(":")[0], kind === "same" ? "has nearly the same exercise" : kind === "story" ? "has the same task with another story" : "has an exercise on the same subject", kind === "same" ? 4 : kind === "story" ? 3 : 1); }
  const w = LINKS.works?.find(w => w.in === b.id); (w?.by || []).forEach(i => add(i, "cites this book", 2)); for (const r of LINKS.refs?.[b.id] || []) { const x = LINKS.works[r[1]]; if (x?.in) add(x.in, "is cited by this book", 2); }
  const say = { uses: ["is named in this file", "names this file"], inside: ["is the archive it came from", "came out of this archive"], answers: ["is what it answers", "is its solution"], made: ["helped to write this book", "was made from this book"] };
  for (const [x, y, w] of LINKS.ties || []) if (x === b.id || y === b.id) add(x === b.id ? y : x, say[w]?.[x === b.id ? 0 : 1] || w, w === "uses" ? 4 : 5);
  if (b.proj) all.filter(o => o.proj === b.proj).slice(0, 14).forEach(o => add(o.id, "is in the same project", .5));
  return [...out].map(([o, v]) => ({ b: o, ...v })).sort((x, y) => y.n - x.n).slice(0, 14);
}
async function threads(b) {
  unthread(); const list = await kin(b); if (!list.length) return say("No thread leads from this book yet"); if (!books.includes(b)) await visit(b);
  const mat = new THREE.MeshBasicMaterial({ color: "#ffc75e", transparent: true, opacity: .95, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, fog: false }), top = o => { const s = spot(o); return V(s.x, s.y + o.h * .72, .12); }, a = top(b); web = { lines: [], mat, books: [b] }; lean(b, true);
  const near = list.filter(x => books.includes(x.b)); near.forEach((x, i) => {
    const c = top(x.b), mid = a.clone().lerp(c, .5).add(V(0, .55 + a.distanceTo(c) * .06, .9 + a.distanceTo(c) * .12 + i * .06)), curve = new THREE.QuadraticBezierCurve3(a, mid, c), m = new THREE.Mesh(new THREE.TubeGeometry(curve, 60, x.n > 2 ? .026 : .014, 6), mat); m.renderOrder = 3; const all = m.geometry.index.count, d = m.userData; d.v = 0; m.geometry.setDrawRange(0, 0); scene.add(m); web.lines.push(m); web.books.push(x.b);
    motion.to(d, { v: 1, duration: still ? .01 : .9, delay: still ? 0 : .15 + i * .16, ease: "power2.inOut", onUpdate: () => { m.geometry.setDrawRange(0, Math.floor(all * d.v / 3) * 3); shed(curve.getPoint(d.v), 3, .3, .4); dirty(); }, onComplete: () => { lean(x.b, true); shed(c, 18, .5, .6); } }); });
  const ys = [a.y, ...near.map(x => top(x.b).y)], y = (Math.max(...ys) + Math.min(...ys)) / 2 - .6; motion.to(cam, { y: THREE.MathUtils.clamp(y, camMin, camMax), duration: still ? .01 : .8, ease: "power2.inOut" });
  say(`${list.length} ${list.length === 1 ? "book is" : "books are"} tied to “${b.t.slice(0, 60)}”`); picks(list.map(x => ({ b: x.b, note: x.why })));
}
$("threads").onclick = () => { if (busy) return; const b = held.b; later = () => threads(b); putBack(); };
/* The rack of tools at the side: each opens beside the books, not instead of them. */
const RACK = [["today", "Today", "sun"], ["quick", "Quick tasks", "convert"], ["writing", "Writing", "pen"], ["reminders", "Reminders", "bell"], ["recall", "Find it with me", "lamp"], ["files", "Files", "folder"], ["", "Bindery", "bind", () => Bench.open()], ["", "Spells", "wand", () => Magic.open()], ["code", "Code", "code"], ["mail", "Mail", "mail"], ["research", "Research", "globe"], ["explore", "Explore", "compass"], ["help", "Help", "help"], ["settings", "Settings", "gear"]];
$("rack").append(...RACK.filter(t => !(window.LESS || []).includes(t[0])).filter(t => window.CAN_SAVE || !["reminders", "files", "mail", "writing", "code"].includes(t[0])).map(([r, t, i, f]) => { const b = document.createElement("button"), s = document.createElement("span"); s.textContent = t; b.append(Icons.of(i, 24), s); b.setAttribute("aria-label", t); if (r) b.dataset.tool = r; b.onclick = () => { if (busy) return; f ? f() : Panels.open(r, t, i, b); }; return b; }));
$("tolook").onclick = e => { if (innerWidth >= 720) { e.preventDefault(); Panels.open("settings", "Settings", "gear"); } }; $("details").onclick = e => { if (innerWidth >= 720) { e.preventDefault(); Panels.open($("details").getAttribute("href").split("#/")[1], "Book", "book"); } };
if (window.CAN_SAVE) { $("give").hidden = false; $("give").onclick = () => { if (!busy && held) Aide.share({books: [held.b.id]}); }; } $("cast").onclick = () => { if (!busy && held) Magic.open(null, [held.b.id]); };
/* Books show their use: the corners of a book that is often opened wear out. */
function used(b) { const n = b.opened = (b.opened || 0) + 1, u = user[b.id] = { ...(user[b.id] || {}), opens: n }; b.dusty = false; if (SAVE) fetch("api/user", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: b.id, change: { opens: n, last: new Date().toISOString() } }) }).catch(() => {}); else try { localStorage.setItem("papershelf", JSON.stringify(user)); } catch { /* not kept */ } return u; }

/* ---------- wonders ---------- */
/* A data book opens as a pop-up book: its numbers stand up from the pages. */
const popsOf = b => window.FACTS?.of?.[b.id]?.pop || [];
const POP = ["#e0a23c", "#3fa38c", "#c8553d", "#6f8fd0", "#a86fb0"];
function lie(text, w, h, size, o = {}) {
  const k = 220, c = canvas(Math.round(w * k), Math.round(h * k)), g = c.getContext("2d"); g.fillStyle = o.ink || "#33190d"; g.textAlign = o.align || "center"; g.textBaseline = "middle"; let px = size * k, rows; do { g.font = `${o.weight || 500} ${px}px Alegreya, serif`; rows = lines(g, text, c.width - 4); } while ((rows.length * px * 1.05 > c.height || rows.some(r => g.measureText(r).width > c.width)) && --px > 9);
  if (o.edge) { g.strokeStyle = o.edge; g.lineWidth = px * .22; g.lineJoin = "round"; rows.forEach((r, i) => g.strokeText(r, c.width / 2, c.height / 2 + (i - (rows.length - 1) / 2) * px * 1.05)); } rows.forEach((r, i) => g.fillText(r, o.align === "left" ? 2 : c.width / 2, c.height / 2 + (i - (rows.length - 1) / 2) * px * 1.05)); const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: tex(c, true), transparent: true, depthWrite: false, toneMapped: false, fog: false })); m.renderOrder = 6; return m;
}
async function popUp(n = 0) {
  const all = held && popsOf(held.b); if (!all?.length || !held.rig || busy) return; if (held.pop) await foldPop(true); busy++; const c = all[n % all.length], g = held.rig, u = g.userData, p = held.pop = new THREE.Group(); p.userData.n = n % all.length; p.position.z = u.z + .03; g.add(p);
  const k = Math.min(c.v.length, 12), room = u.pw * 1.84, step = room / k, top = Math.max(...c.v.map(Math.abs)) || 1, bars = [], base = 0, fmt = v => Math.abs(v) >= 1000 ? Math.round(v).toLocaleString("en") : String(+v.toPrecision(3));
  const cover2 = new THREE.Mesh(new THREE.PlaneGeometry(u.pw * 2 - .04, u.ph - .04), new THREE.MeshStandardMaterial({ color: "#efe2c2", roughness: 1, fog: false, transparent: true, opacity: 0 })); cover2.renderOrder = 5; p.add(cover2); const t = motion.timeline(); t.to(cover2.material, { opacity: 1, duration: .4 }, 0);
  const head = lie(c.t, u.pw * 1.8, .34, .24, { weight: 700 }); head.position.set(0, -u.ph / 2 + .3, .02); p.add(head);
  for (let i = 0; i < k; i++) {
    const v = c.v[i], w = Math.min(.42, step * .62), tall = Math.max(.02, Math.abs(v) / top * 1.2), x = -room / 2 + step * (i + .5), m = new THREE.Mesh(new THREE.BoxGeometry(w, w, 1), new THREE.MeshStandardMaterial({ color: v < 0 ? "#7a2219" : POP[p.userData.n % POP.length], roughness: .7, fog: false, transparent: true })); m.renderOrder = 6; m.position.set(x, base, .01); m.scale.z = .001; m.castShadow = false; p.add(m); bars.push(m);
    const name = lie(c.l[i] || "none", step * .96, .5, k > 8 ? .12 : .15), num = lie(fmt(v), Math.max(step * .95, .5), .24, .17, { weight: 700, ink: "#fff2cf", edge: "#2a130a" }); name.position.set(x, base - w / 2 - .36, .03); num.position.set(x, base, .1); num.rotation.x = 1.02; num.renderOrder = 7; num.material.opacity = 0; p.add(name, num);
    t.to(m.scale, { z: tall, duration: .8, ease: "back.out(1.5)", onUpdate: () => { m.position.z = m.scale.z / 2 + .01; num.position.z = m.scale.z + .16; } }, .55 + i * .06).to(num.material, { opacity: 1, duration: .3 }, .95 + i * .06);
  }
  const home = held.home = held.home || { z: g.position.z, y: g.position.y }; t.to(g.rotation, { x: -1.02, duration: .9, ease: "power2.inOut" }, 0).to(g.position, { y: home.y - .42, z: home.z + .15, duration: .9, ease: "power2.inOut" }, 0); if (still) t.progress(1); await t; busy--; $("popup").textContent = "Lay it flat"; $("nextpop").hidden = all.length < 2;
}
async function foldPop(stay) {
  if (!held?.pop) return; const p = held.pop, g = held.rig; held.pop = null; const own = !stay; if (own) busy++; const t = motion.timeline(); p.children.forEach(m => { if (m.geometry.type === "BoxGeometry") t.to(m.scale, { z: .001, duration: .25, onUpdate: () => { m.position.z = m.scale.z / 2; } }, 0); else t.to(m.material, { opacity: 0, duration: .22 }, 0); });
  if (!stay) t.to(g.rotation, { x: 0, duration: .45, ease: "power2.inOut" }, .1).to(g.position, { ...held.home, duration: .45, ease: "power2.inOut" }, .1); if (still) t.progress(1); await t; g.remove(p); p.traverse(o => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); }); $("popup").textContent = "Pop-up"; $("nextpop").hidden = true; if (own) busy--;
}
$("popup").onclick = () => { if (!busy) held?.pop ? foldPop() : popUp(); }; $("nextpop").onclick = () => !busy && held?.pop && popUp(held.pop.userData.n + 1);

/* Fusion: two books circle each other until the library has made one of them. */
let ring = null;
async function fuseStart(ids) {
  const two = ids.map(i => books.find(b => b.id === i)).filter(b => b && b !== held?.b); if (still || busy || held || two.length < 2) return; busy++; const me = ring = { two, a: 0 }, f = innerWidth > 900 ? 1 - 600 / innerWidth : 1, mid = V(-(1 - f) * camZ * TAN * camera.aspect * .62, cam.y - .6, 3.4); me.mid = mid; two.forEach(async b => { b.mesh.castShadow = false; const art = await coverPicture(b); if (me.over) return art.dispose(); for (const k of [1, -1]) { const f = new THREE.Mesh(new THREE.PlaneGeometry(b.d, b.h), new THREE.MeshStandardMaterial({ map: art, roughness: .55 })); f.position.set(k * (b.w / 2 + .004), b.h / 2, -b.d / 2); f.rotation.y = k * Math.PI / 2; b.mesh.add(f); } });
  const place = (b, i, v) => { const s = spot(b), q = me.a + i * Math.PI, x = mid.x + Math.cos(q) * me.r, y = mid.y + Math.sin(q * .5 + i) * .15, z = mid.z + Math.sin(q) * me.r * .8; b.mesh.position.set(s.x + (x - s.x) * v, s.y + (y - s.y) * v, s.z + (z - s.z) * v); b.mesh.rotation.set(0, v * (-q * 1.2 - 1.2), s.rz * (1 - v)); if (Math.random() < .5) shed(b.mesh.position.clone().add(V(0, b.h / 2, 0)), 1, .5, .6); };
  me.r = 1.25; me.v = 0; me.move = () => two.forEach((b, i) => place(b, i, me.v)); me.rise = motion.to(me, { v: 1, duration: 1, ease: "power2.inOut" }); me.spin = motion.to(me, { a: "+=62.8", duration: 26, ease: "none", onUpdate: me.move, repeat: -1 });
}
async function fuseEnd(ok) {
  const me = ring; if (!me) return; ring = null; await me.rise; if (ok) { await motion.to(me, { r: .12, duration: .8, ease: "power3.in" }); shed(me.mid.clone().add(V(0, 1.2, .3)), 220, .8, 3.4); await motion.to(me, { r: 1, duration: .4, ease: "power2.out" }); } await motion.to(me, { v: 0, duration: .9, ease: "power2.inOut" }); me.spin.kill(); me.over = true; me.two.forEach(b => { b.mesh.children.slice().forEach(f => { b.mesh.remove(f); f.geometry.dispose(); f.material.map.dispose(); f.material.dispose(); }); b.mesh.castShadow = true; settle(b); }); busy--; dirty();
}
document.addEventListener("magic", e => { const d = e.detail; if (d.type === "fuse") fuseStart(d.ids); else if (d.type === "failed") fuseEnd(false); else if (d.type === "sorting") sorting(d.record); else if (d.type === "past") past(); else if (d.type === "living") liveShelves(); else if (d.type === "shelf") { awaited = d.file; fuseEnd(true); const from = d.of.map(i => books.find(b => b.id === i)).filter(Boolean).slice(0, 14); if (!ring && d.spell !== "fuse" && !held && !still) from.forEach((b, i) => motion.delayedCall(.2 + i * .12, () => { if (!books.includes(b)) return; lean(b, true); shed(b.mesh.position.clone().add(V(0, 1, .5)), 16, .5, .6); motion.delayedCall(1.2, () => lean(b, false)); })); setTimeout(() => { Magic.close(); say("The new book is on its way to the shelf"); }, still ? 0 : 1500); } });

/* The Great Sorting: the mess on the floor, then every book finds its place. It can be saved as a video. */
async function sorting(record) {
  if (busy) return; if (held) await putBack(); Magic.close(); unthread(); picks([]); busy++; document.body.classList.add("showtime"); motion.killTweensOf(cam); cam.y = camMax; say(""); let rec = null, bits = [];
  const half = camZ * TAN, floor = cam.y - half + .5, r = rng(String(Date.now())), list = [...books].sort((a, b) => { const p = places.get(a), q = places.get(b); return p.row - q.row || p.x - q.x; });
  list.forEach((b, i) => { const a = (r() + r() + r()) / 1.5 - 1, h = (1 - Math.abs(a)) * 2.7 * r(); b.mesh.position.set(a * W * .52, floor + h, 1.2 + r() * 2.6); b.mesh.rotation.set(-Math.PI / 2 + (r() - .5) * 1.4, r() * 6.3, (r() - .5) * 1.2); b.mesh.castShadow = grade < 2; });
  if (record) try { const st = $("scene").captureStream(30), type = ["video/mp4;codecs=avc1", "video/webm;codecs=vp9", "video/webm"].find(t => MediaRecorder.isTypeSupported(t)); rec = new MediaRecorder(st, { mimeType: type, videoBitsPerSecond: 9e6 }); rec.ondataavailable = e => bits.push(e.data); rec.start(); } catch { say("This browser cannot record the shelves, so only the show is played."); }
  const all = [], gap = Math.min(.075, 6 / list.length); await motion.delayedCall(still ? 0 : 1.3, () => {});
  list.forEach((b, i) => { const s = spot(b), p = b.mesh.position, q = b.mesh.rotation, t = motion.timeline({ delay: i * gap }); t.to(p, { y: s.y + 1.1, z: 3.4, x: (p.x + s.x) / 2, duration: .55, ease: "power2.out", onUpdate: () => { if (Math.random() < .25) shed(p, 1, .4, .5); } }).to(q, { x: 0, y: q.y > 3.1 ? 6.2832 : 0, z: 0, duration: 1, ease: "power2.inOut" }, .1).to(p, { x: s.x, y: s.y + .02, duration: .6, ease: "power2.inOut" }, .5).to(p, { z: .9, duration: .6, ease: "power2.inOut" }, .5).to(p, { z: s.z, y: s.y, duration: .24, ease: "power3.in" }).to(q, { z: s.rz, duration: .15 }); if (still) t.progress(1); all.push(t); });
  const long = list.length * gap; if (!still) motion.to(cam, { y: camMin, duration: Math.max(1.5, long * .8), delay: long * .25 + .6, ease: "power1.inOut" }); await Promise.all(all); if (!still) { await motion.to(cam, { y: camMax, duration: 1.6, ease: "power2.inOut" }); await motion.to({}, { duration: .8 }); } books.forEach(b => { settle(b); b.mesh.castShadow = true; }); document.body.classList.remove("showtime"); busy--; dirty();
  if (rec) { await new Promise(ok => { rec.onstop = ok; rec.stop(); }); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(bits, { type: rec.mimeType })); a.download = `The Great Sorting.${rec.mimeType.includes("mp4") ? "mp4" : "webm"}`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); say("The video is in your downloads. The titles of your books can be read in it."); } else say(`${list.length} books are in their places`);
}

/* The library as it was: books that came later fade away. */
const dayOf = b => { const p = LIB.papers.find(p => p.id === b.id); return p?.day || new Date((p?.changed || 0) * 1000).toISOString().slice(0, 10); };
function past() {
  if (busy || $("past")) return; Magic.close(); const months = [...new Set(books.map(b => dayOf(b).slice(0, 7)))].sort(), when = new Map(books.map(b => [b, dayOf(b).slice(0, 7)])), box = document.createElement("div"), r = document.createElement("input"), t = document.createElement("output"), x = document.createElement("button"); if (months.length < 2) return say("All these books have the same age."); box.id = "past"; r.type = "range"; r.min = 0; r.max = months.length - 1; r.value = r.max; r.setAttribute("aria-label", "Month"); x.textContent = "Back to today"; box.append(r, t, x); document.querySelector("main").append(box); $("ask").hidden = true;
  const go = () => { const m = months[r.value], n = [...when.values()].filter(v => v <= m).length; t.textContent = `${new Date(m + "-15").toLocaleDateString("en-GB", { month: "long", year: "numeric" })}: ${n} ${n === 1 ? "book" : "books"}`; for (const [b, v] of when) { const on = v <= m, s = spot(b), k = b.mesh; if (on === (b.gone !== true)) continue; b.gone = !on; motion.killTweensOf(k.position); if (on) { k.visible = true; k.position.set(s.x, s.y + .9, s.z + .5); motion.to(k.position, { ...{ x: s.x, y: s.y, z: s.z }, duration: still ? .01 : .45, ease: "power2.in" }); } else motion.to(k.position, { z: 1.2, y: s.y + .5, duration: still ? .01 : .3, onComplete: () => { k.visible = false; shed(k.position, 5, .4, .5); dirty(); } }); } dirty(); };
  r.oninput = go; go(); say("Move the slider to see the library as it was"); x.onclick = () => { r.value = r.max; go(); box.remove(); $("ask").hidden = false; say(""); };
}

/* Small candles burn before the books that have a deadline. The shorter the candle, the closer the day. */
let wicks = [];
function lightWicks() {
  wicks.forEach(g => { scene.remove(g); g.traverse(o => { o.geometry?.dispose(); if (o.material && o.material !== flame.material) o.material.dispose(); }); }); wicks = []; const now = Date.now() - 864e5;
  for (const b of books) { const ds = [user[b.id]?.until, ...(window.FACTS?.of?.[b.id]?.dates || []).filter(x => x[1] && b.k !== "Magic book").map(x => x[0])].filter(d => d && Date.parse(d) > now && Date.parse(d) < now + 46 * 864e5).sort(); b.due = ds[0] || ""; }
  for (const b of books.filter(b => b.due).sort((a, b) => a.due < b.due ? -1 : 1).slice(0, 8)) { const left = Math.max(0, (Date.parse(b.due) - now) / 864e5), h = .1 + Math.min(left, 45) / 45 * .55, g = new THREE.Group(), wax = new THREE.Mesh(new THREE.CylinderGeometry(.055, .065, h, 12), new THREE.MeshStandardMaterial({ color: "#f3e3bd", roughness: .6, emissive: "#ff9a40", emissiveIntensity: .25 })), f = new THREE.Sprite(flame.material), s = spot(b); wax.position.y = h / 2; f.position.y = h + .09; f.scale.set(.42, .5, 1); g.add(wax, f); g.position.set(s.x, s.y, .2); g.userData.due = b; scene.add(g); wicks.push(g); }
}
/* Daylight follows the clock of the computer. */
function daylight(hour = new Date().getHours() + new Date().getMinutes() / 60) {
  let d = Math.max(0, Math.sin((hour - 6.5) / 13 * Math.PI)) * (hour > 6.5 && hour < 19.5 ? 1 : 0); if (Look.light.day != null) d = Look.light.day; near3.warm.value.set(...(Look.light.warm || [1, .79, .58])); near3.more.value = (Look.light.more || 1) * (Look.wood.pale ? .86 : 1); glow.color.set("#ffdcae").lerp(new THREE.Color("#fff4e2"), d); glow.intensity = (grade === 2 ? 1.9 : .75) * (1 + .4 * d); moon.color.set("#86a8e0").lerp(new THREE.Color("#fff0d6"), d); moon.intensity = .55 + .9 * d; near3.day.value = d; renderer.toneMappingExposure = 1.04 + .16 * d; if (Look.wood.pale) renderer.toneMappingExposure *= .8; if (Look.light.warm && Look.light.day === 0) glow.color.set("#9db6e6"); dirty();
}
setInterval(() => daylight(), 6e5);

/* A vague memory: a colour, a kind, a season. */
const TINT = { red: [345, 20], rouge: [345, 20], brown: [18, 42], marron: [18, 42], orange: [18, 45], yellow: [42, 65], jaune: [42, 65], green: [75, 172], vert: [75, 172], verte: [75, 172], blue: [172, 250], bleu: [172, 250], bleue: [172, 250], purple: [250, 325], violet: [250, 325], black: 0, noir: 0, dark: 0, white: 1, blanc: 1, pale: 1 };
const SORTS = { table: "Data", tableau: "Data", spreadsheet: "Data", data: "Data", photo: "Picture", picture: "Picture", image: "Picture", screenshot: "Picture", slide: "Slides", slides: "Slides", presentation: "Slides", code: "Code", program: "Code", programme: "Code", exam: "Exercises and exams", examen: "Exercises and exams", tp: "Exercises and exams", letter: "Administrative", lettre: "Administrative", receipt: "Administrative", recu: "Administrative" };
const SEASON = { winter: [12, 1, 2], hiver: [12, 1, 2], spring: [3, 4, 5], printemps: [3, 4, 5], summer: [6, 7, 8], ete: [6, 7, 8], autumn: [9, 10, 11], fall: [9, 10, 11], automne: [9, 10, 11] }, MONTH = {}; ["january janvier", "february fevrier", "march mars", "april avril", "may mai", "june juin", "july juillet", "august aout", "september septembre", "october octobre", "november novembre", "december decembre"].forEach((m, i) => m.split(" ").forEach(n => { MONTH[n] = [i + 1]; }));
function recall(q) {
  const w = words(q), tint = w.find(x => x in TINT), kind = w.find(x => x in SORTS), time = w.find(x => x in SEASON || x in MONTH && x !== "may" && x !== "march"), y = w.find(x => /^20\d\d$/.test(x)), lately = /last (week|month)|semaine derniere|mois dernier|yesterday|hier/.exec(fold(q)); if (!tint && !time && !lately || w.length > 9) return null;
  const hsv = c => { const n = parseInt(c.slice(1), 16), [r, g, b] = [n >> 16, n >> 8 & 255, n & 255], hi = Math.max(r, g, b), lo = Math.min(r, g, b), u = hi - lo; return [u ? ((hi === r ? (g - b) / u + (g < b ? 6 : 0) : hi === g ? (b - r) / u + 2 : (r - g) / u + 4) * 60) % 360 : 0, hi ? u / hi : 0, hi]; };
  const ok = b => { if (tint) { const [h, s, v] = hsv(b.tone), r = TINT[tint]; if (r === 0 ? v > 80 || s > .45 && v > 60 : r === 1 ? v < 150 || s > .5 : s < .2 || !(r[0] > r[1] ? h >= r[0] || h < r[1] : h >= r[0] && h < r[1])) return false; } if (kind && b.k !== SORTS[kind]) return false; const d = dayOf(b); if (time && !(SEASON[time] || MONTH[time]).includes(+d.slice(5, 7)) || y && time && !d.startsWith(y)) return false; if (lately && Date.now() - Date.parse(d) > (/week|semaine/.test(lately[0]) ? 8 : /month|mois/.test(lately[0]) ? 32 : 2) * 864e5) return false; return true; };
  const rest = plain(q).filter(x => !(x in TINT) && !(x in SORTS) && !(x in SEASON) && !(x in MONTH) && !/^(last|week|month|saw|seen|remember|one|thing|vu|20\d\d|derni|semaine|mois|yesterday|hier|from|in|en|du|cover)/.test(x)); let l = all.filter(ok); if (rest.length) { const n = l.filter(b => rest.some(t => b.bag.some(w => w.startsWith(t)))); if (n.length) l = n; } return l.length ? l.sort((a, b) => dayOf(b) < dayOf(a) ? -1 : 1).slice(0, 12) : null;
}

/* ---------- new files ---------- */
let state = null, sending = "";
function progress() { const t = sending || (state?.busy ? state.total ? `Reading ${state.done} of ${state.total}: ${state.file}` : "New files found" : state?.error || ""); if (!t && window.waitsForPlug?.($("work"), state?.waiting)) return; $("work").textContent = t; $("work").hidden = !t; document.body.classList.toggle("working", !!t); }
async function reload() {
  const old = new Set(all.map(b => b.id)), [a, c] = await Promise.all(["data/library.js", "data/user.js"].map(u => fetch(u, { cache: "no-store" }).then(r => r.text())));
  try { const t = await (await fetch("data/topics.js", { cache: "no-store" })).text(); TOPICS = JSON.parse(t.slice(t.indexOf("=") + 1, -1)); topicModes(); } catch { /* keep the old ones */ }
  try { const t = await (await fetch("data/facts.js", { cache: "no-store" })).text(); window.FACTS = JSON.parse(t.slice(t.indexOf("=") + 1, -1)); } catch { /* keep the old ones */ } LIB = JSON.parse(a.slice(a.indexOf("=") + 1, -1)); const given = name => { const at = c.indexOf(`window.${name}=`) + name.length + 8; return JSON.parse(c.slice(at, c.indexOf(";window.", at))); }; user = given("USER"); window.FIXED = given("FIXED"); fixed(); try { const t = await (await fetch("data/exercises.js", { cache: "no-store" })).text(); window.EXERCISES = JSON.parse(t.slice(t.indexOf("=") + 1, -1)); } catch { /* keep the old ones */ } window.LIBRARY = LIB; window.USER = user; LINKS = null; window.Bench?.update(window.EXERCISES || Bench.data, user);
  const now = new Set(LIB.papers.filter(p => !p.edition_of).map(p => p.id)), fresh = new Set([...now].filter(i => !old.has(i)));
  if (!fresh.size && now.size === old.size) return; const go = () => { if (busy || desk) return setTimeout(go, 400); refresh(fresh); if (fresh.size) { const b = all.find(b => fresh.has(b.id)); const mine = awaited && LIB.papers.find(p => p.file === awaited); if (mine) { awaited = null; const n = all.find(x => x.id === mine.id); say(`“${n.t.slice(0, 60)}” is on the shelf`); setTimeout(() => !busy && !held && !desk && threads(n), still ? 200 : 2600); } else say(fresh.size === 1 ? `${b.t.slice(0, 70)} went to ${b.s}` : `${fresh.size} books arrived`); } }; held ? later = go : go();
}
let shown_ = null, took_ = 0, last_ = 0;      // while many files come in, a large library is not loaded again for each of them
async function poll() { try { const s = await (await fetch("api/state")).json(), go = shown_ != null && s.version !== shown_ && !(s.busy && performance.now() - last_ < Math.max(5000, 30 * took_)); state = s; window.Works?.news(s); window.Home?.news(s); shown_ ??= s.version; if (go) { const t = performance.now(); shown_ = s.version; await reload(); liveShelves(); last_ = performance.now(); took_ = last_ - t; } } catch (e) { if (!(e instanceof TypeError) || /fetch|network|load/i.test(e.message)) state = { busy: false, error: "The library server has stopped. Start it again to add or move books." }; else console.error(e); } progress(); setTimeout(poll, state.busy ? 1500 : document.hidden ? 15000 : 3500); }
async function send(files) {
  let bad = 0; const ok = [...files]; for (const [i, f] of ok.entries()) { sending = `Adding ${i + 1} of ${ok.length}: ${f.name}`; progress(); try { const r = await fetch("api/add", { method: "POST", headers: { "Content-Type": "application/x-papershelf", "X-Name": encodeURIComponent(f.name) }, body: f }); if (!r.ok) bad++; } catch { bad++; } }
  sending = ""; progress(); if (bad) say(`${bad} file${bad > 1 ? "s" : ""} could not be added: empty, temporary or too large.`);
}
if (ADD) { $("add").hidden = false; $("add").onclick = () => $("file").click(); $("file").onchange = e => { send(e.target.files); e.target.value = ""; }; addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) e.preventDefault(); }); addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); send(e.dataTransfer.files); } }); }
addEventListener("keydown", e => { if (e.key === "Escape" && web && !held) return unthread(); if (e.key === "Escape") { if (!$("move").hidden) $("nomove").click();  else if (held && !busy) putBack(); else shrinkList(); } if (e.target.matches("input,select,textarea") || Magic.on) return; if (held && e.key === "ArrowRight") turn(1); if (held && e.key === "ArrowLeft") turn(-1); if (!held && e.key === "ArrowDown") glide(STEP); if (!held && e.key === "ArrowUp") glide(-STEP); });

/* ---------- looking around ---------- */
const cam = { y: 0 }; let parallax = 1, mx = 0, my = 0, px = 0, py = 0, speed = 0, drag = null, over = null;
const glide = d => motion.to(cam, { y: THREE.MathUtils.clamp(cam.y - d, camMin, camMax), duration: .5, ease: "power2.out" });
const ray = new THREE.Raycaster(), pt = new THREE.Vector2();
const pick = e => { pt.set(e.clientX / innerWidth * 2 - 1, 1 - e.clientY / innerHeight * 2); ray.setFromCamera(pt, camera); const hit = ray.intersectObjects(shelfBooks.filter(m => m.visible), false); return (hit.find(h => h.object.userData.book === over) || hit[0])?.object.userData.book || null; };      // the book already leaning out stays chosen
function hover(b, e) {
  if (b !== over) { if (over && !leaning.includes(over)) lean(over, false); over = b; if (b && !busy && !leaning.includes(b)) lean(b, true); $("scene").style.cursor = b ? "pointer" : ""; }
  $("tip").style.opacity = b && e ? 1 : 0; if (b && e) { $("tip").textContent = b.a ? `${b.t}, ${b.a}` : b.made ? `${b.t} (${b.what})` : b.t; $("tip").style.left = Math.min(e.clientX + 16, innerWidth - 270) + "px"; $("tip").style.top = Math.max(60, e.clientY - 50) + "px"; }
}
const el = $("scene");
el.addEventListener("pointerdown", e => { el.setPointerCapture(e.pointerId); motion.killTweensOf(cam); drag = { x: e.clientX, y: e.clientY, cy: cam.y, far: 0, t: performance.now(), last: e.clientY, b: held || busy ? null : pick(e) }; speed = 0; });
el.addEventListener("pointermove", e => {
  mx = e.clientX / innerWidth * 2 - 1; my = e.clientY / innerHeight * 2 - 1;
  if (drag) { drag.far = Math.max(drag.far, Math.hypot(e.clientX - drag.x, e.clientY - drag.y)); if (!held && (drag.b && performance.now() - drag.t < 450 ? Math.abs(e.clientY - drag.y) > 28 : drag.far > 8)) { drag.b = null; const k = 2 * camZ * TAN / innerHeight; cam.y = THREE.MathUtils.clamp(drag.cy + (e.clientY - drag.y) * k, camMin, camMax); speed = (e.clientY - drag.last) * k; drag.last = e.clientY; hover(null); } }
  else if (e.pointerType === "mouse" && !held && !busy) hover(pick(e), e);
});
el.addEventListener("pointerup", e => { const d = drag; drag = null; if (!d || !d.b && d.far > 8) return; if (held) { if (!busy && held.rig) { const x = e.clientX / innerWidth; if (x > .62) turn(1); else if (x < .3 && held.page > 1) turn(-1); else if (e.clientY < innerHeight * .12 || e.clientY > innerHeight * .92) putBack(); else $("zoom").click(); } return; } const b = d.b || pick(e); if (b && !busy) { leaning.forEach(q => lean(q, false)); leaning = []; fetchBook(b); } });
/* If the book cannot be shown in 3D for any reason, its pages still open. */
function fetchBook(b) {
  const flat = () => { location.href = `list.html#/read/${b.id}/1`; }, late = setTimeout(() => { if (held?.b === b && !held.rig) flat(); }, 12000);
  bring(b).catch(e => { console.error(e); flat(); }).finally(() => clearTimeout(late));
}
el.addEventListener("pointerleave", () => hover(null));
el.addEventListener("wheel", e => { if (!held) { motion.killTweensOf(cam); cam.y = THREE.MathUtils.clamp(cam.y - e.deltaY * .006, camMin, camMax); } }, { passive: true });

function frameCamera() { camera.position.set(px * parallax, cam.y + py * parallax, camZ); camera.updateMatrixWorld(); }
function resize(force) {
  const w = innerWidth, h = innerHeight; renderer.setPixelRatio(ratio()); renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  const nw = w / h > 1.35 ? 11.5 : w / h > .8 ? 8 : 5.1, changed = nw !== W || !places.size || force === true; W = nw; camZ = (W + (W > 6 ? 1.3 : .75)) / (2 * TAN * camera.aspect) + .3;
  if (changed) { rowsN = Math.max(...(rooms.length > 1 ? [mode] : modesNow()).map(m => arrange(m).rows)); const a = arrange(mode); places = a.out; buildRoom(); setPlates(a.signs, true); placeCandle(a.free, true); books.forEach(b => b !== held?.b && settle(b)); }
  const half = (camZ - .3) * TAN; camMax = TOP + 1.25 - half + (innerWidth <= 900 && rooms.length > 1 ? 100 * camZ * TAN / innerHeight : 0); camMin = rowY(rowsN - 1) - 1.1 + half - half * .28; if (camMin > camMax) camMin = camMax = (camMin + camMax) / 2;
  if (changed && force !== true) cam.y = camMax; cam.y = THREE.MathUtils.clamp(cam.y, camMin, camMax); if (held?.rig && !busy) { frameCamera(); held.rig.position.copy(pose(held.b, true)); } dirty();
}
let shadowDue = true, awake = 0; const dirty = () => { shadowDue = true; };
/* ---------- light on the graphics chip ----------
   When nothing moves, nothing is drawn and the chip rests. */
let moving = false, stopped = 0, drawn = 0, clock = 0, frames = 0, slow = [];
const ratio = () => Math.min(devicePixelRatio, innerWidth < 700 ? 2 : GRADES[grade].sharp) * pinch;      // the same when books move and when they stand, so nothing blurs
let pinch = learned.pinch || 1; const plain3d = new WeakMap();
/* Light for the lightest shelves: worked out for each corner, with the dark of the shelf above and behind. */
const near3 = { lampAt: { value: V(0, 0, 0) }, day: { value: 0 }, warm: { value: V(1, .79, .58) }, more: { value: 1 }, step: { value: STEP } };
function plainly(s) {
  Object.assign(s.uniforms, near3);
  s.vertexShader = `varying vec2 vP; varying vec3 vLit; uniform mat3 mapTransform; uniform vec3 lampAt, warm; uniform float day, step, more;
void main() {
  vec4 w = modelMatrix * vec4(position, 1.); vec3 n = normalize(mat3(modelMatrix) * normal), l = lampAt - w.xyz; float far = length(l); l /= far;
  float cone = smoothstep(.62, .97, dot(l, normalize(lampAt - vec3(.4, lampAt.y - 4.7, -.6)))), out1 = smoothstep(.05, .9, w.z), up = fract(w.y / step + .002);
  float shade = mix(mix(.2, 1., smoothstep(-2.3, .05, w.z)) * (1. - .42 * smoothstep(.45, .95, up)), 1., out1);
  vLit = (mix(vec3(.17, .1, .07), vec3(.62, .5, .38), n.y * .5 + .5) * (.8 + .5 * day) + warm * 2.25 * max(dot(n, l), 0.) * cone * min(1.15, pow(9.5 / far, 1.7)) * mix(1., .55, smoothstep(1.5, 5., w.z))) * shade * more;
  vP = vec2(0.);
#ifdef USE_MAP
  vP = (mapTransform * vec3(uv, 1.)).xy;
#endif
  gl_Position = projectionMatrix * viewMatrix * w;
}`;
  s.fragmentShader = `varying vec2 vP; varying vec3 vLit; uniform vec3 diffuse, emissive; uniform float opacity;
#ifdef USE_MAP
uniform sampler2D map;
#endif
void main() {
  vec4 c = vec4(diffuse, opacity);
#ifdef USE_MAP
  c *= texture2D(map, vP, -.9);
#endif
  gl_FragColor = vec4(sqrt(min(c.rgb * vLit, .8 + .2 * c.rgb * vLit) + emissive * .12), c.a);
}`;
}
const PLAIN = () => "plain", RICH = THREE.Material.prototype.customProgramCacheKey;
function suit() {
  scene.traverse(o => { for (const m of [o.material].flat()) { if (!m?.isMeshStandardMaterial) continue; let k = plain3d.get(m); if (!k) plain3d.set(m, k = { metalness: m.metalness, roughness: m.roughness, metalnessMap: m.metalnessMap, roughnessMap: m.roughnessMap, bumpMap: m.bumpMap, at: 0 }); if (k.at === grade) continue;
    k.at = grade; m.bumpMap = grade ? null : k.bumpMap; m.onBeforeCompile = grade === 3 ? plainly : THREE.Material.prototype.onBeforeCompile; m.customProgramCacheKey = grade === 3 ? PLAIN : RICH; if (grade >= 2) { m.metalness = 0; m.roughness = 1; m.metalnessMap = m.roughnessMap = null; } else { m.metalness = k.metalness; m.roughness = k.roughness; m.metalnessMap = k.metalnessMap; m.roughnessMap = k.roughnessMap; } m.needsUpdate = true; } });
}
function setGrade(n, save) {
  grade = n; const t = n ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap; if (renderer.shadowMap.type !== t) { renderer.shadowMap.type = t; scene.traverse(o => [o.material].flat().forEach(m => { if (m) m.needsUpdate = true; })); }
  scene.environment = n >= 2 ? null : reflection; moon.visible = candleLight.visible = n < 2; lamp.visible = glow.visible = reading.visible = motes.visible = n < 3; daylight();
  if (renderer.shadowMap.enabled !== n < 3) { renderer.shadowMap.enabled = n < 3; scene.traverse(o => [o.material].flat().forEach(m => { if (m) m.needsUpdate = true; })); }
  scene.traverse(o => [o.material].flat().forEach(m => { const t = m?.map; if (t && t !== spark && t.anisotropy !== (n === 3 ? 1 : 8)) { near(t); t.needsUpdate = true; } })); if (lamp.shadow.mapSize.x !== GRADES[n].map) { lamp.shadow.mapSize.setScalar(GRADES[n].map); lamp.shadow.map?.dispose(); lamp.shadow.map = null; }
  suit(); renderer.setPixelRatio(ratio()); slow = []; frames = 0; dirty(); if (save) { learned.grade = n; try { localStorage.setItem("papershelf-grade", JSON.stringify(learned)); } catch { /* not kept */ } }
}
/* Too slow for a while: one step lighter, and remember it for this computer. */
function judge(ms) {
  if (wish !== "auto" || ++frames < 12 || ms > 400) return; slow.push(ms); if (slow.length < 36) return;
  const m = [...slow].sort((a, b) => a - b)[18]; slow = []; if (grade < 3) { if (m > 23) setGrade(grade + 1, true); } else if (m > 60 && pinch > .85) { pinch = .8; learned.pinch = pinch; setGrade(3, true); }
}
/* What this computer can do, measured once with the real shelves, and again after two weeks: it may have become quicker. */
function trial() {
  const keep = () => { try { localStorage.setItem("papershelf-grade", JSON.stringify(learned)); } catch { /* not kept */ } }; if (wish === "auto") keep();
  if (wish !== "auto" || learned.tried && (!learned.grade || /swiftshader|llvmpipe|softpipe|basic render|software/i.test(learned.chip) || Date.now() - learned.tried < 12096e5)) return;
  const gl = renderer.getContext(), px = new Uint8Array(4), cost = g => { setGrade(g); suit(); const all = []; for (let i = 0; i < 6; i++) { const t = performance.now(); renderer.shadowMap.needsUpdate = true; renderer.render(scene, camera); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); all.push(performance.now() - t); } return all.slice(2).sort((a, b) => a - b)[1]; };
  let g = 0; pinch = learned.pinch = 1; const ms = []; while (g < 3 && ms.push(cost(g)) && ms[g] > 11) g++; learned.tried = Date.now(); learned.ms = ms.map(Math.round); setGrade(g, true);
  if ((g === 3) !== keeps && !sessionStorage.getItem("papershelf-regrade")) { sessionStorage.setItem("papershelf-regrade", "1"); location.reload(); }      // the lightest shelves need a picture that stays
}
/* ---------- only what moved is drawn again ---------- */
const stood = new Map(), corner = V(0, 0, 0), BOX = new THREE.Box3(); let view3 = "", veil3 = -1, inside3 = false;
function area(box, matrix) {
  let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9; const w = innerWidth / 2, h = innerHeight / 2;
  for (let i = 0; i < 8; i++) { corner.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z); if (matrix) corner.applyMatrix4(matrix); corner.applyMatrix4(camera.matrixWorldInverse); if (corner.z > -.2) return [0, 0, w * 2, h * 2]; corner.applyMatrix4(camera.projectionMatrix); const x = (corner.x + 1) * w, y = (corner.y + 1) * h; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  return [x0 - 3, y0 - 3, x1 + 3, y1 + 3];
}
/* How far the turning cover and the bending leaves of an open book come towards us. */
function tall(g, b) { let z = Math.abs(Math.sin(g.userData.front.rotation.y)) * b.d + b.w; for (const f of g.children) if (f.userData.bend && f.visible) { const p = f.children[0].geometry.attributes.position; for (let i = 0; i < p.count; i++) z = Math.max(z, f.position.z + p.getZ(i)); } return z + .1; }
/* The part of the window that is not as it was: [x0, y0, x1, y1] from the lower left corner, null for nothing, "all" for everything. */
function changed(force) {
  const view = `${camera.position.x},${camera.position.y},${camera.position.z},${innerWidth},${innerHeight},${renderer.getPixelRatio()}`, inside = !!(desk || web || held?.pop), veilNow = veil.visible ? Math.round(veil.material.opacity / .185) : 0;
  let all = force || view !== view3 || inside || inside3 || veilNow !== veil3, r = null; view3 = view; inside3 = inside; veil3 = veilNow;
  const add = a => { if (a) r = r ? [Math.min(r[0], a[0]), Math.min(r[1], a[1]), Math.max(r[2], a[2]), Math.max(r[3], a[3])] : [...a]; }, here = new Set(scene.children);
  for (const [o, s] of stood) if (!here.has(o)) { add(s.r); stood.delete(o); }
  for (const o of scene.children) {
    if (o.isLight || o === hall || o === veil || o === motes || o === trail || o === lamp.target || o === moon.target) continue;
    const p = o.position, q = o.quaternion, k = o.scale, s = stood.get(o), mine = [o.visible, p.x, p.y, p.z, q.x, q.y, q.z, q.w, k.x], live = o === held?.rig;
    if (s && !live && !(held && o === held.b.mesh && busy) && s.mine.every((v, i) => v === mine[i])) continue;
    let a = null; if (o.visible) { o.updateMatrixWorld(); if (live) { const b = held.b; BOX.min.set(-b.d - .2, -b.h * .56, -b.w); BOX.max.set(b.d + .2, b.h * .56, tall(o, b)); a = area(BOX, o.matrixWorld); } else if (o.geometry) { if (!o.geometry.boundingBox) o.geometry.computeBoundingBox(); a = area(o.geometry.boundingBox, o.matrixWorld); } else a = area(BOX.setFromObject(o)); }
    add(s?.r); add(a); stood.set(o, { mine, r: a });
  }
  let any = false; BOX.makeEmpty(); for (const s of live) if (s.life > 0) { BOX.expandByPoint(s.p); any = true; } const dust = any ? area(BOX.expandByScalar(.12)) : null; add(stood.dust); add(dust); stood.dust = dust;
  return all ? "all" : r;
}
function paint(force) {
  const r = changed(force); if (!r) return false; const o = veil.material.opacity, v = veil.visible; veil.material.opacity = veil3 * .185; veil.visible = v && veil3 > 0;
  if (r === "all" || !keeps) renderer.render(scene, camera);
  else { const x = Math.max(0, Math.floor(r[0])), y = Math.max(0, Math.floor(r[1])), w = Math.min(innerWidth, Math.ceil(r[2])) - x, h = Math.min(innerHeight, Math.ceil(r[3])) - y; if (w > 0 && h > 0) { renderer.setScissorTest(true); renderer.setScissor(x, y, w, h); renderer.render(scene, camera); renderer.setScissorTest(false); } }
  veil.material.opacity = o; veil.visible = v; return r === "all";
}
["pointerdown", "wheel", "keydown", "submit", "click"].forEach(e => addEventListener(e, () => { awake = performance.now() + 350; }, { capture: true, passive: true }));
let before = performance.now();
function tick(now) {
  const act = busy > 0 || shadowDue || !!drag || Math.abs(speed) > .001 || now < awake || motion.active > 0 || live.some(s => s.life > 0);
  if (act) stopped = now;
  const rest = !act && now - stopped > 240;
  if (rest && !moving && (grade === 3 || now - drawn < (grade ? 5000 : 30))) return;       // nothing changed
  if (grade || !rest) suit();       // a book, a plate or a page that came since the last picture
  if (moving === rest) { moving = !rest; if (rest && grade < 3) shadowDue = true; }
  if (act && before && now - drawn < 400 && (grade < 3 || whole)) judge(now - before);
  const dt = Math.min(.05, (now - before) / 1000); before = drawn = now; if (!grade) clock = now; else if (!rest) clock += dt * 1000; const real = now; now = clock;
  if (!drag && Math.abs(speed) > .001) { cam.y = THREE.MathUtils.clamp(cam.y + speed, camMin, camMax); speed *= .93; }
  if (!held) parallax = Math.min(1, parallax + dt); px += ((grade ? 0 : mx) * .35 - px) * .05; py += (-(grade ? 0 : my) * .15 - py) * .05; frameCamera();
  const ly = cam.y; if (Math.abs(lamp.position.y - (ly + 4.2)) > .02) shadowDue = true;
  lamp.position.set(-W * .24, ly + 4.2, 8.2); lamp.target.position.set(.4, ly - .5, -.6); moon.position.set(-9, ly + 3, 6); moon.target.position.set(0, ly, 0);
  if (grade === 3) { near3.lampAt.value.copy(lamp.position); flame.scale.set(1.45, 1.6, 1); }
  lamp.intensity = 330 * (still ? 1 : 1 + Math.sin(now * .0021) * .02 + Math.sin(now * .0137) * .012) * (camZ / 13) ** 1.1;
  const fl = still || grade === 3 ? 1 : 1 + Math.sin(now * .011) * .05 + Math.sin(now * .027) * .04; flame.scale.set(1.45 * fl, 1.6 * fl, 1); candleLight.intensity = 9 * fl;
  if (grade < 3 && (shadowDue || busy)) { const g = GRADES[grade]; if (rest || g.shadow === 1 || !(++beat % g.shadow)) { renderer.shadowMap.needsUpdate = true; shadowDue = false; } }
  const mp = motes.geometry.attributes, half = camZ * TAN * 1.1; if (grade < 3) moteData.forEach((m, i) => { const t = still ? 0 : now * .00004; mp.position.setXYZ(i, ((m[0] + t * (.5 + m[2]) + Math.sin(now * .0003 + m[3]) * .01) % 1 - .5) * W * 1.3, ly + ((m[1] + t * .6) % 1 - .5) * half * 2, .6 + m[2] * 3.6); const q = .22 + .2 * Math.sin(now * .001 + m[3]); mp.color.setXYZ(i, q, q * .8, q * .5); }); mp.position.needsUpdate = mp.color.needsUpdate = true;
  const tp = trail.geometry.attributes; live.forEach((s, i) => { if (s.life <= 0) { tp.position.setX(i, 999); return; } s.life -= dt; s.v.multiplyScalar(.985); s.v.y -= .35 * dt; s.p.addScaledVector(s.v, dt); const q = Math.max(0, s.life / s.max) * (.6 + .4 * Math.random()); tp.position.setXYZ(i, s.p.x, s.p.y, s.p.z); tp.color.setXYZ(i, q, q * .85, q * .6); }); tp.position.needsUpdate = tp.color.needsUpdate = true;
  if (grade < 3) return renderer.render(scene, camera);
  const due = shadowDue; shadowDue = false; whole = paint(due);
}
let beat = 0, whole = false;
$("gfx").value = wish; $("gfx").onchange = e => { wish = e.target.value; try { localStorage.setItem("papershelf-graphics", wish); if (wish === "auto") localStorage.removeItem("papershelf-grade"); sessionStorage.removeItem("papershelf-regrade"); } catch { /* not kept */ } pinch = 1; learned.pinch = 1; if (wish === "auto" || wish === "3" !== keeps) return location.reload(); setGrade(+wish); say({ auto: "The shelves now choose by themselves", 0: "Rich: shadows, reflections and full sharpness", 1: "Balanced: lighter while the books move", 2: "Light: simple shadows", 3: "Lightest: for a computer without a graphics chip" }[wish]); };
if (grade) setGrade(grade);
addEventListener("resize", () => resize()); document.querySelector("h1").textContent = document.title = LIB.name || "Papershelf"; showSort(); makeRooms(); showRooms(); bindRoom(); resize(); frameCamera(); trial(); renderer.compile(scene, camera); renderer.setAnimationLoop(tick);
document.addEventListener("visibilitychange", () => renderer.setAnimationLoop(document.hidden ? null : tick));
daylight(); if (/^#sorting/.test(location.hash)) setTimeout(() => sorting(/record/.test(location.hash)), 1500); if (/^#past/.test(location.hash)) setTimeout(past, 1500); if (/^#at=/.test(location.hash)) { const o = new URLSearchParams(location.hash.slice(1)), b = all.find(b => b.id === o.get("at")); if (b) { const calm = f => busy ? setTimeout(calm, 250, f) : f(); setTimeout(calm, 1200, () => { if (MODES[o.get("by")] && o.get("by") !== mode) setMode(o.get("by")); setTimeout(calm, 400, async () => { if (roomOf(b) !== room) await visit(b); if (books.includes(b)) { motion.to(cam, { y: THREE.MathUtils.clamp(spot(b).y + 1.2, camMin, camMax), duration: .8, ease: "power2.inOut" }); lean(b, true); leaning = [b]; } }); }); } } say(all.length ? "" : ADD ? "The shelves are empty. Press Add files, or drop files here." : "The shelves are empty."); if (SAVE) { poll(); liveShelves(); }
$("wait").style.opacity = 0; setTimeout(() => $("wait").remove(), 900);
window.library = { scene, camera, threads, popUp, foldPop, sorting, past, recall, daylight, get wicks() { return wicks; }, get web() { return web; }, get desk() { return desk; }, motion, tick, search, bring, ask, setMode, enter, putBack, turn, move, cam, get books() { return books; }, get all() { return all; }, get rooms() { return rooms; }, get room() { return room; }, get busy() { return busy; }, get grade() { return grade; }, get learned() { return learned; }, paint, changed, setGrade, get moving() { return moving; }, get held() { return held; }, renderer };
