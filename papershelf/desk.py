"""Papershelf as a program of its own on Windows: a window without tabs, an icon beside the clock, one key from anywhere, a shortcut on the desktop.

Everything here uses only what Windows already has (ctypes), so nothing more is installed. On other systems the window still opens.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

WIN = sys.platform == "win32"
KEYS = (("Ctrl+Alt+P", 0x50), ("Ctrl+Alt+L", 0x4C), ("Ctrl+Alt+F9", 0x78))        # the first one that no other program has taken
SMALL = (820, 620)
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
ICON = Path(__file__).parent / "web" / "icon.ico"


def quiet() -> None:
    """Without a console, every helper program would flash a black window. This keeps them hidden, in the reading processes too."""
    if WIN and Path(sys.executable).name.lower().startswith("pythonw") and not getattr(subprocess, "_papershelf", False):
        first = subprocess.Popen.__init__

        def hidden(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
            first(self, *a, **k)
        subprocess.Popen.__init__, subprocess._papershelf = hidden, True


def browser() -> str | None:
    """A browser that can show a page as a window of its own. The one the reader uses comes first."""
    if not WIN:
        return next((p for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser") if (p := shutil.which(n))), None)
    own = ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
            own = winreg.QueryValueEx(k, "ProgId")[0].lower()
    except OSError:
        pass
    tails = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe", r"BraveSoftware\Brave-Browser\Application\brave.exe"]
    tails.sort(key=lambda t: not ("chrome" in own and "chrome.exe" in t or "brave" in own and "brave" in t))
    for t in tails:
        for r in (os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")):
            if r and (p := Path(r) / t).is_file():
                return str(p)
    return None


def window(url: str, size=None) -> None:
    b = browser()
    if b:
        try:
            subprocess.Popen([b, f"--app={url}", *([f"--window-size={size[0]},{size[1]}"] if size else [])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, close_fds=True)
            return
        except OSError:
            pass
    import webbrowser
    webbrowser.open(url)


def tell(text: str) -> None:
    """Say something when there is no console to write in."""
    if WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Papershelf", 0x40)
    else:
        print(text)


def choose(title="Choose the folder that holds your files", start="") -> str:
    """The folder window of Windows itself, for a Python without tkinter. It opens at start, in front of the other windows."""
    if not WIN:
        return ""
    import ctypes
    from ctypes import wintypes as w

    class Ask(ctypes.Structure):
        _fields_ = [("owner", w.HWND), ("root", ctypes.c_void_p), ("name", w.LPWSTR), ("title", w.LPCWSTR), ("flags", w.UINT), ("fn", ctypes.c_void_p), ("param", w.LPARAM), ("image", ctypes.c_int)]
    shell, ole = ctypes.windll.shell32, ctypes.windll.ole32
    shell.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, w.LPWSTR]
    user, back = ctypes.windll.user32, ctypes.WINFUNCTYPE(ctypes.c_int, w.HWND, w.UINT, w.LPARAM, w.LPARAM)
    user.SendMessageW.argtypes, user.SetForegroundWindow.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPCWSTR], [w.HWND]

    @back
    def ready(win, msg, _a, _b):
        if msg == 1:                             # the window stands: go to the folder, and to the front
            if start:
                user.SendMessageW(win, 0x400 + 103, 1, start)
            user.SetForegroundWindow(win)
        return 0
    ole.CoInitialize(None)
    name, path = ctypes.create_unicode_buffer(260), ctypes.create_unicode_buffer(1024)
    got = shell.SHBrowseForFolderW(ctypes.byref(Ask(None, None, ctypes.cast(name, w.LPWSTR), title, 0x41, ctypes.cast(ready, ctypes.c_void_p), 0, 0)))
    return path.value if got and shell.SHGetPathFromIDListW(got, path) else ""


def command() -> list[str]:
    exe = Path(sys.executable)
    quiet_one = exe.with_name("pythonw.exe")
    return [str(quiet_one if WIN and quiet_one.is_file() else exe), "-I", "-m", "papershelf", "app"]


def startup(on: bool | None = None) -> bool:
    """Whether Papershelf starts with Windows, without showing its window. Give a value to change it."""
    if not WIN:
        return False
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_ALL_ACCESS) as k:
        if on:
            winreg.SetValueEx(k, "Papershelf", 0, winreg.REG_SZ, subprocess.list2cmdline([*command(), "--hidden"]))
        elif on is False:
            try:
                winreg.DeleteValue(k, "Papershelf")
            except FileNotFoundError:
                pass
        try:
            winreg.QueryValueEx(k, "Papershelf")
            return True
        except FileNotFoundError:
            return False


def shortcut() -> bool:
    """An icon on the desktop and in the Start menu."""
    if not WIN:
        return False
    exe, *args = command()
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    made = f"$l.TargetPath={q(exe)};$l.Arguments={q(subprocess.list2cmdline(args))};$l.IconLocation={q(str(ICON) + ',0')};$l.WorkingDirectory={q(Path.home())};$l.Description='Your files as a library';$l.Save()"
    script = "$s=New-Object -ComObject WScript.Shell;" + "".join(f"$l=$s.CreateShortcut((Join-Path ([Environment]::GetFolderPath('{where}')) 'Papershelf.lnk'));{made};" for where in ("Desktop", "Programs"))
    try:
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], capture_output=True, timeout=60, creationflags=0x08000000).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def menu(on: bool | None = None) -> bool:
    """“Papershelf: do something” under Send to, in the menu of the right mouse button. Give a value to change it."""
    place = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "SendTo"
    if not WIN or not place.is_dir():
        return False
    link = place / "Papershelf quick tasks.lnk"
    if on:
        exe, *args = command()
        q = lambda s: "'" + str(s).replace("'", "''") + "'"
        script = f"$l=(New-Object -ComObject WScript.Shell).CreateShortcut({q(link)});$l.TargetPath={q(exe)};$l.Arguments={q(subprocess.list2cmdline([*args[:-1], 'do']))};$l.IconLocation={q(str(ICON) + ',0')};$l.Description='Convert, extract, analyse';$l.Save()"
        try:
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], capture_output=True, timeout=60, creationflags=0x08000000)
        except (OSError, subprocess.SubprocessError):
            pass
    elif on is False:
        link.unlink(missing_ok=True)
    return link.exists()


class Desk:
    """The icon beside the clock and the key. `run` keeps the program alive until the reader quits."""

    def __init__(self, url: str, secret: str | None = None):
        self.url, self.secret, self.key, self.app, self.last = url, secret, "", True, 0.0
        self.end, self.hwnd = threading.Event(), None
        self.say, self.told = None, ""

    def state(self) -> dict:
        return {"key": self.key, "startup": startup(), "windows": WIN}

    def open(self):
        from .gate import address
        window(address(self.url, self.secret))

    def browse(self):
        import webbrowser

        from .gate import address
        webbrowser.open(address(self.url, self.secret, "list.html"))

    def search(self):
        if time.monotonic() - self.last > .6:
            self.last = time.monotonic()
            from .gate import address
            window(address(self.url, self.secret, "quick.html"), SMALL)

    def menu(self, on=None):
        return menu(on) if WIN else None

    def tasks(self, files=()):
        """The small window with the quick tasks, with some files already on the tray."""
        from .gate import address
        window(address(self.url, self.secret, "quick.html") + ("#do=" + ",".join(files)), SMALL)

    def reminders(self):
        self.told = "reminders"
        self.about()

    def notify(self, r: dict):
        """A few words from Windows beside the clock. A click opens what they are about."""
        if self.say:
            self.say(r)
        else:
            from .remind import shout
            shout(r)

    def who(self):
        self.told = "about"
        self.about()

    def about(self):
        from .gate import address
        window(address(self.url, self.secret, f"list.html#/{self.told}" if self.told else ""))

    def quit(self):
        self.end.set()
        if self.hwnd:
            import ctypes
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(self.hwnd), 0x0010, 0, 0)

    def run(self):
        try:
            if WIN:
                self._icon()
            else:
                self.end.wait()
        except KeyboardInterrupt:
            pass
        except Exception as e:                  # no icon is no reason to stop the library
            print("The icon beside the clock could not be shown:", e, flush=True)
            self.end.wait()

    def _icon(self):
        import ctypes
        from ctypes import wintypes as w
        user, shell, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("shell32"), ctypes.WinDLL("kernel32")
        LRESULT, PROC = ctypes.c_ssize_t, ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class Class(ctypes.Structure):
            _fields_ = [("style", w.UINT), ("proc", PROC), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", w.HINSTANCE), ("icon", w.HANDLE), ("cursor", w.HANDLE), ("brush", w.HANDLE), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

        class Note(ctypes.Structure):
            _fields_ = [("size", w.DWORD), ("hwnd", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("msg", w.UINT), ("icon", w.HANDLE), ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD), ("info", w.WCHAR * 256), ("version", w.UINT),
                        ("title", w.WCHAR * 64), ("iflags", w.DWORD), ("guid", ctypes.c_byte * 16), ("big", w.HANDLE)]
        for f, res, args in ((user.DefWindowProcW, LRESULT, [w.HWND, w.UINT, w.WPARAM, w.LPARAM]), (user.CreateWindowExW, w.HWND, [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]), (user.LoadImageW, w.HANDLE, [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT]),
                             (user.CreatePopupMenu, w.HMENU, []), (user.AppendMenuW, w.BOOL, [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR]), (user.TrackPopupMenu, w.BOOL, [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.LPVOID]), (user.DestroyMenu, w.BOOL, [w.HMENU]), (user.SetForegroundWindow, w.BOOL, [w.HWND]),
                             (user.RegisterHotKey, w.BOOL, [w.HWND, ctypes.c_int, w.UINT, w.UINT]), (user.GetMessageW, ctypes.c_int, [w.LPVOID, w.HWND, w.UINT, w.UINT]), (user.DestroyWindow, w.BOOL, [w.HWND]), (shell.Shell_NotifyIconW, w.BOOL, [w.DWORD, w.LPVOID]), (kernel.GetModuleHandleW, w.HMODULE, [w.LPCWSTR])):
            f.restype, f.argtypes = res, args
        again = user.RegisterWindowMessageW("TaskbarCreated")
        note = Note()

        def menu(h):
            m, at = user.CreatePopupMenu(), w.POINT()
            on = startup()
            for n, t in ((1, "Open the library"), (2, "Search" + (f"\t{self.key}" if self.key else "")), (5, "Quick tasks"), (6, "Reminders"), (0, None), (3, "Start with Windows"), (7, "About Papershelf"), (0, None), (4, "Quit Papershelf")):
                user.AppendMenuW(m, 0x800 if not n else 0x8 if n == 3 and on else 0, n, t)
            user.GetCursorPos(ctypes.byref(at))
            user.SetForegroundWindow(h)
            n = user.TrackPopupMenu(m, 0x100 | 0x20, at.x, at.y, 0, h, None)
            user.DestroyMenu(m)
            if n == 3:
                startup(not on)
            elif n:
                {1: self.open, 2: self.search, 4: self.quit, 5: self.tasks, 6: self.reminders, 7: self.who}[n]()

        def proc(h, msg, a, b):
            if msg == 0x0312:
                self.search()
            elif msg == 0x8001:                 # the mouse on the icon
                if b & 0xFFFF == 0x0202:
                    self.open()
                elif b & 0xFFFF == 0x0205:
                    menu(h)
                elif b & 0xFFFF == 0x0405:      # the reader pressed the words of a reminder
                    self.about()
            elif msg == again:                  # the taskbar was started again
                shell.Shell_NotifyIconW(0, ctypes.byref(note))
            elif msg == 0x0010:
                user.DestroyWindow(h)
            elif msg == 0x0002:
                shell.Shell_NotifyIconW(2, ctypes.byref(note))
                user.PostQuitMessage(0)
            else:
                return user.DefWindowProcW(h, msg, a, b)
            return 0
        keep = PROC(proc)
        inst = kernel.GetModuleHandleW(None)
        cls = Class(0, keep, 0, 0, inst, None, None, None, None, "PapershelfDesk")
        user.RegisterClassW(ctypes.byref(cls))
        h = self.hwnd = user.CreateWindowExW(0, "PapershelfDesk", "Papershelf", 0, 0, 0, 0, 0, None, None, inst, None)
        if not h:
            raise OSError("no window")
        for n, (name, code) in enumerate(KEYS, 1):
            if user.RegisterHotKey(h, n, 0x4000 | 0x2 | 0x1, code):          # no repeat, Ctrl, Alt
                self.key = name
                break
        note.size, note.hwnd, note.id, note.flags, note.msg = ctypes.sizeof(Note), h, 1, 7, 0x8001
        note.icon = user.LoadImageW(None, str(ICON), 1, 0, 0, 0x10 | 0x40)
        note.tip = "Papershelf" + (f", search with {self.key}" if self.key else "")
        shell.Shell_NotifyIconW(0, ctypes.byref(note))

        def say(r):
            words = Note.from_buffer_copy(note)
            words.flags, words.title, words.info, words.iflags = 0x10, r["title"][:62], r["text"][:250], 0x4 | 0x80      # with the icon of the program, silent hours respected
            words.big = note.icon
            self.told = r.get("go", "")
            shell.Shell_NotifyIconW(1, ctypes.byref(words))
        self.say = say
        m = w.MSG()
        while not self.end.is_set() and user.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            user.TranslateMessage(ctypes.byref(m))
            user.DispatchMessageW(ctypes.byref(m))
        shell.Shell_NotifyIconW(2, ctypes.byref(note))
        self.end.set()
