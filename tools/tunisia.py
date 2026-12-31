"""Makes papershelf/tunisia.json from the open data of Map Tunisia (OpenStreetMap, ODbL): python tools/tunisia.py papershelf/tunisia.json path/to/map-tunisia/dist"""
import csv,json,re,sys
D = sys.argv[2].rstrip("/") + "/"      # the folder dist of the npm package map-tunisia
rd=lambda n:list(csv.DictReader(open(D+"data/"+n+".csv",encoding="utf8")))
G=rd("governorates"); ours={"La Manouba":"Manouba"}
gi={g["id"]:n for n,g in enumerate(G)}
dele=rd("delegations"); di={d["id"]:n for n,d in enumerate(dele)}
clean=lambda t: re.sub(r"\s*\(\d+\)$","",t).strip()
out={"about":"Places of Tunisia. Map data (c) OpenStreetMap contributors, Map Tunisia by Alaa Taieb, Open Database License (ODbL) 1.0. Population: INS census 2024.",
 "gov":[[ours.get(g["name_fr"],g["name_fr"]),g["name_ar"],int(g["population_2024"]),round(float(g["label_x"]),1),round(float(g["label_y"]),1)] for g in G],
 "del":[[d["name_fr"],d["name_ar"],gi[d["governorate"]],int(d["population_2024"] or 0),d["name_fr_ins"] if d["name_fr_ins"]!=d["name_fr"] else ""] for d in dele],
 "more":[]}
seen=set()
for kind,l in (("m",rd("municipalities")),("c",rd("cities")),("s",rd("sectors"))):
    for x in l:
        dd=di.get(x.get("delegation"),-1); k=(clean(x["name_fr"]).lower(),gi[x["governorate"]],dd)
        if k in seen: continue
        seen.add(k); out["more"].append([clean(x["name_fr"]),clean(x["name_ar"]),gi[x["governorate"]],dd,kind])
# maps
def paths(f,attr):
    s=open(D+f,encoding="utf8").read(); r={}
    for m in re.finditer(r"<path\b[^>]*>",s):
        a=dict(re.findall(r'([\w:-]+)="([^"]*)"',m[0]))
        if a.get("d"): r[a.get("id") or a.get("data-id")]=a["d"]
    vb=re.search(r'viewBox="([^"]+)"',s)[1]; return vb,r
vb,p=paths("svg/governorates/tunisia-governorates-tiny-plain.svg","id"); print(vb,len(p),list(p)[:4])
vb2,q=paths("svg/delegations/tunisia-delegations-low-plain.svg","id"); print(vb2,len(q),list(q)[:4],sum(len(v) for v in q.values()))
out["box"]=vb; pick=lambda r,i:next((v for k,v in r.items() if k and (k==i or k.endswith(i) or k.lower()==i.lower())),"")
out["shape"]=[pick(p,g["id"]) for g in G]; out["shapes"]=[pick(q,d["id"]) for d in dele]
print(sum(not x for x in out["shape"]),sum(not x for x in out["shapes"]),len(out["more"]))
json.dump(out,open(sys.argv[1],"w",encoding="utf8"),ensure_ascii=False,separators=(",",":"))
