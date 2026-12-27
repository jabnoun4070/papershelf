"""Make Papershelf-Setup.exe: one file that installs Papershelf on Windows, with everything it needs inside.

    python tools/installer.py                    (needs the internet, uv and NSIS; works on Windows, Linux and macOS)

It installs for the current user only, so Windows asks for no administrator. Inside are Python, the packages, the engine that reads photographs, and Tesseract with French, English and Arabic.
The models of the eyes and the mind of the spirit are still fetched later, when the reader asks for them.

Beside it stands Papershelf-Update-VERSION-partsN.zip: the program alone, a few MB, for those who have Papershelf already. For a change of the program only, it is made alone in a few seconds:

    python tools/installer.py --update-only

Python comes from python-build-standalone (through uv), the Microsoft runtime from the package msvc-runtime,
Tesseract from the build of the University of Mannheim and its languages from tessdata_fast, the rest from PyPI. 7-Zip opens the build of Tesseract.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = re.search(r'^version = "(.+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)[1]
PARTS = int(re.search(r"^ENGINE = (\d+)", (ROOT / "papershelf" / "__init__.py").read_text(encoding="utf-8"), re.M)[1])
MINOR = "12"
ENGINE = ["onnxruntime", "opencv-python-headless", "numpy>=2.1,<2.2"]          # this numpy also runs under Wine, where the installer is tested
RUNTIME = ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")
LEAVE = ("Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/turtle.py", "Lib/ensurepip", "Lib/venv", "Lib/site-packages", "Lib/pydoc_data", "tcl", "include", "libs", "Scripts", "share", "BUILD",
         "DLLs/_tkinter.pyd", "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "DLLs/_testcapi.pyd", "DLLs/_testinternalcapi.pyd")
READER = ("https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe",
          "c885fff6998e0608ba4bb8ab51436e1c6775c2bafc2559a19b423e18678b60c9")
LETTERS = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/{}.traineddata"
NEEDS = ("tesseract.exe", "zlib1.dll", *(f"lib{n}.dll" for n in (          # what tesseract.exe loads; the rest of that build only trains new languages
    "archive-13", "b2-1", "bz2-1", "crypto-3-x64", "deflate", "expat-1", "gcc_s_seh-1", "gif-7", "iconv-2", "jbig-0", "jpeg-8", "leptonica-6", "Lerc", "lz4", "lzma-5", "openjp2-7", "png16-16", "sharpyuv-0",
    "stdc++-6", "tesseract-5", "tiff-6", "webp-7", "webpmux-3", "winpthread-1", "zstd")))
OTHERS = """Papershelf carries the work of others. Each part keeps its own licence.

Python                      Python Software Foundation licence, python\\LICENSE.txt
Python packages             their licences are in app, in the folders that end with .dist-info
Tesseract, its languages    Apache License 2.0, tesseract\\LICENSE. Built by the University Library of Mannheim, github.com/UB-Mannheim/tesseract
Libraries of Tesseract      Leptonica, libtiff, libjpeg, libpng, libwebp, OpenJPEG, giflib, zlib, zstd, lz4, xz, bzip2, libarchive, expat, OpenSSL and others, from msys2.org; libiconv is under the LGPL
Three.js, KaTeX             their licences are with their files, in app\\papershelf\\web
"""


def run(*a, **k):
    return subprocess.run([str(x) for x in a], check=True, **k)


def fetch(url: str, to: Path, sha: str = "") -> Path:
    with urllib.request.urlopen(url, timeout=120) as r, open(to, "wb") as f:
        shutil.copyfileobj(r, f)
    if sha and hashlib.sha256(to.read_bytes()).hexdigest() != sha:
        sys.exit(f"{url} is not the file that was expected.")
    return to


def reader(top: Path) -> None:
    """Tesseract, so that scans and pictures are read without installing anything else."""
    seven = shutil.which("7z") or shutil.which("7za") or next((str(p) for r in (os.environ.get("ProgramFiles"),) if r and (p := Path(r) / "7-Zip" / "7z.exe").is_file()), None)
    if not seven:
        sys.exit("7-Zip was not found. Install it from 7-zip.org (Linux: apt install p7zip-full).")
    box, to = top.parent / "reader", top / "tesseract"
    run(seven, "x", "-y", f"-o{box}", fetch(READER[0], top.parent / "reader.exe", READER[1]), stdout=subprocess.DEVNULL)
    (to / "tessdata").mkdir(parents=True)
    strip = shutil.which("x86_64-w64-mingw32-strip") or (shutil.which("strip") if os.name == "nt" else None)
    for n in NEEDS:
        shutil.copy(box / n, to / n)
        if strip:                               # this build carries 100 MB of notes for programmers
            run(strip, to / n)
    for d in ("configs", "tessconfigs"):
        shutil.copytree(box / "tessdata" / d, to / "tessdata" / d)
    shutil.copy(box / "tessdata" / "pdf.ttf", to / "tessdata")
    shutil.copy(box / "doc" / "LICENSE", to / "LICENSE")
    for n in ("eng", "fra", "ara", "osd"):
        fetch(LETTERS.format(n), to / "tessdata" / f"{n}.traineddata")


def stage(top: Path, python: Path | None) -> None:
    """Everything the installer will carry, as it will stand on the disk."""
    tmp = top.parent
    if not python:
        run("uv", "python", "install", "--no-bin", f"cpython-3.{MINOR}-windows-x86_64-none")
        where = Path(subprocess.run(["uv", "python", "dir"], check=True, capture_output=True, text=True).stdout.strip())
        python = sorted(where.glob(f"cpython-3.{MINOR}.*-windows-x86_64-none"))[-1]
    py, app = top / "python", top / "app"
    shutil.copytree(python, py, ignore_dangling_symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "*.pdb"))
    for n in LEAVE:
        p = py / n
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    # this Python looks only at its own library and at the packages beside it, whatever else is installed on the computer
    (py / f"python3{MINOR}._pth").write_text("Lib\nDLLs\n..\\app\n", encoding="ascii")
    pip = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--target", app, "--platform", "win_amd64", "--python-version", f"3.{MINOR}", "--implementation", "cp", "--only-binary", ":all:"]
    own = tmp / "own"
    run(sys.executable, "-m", "pip", "wheel", "--quiet", "--disable-pip-version-check", "--no-deps", "-w", own, ROOT)
    run(*pip, next(own.glob("*.whl")), *ENGINE)
    ms = tmp / "ms"
    run(*[ms if x is app else x for x in pip], "--no-deps", "msvc-runtime")
    for n in RUNTIME:
        found = next(ms.rglob(n), None)
        if found and not (py / n).exists():
            shutil.copy(found, py / n)
    if not (py / "msvcp140.dll").exists():
        sys.exit("The Microsoft runtime was not found in the package msvc-runtime.")
    for d in [*app.rglob("__pycache__"), app / "bin", *[p for p in app.rglob("tests") if p.is_dir() and p.relative_to(app).parts[0] in ("sympy", "numpy", "mpmath", "reportlab")], app / "isympy.py", app / "share"]:
        shutil.rmtree(d, ignore_errors=True) if d.is_dir() else d.unlink(missing_ok=True)
    same = shutil.which(f"python3.{MINOR}") or (sys.executable if sys.version_info[1] == int(MINOR) else None)
    if same:                                    # ready to run, so the first start is not slower than the others
        subprocess.run([same, "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", str(app), str(py / "Lib")], stdout=subprocess.DEVNULL)
    reader(top)
    shutil.copy(ROOT / "LICENSE", top / "LICENSE.txt")
    (top / "OTHER LICENSES.txt").write_text(OTHERS, encoding="utf-8", newline="\r\n")
    shutil.copy(ROOT / "papershelf" / "web" / "icon.ico", top / "papershelf.ico")


def small(folder: Path, out: Path) -> Path:
    """The update: this version of the program, without Python and the packages."""
    sys.path.insert(0, str(ROOT))
    from papershelf.update import pack
    return pack(folder, out / f"Papershelf-Update-{VERSION}-parts{PARTS}.zip", VERSION, PARTS)


def alone(out: Path) -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        to = Path(tmp) / "papershelf"
        shutil.copytree(ROOT / "papershelf", to, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        same = shutil.which(f"python3.{MINOR}") or (sys.executable if sys.version_info[1] == int(MINOR) else None)
        if same:
            subprocess.run([same, "-m", "compileall", "-q", "--invalidation-mode", "unchecked-hash", "-s", tmp, str(to)], stdout=subprocess.DEVNULL)
        return small(to, out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--python", type=Path, help="a folder with a Python for Windows, 64 bits, instead of the one from uv")
    ap.add_argument("-o", "--out", type=Path, default=ROOT / "dist" / "Papershelf-Setup.exe")
    ap.add_argument("--update-only", action="store_true", help="make only the small update")
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.update_only:
        p = alone(a.out.parent)
        return print(f"{p}  {p.stat().st_size / 1e6:.1f} MB")
    nsis = shutil.which("makensis") or next((str(p) for r in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")) if r and (p := Path(r) / "NSIS" / "makensis.exe").is_file()), None)
    if not nsis:
        sys.exit("NSIS was not found. Install it from nsis.sourceforge.io (Linux: apt install nsis).")
    with tempfile.TemporaryDirectory() as tmp:
        top = Path(tmp) / "Papershelf"
        top.mkdir()
        stage(top, a.python)
        p = small(top / "app" / "papershelf", a.out.parent)
        print(f"{p}  {p.stat().st_size / 1e6:.1f} MB")
        size = sum(p.stat().st_size for p in top.rglob("*") if p.is_file()) // 1024
        wide = any((d / "zlib-amd64-unicode").is_file() for d in (Path(nsis).parent / "Stubs", Path("/usr/share/nsis/Stubs")))
        run(nsis, "-V2", *(["-DWIDE"] if wide else []), f"-DSEP={os.sep}", "-INPUTCHARSET", "UTF8", f"-DVERSION={VERSION}", f"-DFROM={top}", f"-DOUT={a.out.resolve()}", f"-DSIZE={size}", f"-DART={ROOT / 'tools' / 'welcome.bmp'}", ROOT / "tools" / "setup.nsi")
    print(f"{a.out}  {a.out.stat().st_size / 1e6:.0f} MB, {size / 1024:.0f} MB when installed")


if __name__ == "__main__":
    main()
