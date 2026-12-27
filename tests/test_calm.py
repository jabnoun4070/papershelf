"""Many threads read and draw PDFs at once, as when the shelves are used while new files are read."""
import subprocess
import sys

CODE = r"""
import io, sys, threading
import pypdfium2 as pdfium
from reportlab.pdfgen import canvas
from papershelf import calm
if sys.argv[1] == "calm":
    assert calm.ready() > 300 and calm.ready() > 300
b = io.BytesIO(); c = canvas.Canvas(b)
for n in range(6):
    for k in range(50):
        c.drawString(40, 800 - 15 * k, f"The lamp {n} {k} of the harbour is lit in the evening, and the tide comes in.")
    c.showPage()
c.save(); data = b.getvalue(); bad = []
def work(i):
    try:
        for _ in range(12):
            with pdfium.PdfDocument(data) as d:
                for p in range(len(d)):
                    assert "harbour" in d[p].get_textpage().get_text_range()
                    d[p].render(scale=.7).to_pil()
    except Exception as e:
        bad.append(e)
t = [threading.Thread(target=work, args=(i,)) for i in range(8)]
[x.start() for x in t]; [x.join() for x in t]
assert not bad, bad[0]
print("ok")
"""


def test_the_engine_answers_one_thread_at_a_time():
    r = subprocess.run([sys.executable, "-c", CODE, "calm"], capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-800:]
