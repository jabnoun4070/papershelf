"""Every page in two languages and two widths: errors, things wider than the page, English left over."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import subprocess,sys,time,json,re
from playwright.sync_api import sync_playwright
lib=sys.argv[1]; srv=subprocess.Popen([sys.executable,"-m","papershelf","serve",lib,"--port","8931","--no-browser","--no-key","--no-watch"],cwd=HERE,stdout=open(W+"/out/crawl_srv.log","w"),stderr=subprocess.STDOUT); time.sleep(4)
R="today find inside files quick write research research/check research/table research/follow research/kept research/sources code mail business business/orders business/clients business/places business/goods business/check calendar reminders explore spells topics people people/places people/relations people/timeline logos pictures equations tables figures exam letters settings spirit care power about help ready together phone figure exercises".split()
out=[]
with sync_playwright() as p:
    b=p.chromium.launch()
    for lang in ("en","ar"):
        for w in (1320,400):
            g=b.new_page(viewport={"width":w,"height":860}); err=[]; g.on("pageerror",lambda e: err.append(str(e)[:120])); g.on("response",lambda r: r.status>=500 and err.append(f"{r.status} {r.url[-40:]}"))
            U="http://127.0.0.1:8931/list.html#/"; g.goto(U+"about"); g.wait_for_timeout(1500); g.evaluate(f"Lang.choose('{lang}')"); g.wait_for_timeout(2500)
            for r in R:
                err.clear(); t=time.time()
                try:
                    g.goto(U+r); g.wait_for_timeout(1300)
                    d=g.evaluate("""()=>{const W=document.documentElement.clientWidth, over=[...document.querySelectorAll('main *')].filter(e=>{const r=e.getBoundingClientRect(); if(r.width<3||r.height<3) return false; if(r.right<=W+3&&r.left>=-3) return false; for(let p=e.parentElement;p;p=p.parentElement){const o=getComputedStyle(p).overflowX; if(o!='visible') return false} return true}).slice(0,2).map(e=>e.tagName+'.'+e.className); const t=document.querySelector('main')?.innerText||''; const bare=[...document.querySelectorAll('main button, main a')].filter(e=>!e.innerText.trim()&&!e.getAttribute('aria-label')&&!e.title&&e.offsetWidth).length; return {len:t.length,over,bare,scroll:document.documentElement.scrollWidth-W,busy:!!document.querySelector('main progress'),t}}""")
                    latin=0
                    if lang=="ar": latin=[x for x in d["t"].split("\n") if re.fullmatch(r"[A-Z][a-z]+(?: [a-z,']+){2,}[.?]?",x.strip())][:2]
                    out.append(dict(r=r,lang=lang,w=w,err=list(dict.fromkeys(err)),len=d["len"],over=d["over"],scroll=d["scroll"],bare=d["bare"],en=latin))
                except Exception as e: out.append(dict(r=r,lang=lang,w=w,err=[f"{type(e).__name__} {str(e)[:80]}"],len=0,over=[],scroll=0,bare=0,en=0))
                if lang=="en" and w==1320: g.screenshot(path=f"{W}/shots/p_{r.replace('/','_')}.png")
            g.close()
    b.close()
srv.terminate(); json.dump(out,open(W+"/out/crawl.json","w"))
for o in out:
    if o["err"] or o["over"] or o["scroll"]>3 or o["len"]<40 or o["bare"] or o["en"]: print(o["lang"],o["w"],o["r"],{k:o[k] for k in("err","over","scroll","len","bare","en") if o[k] and k!="len" or k=="len" and o[k]<40})
