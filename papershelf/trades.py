"""Papers of everyday life: a bill, a quote, a card of a shop, a lease. They name a shop and the people around it (who runs it, who works there, who the client is), and not the posts of an institute.

Only papers that show it by themselves are read here: a shop at the head of the page, or a name behind “Client:”, “Gérant:”, “Owner:”.
"""
from __future__ import annotations

import re

from . import contacts as C
from .contacts import _flat

READ = 1
_AR = r"[\u0620-\u064a]"
SHOP = re.compile(r"^(?:(?:le|la|les|the|chez|ste|societe|entreprise)\s+)?(?:ets\b|etablissements?|etude|salon|garage|boutique|magasin|quincaillerie|droguerie|restaurant|pizzeria|snack|cafe|hotel|boulangerie|patisserie|boucherie|epicerie|superette|supermarche|pharmacie|parapharmacie|clinique|cabinet|laboratoire d.?analyses?|atelier|menuiserie|plomberie|electricite|imprimerie|librairie|papeterie|auto[ -]?ecole|agence|pressing|teinturerie|bijouterie|optique|fleuriste|jardinerie|station|salle de (?:sport|fetes?)|studio|ste|societe|entreprise|sarl|suarl|constructions?|batiment|travaux|materiaux|transports?|location|shop|store|bakery|barber\w*|beauty|repair|cleaning|catering)\b(?=.{3})"
                  rf"|^(?:ال)?(?:محل|مطعم|مقهي|صيدليه|مخبزه|مغازه|ورشه|شركه|موسسه|مقاوله|صالون|قاعه|وكاله|عياده|مكتبه|مغسله|نزل|حانوت)(?!{_AR})")
TAIL = re.compile(r"\b(?:services?|plumbing|heating|electrics?|builders?|constructions?|batiment|travaux|transports?|motors?|bakery|salon|garage|store|shop|catering|cleaning|repairs?|decor(?:ation)?|meubles?|design|(?:& |et )(?:fils|freres|cie|sons?|co))$|\b(?:sarl|suarl|ltd|llc|gmbh|inc)\b\.?$")
PAPER = re.compile(r"^\W*(?:facture|devis|contrat|bon (?:de|d)|ordonnance|recu|quittance|note|avoir|invoice|quot(?:e|ation)|estimate|receipt|contract|lease|order|prescription|proforma|commande|attestation|objet|fiche|decharge|فاتوره|عقد|وصل|وصفه|كراس)\b")
CRAFT = re.compile(r"\b(?:coiffeu(?:r|se)\w*|visagiste|estheticien\w*|barbier|plombier\w*|electricien\w*|menuisi\w+|ebeniste|charpentier|macon\w*|carreleu\w+|peintre|platrier|couvreur|serrurier|soudeu\w+|ferronnier|tapissier|decorat\w+|jardinier\w*|paysagiste|mecanicien\w*|tolier|carrossier|chauffeu\w+|taxi\w*|livreu\w+|coursier|demenageu\w+|boulang\w+|patissi\w+|boucher\w*|cuisini\w+|traiteur|serveu\w+|coutur\w+|tailleur|cordonnier|photographe|videaste|fleuriste|opticien\w*|bijoutier|horloger|imprimeur|vendeu\w+|caissi\w+|gardien\w*|concierge|femme de menage|nounou|nourrice|reparateur|entrepreneu\w+|promoteur|courtier|agent (?:immobilier|commercial|d.assurance)"
                   r"|hair ?dresser|hair ?stylist|barber|beautician|plumber|electrician|carpenter|joiner|builder|mason|bricklayer|painter|roofer|locksmith|welder|gardener|landscaper|mechanic|driver|courier|mover|baker|butcher|cook|chef cuisinier|caterer|waiter|waitress|tailor|seamstress|shoemaker|photographer|florist|optician|jeweller|printer|shopkeeper|salesman|saleswoman|cashier|cleaner|babysitter|repairman|contractor|realtor|estate agent|handyman)\b"
                   rf"|(?<!{_AR})(?:ال)?(?:حلاق[هة]?|نجار|كهربايي|سباك|بناء|دهان|ميكانيكي|سايق|خباز|جزار|طباخ|خياط[هة]?|مصور[هة]?|حداد|بايع[هة]?|مقاول|حارس|جنان|اسكافي)(?!{_AR})")
ROLE = {        # what stands before the colon, and what it is called on the card
    "client": r"client(?:e|\(e\))?|customer|buyer|acheteu(?:r|se)|acquereur|bill(?:ed)? to|factur(?:e|er) a|doit|destinataire|(?:ال)?(?:حريف|زبون|عميل|مشتري)", "owner": r"proprietaire|bailleu(?:r|resse)|owner|landlord|landlady|proprio|(?:ال)?(?:مالك|موجر)", "tenant": r"locataire|preneu(?:r|se)|tenant|lessee|(?:ال)?(?:متسوغ|مستاجر)",
    "patient": r"patiente?|(?:ال)?مريض[هة]?", "boss": r"gerante?|patron(?:ne)?|responsable|directeur|directrice|manager|chef d.atelier|chef de chantier|conducteur de travaux|architecte|ingenieur|صاحب[هة]? (?:ال)?(?:محل|شركه|مطعم|ورشه|موسسه|مغازه)|(?:ال)?(?:وكيل|مسير)", "seller": r"vendeu(?:r|se)|commercial|fournisseur|supplier|vendor|seller|sold by|vendu par|contact|interlocuteur|livreur|chauffeur|technicien|(?:ال)?(?:بايع|مزود)"}
NAME = {"client": "Client", "owner": "Propriétaire", "tenant": "Locataire", "patient": "Patient"}
LABEL = re.compile(r"^\W*(?P<l>" + "|".join(f"(?P<{k}>{r})" for k, r in ROLE.items()) + r")(?:\s*n[°o]?\s*\d+)?\s*[:：]\s*")
INLINE = re.compile(r"^\W*(?:(?:et|entre|ainsi que|and|between)\s+)?(?:l[ea]\s+)?(?:nomme[e]?\s+)?(?P<n>[^,،:;]{4,48}?)\s*[,،]\s*(?:(?:le|la|the|ci apres)\s+)?(?:" + "|".join(f"(?P<{k}>{r})" for k, r in ROLE.items()) + r")\b")
LIVES = re.compile(r"(?:demeurant|domicili[ée]e?|habitant|r[ée]sidant|living|residing)\s+(?:à|au|a|at|in)?\s*(.{5,70}?)(?=,\s*(?:titulaire|t[ée]l|cin|n[ée]e?|holder|phone)|\s*[;.]|$)", re.I)
WHOSE = re.compile(r"(?:tel\w*|gsm|mobile|phone|portable|adresse|address)\s*(?:du |de la |de |of (?:the )?)?(?P<r>client|locataire|proprietaire|patient|customer|tenant|owner|gerant)e?\b")


def _title(t: str) -> str:
    return " ".join(w.capitalize() if w.isupper() and len(w) > 3 else w for w in t.split())


def read(lines: list[str]) -> list[dict]:
    """The shop and the people of one page, or nothing when this is no such paper."""
    lines = [C.tidy(t) for t in lines if t.strip()][:70]
    flat = [_flat(t) for t in lines]
    words = sum(len(f.split()) for f in flat)
    house, people, now, sure, since = {}, [], None, False, 9

    def put(x, t):
        t = re.sub(r"(\d{3})\s*[-–/]\s*(?=\d{2}[ .]?\d{3}[ .]?\d{3}\b)", r"\1 ; tél ", t)      # two numbers on one line
        tel, fax = [], []
        for y in t.split(" ; "):
            a, b = C.phones(y)
            tel, fax = tel + a, fax + b
        for k, v in (("phones", tel), ("fax", fax), ("mails", [m.lower() for m in C.EMAIL.findall(t)])):
            x[k] = list(dict.fromkeys([*x.get(k, []), *v]))[:4]

    def who(n, k, t):
        nonlocal now, since
        post = NAME.get(k) or t[:1].upper() + t[1:]
        old = next((p for p in people if C.alike(p["name"], n) == 2), None)
        if not old:
            people.append(old := {"name": n, "post": post, "k": k})
        now, since = old, 0
        return old
    for n, (t, f) in enumerate(zip(lines, flat)):
        since += 1
        if PAPER.match(f) and not C.named(t):
            now = now if since < 3 else None
            continue
        if m := LABEL.match(f):
            k = next(k for k in ROLE if m[k])
            rest = t.split(":", 1)[1] if ":" in t else t.split("：", 1)[-1]
            part = re.split(r"\s*[,;،]\s*|\s+[-–/]\s*(?=\+?\d)|\s+(?=t[ée]l\b)", rest.strip(), maxsplit=1, flags=re.I)
            if w := C.named(part[0]):
                sure = True
                p = who(w[0], k, re.split(r"\s*[:：]", t)[0].strip(" -•*"))
                put(p, rest)
            elif k != "seller" and SHOP.match(_flat(part[0])):      # the client is a firm
                sure, now = True, None
            continue
        if (m := INLINE.match(f)) and (w := C.named(re.sub(r"(?i)^\s*(?:et|entre|and|between)\s+", "", re.split(r"[,،]", t)[0]))):
            k = next(k for k in ROLE if m[k])
            sure = True
            p = who(w[0], k, m[k])
            put(p, t)
            if a := LIVES.search(t):
                p["street"] = a[1].strip(" ,.")
            continue
        q = WHOSE.search(f)
        if q and (p := next((p for p in people if _flat(p["post"]).startswith(q["r"][:5])), None)):
            put(p, t)
            if q[0].startswith(("adresse", "address")) and ":" in t:
                p["street"] = t.split(":", 1)[1].strip()
            continue
        if not house.get("house") and n < 9 and ":" not in t and len(t) < 70 and not C.phones(t)[0] and not C.EMAIL.search(t) and not C.STREET.search(f) and len(f.split()) > 1 and (SHOP.match(f) or TAIL.search(f)) and not C.POST.match(f):
            house["house"], sure, now = _title(t), True, now if people else None
            continue
        near = lines[n - 1] if n and C.named(lines[n - 1]) else lines[n + 1] if n + 1 < len(lines) and C.named(lines[n + 1]) else ""
        if CRAFT.search(f) and len(f.split()) < 7 and ":" not in t and near and words < 90:
            sure = True
            who(C.named(near)[0], "craft", t)
            continue
        target = now if now and (since < 4 or words < 60) else house
        put(target, t)
        if (C.STREET.search(f) or re.match(r"adresse|address|العنوان", f) or re.search(r"^(?:\d+ ?(?:bis)?,? )?(?:avenue|av|rue|route|boulevard|zone)\b|شارع|نهج", f)) and len(f.split()) < 14 and not target.get("street"):
            target["street"] = re.sub(r"(?i)^\W*(?:adresse|address|العنوان)\s*[:：]\s*", "", t).strip(" .-")
    if not sure or not house.get("house") and not people:
        return []
    out = []
    one = next((p for p in people if p["k"] in ("craft", "boss")), None) if len([p for p in people if p["k"] in ("craft", "boss")]) == 1 else None
    if house.get("house"):
        if one and words < 60:                      # the card of a shop: one number for the person and the shop
            for k in ("phones", "mails"):
                both = list(dict.fromkeys([*house.get(k, []), *one.get(k, [])]))
                house[k], one[k] = both, both
            house.setdefault("street", one.pop("street", ""))
        out.append(house)
    for p in people:
        k = p.pop("k")
        out.append({**p, **({"org": house["house"]} if house.get("house") else {}), "life": k})
    return [{k: v for k, v in r.items() if v} for r in out]


def better(rows: list[dict], lines: list[str]) -> list[dict]:
    """What the page says, read as a paper of everyday life when it is one: a shop is no person, and the number of a client is not the number of the shop."""
    got = read(lines)
    if not got:
        return rows
    names = [r["name"] for r in got if r.get("name")]
    house = next((r["house"] for r in got if r.get("house")), "")
    left = [r for r in rows if r.get("name") and not any(C.alike(r["name"], n) for n in names) and not SHOP.match(_flat(r["name"])) and not TAIL.search(_flat(r["name"])) and not PAPER.match(_flat(r["name"])) and (r.get("post") or r.get("mails"))]
    taken = {C.tail(v) for r in got for v in r.get("phones", [])}
    for r in left:
        r["phones"] = [v for v in r.get("phones", []) if C.tail(v) not in taken]
    for r in rows:                                  # what the other reading knew about the same person, such as the title and a longer post
        for g in got:
            if r.get("name") and g.get("name") and C.alike(r["name"], g["name"]) == 2:
                g.update({k: v for k, v in r.items() if k in ("title", "web") and v and not g.get(k)})
    return [*got, *[{k: v for k, v in r.items() if v} for r in left], *([] if house else [r for r in rows if r.get("house")])]
