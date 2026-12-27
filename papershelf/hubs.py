"""GitHub and Hugging Face: look for programs, models and datasets, see what they are, and bring them to the shelves.

Only the words that are typed and the name of what is opened leave the computer. A key is not needed; with one, GitHub answers more often,
and a notebook can be sent to a secret gist to open it in Colab. That is the only thing that is ever sent, and only by a button that says so.
"""
from __future__ import annotations

import csv
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__, locker, vault

AGENT = f"Papershelf/{__version__} (https://github.com/jabnoun4070/papershelf)"
GH, HF, ROWS = "https://api.github.com", "https://huggingface.co", "https://datasets-server.huggingface.co"
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[\w.-]{1,100}")
NAME = re.compile(r"[\w.-]{1,96}(?:/[\w.-]{1,96})?")
MOST = 200_000_000
q = urllib.parse.quote


def _open(url: str, out=None, wait=25, body=None, kind="application/json"):
    host = urllib.parse.urlsplit(url).hostname or ""
    where = "GitHub" if "github" in host else "Hugging Face"
    key = locker.get(out, "github" if where == "GitHub" else "mind-huggingface") if out else ""
    head = {"User-Agent": AGENT, "Accept": kind, **({"Authorization": f"Bearer {key}"} if key and key != "-" and host in ("api.github.com", "huggingface.co", "datasets-server.huggingface.co") else {})}
    if host == "api.github.com":
        head["X-GitHub-Api-Version"] = "2022-11-28"
        head["Accept"] = "application/vnd.github+json" if kind == "application/json" else kind
    try:
        return urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, {**head, **({"Content-Type": "application/json"} if body is not None else {})}), timeout=wait)
    except urllib.error.HTTPError as e:
        left = e.headers.get("X-RateLimit-Remaining") if e.headers else None
        if e.code == 429 or e.code == 403 and left == "0":
            raise ValueError(f"The limit of {where} for this hour is reached. " + ("With a key of your account it answers more often." if not key else "Try again later.")) from None
        if e.code == 401:
            raise ValueError(f"{where} does not accept this key any more. Get a new one.") from None
        if e.code in (403, 451):
            raise ValueError(f"{where} does not show this to everybody. Its owner asks for a sign-in on the site.") from None
        if e.code in (404, 410):
            raise LookupError(url) from None
        if e.code == 422:
            raise ValueError("The question could not be understood. Try other words.") from None
        raise ValueError(f"{where} has a problem of its own ({e.code}). Try again later.") from None
    except (OSError, http.client.HTTPException):
        raise ValueError(f"{where} does not answer. Is this computer connected to the internet?") from None


def _json(url, out=None, **k):
    with _open(url, out, **k) as r:
        try:
            return json.loads(r.read(40_000_000))
        except ValueError:
            raise ValueError("The answer could not be read. Try again later.") from None


def _text(url, out=None, most=2_000_000) -> str:
    with _open(url, out, kind="*/*") as r:
        return r.read(most).decode("utf-8", "replace")


# ---------- GitHub ----------
def _repo(d: dict) -> dict:
    lic = (d.get("license") or {}).get("spdx_id") or ""
    return {"id": d["full_name"], "say": d.get("description") or "", "stars": d.get("stargazers_count") or 0, "forks": d.get("forks_count") or 0, "lang": d.get("language") or "", "licence": "" if lic == "NOASSERTION" else lic, "at": (d.get("pushed_at") or "")[:10], "size": (d.get("size") or 0) * 1024, "branch": d.get("default_branch") or "main", "topics": (d.get("topics") or [])[:8], "old": bool(d.get("archived")), "url": d.get("html_url") or f"https://github.com/{d['full_name']}"}


def repos(out, text: str, order="", lang="") -> dict:
    text = " ".join(str(text or "").split())[:200]
    if not text:
        raise ValueError("Type what you look for.")
    m = re.match(r"(?:https?://)?github\.com/([\w-]+/[\w.-]+)", text) or re.fullmatch(f"({REPO.pattern})", text)
    if m:
        try:
            return {"rows": [_repo(_json(f"{GH}/repos/{m[1].removesuffix('.git')}", out))], "count": 1}
        except LookupError:
            text = m[1].replace("/", " ")
    ask = text + (f" language:{lang}" if re.fullmatch(r"[A-Za-z+#-]{1,20}", lang or "") else "")
    d = _json(f"{GH}/search/repositories?" + urllib.parse.urlencode({"q": ask, "per_page": 30, **({"sort": order, "order": "desc"} if order in ("stars", "updated") else {})}), out)
    return {"rows": [_repo(x) for x in d.get("items") or []], "count": d.get("total_count") or 0}


def repo(out, name: str) -> dict:
    """One repository: its facts, its README, its notebooks and its newest version."""
    if not REPO.fullmatch(name or ""):
        raise ValueError("The request could not be read.")
    try:
        r = _repo(_json(f"{GH}/repos/{name}", out))
    except LookupError:
        raise ValueError("This repository is not there any more, or it is private.") from None
    try:
        tree = _json(f"{GH}/repos/{r['id']}/git/trees/{q(r['branch'])}?recursive=1", out).get("tree") or []
    except LookupError:                         # an empty one
        tree = []
    files = [{"path": t["path"], "size": t.get("size") or 0} for t in tree if t.get("type") == "blob"]
    r["n"], r["bytes"] = len(files), sum(f["size"] for f in files)
    r["files"] = [f for f in files if re.search(r"\.(?:ipynb|py|md|pdf|csv|tsv|xlsx|json|txt|bib|tex|r|jl)$", f["path"], re.I) and f["size"] < 30_000_000][:400]
    head = next((f["path"] for f in files if re.fullmatch(r"readme(?:\.(?:md|rst|txt|markdown))?", f["path"], re.I)), "")
    r["readme"] = _text(raw(r["id"], r["branch"], head), most=300_000) if head else ""
    try:
        v = _json(f"{GH}/repos/{r['id']}/releases/latest", out)
        r["newest"] = {"name": v.get("name") or v.get("tag_name"), "at": (v.get("published_at") or "")[:10]}
    except (LookupError, ValueError):
        r["newest"] = None
    r["followed"] = r["id"] in state(out)["repos"]
    return r


def raw(name, branch, path) -> str:
    return f"https://raw.githubusercontent.com/{name}/{q(branch, safe='/')}/{q(path)}"


def colab(name, branch, path) -> str:
    return f"https://colab.research.google.com/github/{name}/blob/{q(branch, safe='/')}/{q(path)}"


def _save(url: str, p: Path, step, most=MOST, out=None) -> int:
    part, n = p.with_name(p.name + ".part"), 0
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _open(url, out, wait=60, kind="*/*") as r, open(part, "wb") as w:
            size = int(r.headers.get("Content-Length") or 0)
            if size > most:
                raise ValueError(f"This is too large to bring here ({size / 1e6:,.0f} MB). Open it on the site.")
            while b := r.read(1 << 18):
                n += len(b)
                if n > most:
                    raise ValueError(f"This is too large to bring here (more than {most / 1e6:,.0f} MB). Open it on the site.")
                w.write(b)
                step(n // 100_000 / 10, size // 100_000 / 10)
        part.replace(p)
    except (OSError, http.client.HTTPException) as e:
        raise ValueError("The download stopped. Check the connection and press the button again.") from e
    finally:
        part.unlink(missing_ok=True)
    return n


def take_repo(out, folder: Path, name: str, branch: str, path="", step=lambda *a: None) -> str:
    """The whole repository as one zip, or one of its files, into “From GitHub”."""
    from .spells import fresh, safe
    if not REPO.fullmatch(name or "") or not re.fullmatch(r"[\w./-]{1,200}", branch or "") or ".." in path:
        raise ValueError("The request could not be read.")
    short = safe(name.replace("/", " - "))
    try:
        if path:
            p = fresh(folder / "From GitHub" / short, safe(Path(path).name))
            _save(raw(name, branch, path), p, step)
        else:
            p = fresh(folder / "From GitHub", f"{short}.zip")
            _save(f"https://codeload.github.com/{name}/zip/refs/heads/{q(branch, safe='/')}", p, step)
    except LookupError:
        raise ValueError("This file is no longer there.") from None
    from .post import stamp
    stamp(p)
    return f"{p.name} is in your folder “From GitHub”."


def peek(name: str, branch: str, path: str) -> str:
    if not REPO.fullmatch(name or "") or ".." in path:
        raise ValueError("The request could not be read.")
    try:
        return _text(raw(name, branch, path), most=3_000_000)
    except LookupError:
        raise ValueError("This file is no longer there.") from None


def gist(out, title: str, file: str, text: str) -> str:
    """The notebook as a secret gist of the reader, to open it in Colab. Returns the address in Colab."""
    if not locker.get(out, "github"):
        raise ValueError("This needs a key of your GitHub account.")
    try:
        d = _json(f"{GH}/gists", out, body={"description": title[:200], "public": False, "files": {file: {"content": text}}}, wait=40)
    except (LookupError, ValueError) as e:
        if isinstance(e, LookupError) or "everybody" in str(e):
            raise ValueError("This key may not write gists. Make one that may.") from None
        raise
    who = (d.get("owner") or {}).get("login") or ""
    return f"https://colab.research.google.com/gist/{who}/{d['id']}/{q(file)}"


def who(out) -> str:
    """Whose key it is that is kept."""
    return _json(f"{GH}/user", out).get("login") or "GitHub"


def key(out, text: str) -> str:
    """Try a key of GitHub, then keep it. Returns whose it is."""
    k = re.sub(r"\s", "", str(text or ""))
    if not k:
        locker.put(out, "github", "")
        return ""
    if not re.fullmatch(r"gh[a-z]_\w{20,255}|github_pat_\w{20,255}", k):
        raise ValueError("This does not look like a key of GitHub. It begins with ghp_ or github_pat_. Never type your password here.")
    old = locker.get(out, "github")
    locker.put(out, "github", k)
    try:
        return who(out)
    except (ValueError, LookupError) as e:
        locker.put(out, "github", old)
        raise ValueError("GitHub does not accept this key." if "accept" in str(e) or isinstance(e, LookupError) else str(e)) from None


# ---------- Hugging Face ----------
def _licence(tags) -> str:
    return next((t[8:] for t in tags or [] if isinstance(t, str) and t.startswith("license:")), "")


def _hub(d: dict, kind: str) -> dict:
    tags = d.get("tags") or []
    r = {"id": d.get("id") or d.get("modelId") or "", "kind": kind, "loads": d.get("downloads") or 0, "likes": d.get("likes") or 0, "task": d.get("pipeline_tag") or next((t[16:] for t in tags if str(t).startswith("task_categories:")), ""), "licence": _licence(tags), "at": str(d.get("lastModified") or d.get("createdAt") or "")[:10], "gated": bool(d.get("gated")), "langs": [t for t in (str(t).removeprefix("language:") for t in tags) if t in ("en", "fr", "ar", "de", "es", "multilingual")][:6], "papers": [t[6:] for t in tags if str(t).startswith("arxiv:")][:4]}
    r["url"] = f"{HF}/{'datasets/' if kind == 'datasets' else 'spaces/' if kind == 'spaces' else ''}{r['id']}"
    return r


def hub(out, kind: str, text: str, order="downloads", lang="") -> dict:
    if kind not in ("models", "datasets"):
        raise ValueError("The request could not be read.")
    text = " ".join(str(text or "").split())[:200]
    m = re.match(r"(?:https?://)?huggingface\.co/(datasets/)?([\w.-]+/[\w.-]+)", text)
    if m:
        return {"rows": [_hub(_json(f"{HF}/api/{'datasets' if m[1] else 'models'}/{m[2]}", out), "datasets" if m[1] else "models")]}
    ask = [("search", text), ("sort", order if order in ("downloads", "likes", "lastModified") else "downloads"), ("direction", "-1"), ("limit", "40"), ("full", "true")]
    if lang in ("en", "fr", "ar"):
        ask.append(("filter", f"language:{lang}" if kind == "datasets" else lang))
    try:
        d = _json(f"{HF}/api/{kind}?" + urllib.parse.urlencode(ask), out)
    except LookupError:
        d = []
    return {"rows": [_hub(x, kind) for x in d if isinstance(x, dict)][:40]}


def card(out, kind: str, name: str) -> dict:
    """One model or dataset: its facts, its card, its files, and whether it fits this computer."""
    from .lab import fits
    if kind not in ("models", "datasets") or not NAME.fullmatch(name or ""):
        raise ValueError("The request could not be read.")
    try:
        d = _json(f"{HF}/api/{kind}/{name}?blobs=true", out)
    except LookupError:
        raise ValueError("This is not on Hugging Face any more, or it is private.") from None
    r = _hub(d, kind)
    files = [{"path": s.get("rfilename") or "", "size": (s.get("lfs") or {}).get("size") or s.get("size") or 0, "sha": (s.get("lfs") or {}).get("sha256") or ""} for s in d.get("siblings") or []]
    r["bytes"] = sum(f["size"] for f in files)
    if kind == "models":
        weights = [f for f in files if re.search(r"\.safetensors$", f["path"])] or [f for f in files if re.search(r"(?:pytorch_model|model).*\.bin$|\.(?:pt|pth|onnx|h5|ckpt)$", f["path"])]
        r["weight"] = sum(f["size"] for f in weights)
        r["params"] = ((d.get("safetensors") or {}).get("total") or (d.get("gguf") or {}).get("total")) or 0
        r["fits"] = fits(r["weight"]) if r["weight"] else ""
        r["minds"] = sorted(({**f, "fits": fits(f["size"])} for f in files if f["path"].lower().endswith(".gguf") and "mmproj" not in f["path"].lower() and not re.search(r"-\d{5}-of-\d{5}", f["path"]) and f["size"]), key=lambda f: f["size"])[:40]
        r["library"] = d.get("library_name") or ""
    r["files"] = [f for f in files if f["path"] not in (".gitattributes",)][:200]
    try:
        t = _text(f"{r['url']}/raw/main/README.md", out, 200_000)
        r["readme"] = re.sub(r"\A---\n.*?\n---\n", "", t, flags=re.S).strip()
    except (LookupError, ValueError):
        r["readme"] = ""
    return r


def splits(out, name: str) -> list[dict]:
    if not NAME.fullmatch(name or ""):
        raise ValueError("The request could not be read.")
    try:
        d = _json(f"{ROWS}/splits?dataset={q(name, safe='')}", out)
    except LookupError:
        raise ValueError("Hugging Face cannot show the rows of this dataset. Its files are on the site.") from None
    sizes = {}
    try:
        for s in ((_json(f"{ROWS}/size?dataset={q(name, safe='')}", out).get("size") or {}).get("splits") or []):
            sizes[s.get("config"), s.get("split")] = s.get("num_rows")
    except (LookupError, ValueError):
        pass
    return [{"config": s["config"], "split": s["split"], "n": sizes.get((s["config"], s["split"]))} for s in d.get("splits") or []][:200]


def _cell(v):
    if isinstance(v, dict) and "src" in v:      # a picture or a sound lives on the site
        return f"[{'sound' if 'type' in v else 'picture'}]"
    if isinstance(v, list) and v and isinstance(v[0], dict) and "src" in v[0]:
        return "[sound]"
    return v if v is None or isinstance(v, (str, int, float, bool)) else json.dumps(v, ensure_ascii=False)


def rows(out, name: str, config: str, split: str, at=0, n=100) -> dict:
    if not NAME.fullmatch(name or ""):
        raise ValueError("The request could not be read.")
    try:
        d = _json(f"{ROWS}/rows?" + urllib.parse.urlencode({"dataset": name, "config": config, "split": split, "offset": max(0, at), "length": max(1, min(100, n))}), out, wait=45)
    except LookupError:
        raise ValueError("Hugging Face cannot show the rows of this dataset. Its files are on the site.") from None
    head = [f["name"] for f in d.get("features") or []]
    kinds = {f["name"]: (f.get("type") or {}) for f in d.get("features") or [] if isinstance(f.get("type"), dict)}
    names = {k: v["names"] for k, v in kinds.items() if v.get("_type") == "ClassLabel" and v.get("names")}      # 0 and 1 stand for words
    got = []
    for r in d.get("rows") or []:
        x = r.get("row") or {}
        got.append([names[h][x[h]] if h in names and isinstance(x.get(h), int) and 0 <= x[h] < len(names[h]) else _cell(x.get(h)) for h in head])
    return {"head": head, "rows": got, "n": d.get("num_rows_total") or 0}


def take_rows(out, folder: Path, name: str, config: str, split: str, n: int, step) -> str:
    """The first rows of a dataset as a table on the shelves."""
    from .spells import fresh, safe
    n = max(10, min(5000, int(n)))
    head, got, whole = [], [], n
    while len(got) < whole:
        r = rows(out, name, config, split, len(got), min(100, whole - len(got)))
        head, whole = r["head"], min(n, r["n"] or n)
        got += r["rows"]
        step(len(got), whole)
        if not r["rows"]:
            break
        time.sleep(.2)
    if not got:
        raise ValueError("This dataset gave no rows.")
    p = fresh(folder / "From Hugging Face", f"{safe(name.replace('/', ' - '))} {safe(split)} {len(got)}.csv")
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows([[("'" + c if isinstance(c, str) and c[:1] in "=+@" else c) for c in r] for r in got])     # a cell is never a formula
    return f"{p.name} is in your folder “From Hugging Face”."


def take_mind(out, spirit, name: str, path: str, step) -> str:
    """A small language model in one file, as a mind for Warqa. Its sum is compared with the one that is published."""
    from . import eyes
    c = card(out, "models", name)
    f = next((x for x in c["minds"] if x["path"] == path), None)
    if not f:
        raise ValueError("This file is no longer there.")
    if f["fits"] == "no":
        raise ValueError("This model needs more memory than this computer has. Choose a smaller file.")
    import shutil

    from .spirit import home
    home().mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(home()).free < f["size"] * 1.15 + 1e8:
        raise ValueError(f"There is not enough room on the disk: about {f['size'] / 1e9:.1f} GB are needed.")
    spirit.engine(lambda n: step(n // 1_000_000, 0))
    p = home() / "mine" / re.sub(r"[^\w.-]", "_", Path(path).name)
    p.parent.mkdir(exist_ok=True)
    if not (p.is_file() and p.stat().st_size == f["size"]):
        eyes.download(f"{HF}/{name}/resolve/main/{q(path)}", p, f["size"], lambda n: step(n // 1_000_000, f["size"] // 1_000_000), sha256=f["sha"])
    spirit.sleep()
    spirit.keep(own=str(p), cloud="", ollama="")
    return "She has a new mind. Wake her up."


# ---------- the code of a paper ----------
def named(text: str) -> list[str]:
    """The repositories whose address stands in a text, those named most often first. A line may break inside an address."""
    n: dict = {}
    for a, b in re.findall(r"github\.com/\s?([A-Za-z0-9-]{1,39})/\s?([\w.-]{1,100})", text):
        r = f"{a}/{re.sub(r'(?:[.]git)?[.-]*$', '', b)}"
        if REPO.fullmatch(r):
            n[r] = n.get(r, 0) + 1
    return sorted(n, key=lambda r: -n[r])


def of_paper(out, title: str, arxiv="", text="") -> dict:
    """Programs, models and datasets that belong to a paper: what Hugging Face knows by its number, and what GitHub finds by its title."""
    got: dict = {"code": [], "models": [], "datasets": [], "quiet": []}
    arxiv = re.sub(r"^arxiv:\s*|v\d+$", "", str(arxiv or "").strip(), flags=re.I)
    seen = set()
    if re.fullmatch(r"\d{4}\.\d{4,5}|[a-z-]+/\d{7}", arxiv):
        try:
            d = _json(f"{HF}/api/papers/{arxiv}", out)
            m = re.search(r"github\.com/([\w-]+/[\w.-]+)", str(d.get("githubRepo") or ""))
            if m:
                try:
                    r = _repo(_json(f"{GH}/repos/{m[1].removesuffix('.git')}", out))
                    got["code"].append({**r, "sure": True})
                    seen.add(r["id"].lower())
                except (LookupError, ValueError):
                    pass
        except (LookupError, ValueError):
            pass
        try:
            d = _json(f"{HF}/api/arxiv/{arxiv}/repos", out)
            for k in ("models", "datasets"):
                got[k] = sorted((_hub(x, k) for x in d.get(k) or [] if isinstance(x, dict)), key=lambda r: -r["loads"])[:8]
        except LookupError:
            pass
        except ValueError as e:
            got["quiet"].append(str(e))
    for r in named(text)[:4]:                   # the paper itself says where its code is, or which code it used
        if r.lower() not in seen:
            try:
                x = _repo(_json(f"{GH}/repos/{r}", out))
            except LookupError:
                continue
            except ValueError as e:
                got["quiet"].append(str(e))
                break
            if x["id"].lower() not in seen:
                seen.add(x["id"].lower())
                got["code"].append({**x, "sure": False, "named": True})
    words = " ".join(re.findall(r"\w+", str(title or ""))[:12])
    asks = [f'"{arxiv}" in:readme'] if arxiv else []
    short = re.match(r"\s*([A-Z][\w.-]*[A-Z0-9][\w.-]*)\s*:", str(title or ""))      # BERT: Pre-training of ...
    asks += [f'"{words}" in:readme,description'] + ([f"{short[1]} in:name"] if short else [])
    for ask in asks:
        if len(got["code"]) > 5:
            break
        try:
            for x in _json(f"{GH}/search/repositories?" + urllib.parse.urlencode({"q": ask, "sort": "stars", "order": "desc", "per_page": 6}), out).get("items") or []:
                r = _repo(x)
                if r["id"].lower() not in seen and not re.search(r"\b(?:awesome|papers?[-_ ]list|reading[-_ ]list)\b", r["id"], re.I):
                    seen.add(r["id"].lower())
                    got["code"].append({**r, "sure": False})
        except LookupError:
            continue
        except ValueError as e:
            got["quiet"].append(str(e))
            break
    got["quiet"] = list(dict.fromkeys(got["quiet"]))
    got["code"] = got["code"][:8]
    return got


# ---------- what is followed ----------
def state(out) -> dict:
    d = vault.load(Path(out) / "hubs.json", {})
    return {"repos": d.get("repos") or {}, "looked": d.get("looked") or 0}


def follow(out, name: str, on=True) -> None:
    if not REPO.fullmatch(name or ""):
        raise ValueError("The request could not be read.")
    d = state(out)
    if on:
        try:
            v = _json(f"{GH}/repos/{name}/releases/latest", out)
            now = v.get("tag_name") or ""
        except LookupError:
            now = ""
        d["repos"][name] = {"tag": now, "new": ""}
    else:
        d["repos"].pop(name, None)
    vault.save(Path(out) / "hubs.json", d)


def look(out, days=7) -> list[dict]:
    """New versions of the followed programs, asked once a week."""
    d = state(out)
    if not d["repos"] or time.time() - d["looked"] < days * 86400:
        return []
    d["looked"], new = int(time.time()), []
    for name, r in d["repos"].items():
        try:
            v = _json(f"{GH}/repos/{name}/releases/latest", out)
        except LookupError:
            continue
        except ValueError:                      # no internet, or too many questions: again tomorrow
            d["looked"] -= (days - 1) * 86400
            break
        tag = v.get("tag_name") or ""
        if tag and tag != r.get("tag"):
            r.update(tag=tag, new=tag)
            new.append({"id": name, "tag": tag})
    now = state(out)                            # what was changed meanwhile stays
    now.update(looked=d["looked"], repos={k: d["repos"].get(k, v) for k, v in now["repos"].items()})
    vault.save(Path(out) / "hubs.json", now)
    return new


def seen(out, name: str) -> None:
    d = state(out)
    if d["repos"].get(name, {}).get("new"):
        d["repos"][name]["new"] = ""
        vault.save(Path(out) / "hubs.json", d)
