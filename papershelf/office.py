"""Turn Word, PowerPoint and old Excel files into pages with a program that is already installed."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def libreoffice() -> str | None:
    p = shutil.which("soffice") or shutil.which("libreoffice")
    if p:
        return p
    for r in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""), "/Applications"):
        for t in ("LibreOffice/program/soffice.exe", "LibreOffice.app/Contents/MacOS/soffice"):
            if r and (Path(r) / t).exists():
                return str(Path(r) / t)
    return None


# Microsoft Office on Windows. The file is opened read-only and its macros stay off.
WORD = """$a=New-Object -ComObject Word.Application;$a.Visible=$false;$a.DisplayAlerts=0;$a.AutomationSecurity=3
try{$d=$a.Documents.Open($env:PS_IN,$false,$true,$false);$d.ExportAsFixedFormat($env:PS_OUT,17);$d.Close($false)}finally{if($a.Documents.Count -eq 0){$a.Quit()}}"""
SLIDES = """$a=New-Object -ComObject PowerPoint.Application;$a.AutomationSecurity=3
try{$d=$a.Presentations.Open($env:PS_IN,-1,0,0);$d.SaveAs($env:PS_OUT,32);$d.Close()}finally{if($a.Presentations.Count -eq 0){$a.Quit()}}"""      # there is only one PowerPoint: when the reader has it open, it stays open


LEFT = """$t=(Get-Date).AddSeconds(-%d);Get-CimInstance Win32_Process -Filter "Name='WINWORD.EXE' or Name='POWERPNT.EXE'"|?{$_.CommandLine -match 'Embedding|Automation' -and $_.CreationDate -ge $t}|%%{Stop-Process -Id $_.ProcessId -Force}"""


def run(ask: list, seconds: int, **more) -> int:
    """Run a program for at most some seconds. When it hangs, everything that it started ends with it: LibreOffice and Word would otherwise go on unseen."""
    win = sys.platform == "win32"
    more = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, **more, **({"creationflags": 0x08000000} if win else {"start_new_session": True})}
    p = subprocess.Popen(ask, **more)
    try:
        return p.wait(seconds)
    except BaseException:
        if win:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=30, creationflags=0x08000000)
            if ask[0] == "powershell":          # Office was started by Windows itself, so it is no child of ours
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", LEFT % (seconds + 20)], capture_output=True, timeout=60, creationflags=0x08000000)
        else:
            import signal
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                p.kill()
        p.wait(10)
        raise


def to_pdf(path: Path, target: Path, slides=False) -> str:
    """Write the pages of an office file. Returns the program used, or nothing."""
    if sys.platform == "win32" and path.suffix.lower() in (".docx", ".doc", ".docm", ".rtf", ".pptx", ".ppt", ".pptm", ".ppsx"):
        try:
            run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SLIDES if slides else WORD], 240, env={**os.environ, "PS_IN": str(path.resolve()), "PS_OUT": str(target.resolve())})
            if target.exists() and target.stat().st_size > 500:
                return "PowerPoint" if slides else "Word"
        except (OSError, subprocess.SubprocessError):
            pass
        target.unlink(missing_ok=True)
    office = libreoffice()
    if not office:
        return ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        src = Path(d) / ("in" + path.suffix.lower())
        shutil.copyfile(path, src)
        try:
            run([office, f"-env:UserInstallation={(Path(d) / 'profile').as_uri()}", "--headless", "--norestore", "--convert-to", "pdf", "--outdir", d, str(src)], 150)
        except (OSError, subprocess.SubprocessError):
            return ""
        made = Path(d) / "in.pdf"
        if made.exists() and made.stat().st_size > 500:
            shutil.copyfile(made, target)
            return "LibreOffice"
    return ""
