"""Notice files that should not be shown or shared: identity papers, bank details, passwords and keys."""
from __future__ import annotations

import re

MRZ = re.compile(r"[PIAC][A-Z<][A-Z]{3}[A-Z<]{4,}<{2}[A-Z<]*|[A-Z0-9<]{9}\d[A-Z]{3}\d{7}[MFX<]\d{7}[A-Z0-9<]{10,}")
ID_WORDS = re.compile(r"\b(passport|passeport|carte (?:nationale )?d.identit|identity card|titre de s[eé]jour|residence permit|permis de conduire|driving licen[cs]e|date of (?:birth|issue|expiry)|date de naissance|place of birth|lieu de naissance|nationality|nationalit|holder.s signature|signature du titulaire|authority|autorit|personal no|surname|given names|date d.expiration|date de d[eé]livrance)", re.I)
KEYS = [("a private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY")), ("an access key", re.compile(r"\b(?:AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{40,}|hf_[A-Za-z]{30,}|sk-(?:ant-|proj-)?[A-Za-z0-9_-]{32,}|AIza[\w-]{35}|xox[bap]-[\w-]{20,}|glpat-[\w-]{20})")),
        ("a password", re.compile(r"""(?i)\b(?:password|passwd|mot_de_passe|secret|api_?key|token)\s*[=:]\s*["'](?!\s*["'])(?=[^"']*[0-9])(?=[^"']*[A-Za-z])[^"'\s{}<>$]{10,}["']"""))]
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")
CARD = re.compile(r"(?<![\d.])(?:\d[ -]?){15,16}(?![\d.])")


def private(text: str, picture=False, code=False) -> str:
    """Why a file should be kept private, or nothing."""
    flat = text.replace(" ", "")
    if (picture or len(text) < 6000) and (MRZ.search(flat) or len({m.lower()[:9] for m in ID_WORDS.findall(text)}) >= (2 if picture else 4) and (picture or re.search(r"passport|passeport|identit|titre de s[eé]jour|permis de conduire", text, re.I))):
        return "an identity document"
    for why, p in KEYS:
        if p.search(text):
            return why
    for m in IBAN.finditer(text):
        t = m[0].replace(" ", "")
        if 15 <= len(t) <= 34 and int("".join(str(int(c, 36)) for c in t[4:] + t[:4])) % 97 == 1:
            return "a bank account number"
    if not code:
        for m in CARD.finditer(text):
            if not re.search(r"\b(visa|master ?card|amex|cvv|cvc|card (?:no|number)|carte (?:bancaire|bleue)|num[eé]ro de carte|credit card)\b", text[max(0, m.start() - 200):m.end() + 200], re.I):
                continue                        # a long number in a paper is not a bank card
            d = [int(c) for c in m[0] if c.isdigit()]
            if len(d) in (15, 16) and d[0] in (3, 4, 5, 6) and len(set(d)) > 4 and not sum(x if i % 2 == 0 else sum(divmod(2 * x, 10)) for i, x in enumerate(reversed(d))) % 10:
                return "a bank card number"
    return ""
