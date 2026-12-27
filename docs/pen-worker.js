/* The English checker (Harper) in a thread of its own, so that writing stays smooth. */
import {LocalLinter, createBinaryModuleFromUrl, Dialect} from "./pen/en/index.js";
let linter, now = "", second;
const fresh = () => new LocalLinter({binary: createBinaryModuleFromUrl(new URL("pen/en/harper_wasm_slim_bg.wasm", self.location.href).href, "slim")});
/* When no country was chosen, a word is only unknown if neither America nor Britain knows it. */
const both = async (t, l, words) => { if (!l.some(x => x.type === "Spelling")) return l; if (!second) { second = fresh(); await second.setup(); await second.setDialect(Dialect.British); } await second.clearWords(); if (words.length) await second.importWords(words); const o = new Set((await second.lint(t, {language: "plaintext"})).filter(x => x.lint_kind() === "Spelling").map(x => x.span().start)); return l.filter(x => x.type !== "Spelling" && x.type !== "Regionalism" || o.has(x.a)); };
const ready = async (dialect, words) => {
  const want = dialect + words.length; if (linter && want === now) return;
  linter ||= fresh();
  await linter.setup(); await linter.setDialect(dialect === "british" ? Dialect.British : Dialect.American); await linter.clearWords(); if (words.length) await linter.importWords(words); now = want;
};
self.onmessage = async ({data: {id, texts, dialect, words}}) => {
  try {
    await ready(dialect, words); const out = [];
    for (const t of texts) { const l = (await linter.lint(t, {language: "plaintext"})).map(l => { const s = l.span(), p = l.get_problem_text(); return {a: s.start, b: s.end, give: l.suggestions().map(x => x.kind() === 1 ? "" : x.kind() === 2 ? p + x.get_replacement_text() : x.get_replacement_text()), type: l.lint_kind(), say: l.message().replace(/`([^`]*)`/g, "“$1”")}; }); out.push(dialect === "any" ? await both(t, l, words) : l); }
    self.postMessage({id, out});
  } catch (e) { self.postMessage({id, bad: String(e)}); }
};
