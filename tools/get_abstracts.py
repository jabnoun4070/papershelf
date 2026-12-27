import urllib.request,urllib.parse,time,json,xml.etree.ElementTree as ET
A='{http://www.w3.org/2005/Atom}'; X='{http://arxiv.org/schemas/atom}'
C={'Computing':'cs.DB cs.SE cs.CL cs.LG cs.OS cs.CR cs.NI cs.CV cs.HC'.split(),'Mathematics':'math.AG math.PR math.NT math.AP math.CO math.ST math.GR'.split(),
'Physics and engineering':'astro-ph.GA astro-ph.HE astro-ph.EP hep-ph cond-mat.supr-con quant-ph cond-mat.mtrl-sci physics.optics physics.app-ph physics.flu-dyn eess.SP eess.SY'.split(),
'Medicine and biology':'q-bio.GN q-bio.NC q-bio.BM q-bio.QM q-bio.PE physics.med-ph q-bio.TO'.split(),'Earth and environment':'physics.ao-ph physics.geo-ph'.split(),
'Economics, law and administration':'econ.GN econ.EM econ.TH q-fin.GN q-fin.RM q-fin.EC'.split()}
D=[]
for s,cs in C.items():
    for c in cs:
        for start in ((0,300,600) if s[:2]=='Ea' else (0,)):
            for t in range(5):
                try:
                    r=ET.fromstring(urllib.request.urlopen('https://export.arxiv.org/api/query?'+urllib.parse.urlencode({'search_query':'cat:'+c,'start':start,'max_results':300,'sortBy':'submittedDate'}),timeout=60).read()); break
                except Exception as e: r=None; time.sleep(8*(t+1))
            if r is None: print('miss',c); continue
            n=0
            for e in r.iter(A+'entry'):
                if e.find(X+'primary_category').get('term')==c: D.append([s,c,e.findtext(A+'id').split('/')[-1],e.findtext(A+'title'),e.findtext(A+'summary')]); n+=1
            print(c,n,flush=True); time.sleep(3.2)
    json.dump(D,open('d.json','w'))
print(len(D))
