"""Every address of the server: status, time, size, memory."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import subprocess,sys,time,urllib.request,re,json
lib=sys.argv[1]; log=open(W+"/out/srv.log","w"); t=time.time()
s=subprocess.Popen([sys.executable,"-m","papershelf","serve",lib,"--port","8911","--no-browser","--no-key","--no-watch"],cwd=HERE,stdout=log,stderr=log)
def get(u):
    t=time.time()
    try:
        with urllib.request.urlopen("http://127.0.0.1:8911/"+u,timeout=60) as r: b=r.read(); return r.status,round((time.time()-t)*1000),len(b)//1024
    except urllib.error.HTTPError as e: return e.code,round((time.time()-t)*1000),0
    except Exception as e: return type(e).__name__,round((time.time()-t)*1000),0
while get("api/where")[0]!=200 and time.time()-t<60: time.sleep(.2)
print("start s",round(time.time()-t,1)); rss=lambda: int(open(f"/proc/{s.pid}/statm").read().split()[1])*4//1024
print("MB idle",rss()); src=open(HERE+"/papershelf/server.py").read(); web="".join(open(f).read() for f in __import__("glob").glob(HERE+"/papershelf/web/*.js"))
us=sorted(set(re.findall(r'(?<![\w/])/?(api/[\w/]+)',src+web))); rows=[]
for u in us:
    r=get(u); r2=get(u); rows.append((r2[1],r[1],r[0],r2[2],u))
print(len(us),"addresses"); [print(*r) for r in sorted(rows,key=lambda r:-r[1])[:22]]; print("5xx/broken",[r for r in rows if r[2] not in(200,400,404,405,403)]); print("MB after",rss()); s.terminate()
