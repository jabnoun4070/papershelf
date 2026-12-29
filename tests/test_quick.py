"""The quick panel: one structure for every file, a receipt after each conversion, and pages in three languages. All texts are invented."""
import io
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

import papershelf
from papershelf import cite, maths, parts, receipt, tasks, tray, write

WEB = Path(papershelf.__file__).parent / "web"

TEXT = r"""---
title: Tides and lamps
author: Ada Fern, Noor Selmi
date: 2025
---
## Abstract

We light a harbour with **tidal** lamps. The lamps use 32% less power than *gas* lamps and cost 1,240 euros.

## 1 Introduction

A lamp that follows the tide has the power $P(t) = P_0 \sin^2(\omega t)$. See [the map](https://example.org/map).

- first point with `code`
- second point

$$
E = \sum_{i=1}^{n} \frac{m_i v_i^2}{2}
$$

## 2 Results

![Figure 1: Power of four lamps](bars.png)

Table 1: Lamps and their light

| Lamp | Light | Cost |
|---|---:|---:|
| North | 1,200 | 34.5 |
| South | 980 | 28.1 |

As shown in [1] and [2], it works.

```python
def light(t):
    return 3 * t
```

## References

1. A. Fern and B. Moss. Lamps by the sea. Journal of Harbours, 12(3), 2019. doi:10.1234/jh.2019.12
2. C. Reed. Tides at night. In Proceedings of the Sea Conference, 2021.
"""


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    d = tmp_path_factory.mktemp("sample")
    im = Image.new("RGB", (640, 400), "white")
    p = ImageDraw.Draw(im)
    for k, h in enumerate((120, 260, 190, 320)):
        p.rectangle((60 + 140 * k, 380 - h, 160 + 140 * k, 380), fill=(20, 90 + 30 * k, 120))
    im.save(d / "bars.png")
    (d / "tides.md").write_text(TEXT, encoding="utf-8")
    return d / "tides.md"


def doc(sample, tmp_path):
    return parts.read(sample, place=tmp_path / "place")


def test_reads_the_whole_structure(sample, tmp_path):
    d = doc(sample, tmp_path)
    assert len(d.of("table")) == 1 and len(d.of("figure")) == 1 and len(d.of("eq")) == 1 and len(d.of("code")) == 1 and len(d.refs) == 2
    assert "Tides and lamps" in d.title


@pytest.mark.parametrize("to", ["docx", "pptx", "html", "md", "tex", "epub", "txt", "json"])
def test_nothing_is_lost_on_the_way(sample, tmp_path, to):
    d = doc(sample, tmp_path)
    t = tmp_path / f"new{write.ending(d, to) if write.ending(d, to).startswith('.') else '.' + write.ending(d, to)}"
    getattr(write, {"json": "json_"}.get(to, to))(d, t)
    r = receipt.check(d, t, to)
    assert r["words"][0] >= .97 * r["words"][1], r
    for k in ("tables", "figures", "equations", "code"):
        if k in r and to not in ("txt",):
            assert r[k][0] == r[k][1], (to, k, r)


def test_tables_and_references(sample, tmp_path):
    d = doc(sample, tmp_path)
    write.xlsx(d, tmp_path / "t.xlsx")
    from openpyxl import load_workbook
    cells = [c.value for row in load_workbook(tmp_path / "t.xlsx").worksheets[0] for c in row]
    assert 34.5 in cells and 1200 in cells
    b = cite.bibtex(d.refs)
    assert b.count("@") >= 2 and "Lamps by the sea" in b and "10.1234/jh.2019.12" in b
    (tmp_path / "r.bib").write_text(b, encoding="utf-8")
    assert len(cite.read_bib(b)) == 2


def test_formulas_go_and_come_back():
    from xml.etree import ElementTree as etree
    for t in (r"\frac{a}{b}+\sqrt{x}", r"\sum_{i=1}^{n} x_i^2", r"\int_0^1 f(x)\,dx", r"\begin{pmatrix}a&b\\c&d\end{pmatrix}"):
        word = etree.fromstring(f'<w xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">{maths.omml(t)}</w>')[0]
        back = maths.from_omml(word)
        assert maths.tree(back) is not None
        assert "math" in maths.mathml(t)
    with pytest.raises(maths.Unknown):
        maths.tree(r"\nosuchcommand{x}")


def test_analysis_and_fields(sample, tmp_path):
    d = doc(sample, tmp_path)
    v = tasks.analyse(d)
    assert v
    a = tasks.annotate(d, ["title", "abstract", "tables", "references"], ["cost of the lamps"])
    assert "Tides" in a["title"] and "harbour" in a["abstract"] and len(a["tables"]) == 1 and len(a["references"]) == 2
    s = tasks.summary(d)
    whole = re.sub(r"\s+", " ", d.text())
    said = [x for p in s.parts if p["k"] in ("par", "item") for x in [re.sub(r"\s*\(p\. \d+\)$", "", parts.plain(p["runs"])).strip()] if len(x) > 40]
    assert all(re.sub(r"\s+", " ", x)[:40] in whole for x in said)     # its own sentences, nothing invented


def test_wrong_wishes_are_refused(tmp_path):
    for bad in ([], [{"do": "rm"}], [{"do": "convert", "to": ["exe"]}], "x"):
        with pytest.raises(ValueError):
            tray.checked(bad)
    assert tasks.wanted("1-3, 5", 9) == [0, 1, 2, 4] or tasks.wanted("1-3, 5", 9) == [1, 2, 3, 5]
    with pytest.raises(ValueError):
        tasks.wanted("99", 9)


def test_a_job_from_start_to_end(sample, tmp_path):
    t = tray.Tray(tmp_path / "lib")
    try:
        f = t.take("tides & lamps.md", len(TEXT.encode()), io.BytesIO(TEXT.encode()))
        key = f.get("file") or f.get("id")
        j = t.start([{"file": key}], [{"do": "convert", "to": ["docx", "md"]}, {"do": "analyse"}])
        for _ in range(240):
            j = t.job(j["id"])
            if j["state"] in ("done", "failed", "stopped"):
                break
            time.sleep(.25)
        assert j["state"] == "done", j
        item = j["items"][0]
        assert not item.get("error") and len(item["files"]) >= 2 and all(r["words"][0] == r["words"][1] for r in item["receipts"] if "words" in r)
        assert t.all(j["id"]).stat().st_size > 1000
    finally:
        t.close()


def test_a_password_is_never_kept(tmp_path):
    t = tray.Tray(tmp_path / "lib")
    try:
        with pytest.raises(ValueError):
            t.keep("Locked", [{"do": "lock", "word": "harbour-1"}])
    finally:
        t.close()


def test_smaller_gives_no_second_file(tmp_path):
    import pikepdf
    p = tmp_path / "a.pdf"
    with pikepdf.new() as d:
        d.add_blank_page()
        d.save(p, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
    assert "already" in tasks.smaller(p, tmp_path / "b.pdf") and not (tmp_path / "b.pdf").exists()


# ---------- the languages ----------
def words_of(code):
    s = (WEB / f"lang-{code}.js").read_text(encoding="utf-8")
    return json.loads(s[s.index("{"):s.rindex("}") + 1])


def test_french_and_arabic_say_the_same():
    fr, ar = words_of("fr"), words_of("ar")
    assert set(fr) == set(ar) and len(fr) > 2000
    for k in fr:
        assert fr[k].strip() and ar[k].strip(), k
        assert fr[k].count("{}") <= k.count("{}") and all(x.count("{}") <= k.count("{}") for x in ar[k].split("|")), k


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_words_of_the_page(tmp_path):
    js = """
    const fs = require("fs"); global.window = global; global.localStorage = {getItem: () => null, setItem() {}}; const doc = {documentElement: {}, readyState: "loading", addEventListener() {}, write() {}, styleSheets: []};
    global.document = doc; global.addEventListener = () => {}; global.MutationObserver = class { observe() {} }; window.LOOK = {lang: process.argv[2]}; window.CAN_SAVE = true;
    const run = f => (0, eval)(fs.readFileSync(f, "utf8")); (0, eval)(fs.readFileSync(process.argv[3] + "/lang.js", "utf8")); run(process.argv[3] + "/lang-" + process.argv[2] + ".js");
    console.log(JSON.stringify(JSON.parse(process.argv[4]).map(x => window.T(x))));"""
    (tmp_path / "t.js").write_text(js, encoding="utf-8")
    say = lambda code, *t: json.loads(subprocess.run(["node", str(tmp_path / "t.js"), code, str(WEB), json.dumps(t)], capture_output=True, encoding="utf-8", check=True).stdout)
    assert say("fr", "3 files", "Quick tasks", "27 December 2026", "2.7 MB, 900 files") == ["3 fichiers", "Tâches rapides", "27 décembre 2026", "2.7 Mo, 900 fichiers"]
    assert say("ar", "1 file", "2 files", "5 files", "27 files") == ["ملف واحد", "ملفان", "5 ملفات", "27 ملفا"]
    mine = ["My files", "Lease of a two-room flat", "Exams and exercises", "A paper about lamps"]
    assert say("ar", *mine) == mine                                        # names and titles stay as they are


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows only")
def test_send_to_menu():
    from papershelf import desk
    was = desk.menu()
    try:
        assert desk.menu(True) and not desk.menu(False)
    finally:
        desk.menu(was)
