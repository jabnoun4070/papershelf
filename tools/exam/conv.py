"""Convert: every office, web and mail file to Word and Markdown."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import subprocess,sys,glob,os,time,collections,json,re
fs=[f for f in sorted(glob.glob(W+"/corpus/office/*")+glob.glob(W+"/corpus/web/*")+glob.glob(W+"/corpus/mail/*")+glob.glob(W+"/corpus/other/*")) if not f.endswith((".wav",".mp3",".m4a",".mp4"))]
out=open(W+"/out/conv.jsonl","w"); c=collections.Counter()
for f in fs:
    t=time.time(); d=W+"/out/conv"; os.makedirs(d,exist_ok=True)
    try: p=subprocess.run([sys.executable,"-m","papershelf","convert",f,"--to","docx,md","--out",f"{d}/{len(c)}_{sum(c.values())}"],capture_output=True,text=True,timeout=90,cwd=HERE); s=p.stdout+p.stderr
    except subprocess.TimeoutExpired: s="TIMEOUT"; p=None
    k="timeout" if p is None else "crash" if "Traceback" in s else "refused" if p.returncode else "ok"; low=re.findall(r"kept: ([\d.]+)%",s); c[k]+=1
    out.write(json.dumps(dict(f=os.path.basename(f),k=k,s=round(time.time()-t,1),kept=low,say=s.strip().split("\n")[-1][:160]))+"\n"); out.flush()
print(c)
