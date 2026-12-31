"""PDF to Word: every file in its own process with a time limit; the words are counted again here, the receipt of the program is not believed."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import subprocess,sys,json,time,glob,os,resource,re,collections
sys.path[:0]=[HERE,W]
if len(sys.argv)>2:
    from papershelf import twin
    t=time.time(); r={}
    try:
        g=twin.docx(sys.argv[1],sys.argv[2]); r={"ok":True,"said":{k:(v if not isinstance(v,(list,dict)) else len(v)) for k,v in g.items()} if isinstance(g,dict) else str(g)[:200]}
    except ValueError as e: r={"ok":False,"why":str(e)[:200],"kind":"told"}
    except Exception as e:
        import traceback; r={"ok":False,"why":f"{type(e).__name__}: {e}"[:200],"kind":"crash","at":traceback.format_exc().split("\n")[-4].strip()[:140]}
    r["s"]=round(time.time()-t,1); r["mb"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024; print("@@"+json.dumps(r)); sys.exit()
import pypdfium2 as pdfium, docx
def words(t): return collections.Counter(w for w in re.findall(r"\w+",t.casefold()) if len(w)>1)
out=open(W+"/out/word.jsonl","w")
for f in sorted(glob.glob(W+"/corpus/pdf/*.pdf")):
    tgt=W+"/out/word/"+os.path.basename(f)[:-4]+".docx"; os.makedirs(W+"/out/word",exist_ok=True); r={"f":os.path.basename(f)}
    try:
        p=subprocess.run([sys.executable,__file__,f,tgt],capture_output=True,text=True,timeout=240); m=re.search(r"@@(.*)",p.stdout); r.update(json.loads(m[1]) if m else {"ok":False,"kind":"died","why":p.stderr[-200:]})
    except subprocess.TimeoutExpired: r.update(ok=False,kind="slow",s=240)
    if r.get("ok"):
        try:
            d=pdfium.PdfDocument(f); a=words(" ".join(x.get_textpage().get_text_bounded() for x in d)); r["pages"]=len(d)
            import zipfile
            z=zipfile.ZipFile(tgt); t=" ".join("".join(re.findall(r"<(?:w|m):t(?: [^>]*)?>([^<]*)|(</w:p>|<w:br/>|<w:tab/>)",z.read(n).decode()) and [ (x or " ") for x,y in re.findall(r"<(?:w|m):t(?: [^>]*)?>([^<]*)|(</w:p>|<w:br/>|<w:tab/>)",z.read(n).decode())]) for n in z.namelist() if re.search(r"word/(document|header|footer|footnotes).*\.xml$",n))
            import html; b=words(html.unescape(t)); n=sum(a.values()); r["words"]=n; r["kept"]=round(sum(min(v,b[w]) for w,v in a.items())/n,3) if n else None; docx.Document(tgt)
        except Exception as e: r["check"]=f"{type(e).__name__}: {e}"[:150]
    out.write(json.dumps(r)+"\n"); out.flush()
