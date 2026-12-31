"""Rebuilding: pages that nobody tuned for. Prints what came out; look at the pictures beside each other."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import sys,os,re,json,time,glob; sys.path[:0]=[HERE]
from pathlib import Path
from PIL import Image
import pypdfium2 as pdfium
from papershelf import remake,suits,studio
C=W+"/corpus/"; L=[C+"image/"+x for x in ("2206.01062.tif","cas-email.jpeg","example_image_01.png","qr_bill_example.jpg","rotated_90_dense_text.png","rotated_180_dense_text.png","self_authored_page.png","test.jpg","test_llm.jpg","webp-test.webp","html_freq_v4.png","llama_vs_mistral_example.png","230927_bars.png","image.png")]+[(C+"pdf/"+x,p) for x,p in (("MEDRPT-2024-PAT-3847_medical_report_scan.pdf",0),("table_misidentified_as_form.pdf",0),("sample_with_rotation_mismatch.pdf",0),("ocr_test_rotated_90.pdf",0),("right_to_left_02.pdf",0),("newspaper-00.pdf",0),("nemotron_multipage.pdf",1))]
O=Path(W+"/out/photos"); O.mkdir(exist_ok=True); log=open(W+"/out/photos.jsonl","a")
for n,x in enumerate(L):
    f,p=x if isinstance(x,tuple) else (x,None); im=(pdfium.PdfDocument(f)[p].render(scale=2.2).to_pil() if p is not None else Image.open(f)).convert("RGB"); t=time.time(); v=suits.look(im); r={"n":n,"f":os.path.basename(f),"size":im.size,"verdict":v["level"],"high":v["high"]}
    try:
        m=remake.make(im); r["s"]=round(time.time()-t,1); r["kept"]=m.get("kept"); r["items"]={k:sum(i["type"]==k for i in m["items"]) for k in {i["type"] for i in m["items"]}}
        json.dump(m,open(O/f"{n:02}.json","w")); im.thumbnail((1400,1400)); im.save(O/f"{n:02}a.png")
    except Exception as e: r["bad"]=f"{type(e).__name__}: {e}"[:200]
    log.write(json.dumps(r)+"\n"); log.flush(); print(r,flush=True)
