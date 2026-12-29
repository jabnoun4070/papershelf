"""Presses every button of every page, in a library made for it, and notes each fault. Buttons that would fetch large files, go to the internet or open windows of Windows are left alone."""
import json
import re
import time

LEAVE = re.compile(r"^(?:bring|fetch|take it away|install|download|get my key|connect|open the (?:folder|list|page)|open (?:in|it with)|show (?:it )?in|see the file|open file|look for a new|update from|look on|go to|print|paste|listen|from this computer|choose a file|choose files|the page of|open it in colab|close papershelf|take the photo|test the|send|share|give|quit|stop papershelf|phone|add files|make it lighter|measure|open$|report$|take a picture)|\d+ ?(?:mb|gb)", re.I)
BUTTONS = """(()=>{const w=e=>(e.innerText||e.getAttribute('aria-label')||e.title||'').replace(/\\s+/g,' ').trim();return [...document.querySelectorAll('main button,main summary,main [role=tab],dialog[open] button')].filter(e=>e.offsetWidth&&!e.disabled).map(w).filter(Boolean)})()"""


def press_everything(B, routes, go, log, most=40, step=print):
    """go(route) opens a page. log() gives the messages of the server so far. Returns (pressed, faults)."""
    pressed, faults, seen = 0, [], set()
    base = len(log())
    for r in routes:
        go(r)
        names = [n for n in dict.fromkeys(B.js(BUTTONS)) if not LEAVE.search(n)][:most]
        for n in names:
            key = (r.split("?")[0].split("/")[1] if "/" in r else r, re.sub(r"\d+", "#", n))
            if key in seen:
                continue
            seen.add(key)
            go(r)
            hit = B.js(f"(()=>{{const w=e=>(e.innerText||e.getAttribute('aria-label')||e.title||'').replace(/\\s+/g,' ').trim();const e=[...document.querySelectorAll('main button,main summary,main [role=tab],dialog[open] button')].filter(e=>e.offsetWidth&&!e.disabled).find(e=>w(e)==={json.dumps(n)});if(!e)return false;e.click();return true}})()")
            if not hit:
                continue
            pressed += 1
            time.sleep(.45)
            try:
                t = B.js("(()=>{const x=[...document.querySelectorAll('.toast,[role=alert],.note.bad,.bad')].filter(e=>e.offsetWidth).map(e=>e.innerText).join(' | ');return x.slice(0,300)+(/undefined|\\[object|NaN\\b/.test((document.querySelector('main')||document.body||{innerText:''}).innerText)?' <strange word on the page>':'')})()")
            except RuntimeError:                # it led to another page
                time.sleep(1)
                t = ""
            if B.errors:
                faults.append(f"{r}, “{n[:50]}”: {B.errors[0][:260]}")
                B.errors = []
            elif re.search(r"went wrong|strange word|could not be read|TypeError|KeyError|HTTP 5", t):
                faults.append(f"{r}, “{n[:50]}”: {t[:260]}")
            x = log()[base:]
            if "Traceback" in x:
                faults.append(f"{r}, “{n[:50]}”: the server: {x[x.index('Traceback'):][-420:]}")
            base = len(log())
            B.js("(()=>{for(const d of document.querySelectorAll('dialog[open]'))d.close()})()")
            if faults and faults[-1] not in seen:
                seen.add(faults[-1])
                step("  FAULT " + faults[-1])
        step(r)
    return pressed, faults
