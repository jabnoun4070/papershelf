"""Search: three rare words of each file have to bring that file."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import sys,re,json,glob,os,collections,random,time; sys.path[:0]=[HERE]
from pathlib import Path
from papershelf import spirit
from papershelf.spells import Room
lib=Path(W+"/lib"); r=Room(lib); by=collections.defaultdict(list)
for m in r.all: by[os.path.basename(m["file"])].append(m)
gt={}
for f in glob.glob(W+"/src/dl/tests/data/**/groundtruth/**/*.md",recursive=True)+glob.glob(W+"/src/dl/tests/data/groundtruth/**/*.md",recursive=True): gt.setdefault(re.sub(r"\.md$","",os.path.basename(f)),f)
D={}
for k,f in gt.items():
    c=[n for n in by if n==k or n.rsplit(".",1)[0]==k]
    if c: D[c[0]]=set(w for w in re.findall(r"[^\W\d_]{5,}",re.sub(r"<[^>]+>|https?:\S+|\(.*?\)","",open(f,errors="ignore").read()).casefold()))
df=collections.Counter(w for s in D.values() for w in s); random.seed(3); res=collections.defaultdict(list); T=[]
for n,s in D.items():
    u=sorted(w for w in s if df[w]==1)
    if len(u)<3: continue
    q=" ".join(random.sample(u,3)); t=time.time(); g=spirit.books(lib,r,q); T.append(time.time()-t); ids=[r.of[x["id"]]["file"].split("/",1)[1] for x in g]
    ok=bool(ids) and any(os.path.basename(i)==n or n in i for i in ids[:3]); res[n.rsplit(".",1)[-1]].append(ok)
    if not ok: print("  not found:",n,"|",q,"|",ids[:2])
print({k:f"{sum(v)}/{len(v)}" for k,v in res.items()},"all",sum(sum(v) for v in res.values()),"of",sum(map(len,res.values())),"ms",round(1000*sum(T)/len(T)))
