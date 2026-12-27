"""Minds that live elsewhere: language models behind a key of the reader. They speak one common form, so Warqa and the writing desk can use any of them.

Nothing goes there unless the reader connected it and asks for something; then only the question and the passages it needs. Private papers and mail are never among them.
"""
from __future__ import annotations

import json
import re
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
SKIP = re.compile(r"embed|whisper|tts|audio|image|imagen|veo|lyria|live|guard|moderation|dall|sora|realtime|transcri|ocr|robotics|computer-use|aqa|rerank|codestral|vision-only|deep-research", re.I)


def _open(url, key, body=None, wait=60):
    head = {"Content-Type": "application/json", "User-Agent": "Papershelf", **({"Authorization": f"Bearer {key}"} if key else {})}
    if "api.anthropic.com" in url:
        head |= {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, head), timeout=wait)


def _why(e, name) -> str:
    code = getattr(e, "code", 0)
    if code in (400, 401, 403):
        try:
            text = e.read(3000).decode("utf-8", "replace")
        except OSError:
            text = ""
        if code != 400 or re.search(r"api.?key", text, re.I):
            return f"{name} does not accept this key."
        return f"{name} did not understand the question. Try another model."
    if code == 429:
        return f"The limit of {name} is reached for now. Wait a little, or choose another mind."
    if code == 402:
        return f"{name} asks for credit on your account."
    if code == 404:
        return f"{name} no longer has this model. Choose another one."
    return f"{name} does not answer. Is this computer connected to the internet?" if not code else f"{name} has a problem of its own ({code}). Try again later."


def models(place: str, key: str, url="") -> list[str]:
    p = PLACES[place]
    try:
        with _open((url or p["url"]).rstrip("/") + "/models", key, wait=25) as r:
            d = json.load(r)
    except (OSError, ValueError) as e:
        raise ValueError(_why(e, p["name"])) from None
    ids = [re.sub(r"^models/", "", str(m.get("id") or "")) for m in (d.get("data") if isinstance(d, dict) else d) or [] if isinstance(m, dict)]
    ids = [i for i in dict.fromkeys(ids) if i and not SKIP.search(i)]
    new = lambda i: [int(x) for x in re.findall(r"\d+", i)[:3]]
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
    kept = {**(s.get("places") or {}), place: {"url": url, "model": ids[0], "models": ids[:200]}}
    spirit.sleep()
    spirit.keep(places=kept, cloud=place)
    return kept[place]


def drop(out, spirit, place: str) -> None:
    locker.put(out, "mind-" + place, "")
    s = spirit.settings()
    kept = {k: v for k, v in (s.get("places") or {}).items() if k != place}
    spirit.keep(places=kept, **({"cloud": ""} if s.get("cloud") == place else {}))


def about(out, spirit) -> list[dict]:
    s, keys = spirit.settings(), locker.about(out)
    kept = s.get("places") or {}
    return [{"id": k, "name": p["name"], "keys": p["keys"], "free": bool(p.get("free")), "learn": bool(p.get("learn")), "here": "mind-" + k in keys and k in kept, "used": s.get("cloud") == k and "mind-" + k in keys, "end": (keys.get("mind-" + k) or {}).get("end", ""), **{x: kept.get(k, {}).get(x) for x in ("model", "models", "url")}} for k, p in PLACES.items()]


def chosen(out, s: dict) -> dict | None:
    """The mind behind a key, when one is in use."""
    k = s.get("cloud")
    v = (s.get("places") or {}).get(k)
    if k not in PLACES or not v:
        return None
    key = locker.get(out, "mind-" + k)
    return {"how": "key", "place": k, "model": v["model"], "url": v.get("url") or PLACES[k]["url"], "key": "" if key == "-" else key, "name": f"{v['model'].split('/')[-1]} ({PLACES[k]['name']})"} if key else None


def say(c: dict, messages, most=400, shape=None, heat=.2):
    """The words of the model, one after the other. What a place does not know (a shape, a way of thinking) is left out at the second try."""
    name, url = PLACES[c["place"]]["name"], c["url"].rstrip("/") + "/chat/completions"
    plain = {"model": c["model"], "messages": messages, "stream": True, "max_tokens": most + 2500}
    more = {"temperature": heat, **PLACES[c["place"]].get("more", {}), **({"response_format": {"type": "json_schema", "json_schema": {"name": "a", "strict": True, "schema": {**shape, "additionalProperties": False}}}} if shape else {})}
    r = None
    for body in ({**plain, **more}, plain, {**{k: v for k, v in plain.items() if k != "max_tokens"}, "max_completion_tokens": most + 2500}):
        try:
            r = _open(url, c["key"], body, 180)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (400, 422) or "max_completion_tokens" in body:
                raise ValueError(_why(e, name)) from None
            err = e
        except OSError as e:
            raise ValueError(_why(e, name)) from None
    if r is None:
        raise ValueError(_why(err, name))
    quiet = False
    try:
        with r:
            for line in r:
                line = line.strip()
                if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                    continue
                d = json.loads(line[5:])
                if d.get("error"):
                    raise ValueError(f"{name} stopped in the middle. Try again.")
                t = "".join((x.get("delta") or {}).get("content") or "" for x in d.get("choices") or [])
                if "<think>" in t:
                    quiet = True
                if not quiet and t:
                    yield t
                if "</think>" in t:
                    quiet, t = False, t.split("</think>")[-1]
                    if t:
                        yield t
    except (OSError, json.JSONDecodeError):
        raise ValueError(f"{name} stopped in the middle. Try again.") from None
