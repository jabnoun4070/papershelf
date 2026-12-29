"""The live demo is made of the pages of the program. This adds the way to the download page, which the program itself does not need: python tools/demo-link.py"""
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
LINK = '<a href="download.html">Download</a>'
f = DOCS / "index.html"
t = f.read_text(encoding="utf-8")
if LINK not in t:
    mark = '<a href="list.html">Plain list</a></div>'
    assert t.count(mark) == 1
    f.write_text(t.replace(mark, mark.replace("</div>", LINK + "</div>")), encoding="utf-8", newline="\n")
