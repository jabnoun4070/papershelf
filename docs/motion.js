/* Motion for the shelves: numbers that glide to other numbers, alone or in order on a timeline. Written for Papershelf, MIT. */
const pow = n => ({in: p => p ** n, out: p => 1 - (1 - p) ** n, inOut: p => p < .5 ? (2 * p) ** n / 2 : 1 - (2 - 2 * p) ** n / 2});
const EASE = {power1: pow(2), power2: pow(3), power3: pow(4), sine: {in: p => 1 - Math.cos(p * Math.PI / 2), out: p => Math.sin(p * Math.PI / 2), inOut: p => (1 - Math.cos(p * Math.PI)) / 2}};
const curve = name => {
  if (name === "none") return p => p; const m = /^(\w+)\.(\w+)(?:\(([\d.]+)\))?$/.exec(name || "power1.out"); if (m[1] !== "back") return EASE[m[1]][m[2]];
  const s = +(m[3] || 1.70158); return p => { const q = p - 1; return p ? q * q * ((s + 1) * q + s) + 1 : 0; };
};
const OWN = new Set(["duration", "delay", "ease", "repeat", "onStart", "onUpdate", "onComplete", "onCompleteParams"]);

class Motion {
  constructor(o = {}) { this.o = o; this.at = 0; this.now = 0; this.done = this.dead = this.begun = false; this.waits = []; }
  get end() { return this.at + (this.o.delay || 0) + this.length; }
  /* Awaited like a promise. It answers with nothing, since a motion that answered with itself would be awaited for ever. */
  then(ok) { return new Promise(r => this.done || this.dead ? r() : this.waits.push(r)).then(() => ok?.()); }
  time() { return Math.max(0, this.now); }
  kill() { this.dead = true; this.waits.splice(0).forEach(f => f()); return this; }
  run(t) {                                /* t: seconds since its place on the timeline above it */
    if (this.dead || this.done) return; this.now = t - (this.o.delay || 0); if (this.now < 0) return;
    if (!this.begun) { this.begun = true; this.start?.(); this.o.onStart?.(); }
    let over = this.o.repeat !== -1 && this.now >= this.length; this.draw(over); if (this.dead) return; over &&= this.now >= this.length; this.o.onUpdate?.();
    if (over && !this.dead) { this.done = true; this.o.onComplete?.(...(this.o.onCompleteParams || [])); this.waits.splice(0).forEach(f => f()); }
  }
}
class Tween extends Motion {
  constructor(what, o) { super(o); this.what = [what].flat(); this.length = o.duration ?? .5; this.ease = curve(o.ease); }
  start() { this.steps = this.what.flatMap(w => Object.keys(this.o).filter(k => !OWN.has(k)).map(k => { const v = this.o[k], a = w[k], m = typeof v === "string" && /^([+-])=(.+)$/.exec(v); return [w, k, a, m ? a + (m[1] === "+" ? 1 : -1) * m[2] : +v]; })); }
  draw(over) { const n = this.length ? this.now / this.length : 1, p = over ? 1 : this.ease(this.o.repeat === -1 ? n % 1 : Math.min(1, n)); for (const [w, k, a, b] of this.steps) w[k] = p === 1 ? b : a + (b - a) * p; }
}
class Timeline extends Motion {
  constructor(o) { super(o); this.kids = []; }
  get length() { return this.kids.reduce((n, k) => Math.max(n, k.end), 0); }
  put(k, at) {
    const last = this.kids[this.kids.length - 1], m = typeof at === "string" && /^([+-])=(.+)$/.exec(at); k.at = at === "<" ? (last ? last.at + (last.o.delay || 0) : 0) : m ? Math.max(0, this.length + (m[1] === "+" ? 1 : -1) * m[2]) : at ?? this.length;
    this.kids.push(k); if (this.done) { this.done = false; awake(this); } return this;
  }
  to(what, o, at) { return this.put(new Tween(what, o), at); }
  call(f, args, at) { return this.put(new Tween({}, {duration: 0, onComplete: f, onCompleteParams: args}), at); }
  draw() { for (const k of [...this.kids].sort((a, b) => a.at - b.at)) if (!this.dead) k.run(this.now - k.at); }
  kill() { this.kids.forEach(k => k.kill()); return super.kill(); }
}

/* One clock for all of them. After a pause of the computer it goes on from where it stood, instead of jumping to the end. */
const all = new Set(); let clock = 0, before = 0, due = 0;
function awake(m) { m.at = clock - (m.done ? m.now : 0); all.add(m); if (!due) { before = performance.now(); due = requestAnimationFrame(beat); } return m; }
function beat(t) {
  due = requestAnimationFrame(beat); const d = Math.max(0, t - before); before = t; clock += (d > 500 ? 33 : d) / 1000;
  for (const m of [...all]) { m.run(clock - m.at); if (m.done || m.dead) all.delete(m); }
  if (!all.size) { cancelAnimationFrame(due); due = 0; }
}
export const motion = {
  to: (what, o) => awake(new Tween(what, o)), timeline: o => awake(new Timeline(o)), delayedCall: (s, f, args) => awake(new Tween({}, {duration: 0, delay: s, onComplete: f, onCompleteParams: args})),
  killTweensOf(what) { const of = new Set([what].flat()), look = l => { for (const m of l) if (m.kids) look(m.kids); else if (!m.done && m.what.some(w => of.has(w))) { if (m.what.length > 1) { m.what = m.what.filter(w => !of.has(w)); m.steps &&= m.steps.filter(s => !of.has(s[0])); if (m.what.length) continue; } m.kill(); } }; look(all); },
  get active() { return all.size; },
};
