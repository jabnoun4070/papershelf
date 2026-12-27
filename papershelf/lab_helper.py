"""A Python of the reader that keeps its variables between the cells. Started by lab.py in a folder of its own.

It reads one line of JSON for each cell, and tells what happens in lines of JSON. What the cell prints, also through other programs, is caught on the way.
"""
import asyncio
import builtins
import inspect
import json
import os
import sys
import threading
import time

os.environ.setdefault("MPLBACKEND", "Agg")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != HERE]
import importlib.util  # noqa: E402

_s = importlib.util.spec_from_file_location("lab_show", os.path.join(HERE, "lab_show.py"))
show = importlib.util.module_from_spec(_s)
_s.loader.exec_module(show)
sys.path.insert(0, "")

asks, tells, lock = os.fdopen(os.dup(0), "rb"), os.fdopen(os.dup(1), "wb"), threading.Lock()
MARK = "\u2063lab-end\u2063"
size = [0]


def emit(row):
    with lock:
        tells.write(json.dumps(row).encode() + b"\n")
        tells.flush()


def catch(fd, name):
    r, w = os.pipe()
    os.dup2(w, fd)
    os.close(w)
    done = threading.Event()

    def read():
        rest = b""
        while True:
            b = os.read(r, 65536)
            if not b:
                return
            t = (rest + b).decode("utf-8", "surrogateescape")
            cutoff = next((k for k in range(1, 4) if t[-k:-k + 1 or None] and 0xdcc2 <= ord(t[-k]) <= 0xdcf4), 0)      # half a letter waits for its other half
            rest, t = (t[-cutoff:].encode("utf-8", "surrogateescape"), t[:-cutoff]) if cutoff else (b"", t)
            t = t.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
            if MARK in t:
                t = t.replace(MARK, "")
                if t:
                    say(t)
                done.set()
            elif t:
                say(t)

    def say(t):
        if size[0] < 400_000:
            size[0] += len(t)
            emit({name: t})
            if size[0] >= 400_000:
                emit({"err": "\n… (more was printed than is shown)\n"})
    threading.Thread(target=read, daemon=True).start()
    return done


def no_input(prompt=""):
    raise RuntimeError("input() cannot ask here. Write the value into the cell instead.")


def main():
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    ends = [(1, catch(1, "out")), (2, catch(2, "err"))]
    for n, fd in (("stdout", 1), ("stderr", 2)):
        setattr(sys, n, open(fd, "w", encoding="utf-8", errors="replace", newline="\n", buffering=1, closefd=False))
    ns = {"__name__": "__main__", "__builtins__": builtins, "display": lambda *v: [show.value(x, emit) for x in v] and None}
    builtins.input = no_input

    def settle():
        """All that was printed is told before the next thing."""
        for fd, done in ends:
            done.clear()
            getattr(sys, "stdout" if fd == 1 else "stderr").flush()
            os.write(fd, MARK.encode())
            done.wait(3)
    emit({"ready": sys.version.split()[0]})
    for line in asks:
        d = json.loads(line)
        size[0], before, t0 = 0, show.listed(), time.time()
        try:
            body, last, asked = show.cut(d["code"], "Cell %s" % d["n"])
            for a in asked:
                emit({"asks": a})
            v = eval(body, ns)
            if inspect.iscoroutine(v):
                asyncio.run(v)
            settle()
            if last:
                v = eval(last, ns)
                v = asyncio.run(v) if inspect.iscoroutine(v) and last.co_flags & inspect.CO_COROUTINE else v
                ns["_"] = v
                settle()
                show.value(v, emit)
            show.figures(emit)
        except KeyboardInterrupt as e:
            show.wrong(e, emit)
        except SystemExit as e:
            emit({"err": "The code ended itself (exit %s).\n" % (e.code or 0)})
        except BaseException as e:
            settle()
            show.wrong(e, emit)
            try:
                show.figures(emit)
            except Exception:
                pass
        settle()
        now = show.listed()
        new = [{"name": k, "size": v[0]} for k, v in now.items() if before.get(k) != v]
        emit({"done": True, "took": round(time.time() - t0, 2), "files": new[:60]})


main()
