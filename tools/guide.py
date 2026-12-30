"""The guide of both programs out of its cards: python tools/guide.py ../flowcraft [--words]
Writes papershelf/web/guide/cards.json (what Warqa knows and the help shows) and guide.pdf, with pictures taken from the running programs, and puts the PDF into FlowCraft too.
--words writes only cards.json. The pictures need Chrome and playwright. All documents in them are invented here."""
import base64
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAPTERS = ["Begin", "Find and read", "Files", "Make and change", "Days and mail", "Research and code", "Set up", "Draw", "Pictures", "Workshop", "The two together"]
ORDER = "start-the-library ask-warqa find-anything find-and-describe-pictures put-a-folder-in-order quick-tasks rebuild-a-page check-beside-the-photo open-at-the-writing-desk write-and-correct write-a-letter make-an-exam draw-an-exam-figure mail-and-dates address-book research run-code give-warqa-a-mind keep-it-safe draw-a-diagram diagram-from-words work-on-a-photo poster-and-slides make-a-stencil put-in-a-drawing take-a-figure-of-a-book open-a-photographed-page recipe-exam recipe-figure recipe-mirror".split()
INTRO = """<h2>Two programs that know each other</h2>
<p><b>Papershelf</b> is a library for all your documents. It reads the folders you name, finds what stands in them, and helps to write, correct and print. Its helper is called <b>Warqa</b>.</p>
<p><b>FlowCraft</b> is a drawing table: diagrams, exam figures, photos, posters and stencils.</p>
<p>Each works alone. When both are on one computer, a figure of a book opens in FlowCraft, a drawing stands in a text of Papershelf and renews itself, and FlowCraft draws the exam figures of the exercise sheets. Both are free, need no account, and keep everything on your computer.</p>
<h2>The first ten minutes</h2><ol><li>Install Papershelf and open it. Name one folder with documents, better a small one at first.</li><li>Install FlowCraft and open it once, so that the two see each other.</li><li>In Papershelf, press on Warqa and ask her for something that stands in one of your files.</li><li>Open <b>Writing</b>, then <b>Draw an exam figure</b>, and press one of the examples.</li><li>Open <b>Is everything ready?</b> in the settings. It says what is missing, and why you may not need it.</li></ol>
<h2>How to read this guide</h2><p>Each page is one thing you can do. <b>Bold words</b> are the words on the screen. The numbers in red on a picture are the places to press. Under each title stands a short version in French and Arabic. You can also ask Warqa: <i>How do I …</i></p>"""
END = """<h2>When something does not work</h2><table><tr><td>A part is missing or stopped</td><td><b>Is everything ready?</b> in the settings of Papershelf tests every part and says what to do.</td></tr><tr><td>The shelves are slow</td><td><b>Performance</b> in the settings. The plain pages do everything the shelves do.</td></tr><tr><td>Papershelf does not see FlowCraft</td><td>Open FlowCraft once, then the page of FlowCraft in Papershelf, and press <b>Look again</b>.</td></tr><tr><td>Warqa answers strangely</td><td>Look at the pages under her answer. A larger mind helps: <b>Minds for Warqa</b>.</td></tr><tr><td>Windows warns about the installer</td><td>The programs are not signed, because a signature costs money every year. Take them only from the pages of their author on GitHub.</td></tr><tr><td>Something is gone</td><td>Files, then History, takes back what Papershelf moved. Deleted files are in the recycle bin. <b>Safety and updates</b> has a copy of your notes for every day.</td></tr></table>
<h2>What leaves the computer</h2><p>Nothing by itself. Only what you connect: a mind of a service gets your question and the pages it needs, a search in Research gets your words, and mail is fetched from your own account. Keys and passwords are typed only in the programs, never in a chat.</p>"""


def read(f: Path) -> dict:
    t = f.read_text(encoding="utf-8")
    top, body = t[4:].split("\n---\n", 1)
    d = dict(x.split(": ", 1) if ": " in x else (x.rstrip(": "), "") for x in top.splitlines())
    parts = {k: v.strip() for k, v in re.findall(r"\*\*(What|When|Steps|Example|Good to know|Limits)\.\*\*\s*(.*?)(?=\n\*\*(?:What|When|Steps|Example|Good to know|Limits)\.\*\*|\Z)", body, re.S)}
    d["parts"] = {**parts, "Steps": [s.strip() for s in re.split(r"(?m)^\d+\. ", parts["Steps"]) if s.strip()]}
    return {"id": f.stem, **d}


def cards(other: Path) -> list[dict]:
    got = {}
    for root in (ROOT, other):
        for f in sorted((root / "guide/cards").glob("*.md")):
            if f.name != "README.md":
                c = read(f)
                got.setdefault(c["id"], c)                       # the exam figure has a card in both: Papershelf's is the longer way
    return sorted(got.values(), key=lambda c: (CHAPTERS.index(c["chapter"]), ORDER.index(c["id"]) if c["id"] in ORDER else 99))


MARK = """names=>{const at=(n,all)=>{const L=[...document.querySelectorAll('button,a,select,textarea,input,label,summary,[role=button]')].filter(e=>{const r=e.getBoundingClientRect();return r.width>4&&r.height>4&&(all||r.bottom>0&&r.top<innerHeight&&r.right>0&&r.left<innerWidth)});const w=e=>(e.innerText||e.placeholder||e.getAttribute('aria-label')||'').trim();return L.find(e=>w(e)===n)||L.find(e=>(e.getAttribute('aria-label')||'').trim()===n)||L.find(e=>w(e).startsWith(n))};
const host=document.querySelector('dialog[open]')||document.body;const far=names.find(n=>!/^[#.]/.test(n)&&!at(n)&&at(n,1));if(far)at(far,1).scrollIntoView({block:'center'});let miss=[];names.forEach((n,i)=>{const e=n.startsWith('#')||n.startsWith('.')?document.querySelector(n):at(n);if(!e){miss.push(n);return}const r=e.getBoundingClientRect(),d=document.createElement('div');d.textContent=i+1;d.className='gmark';d.style.cssText=`position:fixed;left:${Math.max(2,r.left-13)}px;top:${Math.max(2,r.top-13)}px;width:26px;height:26px;border-radius:50%;background:#D3222A;color:#fff;font:700 15px/26px sans-serif;text-align:center;z-index:2147483647;box-shadow:0 0 0 2px #fff`;host.append(d);const o=document.createElement('div');o.className='gmark';o.style.cssText=`position:fixed;left:${r.left-3}px;top:${r.top-3}px;width:${r.width+6}px;height:${r.height+6}px;border:2.5px solid #D3222A;border-radius:9px;z-index:2147483646;pointer-events:none`;host.append(o)});return miss}"""
DOCS = {"Course on circuits": "Ohm's law. The voltage across a resistor is the product of its resistance and the current. In series the resistances add up. In parallel their inverses add up.", "Automata, chapter 2": "A finite automaton has states, transitions and an alphabet. A word is accepted when the way ends in a final state.", "Letter to the director": "Subject: request for two days off, 12 May 2027 and 13 May 2027. Yours sincerely, Salma Example.", "Electricity bill March": "Invoice number 20817. Amount due 84.500 TND before 15 April 2027.", "Trees and heaps": "A search tree keeps smaller keys on the left. An AVL tree is balanced after each insertion.", "Minutes of the meeting": "Present: Salma, Karim, Ines. The exams take place from 7 June 2027 to 12 June 2027.", "Sorting in Python": "Quicksort chooses a pivot and sorts both sides. Its mean cost is n log n.", "Notes on optics": "Light is refracted when it passes from air into glass. The index of glass is about 1.5."}


def pictures(other: Path) -> dict:
    from playwright.sync_api import sync_playwright
    T, out, P, F = Path(tempfile.mkdtemp()), {}, "8981", "8982"
    env = {**os.environ, "HOME": str(T / "h"), "LOCALAPPDATA": str(T / "l"), "PAPERSHELF_MODELS": str(T / "m"), "PYTHONPATH": str(ROOT)}
    for d in ("h", "l", "m", "Documents of Salma"):
        (T / d).mkdir()
    for k, v in DOCS.items():
        (T / "Documents of Salma" / f"{k}.txt").write_text(f"{k}\n\n{v}\n\n" + v, encoding="utf-8")
    subprocess.run([sys.executable, "-m", "papershelf", "build", str(T / "Documents of Salma"), "-o", str(T / "lib")], env=env, check=True, stdout=subprocess.DEVNULL)
    os.environ.update(HOME=env["HOME"], LOCALAPPDATA=env["LOCALAPPDATA"], PAPERSHELF_MODELS=env["PAPERSHELF_MODELS"])
    sys.path.insert(0, str(ROOT))
    from papershelf import __version__, gate, together
    (T / "lib/ready.json").write_text(json.dumps({"version": __version__, "uses": ["study"], "set": "2027-01-01"}))
    runs = [subprocess.Popen([sys.executable, "-m", "flowcraft", "serve", "--port", F, "--folder", str(T / "d")], cwd=other, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
            subprocess.Popen([sys.executable, "-m", "papershelf", "serve", str(T / "lib"), "--port", P, "--no-browser"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    time.sleep(6)
    try:
        together.lend(T / "lib")
        with sync_playwright() as pw:
            b = pw.chromium.launch(args=["--no-sandbox"])
            p = b.new_context(viewport={"width": 1180, "height": 760}, device_scale_factor=1.5).new_page()

            def snap(name, marks, crop=None):
                miss = p.evaluate(MARK, marks)
                if miss:
                    print("not on the picture of", name, miss)
                out[name] = p.screenshot(type="jpeg", quality=82, **({"clip": crop} if crop else {}))
                p.evaluate("document.querySelectorAll('.gmark').forEach(e=>e.remove())")

            def close():
                for t in ("I understand", "I agree", "Accept", "Not now", "Later", "Sleep again"):
                    for e in p.get_by_text(t, exact=True).all():
                        try:
                            e.click(timeout=250)
                        except Exception:
                            pass
            p.goto(gate.address(f"http://127.0.0.1:{P}/", gate.key(T / "lib"), "list.html"))
            p.wait_for_timeout(2500)
            close()
            p.wait_for_timeout(6500)
            close()

            def go(h, ms=1500):
                p.evaluate(f"location.hash={json.dumps(h)}")
                p.wait_for_timeout(ms)
                close()
            for name, where, marks in (("start-the-library", "#/files?see=folders", ["Files"]), ("find-anything", "#/search?q=tree", ["#q"]), ("quick-tasks", "#/quick", ["Quick tasks"]), ("write-and-correct", "#/writing", ["Write something new", "Paste a text", "Correct a Word file"]), ("write-a-letter", "#/templates", []), ("mail-and-dates", "#/mail/accounts", ["Mail"]), ("research", "#/research", ["Research"]), ("run-code", "#/code", ["Code"]), ("give-warqa-a-mind", "#/minds", []), ("keep-it-safe", "#/care", ["Make a copy now"])):
                go(where)
                snap(name, marks)
            go("#/figure", 1800)
            p.get_by_label("Say which figure you need").first.fill("A circuit with a 12 V battery, R1 = 4 Ω in series with R2 = 6 Ω and R3 = 3 Ω in parallel")
            p.keyboard.press("Enter")
            p.wait_for_timeout(500)
            p.get_by_role("button", name="With the answers").click()
            p.wait_for_timeout(300)
            snap("draw-an-exam-figure", ["Say which figure you need", "Draw the figure", "Hide nothing more", "With the answers", "Put it into an exercise sheet"])
            p.get_by_role("button", name="Put it into an exercise sheet").click()
            p.wait_for_timeout(2600)
            close()
            p.get_by_label("Text of the exercise").first.fill("Calculate the current of the battery, then the voltage of each resistor.")
            p.wait_for_timeout(900)
            snap("make-an-exam", ["Text of the exercise", "Exam figure"])
            go("#/", 1200)
            p.evaluate("window.Spirit&&Spirit.open()")
            p.wait_for_timeout(1800)
            snap("ask-warqa", ["#wq textarea"])
            p.goto(f"http://127.0.0.1:{F}/")
            p.wait_for_timeout(1800)
            snap("draw-a-diagram", [])
            p.goto(f"http://127.0.0.1:{F}/flowcraft-pro.html?new=1")
            p.wait_for_timeout(1800)
            p.keyboard.press("Escape")
            p.evaluate("makeDiagram('words')")
            p.wait_for_timeout(1500)
            p.locator("#fcMake .chips button").first.click()
            p.wait_for_timeout(700)
            snap("diagram-from-words", ["#fcMake textarea.mono", "Put it on the page"])
            p.keyboard.press("Escape")
            p.evaluate("()=>{const a=(t,x,y,w,h,o)=>{const s=makeShape({t,w,h},0,0);Object.assign(s,{x,y},o);state.shapes.push(s)};a('ellipse',100,100,400,400,{fill:'none',stroke:'#000000',strokeW:34,text:''});a('text',150,225,300,150,{text:'BOA',fontSize:120,bold:true,fill:'none',stroke:'none',tColor:'#000000'});renderAll();makeStencil()}")
            p.wait_for_timeout(1500)
            p.select_option("#fcSt [data-k=kind]", "plate")
            p.wait_for_function("/Cutting way/.test(document.querySelector('#fcSt').innerText)", timeout=60000)
            snap("make-a-stencil", ["#fcSt [data-k=size]", "#fcSt [data-k=kind]", "#fcSt [data-k=least]", "Save DXF"])
            b.close()
    finally:
        for r in runs:
            r.terminate()
    return out


CSS = """@page{size:A4;margin:17mm 17mm 16mm}*{box-sizing:border-box}body{font:10.6pt/1.5 Georgia,'Noto Serif','DejaVu Serif',serif;color:#1C2430;margin:0}h1,h2,h3,.k,.ch{font-family:'Noto Sans','DejaVu Sans',Arial,sans-serif}
.cover{height:255mm;display:flex;flex-direction:column;justify-content:center}.cover h1{font-size:34pt;line-height:1.12;margin:0 0 6mm}.cover p{font-size:13pt;max-width:130mm;margin:0 0 3mm}.cover .v{margin-top:20mm;color:#55606F;font-size:10pt}
section{break-before:page}h2{font-size:16pt;margin:7mm 0 2.5mm;line-height:1.2}section>h2:first-child{margin-top:0}.ch{color:#55606F;font-size:9.5pt;margin:0 0 1mm}ol,ul{padding-left:6mm;margin:1.5mm 0}li{margin:1mm 0}b{font-weight:700}
.t{display:grid;grid-template-columns:1fr 1fr;gap:6mm;border-top:.3mm solid #C9D0DA;border-bottom:.3mm solid #C9D0DA;padding:2.5mm 0;margin:2mm 0 3mm;font-size:9.6pt;line-height:1.42}.t [dir=rtl]{font-family:'Noto Naskh Arabic','Noto Sans Arabic','DejaVu Sans',sans-serif;font-size:10.4pt}
.k{break-after:avoid;font-size:9.8pt;font-weight:700;margin:3mm 0 .6mm}p{margin:0 0 1.6mm}.w{font-size:9.6pt;color:#3C4756;margin-bottom:2.5mm}img{display:block;max-width:100%;max-height:100mm;border:.3mm solid #C9D0DA;border-radius:1.5mm;margin:3mm 0}img.low{max-height:72mm}img.low2{max-height:50mm}code{font:9.4pt 'DejaVu Sans Mono',monospace;background:#EEF1F5;padding:0 1mm}
.toc a{color:inherit;text-decoration:none}.toc{columns:2;column-gap:9mm}.toc h3{font-size:10.5pt;margin:3.5mm 0 1mm;break-after:avoid}.toc h3:first-child{margin-top:0}.toc div{margin:.8mm 0;padding-left:9mm;text-indent:-9mm}.toc span{display:inline-block;width:9mm;text-indent:0;color:#55606F}table{border-collapse:collapse;width:100%}td{border-top:.3mm solid #C9D0DA;padding:2mm 3mm 2mm 0;vertical-align:top}td:first-child{width:52mm;font-weight:700}"""


def rich(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    return re.sub(r"\*([^*]+)\*", r"<i>\1</i>", t)


def book(L: list[dict], pics: dict, versions: str) -> str:
    out, toc, n, ch, k = [], [], 0, None, 0
    for c in L:
        if c["chapter"] != ch:
            ch, n, k = c["chapter"], n + 1, 0
            toc.append(f"<h3>{n}. {ch}</h3>")
        k += 1
        toc.append(f'<div><span>{n}.{k}</span><a href="#{c["id"]}">{html.escape(c["name"])}</a></div>')
        p, pic = c["parts"], pics.get(c["id"])
        out.append(f'<section id="{c["id"]}"><p class="ch">{n}. {ch}, {c["app"]} {c["since"]} or newer</p><h2>{n}.{k} {html.escape(c["name"])}</h2><p>{rich(p["What"])}</p><div class="t"><div lang="fr">{html.escape(c["fr"])}</div><div lang="ar" dir="rtl">{html.escape(c["ar"])}</div></div>'
                   f'<p class="w"><b>Where:</b> {rich(c["where"])}. <b>Needs:</b> {rich(c["needs"])}.</p><p class="k">When</p><p>{rich(p["When"])}</p><p class="k">Steps</p><ol>{"".join(f"<li>{rich(s)}</li>" for s in p["Steps"])}</ol>'
                   + (f'<img alt="" class="{"low2" if len(str(p)) > 1400 else "low" if len(str(p)) > 1000 else ""}" src="data:image/jpeg;base64,{base64.b64encode(pic).decode()}">' if pic else "") + "".join(f'<p class="k">{x}</p><p>{rich(p[x])}</p>' for x in ("Example", "Good to know", "Limits") if x in p) + "</section>")
    return f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Papershelf and FlowCraft: user guide</title><style>{CSS}</style><div class="cover"><h1>Papershelf and FlowCraft</h1><p>User guide: what each program does, how to do it step by step, and how the two work together.</p><p lang="fr">Guide d’utilisation, avec un résumé de chaque page en français.</p><p lang="ar" dir="rtl" style="text-align:right;max-width:none">دليل الاستعمال، مع ملخص لكل صفحة بالعربية</p><p class="v">{versions}<br>By Jihed Jabnoun. The documents in the pictures are invented.</p></div><section>{INTRO}</section><section><h2>Contents</h2><div class="toc">{"".join(toc)}</div></section>{"".join(out)}<section>{END}</section></html>'


def main(other: str, *more):
    other, to = Path(other).resolve(), ROOT / "papershelf/web/guide"
    to.mkdir(exist_ok=True)
    L = cards(other)
    (to / "cards.json").write_text(json.dumps(L, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(len(L), "cards")
    if "--words" in more:
        return
    v = [re.search(r'__version__ = "([^"]+)"', (r / n / "__init__.py").read_text(encoding="utf-8"))[1] for r, n in ((ROOT, "papershelf"), (other, "flowcraft"))]
    t = book(L, pictures(other), f"Papershelf {v[0]}, FlowCraft {v[1]}")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--no-sandbox"])
        p = b.new_page()
        p.set_content(t, wait_until="load")
        p.pdf(path=str(to / "guide.pdf"), prefer_css_page_size=True, print_background=True, display_header_footer=True, header_template="<span></span>", footer_template='<div style="font:8pt sans-serif;color:#55606F;width:100%;padding:0 17mm;text-align:right"><span class="pageNumber"></span></div>', outline=True, tagged=True)
        b.close()
    (other / "flowcraft/web/guide.pdf").write_bytes((to / "guide.pdf").read_bytes())
    print("guide.pdf", (to / "guide.pdf").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(*sys.argv[1:])
