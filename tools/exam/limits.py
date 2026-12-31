"""Rebuilding: one known page in three languages, made worse step by step, until it fails."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import sys,re,json,time,difflib,html,resource; sys.path[:0]=[HERE]
import numpy as np, cv2
from PIL import Image,ImageDraw,ImageFont,ImageFilter
from papershelf import remake,suits,kept
from playwright.sync_api import sync_playwright
P={"en":("ltr","The keeper of the lighthouse","Every evening the keeper climbed the ninety steps and lit the great lamp. Ships far out at sea counted the seconds between two flashes and knew where they were. On quiet nights he wrote in a small green book: the wind, the height of the water, and the names of the boats that passed.",[["Night","Ships","Wind"],["Monday","14","north"],["Tuesday","9","west"],["Friday","21","calm"]]),
"fr":("ltr","Le gardien du phare","Chaque soir, le gardien montait les quatre-vingt-dix marches et allumait la grande lampe. Au large, les navires comptaient les secondes entre deux éclairs et savaient où ils étaient. Les nuits calmes, il écrivait dans un petit carnet vert : le vent, la hauteur de l’eau et le nom des bateaux.",[["Nuit","Navires","Vent"],["Lundi","14","nord"],["Mardi","9","ouest"],["Vendredi","21","calme"]]),
"ar":("rtl","حارس المنارة","كان الحارس يصعد كل مساء تسعين درجة ويضيء المصباح الكبير. وكانت السفن البعيدة تعد الثواني بين ومضتين فتعرف أين هي. وفي الليالي الهادئة كان يكتب في دفتر أخضر صغير: الريح وارتفاع الماء وأسماء القوارب التي مرت.",[["الليلة","السفن","الريح"],["الاثنين","14","شمالية"],["الثلاثاء","9","غربية"],["الجمعة","21","هادئة"]])}
pg={}
with sync_playwright() as p:
    b=p.chromium.launch(); g=b.new_page(viewport={"width":900,"height":760},device_scale_factor=2.4)
    for l,(d,t,x,r) in P.items():
        g.set_content(f"<html dir={d}><body style='margin:60px;font:21px/1.6 {'Amiri,serif' if l=='ar' else 'serif'};background:#fff'><h1 style='font-size:32px'>{t}</h1><p>{x}</p><p>{x}</p><table border=1 cellspacing=0 cellpadding=8 style='width:80%'>"+"".join("<tr>"+"".join(f"<td>{c}</td>" for c in q)+"</tr>" for q in r)+"</table></body></html>"); g.screenshot(path=f"{W}/out/pg_{l}.png"); pg[l]=Image.open(f"{W}/out/pg_{l}.png").convert("RGB")
    b.close()
def scale(k): return lambda im: im.resize((round(im.width*k),round(im.height*k)),Image.LANCZOS)
def blur(s): return lambda im: im.filter(ImageFilter.GaussianBlur(s))
def turn(a): return lambda im: im.rotate(a,expand=True,fillcolor="white",resample=Image.BICUBIC)
def shade(k): return lambda im: Image.fromarray((np.asarray(im)*np.linspace(1,k,im.width)[None,:,None]).clip(0,255).astype(np.uint8))
def jpg(q):
    def f(im):
        import io; b=io.BytesIO(); im.save(b,"JPEG",quality=q); return Image.open(b).convert("RGB")
    return f
def persp(k):
    def f(im):
        w,h=im.size; M=cv2.getPerspectiveTransform(np.float32([[0,0],[w,0],[w,h],[0,h]]),np.float32([[w*k,h*k/2],[w*(1-k/3),0],[w,h],[0,h*(1-k/2)]])); return Image.fromarray(cv2.warpPerspective(np.asarray(im),M,(w,h),borderValue=(70,60,50)))
    return f
def noise(s): return lambda im: Image.fromarray((np.asarray(im)+np.random.default_rng(1).normal(0,s,np.asarray(im).shape)).clip(0,255).astype(np.uint8))
def curl(a):
    def f(im):
        w,h=im.size; y,x=np.mgrid[0:h,0:w].astype(np.float32); return Image.fromarray(cv2.remap(np.asarray(im),x,y+a*np.sin(x/w*3.1),cv2.INTER_LINEAR,borderValue=(255,255,255)))
    return f
T=[("clean",lambda im:im),("size .5",scale(.5)),("size .33",scale(.33)),("size .25",scale(.25)),("size .2",scale(.2)),("blur 2",blur(2)),("blur 4",blur(4)),("blur 7",blur(7)),("turn 2",turn(2)),("turn 7",turn(7)),("turn 15",turn(15)),("turn 90",turn(90)),("turn 180",turn(180)),("shadow .5",shade(.5)),("shadow .2",shade(.2)),("noise 25",noise(25)),("noise 60",noise(60)),("jpeg 10",jpg(10)),("slant .08",persp(.08)),("slant .2",persp(.2)),("curl 20",curl(20)),("curl 50",curl(50))]
import os
if os.environ.get("FEW"): T=[x for x in T if x[0] in os.environ["FEW"].split(",")]
def flat(m):
    out=[]; cells=0
    def walk(x,k=""):
        if isinstance(x,dict):
            if isinstance(x.get("t"),str): out.append(x["t"])
            for a,v in x.items():
                if a not in("src","lost"): walk(v,a)
        elif isinstance(x,list): [walk(v,k) for v in x]
    walk(m.get("items",[])); return " ".join(out)
N=lambda t:re.sub(r"[^\w]","",re.sub("[\u064b-\u0652\u0640]","",t).replace("أ","ا").replace("إ","ا").replace("آ","ا").replace("ى","ي").replace("ة","ه")).casefold()
only=sys.argv[1:]; out=open(W+"/out/limits.jsonl","a")
for l in only or P:
    d,t,x,r=P[l]; gt=N(t+x+x+"".join(c for q in r for c in q))
    for n,f in T:
        im=f(pg[l]); t0=time.time(); v=suits.look(im)["level"]
        try: m=remake.make(im); s=N(flat(m)); q=round(sum(b.size for b in difflib.SequenceMatcher(None,gt,s,autojunk=False).get_matching_blocks())/len(gt),2); tb=sum(i["type"]=="table" for i in m["items"]); extra=round(len(s)/len(gt),2); pic=sum(i["type"]=="image" for i in m["items"])
        except Exception as e: q,tb,extra,pic=type(e).__name__+str(e)[:60],0,0,0
        row=dict(l=l,n=n,read=q,extra=extra,tables=tb,pics=pic,verdict=v,s=round(time.time()-t0,1)); out.write(json.dumps(row)+"\n"); out.flush(); print(*row.values(),flush=True)
print("MB",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024)
