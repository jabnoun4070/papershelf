"""Minds that live elsewhere: language models behind a key of the reader. They speak one common form, so Warqa and the writing desk can use any of them.

Nothing goes there unless the reader connected it and asks for something; then only the question and the passages it needs. Private papers and mail are never among them.
When one of them is full or silent, the next one goes on. The reader says which may see passages of books and which only get questions.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import locker

# base address, page for the key, what a key looks like, which model first, what to know
PLACES = {
    "gemini": {"name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai", "keys": "https://aistudio.google.com/apikey", "like": r"AI\w[\w.-]{20,}|AQ\.[\w.-]{20,}", "first": r"gemini-[\d.]+-flash$", "free": True, "learn": True, "more": {"reasoning_effort": "low"}},
    "groq": {"name": "Groq", "url": "https://api.groq.com/openai/v1", "keys": "https://console.groq.com/keys", "like": r"gsk_\w{20,}", "first": r"gpt-oss-120b|llama-[\d.]+-70b|qwen", "free": True},
    "openrouter": {"name": "OpenRouter", "url": "https://openrouter.ai/api/v1", "keys": "https://openrouter.ai/settings/keys", "like": r"sk-or-[\w-]{20,}", "first": r":free$", "free": True, "learn": True},
    "mistral": {"name": "Mistral", "url": "https://api.mistral.ai/v1", "keys": "https://console.mistral.ai/api-keys", "like": r"\w{24,}", "first": r"mistral-medium-latest|mistral-large-latest|mistral-small-latest", "free": True, "learn": True},
    "huggingface": {"name": "Hugging Face", "url": "https://router.huggingface.co/v1", "keys": "https://huggingface.co/settings/tokens", "like": r"hf_\w{20,}", "first": r"gpt-oss-120b|qwen.*instruct|llama.*70b"},
    "anthropic": {"name": "Anthropic Claude", "url": "https://api.anthropic.com/v1", "keys": "https://platform.claude.com/settings/keys", "like": r"sk-ant-[\w-]{20,}", "first": r"sonnet|haiku"},
    "openai": {"name": "OpenAI", "url": "https://api.openai.com/v1", "keys": "https://platform.openai.com/api-keys", "like": r"sk-(?!ant-|or-)[\w-]{20,}", "first": r"gpt-[\d.]+-mini$|gpt-[\d.]+$"},
    "own": {"name": "A server of your own", "url": "", "keys": "", "like": r".{0,300}", "first": r"."},
}
SKIP = re.compile(r"orpheus|nano-banana|genie|omni|decision|antigravity|:batch|toolcall|customtools|safeguard|embed|whisper|tts|audio|image|imagen|veo|lyria|live|guard|moderation|dall|sora|realtime|transcri|ocr|robotics|computer-use|aqa|rerank|codestral|vision-only|deep-research", re.I)


# What is good for real writing, and what for small things such as understanding a wish. The first pattern that a place knows is taken, the newest of its kind first.
GOOD = {
    "gemini": {"strong": [r"gemini-[\d.]+-flash$", r"gemini-\d+-hydrogen$"], "light": [r"gemini-[\d.]+-flash-lite$", r"gemini-flash-lite-latest$"]},
    "groq": {"strong": [r"gpt-oss-120b$", r"qwen[\d.]+-\d+b$", r"llama-[\d.]+-70b"], "light": [r"gpt-oss-20b$", r"llama-[\d.]+-8b"]},
    "openrouter": {"strong": [r"/glm-[\d.]+:free$", r"nemotron-[\d.]+-ultra[^:]*:free$", r"gpt-oss-120b:free$", r"/gemma-\d+-31b[^:]*:free$", r"^(?!.*(?:-vl|code|lfm|~|-\d\.?\d?b)).*:free$"], "light": [r"/gemma-\d+-26b[^:]*:free$", r"gpt-oss-20b:free$"]},
    "mistral": {"strong": [r"^mistral-medium-latest$", r"^mistral-large-latest$"], "light": [r"^mistral-small-latest$", r"^ministral-8b-latest$"]},
    "huggingface": {"strong": [r"gpt-oss-120b", r"qwen.*instruct", r"llama.*70b"], "light": [r"gpt-oss-20b"]},
    "anthropic": {"strong": [r"sonnet"], "light": [r"haiku"]},
    "openai": {"strong": [r"^gpt-[\d.]+$"], "light": [r"^gpt-[\d.]+-mini$", r"^gpt-[\d.]+-nano$"]},
}
# Free requests a day, as told by the service or by many readers in December 2026. What a service says itself is taken instead.
DAY = {"gemini": ((r"flash-lite", 500), (r"flash|hydrogen", 20)), "groq": ((r"gpt-oss", 100),), "openrouter": ((r":free$", 50),)}
SHARED = {"openrouter"}                         # one allowance for all its models
PAID = {"openrouter": r"^(?!.*:free$)", "gemini": r"-pro|argon|carbon|helium|neon"}
LOCK = threading.Lock()


class Trouble(ValueError):
    """A place that does not answer now. kind: full, busy, net, key, credit, gone, long, odd. wait: seconds until it is worth another try."""
    def __init__(self, text, kind="odd", wait=60.0):
        super().__init__(text)
        self.kind, self.wait = kind, wait


def _open(url, key, body=None, wait=60):
    head = {"Content-Type": "application/json", "User-Agent": "Papershelf", **({"Authorization": f"Bearer {key}"} if key else {})}
    if "api.anthropic.com" in url:
        head |= {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, head), timeout=wait)


def _why(e, name) -> Trouble:
    code, head = getattr(e, "code", 0), getattr(e, "headers", None) or {}
    text = ""
    if code:
        try:
            text = e.read(6000).decode("utf-8", "replace")
        except (OSError, ValueError, AttributeError):
            pass
    if code in (400, 401, 403):
        if code != 400 or re.search(r"api.?key", text, re.I):
            return Trouble(f"{name} does not accept this key.", "key", 86400)
        return Trouble(f"{name} did not understand the question. Try another model.", "odd", 600)
    if code in (429, 498):
        return Trouble(f"The limit of {name} is reached for now. Wait a little, or choose another mind.", "full", _pause(head, text))
    if code == 413:
        return Trouble(f"This is too long for {name}.", "long", 0)
    if code == 402:
        return Trouble(f"{name} asks for credit on your account.", "credit", 86400)
    if code == 404:
        return Trouble(f"{name} no longer has this model. Choose another one.", "gone", 86400)
    return Trouble(f"{name} does not answer. Is this computer connected to the internet?", "net", 30) if not code else Trouble(f"{name} has a problem of its own ({code}). Try again later.", "busy", 60)


def _seconds(t) -> float:
    """ "2m59.56s", "7.66s", "120" or 1799999999000 as seconds from now."""
    t = str(t or "").strip()
    if re.fullmatch(r"\d{10}|\d{13}", t):
        return max(0.0, int(t) / (1000 if len(t) == 13 else 1) - time.time())
    if re.fullmatch(r"[\d.]+", t):
        return float(t)
    m = re.fullmatch(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?(?:([\d.]+)ms)?", t)
    return sum(float(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1, .001))) if m and t else 0.0


def _pause(head, text) -> float:
    """How long a full place rests. A limit of the day rests until the day is over there; a limit of the minute only a moment."""
    told = _seconds(head.get("retry-after")) or max([_seconds(x) for x in re.findall(r'"retryDelay"\s*:\s*"([\d.]+s)"', text)] or [0]) or _seconds(head.get("x-ratelimit-reset"))
    if re.search(r"per.?day|PerDay|\bRPD\b|\bTPD\b|daily|free-models-per-day", text):
        if told > 600:
            return min(told, 86400)
        now = dt.datetime.now(dt.timezone.utc)
        end = now.replace(hour=8 if "googleapis" in text or "quotaId" in text else 0, minute=1, second=0) + dt.timedelta(1)     # midnight in California, or in Greenwich
        return min((end - now).total_seconds() % 86400 or 3600, 86400)
    return min(max(told, 2), 86400) if told else 45


def _new(i) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", i.split("/")[-1])[:3]]


def pick(place: str, ids: list[str], tier: str) -> list[str]:
    """The models of a place for a kind of work, the best first."""
    got = []
    for rule in GOOD.get(place, {}).get(tier, []):
        fit = sorted((i for i in ids if re.search(rule, i, re.I) and not SKIP.search(i) and "preview" not in i and "exp" not in i), key=_new, reverse=True)
        got += [i for i in fit[:1] if i not in got]
    return got[:3]


def models(place: str, key: str, url="") -> list[str]:
    p = PLACES[place]
    try:
        with _open((url or p["url"]).rstrip("/") + "/models", key, wait=25) as r:
            d = json.load(r)
    except (OSError, ValueError) as e:
        raise _why(e, p["name"]) from None
    ids = [re.sub(r"^models/", "", str(m.get("id") or "")) for m in (d.get("data") if isinstance(d, dict) else d) or [] if isinstance(m, dict)]
    ids = [i for i in dict.fromkeys(ids) if i and not SKIP.search(i)]
    new = _new
    first = sorted((i for i in ids if re.search(p["first"], i, re.I) and "preview" not in i and "exp" not in i), key=new, reverse=True)
    if "|" in p["first"]:
        first.sort(key=lambda i: next(n for n, x in enumerate(p["first"].split("|")) if re.search(x, i, re.I)))
    return first + sorted(i for i in ids if i not in first)


def add(out, spirit, place: str, key: str, url="") -> dict:
    """Try the key by asking which models there are, then keep it. A key of another place is named as such."""
    if place not in PLACES:
        raise ValueError("The request could not be read.")
    p, key, url = PLACES[place], re.sub(r"\s", "", str(key or "")), str(url or "").strip().rstrip("/")
    if place == "own":
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ValueError("Write the whole address, for example http://127.0.0.1:1234/v1")
    elif not key:
        raise ValueError("Paste the key first.")
    elif not re.fullmatch(p["like"], key):
        other = next((q["name"] for k, q in PLACES.items() if k not in (place, "own", "mistral") and re.fullmatch(q["like"], key)), "")
        raise ValueError(f"This looks like a key of {other}." if other else "This does not look like a key of this service. Copy it again, whole.")
    ids = models(place, key, url)
    if not ids:
        raise ValueError("This service offers no model that can write.")
    locker.put(out, "mind-" + place, key or "-")
    s = spirit.settings()
    auto = bool(pick(place, ids, "strong"))
    was = s.get("places") or {}
    kept = {**was, place: {"url": url, "model": "" if auto else ids[0], "models": sorted(ids, key=lambda i: bool(re.search(PAID.get(place, "^$"), i)))[:300], "see": "words" if p.get("learn") else "books"}}
    order = [k for k in s.get("order") or was if k != place and k in was]
    spirit.sleep()
    # the first one is used; a further one stands behind it, and helps when it is full. One that costs money never comes by itself
    first = s.get("cloud") if s.get("cloud") in was and p.get("free") else place
    if p.get("free") and not s.get("mine"):     # nobody said which one is first: one that does not learn
        first = _line([*(k for k in order if PLACES[k].get("free")), place])[0]
    spirit.keep(places=kept, cloud=first, order=_line([*order, place], first), tuned=TUNED)
    _forget(spirit, place)
    return {**kept[place], "model": kept[place]["model"] or ids[0]}


def drop(out, spirit, place: str) -> None:
    locker.put(out, "mind-" + place, "")
    s = spirit.settings()
    kept = {k: v for k, v in (s.get("places") or {}).items() if k != place}
    order = [k for k in s.get("order") or kept if k in kept]
    spirit.keep(places=kept, order=order, **({"cloud": next((k for k in order if PLACES[k].get("free")), "")} if s.get("cloud") == place else {}))
    _forget(spirit, place)


TUNED = 1                                       # the arrangement below; raised when it should be made anew


def _line(order, first="") -> list[str]:
    """Those that do not learn from what they get come first, unless the reader chose otherwise."""
    order = sorted(dict.fromkeys(k for k in order if k in PLACES), key=lambda k: (k != first, bool(PLACES[k].get("learn")), not PLACES[k].get("free")))
    return order


def tune(out, spirit) -> bool:
    """Once: services that were connected before get a good arrangement. The free ones that do not learn come first, each model is chosen by the work, and services that learn see no books."""
    s = spirit.settings()
    if s.get("tuned") == TUNED or not s.get("places"):
        return False
    here = [k for k in s["places"] if k in PLACES and locker.get(out, "mind-" + k)]
    if not here:
        return False
    places, cloud = {}, s.get("cloud") or ""
    alone = not any(not PLACES[k].get("learn") for k in here) and not spirit.near()       # the only mind was one that learns: she must not fall silent
    for k, v in s["places"].items():
        ids = [i for i in v.get("models") or [] if not SKIP.search(i)]
        old = v.get("model") or ""
        usual = not old or old in ids[:1] or old not in ids or re.search(PAID.get(k, "^$"), old)
        places[k] = {**v, "models": ids, "model": "" if usual and pick(k, ids, "strong") else old, "see": "words" if PLACES.get(k, {}).get("learn") and not (alone and k == cloud) else "books"}
    if cloud and PLACES.get(cloud, {}).get("free"):
        cloud = _line([k for k in here if PLACES[k].get("free")])[0]
    spirit.keep(places=places, cloud=cloud, order=_line(here, cloud), tuned=TUNED)
    return True


# ---------- how much of each was used ----------
def _file(spirit):
    return spirit.file.with_name("minds.json")


def _uses(spirit) -> dict:
    from .library import read_json
    d = read_json(_file(spirit), {})
    day = dt.datetime.now(dt.timezone.utc).date().isoformat()
    if d.get("day") != day:
        d = {"day": day, "n": {}, "left": {}, "rest": {k: v for k, v in (d.get("rest") or {}).items() if v[0] > time.time()}, "form": d.get("form") or {}}
    return d


def _note(spirit, change) -> None:
    from .library import write_json
    with LOCK:
        d = _uses(spirit)
        change(d)
        _file(spirit).parent.mkdir(parents=True, exist_ok=True)
        write_json(_file(spirit), d)


def _forget(spirit, place) -> None:
    _note(spirit, lambda d: [d[k].pop(x) for k in ("rest", "left", "form") for x in list(d[k]) if x.split("|")[0] == place])


def _id(c) -> str:
    return f"{c['place']}|{c['model']}"


def rest(spirit, c, e: Trouble) -> None:
    """A place that failed is left alone for a while: the model that is full, or all of it when the key, the credit or the line is the reason."""
    if e.wait <= 0:
        return
    k = f"{c['place']}|" + ("" if e.kind in ("key", "credit", "net") or e.kind == "full" and c["place"] in SHARED and e.wait > 300 else c["model"])
    _note(spirit, lambda d: d["rest"].update({k: [time.time() + e.wait, e.kind, str(e)]}))


def resting(d: dict, c) -> list | None:
    now = time.time()
    return next((v for k in (_id(c), f"{c['place']}|") if (v := d["rest"].get(k)) and v[0] > now), None)


def daily(place, model) -> int:
    return next((n for rule, n in DAY.get(place, ()) if re.search(rule, model)), 0)


def about(out, spirit) -> list[dict]:
    s, keys, use = spirit.settings(), locker.about(out), _uses(spirit)
    kept, order = s.get("places") or {}, s.get("order") or []
    rows = []
    for k, p in PLACES.items():
        v, here = kept.get(k, {}), "mind-" + k in keys and k in kept
        ids = [i for i in v.get("models") or [] if not SKIP.search(i)]
        best = {t: pick(k, ids, t) for t in ("strong", "light")}
        r = {"id": k, "name": p["name"], "keys": p["keys"], "free": bool(p.get("free")), "learn": bool(p.get("learn")), "here": here, "used": s.get("cloud") == k and here, "end": (keys.get("mind-" + k) or {}).get("end", ""), "url": v.get("url"), "model": v.get("model") or "",
             "models": ids, "auto": bool(best["strong"]), "best": best, "paid": [i for i in ids if re.search(PAID.get(k, "^$"), i)], "see": v.get("see") or "books", "place": order.index(k) + 1 if k in order and here else 0}
        if here:
            now = [{"place": k, "model": m} for m in ([v["model"]] if v.get("model") else [*best["strong"], *best["light"]])]
            if k in SHARED:
                r["all"] = [sum(use["n"].get(_id(c), 0) for c in now), max(daily(k, c["model"]) for c in now)]
            r["use"] = [{"model": c["model"], "n": use["n"].get(_id(c), 0), "day": (use["left"].get(_id(c)) or [0, 0])[1] or daily(k, c["model"]), "left": (use["left"].get(_id(c)) or [None])[0], "until": (w := resting(use, c)) and w[0], "kind": w and w[1], "why": w and w[2]} for c in now]
        rows.append(r)
    return rows


def line(out, spirit, need="strong", books=True) -> list[dict]:
    """The minds behind keys that may do this work, in the order in which they are asked. need: strong or light. books: whether passages of books are in it."""
    s = spirit.settings()
    kept, first = s.get("places") or {}, s.get("cloud")
    if not first or first not in kept:
        return []
    order = [first, *(k for k in s.get("order") or [] if k != first)] if s.get("switch", True) else [first]
    rows: list = []
    for n, k in enumerate(order):
        v = kept.get(k)
        if k not in PLACES or not v or v.get("see") == "off" or books and v.get("see", "books") != "books" or k != first and not PLACES[k].get("free") and k != "own":
            continue
        key = locker.get(out, "mind-" + k)
        if not key:
            continue
        if v.get("model"):
            tiers = {"strong": [v["model"]], "light": [v["model"]]}
        else:
            tiers = {t: pick(k, v.get("models") or [], t) for t in ("strong", "light")}
        for t in ("strong", "light"):
            for i, m in enumerate(tiers[t]):
                rows.append((t != need, i if t == need else 0, -daily(k, m) if need == "light" else 0, n, i, {"how": "key", "place": k, "model": m, "url": v.get("url") or PLACES[k]["url"], "key": "" if key == "-" else key, "name": f"{m.split('/')[-1]} ({PLACES[k]['name']})"}))
    got, seen = [], set()
    for r in sorted(rows, key=lambda r: r[:5]):
        if _id(r[5]) not in seen:
            seen.add(_id(r[5]))
            got.append(r[5])
    return got


def closed(out, spirit) -> list[dict]:
    """Connected places that get questions, but no passages of books."""
    s = spirit.settings()
    return [{"id": k, "name": PLACES[k]["name"]} for k in s.get("order") or [] if s.get("cloud") and (s.get("places") or {}).get(k, {}).get("see") == "words"]


def say(c: dict, messages, most=400, shape=None, heat=.2, spirit=None, wait=180):
    """The words of the model, one after the other. What a place does not know (a shape, a way of thinking) is left out at the second try, and it is remembered."""
    name, url = PLACES[c["place"]]["name"], c["url"].rstrip("/") + "/chat/completions"
    quick = c["place"] == "groq" and "gpt-oss" in c["model"]
    room = most + (1100 if quick else 2500)     # its thinking counts too
    plain = {"model": c["model"], "messages": messages, "stream": True, "max_tokens": room}
    more = {"temperature": heat, **({"reasoning_effort": "low"} if quick else {}), **PLACES[c["place"]].get("more", {}), **({"response_format": {"type": "json_schema", "json_schema": {"name": "a", "strict": True, "schema": {**shape, "additionalProperties": False}}}} if shape else {})}
    forms = [{**plain, **more}, {**plain, "temperature": heat}, plain, {**{k: v for k, v in plain.items() if k != "max_tokens"}, "max_completion_tokens": room}]
    known = f"{_id(c)}{'|shape' if shape else ''}"
    start = _uses(spirit)["form"].get(known, 0) if spirit else 0
    r = err = None
    for n in range(start, len(forms)):
        try:
            r = _open(url, c["key"], forms[n], wait)
            break
        except urllib.error.HTTPError as e:
            t = _why(e, name)
            if e.code not in (400, 404, 422) or t.kind == "key" or e.code == 404 and c["place"] != "openrouter":
                raise t from None
            err = t
        except OSError as e:
            raise _why(e, name) from None
    if r is None:
        raise err
    if spirit:
        left, whole = r.headers.get("x-ratelimit-remaining-requests"), r.headers.get("x-ratelimit-limit-requests")

        def note(d):
            d["n"][_id(c)] = d["n"].get(_id(c), 0) + 1
            if n != start:
                d["form"][known] = n
            if str(left).isdigit() and str(whole).isdigit():
                d["left"][_id(c)] = [int(left), int(whole)]
        _note(spirit, note)
    quiet = said = False
    try:
        with r:
            for row in r:
                row = row.strip()
                if not row.startswith(b"data:") or row[5:].strip() == b"[DONE]":
                    continue
                d = json.loads(row[5:])
                if d.get("error"):
                    raise Trouble(f"{name} stopped in the middle. Try again.", "full" if str((d["error"] or {}).get("code") if isinstance(d["error"], dict) else "") == "429" else "busy", 45)
                t = "".join((x.get("delta") or {}).get("content") or "" for x in d.get("choices") or [])
                if "<think>" in t:
                    quiet = True
                if not quiet and t:
                    said = said or bool(t.strip())
                    yield t
                if "</think>" in t:
                    quiet, t = False, t.split("</think>")[-1]
                    if t:
                        said = said or bool(t.strip())
                        yield t
    except (OSError, json.JSONDecodeError):
        raise Trouble(f"{name} stopped in the middle. Try again.", "busy", 45) from None
    if not said:                                # it only thought, or said nothing at all
        raise Trouble(f"{name} gave no answer.", "odd", 30)
