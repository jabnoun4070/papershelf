"""What kind of mail a message is, why, and what it asks for. Rules only: no model reads the mail, and every verdict has its reason.

A message is something a stranger wrote. Its words are weighed here and shown on the page; they are never followed as orders.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import urllib.parse
from html.parser import HTMLParser

from . import facts, remind
from .metadata import fold

KINDS = ("work", "personal", "normal", "company", "subscription", "bank", "code", "alert", "doubt")
FREE = {"gmail.com", "googlemail.com", "yahoo.com", "yahoo.fr", "ymail.com", "hotmail.com", "hotmail.fr", "outlook.com", "outlook.fr", "live.com", "live.fr", "msn.com", "icloud.com", "me.com", "mac.com", "aol.com", "gmx.com", "gmx.de", "gmx.fr", "web.de", "proton.me", "protonmail.com", "orange.fr", "wanadoo.fr", "free.fr", "sfr.fr", "laposte.net", "topnet.tn", "planet.tn", "gnet.tn", "yandex.com", "mail.ru"}
# names that are often borrowed by others, and where their mail really comes from
BRANDS = {"paypal": "paypal", "amazon": "amazon", "apple": "apple", "microsoft": "microsoft|office|outlook", "google": "google|youtube|gmail", "netflix": "netflix", "facebook": "facebook|facebookmail|meta", "instagram": "instagram|meta", "whatsapp": "whatsapp|meta|facebook", "dhl": "dhl", "fedex": "fedex", "aramex": "aramex", "linkedin": "linkedin", "ebay": "ebay",
          "biat": "biat", "attijari": "attijari", "amen bank": "amenbank", "poste tunisienne": "poste", "d17": "poste", "la poste": "laposte|poste", "ameli": "ameli", "impots": "gouv|impots|finances"}
CODE = re.compile(r"\b(verification code|security code|one.time (?:code|password|pass)|login code|sign.?in code|confirmation code|passcode|\botp\b|2fa|code de (?:verification|securite|confirmation|connexion|validation)|code a usage unique|votre code)\b|رمز (?:التحقق|الامان|الدخول|التاكيد)|كود التحقق", re.I)
MEET = re.compile(r"zoom\.\w+/|meet\.google|teams\.(?:microsoft|live)|webex|meeting id|join (?:the |zoom )?meeting|rejoindre la reunion|id de (?:la )?reunion|jitsi", re.I)      # its passcode opens a meeting, no account
DIGITS = re.compile(r"(?<![\w.,:/-])(?:[A-Z]{1,3}-)?(\d{4,8}|\d{3}[ -]\d{3})(?![\w.,:/-]*\w)")
ALERT = re.compile(r"(new sign.?in|new login|new device|security alert|unusual (?:activity|sign)|password (?:was |has been )?(?:changed|reset)|suspicious (?:activity|login)|recovery (?:e-?mail|phone)|nouvelle connexion|alerte de securite|activite (?:inhabituelle|suspecte)|mot de passe (?:a ete )?(?:modifie|change|reinitialise)|connexion (?:inhabituelle|suspecte)|تنبيه امان|تسجيل دخول جديد|تغيير كلمه (?:السر|المرور))", re.I)
FAIL = re.compile(r"\b(?:run|runs|build|deploy(?:ment)?|pipeline|workflow|job|backup|sync|synchroni[sz]ation|test|tests|check|checks)\b.{0,40}\b(?:failed|failing|failure)\b|\b(?:failed|broken) (?:run|build|deployment|pipeline|workflow|job|backup)\b|\bechec (?:de |du |d.)(?:la |l.)?(?:build|compilation|deploiement|pipeline|sauvegarde|synchronisation|tache)", re.I)
BANK = re.compile(r"\b(bank|banque|bancaire|account statement|releve (?:de compte|bancaire)|virement|wire transfer|carte (?:bancaire|bleue)|credit card|debit card|iban|solde (?:de votre|du) compte|prelevement|mandat minute)\b|بنك|المصرف|تحويل بنكي|كشف حساب|البطاقه البنكيه", re.I)
BANKS = re.compile(r"(?:^|[.@-])(?:\w*bank\w*|\w*banque\w*|bnpparibas|societegenerale|creditagricole|labanquepostale|boursorama|revolut|wise|n26|biat|stb|bna|bh|uib|attijari\w*|amen|zitouna\w*|albaraka\w*|ubci|bfi)\.", re.I)
TRADE = re.compile(r"\b(invoice|receipt|order (?:number|confirm|no)|your order|shipped|shipping|delivery|tracking|booking|reservation|payment received|facture|recu|commande|livraison|expedi|colis|reservation|paiement|devis|abonnement|billet)\b|فاتوره|وصل|طلبيه|توصيل|شحنه|حجز", re.I)
WORK = re.compile(r"\b(meeting|project|deadline|report|review(?:er)?|manuscript|submission|paper|conference|student|thesis|exam|course|schedule|committee|contract|budget|reunion|projet|rapport|soutenance|these|memoire|examen|cours|emploi du temps|etudiants?|enseignants?|article|colloque|jury|encadr|stage|departement|proces.verbal|convocation|candidature|collegue)\w{0,3}\b|اجتماع|مشروع|تقرير|امتحان|طالب|طلبه|اطروحه|مذكره|تربص|مؤتمر|لجنه|قسم", re.I)
ASKS = re.compile(r"\?|؟|\b(could you|can you|would you|please (?:send|confirm|reply|let me know|find|review|sign)|let me know|waiting for your|pouvez.vous|peux.tu|pourriez.vous|merci de (?:me |nous |bien vouloir )?(?:confirmer|envoyer|repondre|transmettre|m|n)|veuillez|priere de|dans l.attente de votre|j.attends)\b|الرجاء|يرجي|هل يمكن|من فضلك|في انتظار ردك", re.I)
URGENT = re.compile(r"\b(urgent|immediately|within 24 hours|as soon as possible|asap|final notice|last chance|act now|immediatement|sous 24 ?h|au plus vite|derniere chance|dernier avertissement)\b|عاجل|فورا|خلال 24 ساعه", re.I)
BAIT = re.compile(r"(your account (?:has been|will be|is) (?:suspended|limited|closed|locked|blocked)|verify your (?:account|identity|information|payment)|confirm your (?:password|identity|bank|card)|update your payment|you have won|unclaimed|inheritance|bitcoin|gift card|votre compte (?:a ete|sera|est) (?:suspendu|bloque|limite|ferme)|(?:verifiez|confirmez|mettez a jour) (?:votre|vos) (?:compte|identite|informations|mot de passe|paiement)|vous avez gagne|heritage|carte cadeau|تم (?:ايقاف|تعليق|حظر) حسابك|لقد ربحت|تاكيد حسابك)", re.I)
OFFER = re.compile(r"(% off|sale|discount|offer|promo|solde|remise|offre|reduction|تخفيض|عرض)", re.I)
QUOTE = re.compile(r"^(?:>|(?:on|le|am|el) .{8,160}(?:wrote|a [eé]crit|schrieb)\s*:?\s*$|-{2,}\s*(?:original message|message d'origine|message original|forwarded message|message transf[eé]r[eé]).*|_{10,}\s*$|(?:from|de|من)\s?: .{3,120}$)", re.I)


# ---------- reading the words of a message ----------
class _Page(HTMLParser):
    """The words of an HTML mail, and where its links really lead. Pictures are not loaded, so nobody learns that the mail was read."""
    LINE = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote", "hr", "ul", "ol"}
    DEAF = {"style", "script", "head", "title", "template", "svg", "noscript"}
    EMPTY = {"br", "hr", "img", "input", "meta", "link", "area", "col", "wbr", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.links, self.a, self.stack, self.off = [], [], None, [], 0

    def handle_starttag(self, tag, attrs):
        at = dict(attrs)
        hide = tag in self.DEAF or "hidden" in at or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?!\.|\d)|mso-hide\s*:\s*all|max-height\s*:\s*0(?!\.|\d)", at.get("style") or "", re.I)
        if tag not in self.EMPTY and len(self.stack) < 300:     # no honest mail goes deeper; one made to hold up the reader does
            self.stack.append((tag, bool(hide)))
            self.off += bool(hide)
        if tag in self.LINE:
            self.out.append("\n")
        if tag == "a" and at.get("href") and not self.off:
            self.a = [at["href"], ""]

    def handle_endtag(self, tag):
        if tag not in [t for t, _ in self.stack]:
            return
        while self.stack:
            t, hide = self.stack.pop()
            self.off -= hide
            if t == tag:
                break
        if tag == "a" and self.a:
            if re.match(r"https?:", self.a[0], re.I):
                self.links.append([re.sub(r"\s+", " ", self.a[1]).strip()[:120], self.a[0][:1500]])
            self.a = None
        if tag in self.LINE:
            self.out.append("\n")

    def handle_data(self, d):
        if not self.off:
            self.out.append(re.sub(r"[ \t\r\n\u200b\u200c\u200d\ufeff\u00ad\u034f]+", " ", d))
            if self.a:
                self.a[1] += d


def words_of(page: str) -> tuple[str, list]:
    p = _Page()
    try:
        p.feed(page[:1_500_000])
        p.close()
    except (AssertionError, ValueError):
        return html.unescape(re.sub(r"<[^>]+>", " ", page))[:60_000], []
    t = "\n".join(re.sub(r" {2,}", " ", x).strip() for x in "".join(p.out).split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip(), p.links[:200]


def links_in(text: str) -> list:
    return [[u, u] for u in dict.fromkeys(re.findall(r"https?://[^\s<>\"')\]]+", text))][:100]


def fresh_part(text: str) -> str:
    """What the sender wrote now, without the older mail below it."""
    out = []
    lines = text.split("\n")
    for n, x in enumerate(lines):
        s = x.strip()
        if QUOTE.match(s) or QUOTE.match(f"{s} {lines[n + 1].strip()}") if n + 1 < len(lines) and re.match(r"(?:on|le) ", s, re.I) else QUOTE.match(s):
            break
        out.append(x)
    return "\n".join(out).strip() or text


def site(host: str) -> str:
    """example.co.uk of mail.example.co.uk."""
    p = (host or "").lower().strip(".").split(".")
    if len(p) > 2 and len(p[-1]) == 2 and len(p[-2]) <= 3:
        return ".".join(p[-3:])
    return ".".join(p[-2:])


# ---------- the verdict ----------
def judge(m: dict, ctx: dict) -> tuple[str, bool, list[str]]:
    """(kind, important, reasons). m: name, addr, subj, text, links, head (lower-case header names), files, mine, answer. ctx: known {addr: how often I wrote}, rules {addr or @site: kind}, own (my addresses), work (sites)."""
    addr = m["addr"].lower()
    dom = addr.rpartition("@")[2]
    base, h = site(dom), m.get("head") or {}
    body = fresh_part(m.get("text") or "")
    t, s = fold(body[:20_000]), fold(m.get("subj") or "")
    both = f"{s}\n{t}"
    known, why = ctx["known"].get(addr, 0), []
    bulk = bool(h.get("list-unsubscribe") or h.get("list-id") or re.search(r"bulk|list|junk", h.get("precedence") or "", re.I))
    robot = bool(re.match(r"(?:no-?reply|do-?not-?reply|ne-?pas-?repondre|notifications?|mailer|alerts?|news(?:letter)?|info|contact|support|service|billing|noreply\w*)[@+._-]", addr))
    rule = ctx["rules"].get(addr) or ctx["rules"].get("@" + base)
    if rule:
        kind, why = rule, ["You sorted this sender yourself"]
    else:
        doubt = suspicious(m, both, known, base)
        if len(doubt) > 1:
            return "doubt", False, doubt
        if CODE.search(both) and not MEET.search(both) and len(t) < 3500 and DIGITS.search(f"{m.get('subj')}\n{body}"):
            return "code", False, ["It holds a code to sign in or confirm"]
        if ALERT.search(s) or ALERT.search(t[:600]) and (robot or bulk):
            return "alert", True, ["It speaks of a sign-in or a password"]
        if FAIL.search(s) and (robot or bulk) and not known:
            return "alert", False, ["Something that runs by itself did not succeed"]
        if BANKS.search(addr) or BANK.search(s) and not known and not bulk or len(BANK.findall(t)) > 2 and robot:
            kind, why = "bank", ["The sender or the words belong to a bank"]
        elif bulk and not known:
            kind, why = ("company", ["An order, a bill or a booking"]) if TRADE.search(s) and not OFFER.search(s) else ("subscription", ["It was sent to a list, with a way to leave it"])
        elif robot and not known:
            kind, why = "company", ["It was sent by a machine of a company"]
        elif base in ctx["work"] or known and base not in FREE:
            kind, why = "work", ["The sender has an address of your work" if base in ctx["work"] else "You write to this address, and it belongs to an organisation"]
        elif len(set(x if isinstance(x, str) else x[0] for x in WORK.findall(both))) > 1:
            kind, why = "work", ["Its words speak of work or study"]
        elif known:
            kind, why = "personal", ["You write to this person"]
        elif TRADE.search(s):
            kind, why = "company", ["An order, a bill or a booking"]
        else:
            kind, why = "normal", ["Someone you have not written to yet"]
    big = []
    if kind in ("work", "personal", "normal", "bank"):
        if m.get("answer"):
            big.append("It answers a mail of yours")
        if ASKS.search(t[:4000]) and (known or kind == "work"):
            big.append("It asks you something")
        if URGENT.search(both) and (known or kind == "work"):
            big.append("It says that it is urgent")
        if m.get("dates"):
            big.append("It names a day that matters")
        if m.get("marked"):
            big.append("Your mail service marks it as important")
    strong = bool(big) and (known > 0 or len(big) > 1 or kind in ("work", "bank"))
    return kind, strong and not bulk, [*why, *(big if strong else [])]


def suspicious(m: dict, both: str, known: int, base: str) -> list[str]:
    out, h = [], m.get("head") or {}
    who = fold(m.get("name") or "")
    for brand, real in BRANDS.items():
        if re.search(rf"\b{re.escape(brand)}\b", who) and not re.search(real, base):
            out.append("The name of the sender and the address do not belong together")
            break
    other = re.search(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", m.get("name") or "")
    if other and site(other[1]) != base:
        out.append("The name of the sender shows another address")
    auth = h.get("authentication-results") or ""
    if re.search(r"dmarc=fail|spf=fail|dkim=fail", auth, re.I) and not re.search(r"dmarc=pass", auth, re.I):
        out.append("The mail service could not confirm where it comes from")
    back = re.search(r"@([\w.-]+)", h.get("reply-to") or "")
    if back and site(back[1]) != base and site(back[1]) in FREE and base not in FREE:
        out.append("The answer would go to another address")
    for text, url in (m.get("links") or [])[:60]:
        shown = re.match(r"\s*(?:https?://)?((?:[\w-]+\.)+[a-z]{2,})(?:[/\s?]|$)", text or "", re.I)
        try:
            real = urllib.parse.urlsplit(url).hostname or ""
        except ValueError:
            real = ""
        if shown and real and site(shown[1]) != site(real) and not (h.get("list-unsubscribe") and re.search(r"click|track|link|email|mail|url|go\.|r\.|e\.", real)):
            out.append("A link shows one address and leads to another")
            break
        if re.fullmatch(r"\d+(?:\.\d+){3}", real) or real.startswith("xn--") or ".xn--" in real:
            out.append("A link leads to a hidden address")
            break
    if BAIT.search(both):
        out.append("It asks for your account, your card or a prize")
        if not known and URGENT.search(both):
            out.append("It presses you to act at once")
    bent = lambda x: x.replace("1", "l").replace("0", "o").replace("5", "s").replace("vv", "w").replace("rn", "m")
    raw = (m.get("name") or "").replace("I", "l").lower() + " " + base
    for brand, real in BRANDS.items():          # PayPaI with a large i, paypa1 with a one
        if len(brand) > 4 and not re.search(real, base) and brand in bent(raw) and brand not in f"{who} {base}":
            out.append("It imitates the name of a company with other letters")
            break
    if any(f.get("state") == "never" for f in m.get("files") or []):
        out.append("It carries a program")
    return [] if known > 1 and len(out) < 2 else out


def mask(t: str) -> str:
    return re.sub(r"\d", "•", t)


# ---------- days that matter ----------
CUE = re.compile(facts.ENDS.pattern + r"|\b(before|meet|se voir|by (?:the|(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*|tomorrow|\d+)|meeting|avant|d.ici|pour le|reunion|rendez.vous|soutenance|appointment|interview|entretien|pay by|a regler)\b|قبل|موعد|اجتماع|في اجل|نلتقي|لقاء|تسليم|اخر يوم", re.I)


def days(subj: str, text: str, at: float) -> list[dict]:
    """Days in the future that a mail speaks of with a word such as "before" or "meeting": [{say, day, time}]."""
    now, out, seen = dt.datetime.fromtimestamp(at), [], set()
    for x in re.split(r"(?<=[.!?؟;])\s+|\n+", f"{subj}\n{fresh_part(text)[:12_000]}"):
        x = re.sub(r"\b(?:24|24h)\s?/\s?7(?:j|d)?\b(?!\s?/)|\b7\s?j?\s?/\s?7j?\b(?!\s?/)", "always", " ".join(x.split()), flags=re.I)      # “24/7” is no 24 July
        if not 8 < len(x) < 420 or not CUE.search(fold(x)):
            continue
        day, hour = "", ""
        for m in facts.DATE.finditer(fold(x)):
            d = facts.day(m)
            if d and d >= now.date().isoformat():
                day = d
                break
        plain_ = re.sub(r"\b(?:by|before|until|avant|d.ici|jusqu.[àa]|pour)\s+(?=(?:mon|tues|wednes|thurs|fri|satur|sun)day|tomorrow|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|demain)", "", x, flags=re.I)
        r = remind.understand("remind me " + plain_, now)
        if r and r["at"]:
            when = dt.datetime.fromisoformat(r["at"])
            if not day and when.date() >= now.date() and re.search(r"\d{1,2}[/. ]|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day|tomorrow|today|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|demain|aujourd|غدا|اليوم|الاثنين|الثلاثاء|الاربعاء|الخميس|الجمعه|السبت|الاحد", fold(x)):
                day = when.date().isoformat()
            if day == when.date().isoformat() and re.search(r"\d\s?(?:h|:|am|pm|heures?)\d{0,2}|الساعه", fold(x)):
                hour = when.strftime("%H:%M")
        if not day or day in seen or (dt.date.fromisoformat(day) - now.date()).days > 400:
            continue
        seen.add(day)
        out.append({"say": x[:200], "day": day, "time": hour})
    return out[:4]


def invite(text: str) -> dict | None:
    """The meeting of a calendar file: {say, day, time}."""
    t = re.sub(r"\r?\n[ \t]", "", text or "")
    if re.search(r"^METHOD:(?:CANCEL|REPLY)", t, re.M):
        return None
    e = re.search(r"BEGIN:VEVENT(.*?)END:VEVENT", t, re.S)
    a = e and re.search(r"^DTSTART[^:\n]*:(\d{8})(?:T(\d{4})\d\d(Z?))?", e[1], re.M)
    if not a:
        return None
    say = re.search(r"^SUMMARY[^:\n]*:(.+)$", e[1], re.M)
    try:
        d = dt.datetime.strptime(a[1] + (a[2] or "0000"), "%Y%m%d%H%M")
    except ValueError:
        return None
    if a[3]:
        d = d.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    return {"say": re.sub(r"\\(.)", r"\1", say[1]).strip()[:200] if say else "", "day": d.date().isoformat(), "time": d.strftime("%H:%M") if a[2] else "", "meet": True}
