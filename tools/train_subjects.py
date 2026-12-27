"""Trains papershelf/subjects.json from the abstracts saved by get_abstracts.py (arXiv metadata, CC0)."""
import json,re,random,sys,math; import numpy as np; sys.path.insert(0,'.')
from papershelf.metadata import fold,STOP
D=json.load(open('d.json')); random.Random(1).shuffle(D); S=sorted({d[0] for d in D})
tok=lambda s:[t for t in re.findall(r'[a-z]{3,}',fold(re.sub(r'\\[a-z]+|\$','',s))) if t not in STOP]
seen=set(); D=[d for d in D if not (d[2] in seen or seen.add(d[2]))]
cut=int(.85*len(D)); TR,TE=D[:cut],D[cut:]; json.dump(TE,open('test.json','w'))
df={}
for d in TR:
    for t in set(tok(d[3]+' '+d[4])): df[t]=df.get(t,0)+1
V=[t for t,c in df.items() if c>=6]; ix={t:i for i,t in enumerate(V)}
N=np.zeros((len(S),len(V)))
for d in TR:
    c={}
    for t in tok(d[3]+' '+d[3]+' '+d[4]): c[t]=c.get(t,0)+1
    for t,n in c.items():
        if t in ix: N[S.index(d[0]),ix[t]]+=math.log1p(n)
P=(N+.3)/(N+.3).sum(1,keepdims=True); L=np.log(P); L-=L.mean(0,keepdims=True)
spread=np.abs(L).max(0)*np.log1p([df[t] for t in V]); keep=np.argsort(-spread)[:5200]
W={V[i]:[round(float(x),1) for x in L[:,i]] for i in keep}
def pred(text,mult=1):
    c={}
    for t in tok(text): c[t]=c.get(t,0)+1
    v=np.zeros(len(S)); n=0
    for t,k in c.items():
        if t in W: v+=math.log1p(k)*np.array(W[t]); n+=1
    return v,n
ok=0; conf=np.zeros((len(S),len(S)),int)
for d in TE:
    v,n=pred(d[3]+' '+d[3]+' '+d[4]); p=int(v.argmax()); conf[S.index(d[0]),p]+=1; ok+=S[p]==d[0]
print(len(TR),len(TE),'abstracts right',round(ok/len(TE),3)); print(S); print(conf)
json.dump({'subjects':S,'words':dict(sorted(W.items()))},open('papershelf/subjects.json','w'),separators=(',',':'))
