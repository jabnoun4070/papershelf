"""What Warqa can do beyond finding and answering: write an email, check a text, change it, translate, make a quiz, and open the right place of the app.

The common wishes are understood by rules, without any mind. For the others a mind chooses from the list of what the app can do, and may name up to three steps. Nothing here sends, moves, renames or deletes: a text is written, a page is opened, and the reader presses the button.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from .metadata import fold

LANG = {"en": "English", "fr": "French", "ar": "Arabic"}
SAID = {**dict.fromkeys(("english", "anglais", "الانجليزيه", "انجليزيه", "انقليزيه"), "en"), **dict.fromkeys(("french", "francais", "الفرنسيه", "فرنسيه"), "fr"), **dict.fromkeys(("arabic", "arabe", "العربيه", "عربيه"), "ar")}
L = "|".join(SAID)
P = r"(?:(?:please|warqa|hey|hi|can you|could you|would you|will you|i want you to|i need you to|i want to|i need to|i need|i want|help me(?: to)?|let s|peux tu|pouvez vous|tu peux|est ce que tu peux|s il te plait|stp|svp|je veux|je voudrais|j ai besoin d|j ai besoin de|il me faut|aide moi a|من فضلك|هل يمكنك|هل تستطيعين|اريد ان|اريد|ممكن) )*"
MAKE = r"(?:write|draft|prepare|compose|make|create|send|type|ecris|ecrire|redige|rediger|prepare|preparer|compose|composer|fais|envoie|envoyer|اكتبي|اكتب|حرر|حرري|حضري|حضر|جهز|جهزي|ارسل|ارسلي)"
MAILS = r"(?:e ?mails?|mails?|messages?|courriels?|letters?|lettres?|رساله|ايميل|بريد|بريدا|مايل)"
TONE = r"(?:(?:short|quick|formal|polite|nice|friendly|professional|new|small|simple|warm) )*"
EMAIL = re.compile(rf"^{P}(?:{MAKE}(?: me| moi| for me| pour moi| لي)?|(?:reply|answer))? ?(?:an?|the|un|une|l|la|le)? ?{TONE}{MAILS}(?: (?:court|courte|formel|formelle|poli|polie|professionnel|professionnelle|رسميه|قصيره))*\b(?: (.*))?$")
REPLY = re.compile(rf"^{P}(?:reply|answer|respond|write back|reponds|repondre|repond|جاوب|اجب|رد|ردي) (?:to |on |a |au |aux |على |علي )?(?:the |my |le |la |l |son |ce |cet |this |that )?(?:last |latest |dernier |derniere |اخر )?(?:{MAILS} )?(?:(?:from|of|by|de|du|d|من) )?(.{{0,120}})$")
CHECK = re.compile(rf"^{P}(?:check|verify|proofread|correct|review|fix|verifie|verifier|corrige|corriger|relis|relire|controle|تحقق من|صحح|صححي|راجع|راجعي)(?: the| my| this| that| le| la| les| l| mon| ma| mes| ce| cet| cette)?(?: (?:grammar|spelling|mistakes|errors|language|fautes|orthographe|grammaire|language|english|french|anglais|francais)(?: and (?:grammar|spelling))?(?: (?:of|in|de|du|dans))?(?: the| my| this| le| la| l| mon| ma| ce| cet| cette)?)? ?({MAILS}|texts?|textes?|paragraphs?|paragraphes?|drafts?|brouillons?|letter|lettre|writing|it|sentence|phrase|نص|النص|نصي|رسالتي|الرساله|هذا النص)\b(.*)$")
TRANSLATE = re.compile(rf"^{P}(?:translate|traduis|traduire|traduit|ترجم(?:ي|ه|ها|يه|يها)?)\b(.*)$")
CHANGE = re.compile(rf"^{P}(?:make|rends|rend|اجعل|اجعله|اجعلها)(?: it| this| that| the text| the {MAILS}| le| la| l| ce texte| cet {MAILS}| النص| الرساله)? ?(?:more |much |a bit |plus |un peu plus |اكثر )?(shorter|short|longer|formal|polite|clearer|clear|simpler|simple|friendly|warmer|warm|court|courte|long|longue|formel|formelle|poli|polie|clair|claire|simples?|chaleureux|اقصر|اطول|رسميه|رسميا|اوضح|ابسط|لطفا)$|^{P}(shorten|simplify|raccourcis|simplifie|اختصر(?:ه|ها)?|بسط(?:ه|ها)?)(?: it| this| the text| the {MAILS}| le| la| ce texte| النص)?$")
HOWS = {"short": "shorter short shorten court courte raccourcis اقصر اختصر اختصره اختصرها", "formal": "formal polite formel formelle poli polie رسميه رسميا", "clear": "clearer clear clair claire اوضح", "simple": "simpler simple simples simplify simplifie ابسط بسط بسطه بسطها"}
QUIZ = re.compile(rf"^{P}(?:{MAKE}|give|ask|donne|اعطني|اعمل|اعملي)(?: me| moi| لي)? ?(?:an?|un|une|some|des)? ?(?:short |small |little |petit )?(?:quiz(?:zes)?|qcm|mcq|questions?|اسئله|اختبارا? قصيرا?)\b(?: (?:about|on|from|of|for|with|sur|de|du|des|a partir de|avec|حول|من|عن) (.{{2,120}}))?$")
RECENT = re.compile(r"^(?:what|which|show|show me|list|quels?|quelles?|montre(?: moi)?|ما|اي|اعرض)\b.*\b(?:files?|books?|documents?|pdfs?|fichiers?|livres?|ملفات|كتب|الملفات|الكتب)\b.*\b(?:add|added|new|recent|recently|latest|last|arrived|came|ajoute|ajoutes|ajoutee?s?|nouveaux?|recents?|derniers?|اضفت|اضيفت|جديده|الجديده|الاخيره)\b.*$|^(?:recent|latest|new|last added|derniers|nouveaux) (?:files|books|documents|fichiers|livres)$|^(?:les |mes |the |my )?(?:files|books|documents|fichiers|livres|ملفات) (?:from |of |d |de |du )?(?:yesterday|today|last week|this week|hier|aujourd hui|la semaine derniere|cette semaine|امس|اليوم)$")
SPEAK = re.compile(rf"^{P}(?:switch|change|put|set|turn|passe|passer|mets|mettre|change[rz]?|غير|غيري|حول)(?: the| la| le| l)?(?: (?:app|application|language|interface|langue|everything|tout|programme?|library|اللغه|التطبيق))?(?: of the app| of the library| de l application)? ?(?:to|in|into|en|a|au|vers|الي)? ?(?:the |l |le )?({L})(?: please)?$|^(?:speak|parle|تكلمي) (?:to me |moi )?(?:in |en |ب ?)?({L})$")
WEB = re.compile(rf"^{P}(?:search|look|find|cherche|chercher|recherche|ابحث|ابحثي)(?: me| for| on| in| moi)* ?(?:the web|online|internet|on the internet|the internet|sur internet|sur le web|en ligne|في الانترنت|علي الانترنت)(?: for| about| on| pour| sur| des| de| عن)* (?:papers?|articles?|publications?|studies|work|des articles|مقالات)?(?: (?:about|on|for|sur|de|عن|حول))* ?(.{{2,120}})$")
GOES = [(re.compile(p), to) for p, to in (
    (r"^(?:delete|remove|clean|find|show|supprime[rz]?|enleve[rz]?|nettoie|trouve|montre|احذف|امسح)(?: me| moi)?(?: the| my| all| all the| les| mes| tous les)? ?(?:duplicates?|duplicate files|copies|doubles?|doublons|equal files|النسخ|المكرره|الملفات المكرره)$", "files?see=copies"),
    (r"^(?:how much|combien d|combien de|what s using|what is using|what takes|qu est ce qui prend|كم)\b.*\b(?:space|room|disk|espace|place|disque|storage|مساحه|المساحه)\b.*$", "files?see=space"),
    (r"^(?:change|customi[sz]e|modify|personnalise[rz]?|change[rz]?|modifie[rz]?|غير|غيري)(?: the| my| les| la| le| mes)? ?(?:colou?rs?|look|theme|background|appearance|couleurs?|apparence|fond|الالوان|المظهر).*$", "settings"),
    (r"^(?:open |show |go to |ouvre |montre |افتح |افتحي )?(?:the |my |les |mes |la )?(?:settings|options|preferences|parametres|reglages|الاعدادات)$", "settings"),
    (r"^(?:open |show |go to |ouvre )?(?:the |my |les |mes )?(?:minds|models|mind settings|modeles|esprits)$", "minds"))]
FIGURE = (r"(?:\w+ ){0,2}(?:circuits?\b|montage\b|logigramme|automat(?:on|a|e|es)\b|(?:dfa|nfa|afd|afn|bst|abr|avl)\b|logic gates?|(?:nand|nor|xor|and|or|not) gate|portes? (?:logiques?|et|ou|non|nand|nor|xor)\b|schema (?:logique|electrique|de circuit)|half adder|full adder|(?:demi )?additionneur|"
          r"(?:binary |search |expression |avl )+tree|arbres? (?:binaires?|de recherche|avl|d ?.?expression|de l.expression)|heap\b|tas (?:min|max)|(?:(?:un)?directed |weighted |complete |bipartite )+graph|graph (?:with|of) .{0,24}(?:vert|edge|node)|graphes? (?:oriente|non oriente|pondere|complet|biparti|a \d|avec)|"
          r"دار[هة]|(?:ا?ل?الي|اليا)(?: |$)|بواب[هة]|نصف جامع|شجر[هة]|(?:ال)?بيان(?:ا)?(?: |$))")
DRAW = re.compile(rf"(?:^|[\s,.:;'’])(?:(?:draw|sketch|construct|dessine[rz]?|trace[rz]?|represente[rz]?|construi(?:re|[st]e?[rz]?)|ارسم(?:ي)?|رسم)\b.{{0,40}}?|(?:build|make|give me|generate|create|fais|donne|genere[rz]?|cree[rz]?|il me faut|je veux|i need|i want|اعمل(?:ي)?|انجز)(?:[ -](?:me|moi|a|an|the|un|une|le|la|l|لي))* ){FIGURE}")
THANKS = re.compile(r"^(?:(?:ok|okay|great|good|perfect|super|parfait)[ ,!.]*)*(?:thanks?(?: you)?(?: so much| a lot| very much)?|thx|merci(?: beaucoup| bien)?|شكرا(?: جزيلا)?|bravo|well done|good job|بارك الله فيك|يعطيك الصحه)[ !.]*(?:warqa)?[ !.]*$")
WHO = re.compile(r"^(?:who|what) are you$|^(?:tu es qui|qui es tu|c est qui warqa|who is warqa)$|^من انت[ي]?$")


def body_of(text: str) -> str:
    """The text that was given with the wish, after a colon or on the next lines."""
    m = re.search(r"[:\n]\s*(\S.*)$", text.strip(), re.S)
    return m[1].strip().strip("“”\"«»").strip() if m and len(m[1].split()) >= 3 else ""


def understand(text: str, flat: str) -> dict | None:
    """A wish that needs no mind to be understood."""
    given = body_of(text)
    line = flat
    if given:
        line = re.split(r"[:\n]", fold(text).strip(), maxsplit=1)[0]
    bare = " ".join(re.sub(r"[^\w\s@.+#]+", " ", re.sub(r"[’'\-]", " ", line)).replace(". ", " ").strip(" .").split())
    if THANKS.match(bare):
        return {"act": "thanks"}
    if WHO.match(bare):
        return {"act": "who"}
    m = SPEAK.match(bare)
    if m:
        return {"act": "speak", "lang": SAID[m[1] or m[2]]}
    m = CHECK.match(bare)
    if m and not re.search(r"\b(?:references?|citations?|keys?|code)\b", bare) and (given or len(m[2].split()) < 12):
        return {"act": "check", "text": given, "last": m[1] in ("it",) or bool(re.search(r"\b(?:this|that|it|ce|cet|cette|هذا|هذه)\b", bare))}
    m = REPLY.match(bare)
    if m and re.search(rf"\b(?:{MAILS})\b|\b(?:to|a|au|على|علي) \w", bare) and not re.search(r"\bquestion", bare):
        who, say = _parts(m[1])
        return {"act": "reply", "to": who, "text": given or say}
    m = EMAIL.match(bare)
    if m and (re.match(rf"{P}{MAKE}\b", bare) or re.match(rf"{P}(?:an?|un|une) {TONE}{MAILS} (?:to|a|au|for|pour|الي)\b", bare)) and not re.search(r"^(?:from|de la part)|\b(?:by|par) (?:e ?mail|mail)\b", m[1] or "") and not re.match(rf"{P}(?:send|envoie|envoyer|ارسل) (?:it|this|the|le|la|ce|cet)\b", bare):
        who, say = _parts(m[1] or "")
        return {"act": "email", "to": who, "text": given or say, "wish": text}
    m = CHANGE.match(bare)
    if m:
        w = m[1] or m[2]
        how = next((h for h, ws in HOWS.items() if w in ws.split()), "")
        return {"act": "change", "how": how, "text": given, "wish": text}
    if DRAW.search(re.sub(r"[-\s]+", " ", fold(text))):          # a figure for an exam: the page draws it by rules, or asks her mind
        from .aide import _quote
        return {"act": "go", "to": "figure?ask=" + _quote(" ".join(text.split())[:1500]), "say": "draw"}
    m = TRANSLATE.match(bare)
    if m:
        to = next((SAID[w] for w in reversed(m[1].split()) if w in SAID), "")
        what = " ".join(w for w in re.sub(rf"\b(?:to|into|in|en|vers|الي|ب|من|from|du|de|l|the|please)\b|\b(?:{L})\b", " ", m[1]).split())
        if given or not what or re.fullmatch(r"(?:this|it|that|the|my|ce|cet|cette|la|le|هذا|هذه|ها)? ?(?:page|text|texte|paragraph|paragraphe|email|mail|letter|lettre|book|document|file|livre|draft|الصفحه|النص|الرساله|it|this|that)?", what):
            return {"act": "translate", "to": to, "text": given, "page": bool(re.search(r"\bpage\b|الصفحه", what)), "what": what}
        return {"act": "translate", "to": to, "text": given or _cut(text, what), "what": ""}
    m = QUIZ.match(bare)
    if m:
        return {"act": "quiz", "text": m[1] or ""}
    if RECENT.match(bare):
        return {"act": "recent", "days": 7 if re.search(r"\bweek|semaine|اسبوع", bare) else 1 if re.search(r"today|aujourd|اليوم", bare) else 2 if re.search(r"yesterday|hier|امس", bare) else 31}
    m = WEB.match(bare)
    if m:
        from .aide import _quote
        return {"act": "go", "to": "research?q=" + _quote(m[1])}
    for rule, to in GOES:
        if rule.match(bare):
            return {"act": "go", "to": to}
    if re.match(r"^(?:rename|renomme[rz]?|غير اسم) (?:this|the|it|ce|cet|le|هذا)(?: (?:file|book|document|fichier|livre|الملف))?$", bare):
        return {"act": "name", "text": ""}
    return None


SAYS = re.compile(r"\b(?:to (?:say|tell|ask|thank|inform|invite|apologi[sz]e|remind|let|confirm|explain|request|congratulate|cancel|announce)|saying|asking|telling|that|about|because|for (?:a|an|the|his|her|their|my)|pour(?: lui)? (?:dire|demander|remercier|informer|inviter|confirmer|expliquer|annoncer|m excuser|le |la |les )|pour|que|afin|au sujet|a propos|concernant|لاقول|لاخبره|لاشكره|لشكر|بخصوص|حول|عن|لطلب|ان)\b")


def _parts(rest: str) -> tuple[str, str]:
    """ "to Sami to say the meeting moved" as (Sami, to say the meeting moved)."""
    rest = " ".join(rest.split())
    m = re.match(r"(?:to|for|a|au|aux|pour|الي|ل)\s+(.+)$", rest)
    whole = m[1] if m else rest
    x = SAYS.search(whole)
    who, say = (whole[:x.start()].strip(), whole[x.start():].strip()) if x else (whole if m or len(whole.split()) < 4 else "", "" if m or len(whole.split()) < 4 else whole)
    if len(who.split()) > 4 and not say:
        w = whole.split()
        k = 2 if w[0] in ("my", "the", "our", "mon", "ma", "mes", "le", "la", "les") else 1
        who, say = " ".join(w[:k]), " ".join(w[k:])
    elif len(who.split()) > 7:
        who, say = "", whole
    who = re.sub(r"^(?:my|the|our|mon|ma|mes|le|la|les|l|notre|all my|last|latest|dernier|email|mail|from|of|de)\s+", "", who).strip()
    return who, say


def _cut(text: str, what: str) -> str:
    """The words of a wish as they were typed."""
    f = re.sub(r"[’'\-]", " ", fold(text))
    i = f.find(what)
    return text[i:i + len(what)] if i >= 0 and len(f) == len(text) else what


MINE = ("thanks", "who", "said", "speak", "recent", "email", "reply", "check", "change", "translate", "write", "quiz")


# ---------- a mind chooses ----------
ACTS = """find: look for files or books. text = key words.
open: open one book. text = its title.
ask: a question whose answer may stand in the reader's books. text = the full question, understandable alone.
summary: sum up a book. text = its title, or empty for the open one.
email: write a new email or letter. to = for whom, text = everything it must say.
reply: answer a mail that came. to = who wrote it, text = what to answer.
check: look for mistakes in a text. text = the text, or empty.
change: rewrite the text that was written last. text = what to change.
translate: to = English, French or Arabic, text = the text, or empty for the open page or the last text.
write: write another kind of text: a paragraph, a plan, an announcement, a post. text = what to write.
quiz: questions with answers from a book. text = the book or subject.
rename: propose a name for the open file.
convert: make a file of the text or book. to = docx, pdf, pptx, xlsx, md, tex or epub, text = title, or empty.
remind: text = "remind me to ..." with day and hour.
mark: put a date in the calendar. text = "put ... on my calendar on ..." with day and hour.
days: what stands in the calendar. text = the days that are meant, for example "next week".
recent: files that came lately.
total: add up money in receipts and invoices. text = which ones.
papers: search for scientific papers on the internet. text = subject.
language: change the language of the app. to = English, French or Arabic.
figure: draw an electric circuit, logic gates, a finite automaton, a graph or a binary tree for an exam or a course. text = the full request.
go: open a page of the app. to = one of: today, files, mail, calendar, reminders, writing, research, code, settings, minds, templates, quick tasks, exercise sheets, duplicates, disk space.
mails: read or sum up mails that came. to = who wrote them, or empty for the newest. text = empty.
talk: small talk, or a general question that has nothing to do with the reader's files. text = your answer in the reader's language: warm, lively and complete, like a clever friend, in one to five sentences."""
NAMES = [x.split(":")[0] for x in ACTS.splitlines()]
STEP = {"type": "object", "properties": {"act": {"type": "string", "enum": NAMES}, "to": {"type": "string"}, "text": {"type": "string"}}, "required": ["act", "to", "text"], "additionalProperties": False}
SHAPE = {"type": "object", "properties": {"steps": {"type": "array", "items": STEP}, "question": {"type": "string"}}, "required": ["steps", "question"]}
PLACES = {"today": "today", "files": "files", "mail": "mail", "calendar": "calendar", "reminders": "reminders", "writing": "writing", "research": "research", "code": "code", "settings": "settings", "minds": "minds", "templates": "templates", "quick tasks": "quick", "exercise sheets": "sheet", "duplicates": "files?see=copies", "disk space": "files?see=space"}


def plan(sp, text: str, past: list, opened: bool, drafted: bool) -> dict:
    """What a wish needs, as steps from the list. A light mind is enough."""
    say = ("You are Warqa, the helper inside a library program on the reader's computer. Choose what the reader's last message needs from this list. Usually one step; at most three, in order, when the message asks for several things.\n" + ACTS
           + f"\n\nToday is {dt.date.today():%A %d %B %Y}. A book is {'open' if opened else 'not open'}. {'A text was just written together.' if drafted else 'No text was written yet.'}"
           + "\nWhen something needed is truly missing and you cannot guess it, give no steps and write one short question in \"question\", in the reader's language. Otherwise leave it empty."
           + '\nAnswer only with JSON: {"steps": [{"act": "...", "to": "...", "text": "..."}], "question": ""}')
    got = sp.whole([{"role": "system", "content": say}, *past, {"role": "user", "content": text[:3000]}], 700, SHAPE, .1, need="light", books=False)
    return read(got)


def read(got: str) -> dict:
    """The answer of a mind as steps; what is not on the list is left out."""
    m = re.search(r"\{.*\}", got, re.S)
    try:
        d = json.loads(m[0]) if m else {}
    except ValueError:
        d = {}
    if not isinstance(d, dict):
        d = {}
    if "act" in d and "steps" not in d:
        d = {"steps": [d], "question": d.get("question") or ""}
    steps = [{"act": s["act"], "to": str(s.get("to") or "").strip()[:200], "text": str(s.get("text") or "").strip()[:4000]} for s in d.get("steps") or [] if isinstance(s, dict) and s.get("act") in NAMES][:3]
    return {"steps": steps, "question": str(d.get("question") or "").strip()[:300] if not steps else ""}


# ---------- writing ----------
def person(out, who: str) -> dict | None:
    """Whom the reader means, among the people of the mail. Only looked up here; no address goes to a mind."""
    from . import post
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", who or "")
    if m:
        return {"name": "", "addr": m[0]}
    ask = [w for w in re.findall(r"\w+", fold(who or "")) if len(w) > 2 and w not in {"director", "directeur", "students", "colleague", "collegue", "team", "professor", "prof", "monsieur", "madame"}]
    if not ask:
        return None
    try:
        rows = post.people(out, 400)
    except Exception:                           # no mail is connected, or its store is busy
        return None
    return next(({"name": p["name"], "addr": p["addr"]} for p in rows if all(w in re.findall(r"\w+", fold(f"{p['name']} {p['addr'].split('@')[0]}")) for w in ask)), None)


def gmail(out) -> str:
    """The first connected address of Gmail, whose own page can open a new mail with the text in it."""
    from . import post
    return next((a["address"] for a in post.state(out)["accounts"] if "gmail" in (a.get("host") or "")), "")


def split(got: str) -> tuple[str, str]:
    """Subject and text of a letter that a mind wrote."""
    got = re.sub(r"^\s*```\w*\n|\n```\s*$", "", got).strip()
    m = re.match(r"(?:\*\*)?(?:subject|objet|sujet|الموضوع)(?:\*\*)?\s*[:：]\s*(?:\*\*)?(.+?)(?:\*\*)?\s*\n+(.*)$", got, re.S | re.I)
    return (m[1].strip(), m[2].strip()) if m else ("", got)


BYE = {"en": "Best regards,", "fr": "Cordialement,", "ar": "مع أطيب التحيات،"}
HELLO = {"en": "Hello{},", "fr": "Bonjour{},", "ar": "مرحبا{}،"}


def signed(body: str, name: str, lang: str) -> str:
    """The name of the reader is put under the letter here, so no mind needs to know it."""
    body = re.sub(r"\n+\s*\[?(?:your name|votre nom|name|nom|اسمك|الاسم)\]?\s*$", "", body.strip(), flags=re.I).strip()
    if name and not fold(body[-len(name) - 30:]).count(fold(name)):
        body += ("\n" if re.search(r"[,،]\s*$", body) else f"\n\n{BYE[lang]}\n") + name
    return body


def letter(sp, wish: str, who: str, say: str, lang: str, past: list, answer="") -> tuple[str, str]:
    """Subject and body, from the words of the reader only."""
    ask = (f"Write the email or letter that the reader asks for, in {LANG[lang]}. First line: \"Subject: ...\" (translate this word if needed), then an empty line, then the text. "
           "Use only what the reader said. Where a needed fact is missing, put it in square brackets, like [date]. Natural and polite, not long, no phrases that say nothing. End with a closing formula and no name.")
    if answer:
        ask += " It answers a mail that you were not shown, so do not pretend to know what that mail says."
    got = sp.whole([{"role": "system", "content": ask}, *past, {"role": "user", "content": wish if not say or say in fold(wish) else f"{wish}\n\n{say}"}], 900, heat=.4, books=False)
    return split(got)


def skeleton(who: str, say: str, lang: str) -> tuple[str, str]:
    """A letter without any mind: greeting, the reader's own words, closing."""
    say = re.sub(r"^(?:to (?:say|tell \w+|ask|let \w+ know|inform \w+)|saying|that|about|pour(?: lui)? (?:dire|demander|annoncer)|que|لاقول|ان)\s+(?:that |que |ان )?", "", say).strip()
    name = who[:1].upper() + who[1:] if who else ""
    return (say[:1].upper() + say[1:60]) if say else "", f"{HELLO[lang].format(' ' + name if name else '')}\n\n{say[:1].upper() + say[1:] + '.' if say else '…'}\n\n{BYE[lang]}"


def language(text: str, tie: str) -> str:
    from .spirit import lang
    return {"English": "en", "French": "fr", "Arabic": "ar"}[lang(text, {"en": "English", "fr": "French", "ar": "Arabic"}.get(tie, "English"))]


def asked_language(text: str) -> str:
    """ "an email in French": the language that a wish names."""
    m = re.search(rf"\b(?:in|en|ب|بال)\s*({L})\b", re.sub(r"[’'\-]", " ", fold(text)))
    return SAID[m[1]] if m else ""


def page_of(room, at: str) -> tuple[str, int]:
    """The book and page that are open in the app."""
    m = re.match(r"#?/?(?:read|paper|remake)/([0-9a-f]{12})(?:/(\d+))?", at or "")
    return (m[1], int(m[2] or 1)) if m and m[1] in room.of else ("", 0)


def text_of(room, pid: str, page: int, most=4500) -> str:
    return "\n".join(" ".join(x[4] for x in t["l"]) for t in room.passages(pid) if t.get("p") == page)[:most]


# ---------- doing it ----------
def steps_of(p: dict, text: str) -> list[dict]:
    """The steps of a plan in the form that the rest of the program knows."""
    from . import mine, remind
    from .aide import TO, _quote
    got = []
    for s in p["steps"]:
        a, to, t = s["act"], s["to"], s["text"]
        if a == "talk" and not t:
            a = "ask"
        if a in ("find", "open", "ask"):
            got.append({"act": a, "text": t or text})
        elif a == "summary":
            got.append({"act": "summary", "text": t or "this"})
        elif a == "talk":
            got.append({"act": "said", "text": t})
        elif a == "mails":
            got.append({"act": "mails", "n": 1 if to else 3, "who": to, "new": False})
        elif a in ("email", "reply"):
            got.append({"act": a, "to": to, "text": t, "wish": text})
        elif a in ("check", "write", "quiz"):
            got.append({"act": a, "text": t, "last": True, "wish": text})
        elif a == "change":
            got.append({"act": a, "how": "", "text": "", "wish": t or text})
        elif a == "translate":
            got.append({"act": a, "to": SAID.get(fold(to), ""), "text": t if len(t.split()) > 1 else "", "page": False, "what": ""})
        elif a == "rename":
            got.append({"act": "name", "text": ""})
        elif a == "convert":
            got.append({"act": a, "to": TO.get(fold(to), "docx"), "which": t})
        elif a == "remind":
            r = remind.understand(t if remind.ASK.match(fold(t)) else "remind me to " + t)
            got.append({"act": a, **r} if r else {"act": "go", "to": "reminders"})
        elif a == "mark":
            got.append({"act": a, "text": t})
        elif a == "days":
            got.append({**(mine.understand(" ".join(re.sub(r"[^\w\s]+", " ", fold("my calendar " + t)).split())) or {"act": "go", "to": "calendar"}), "text": t})
        elif a == "recent":
            got.append({"act": a, "days": 31})
        elif a == "total":
            got.append({"act": a, "text": text})
        elif a == "papers":
            got.append({"act": "go", "to": "research?q=" + _quote(t or text)})
        elif a == "language" and fold(to) in SAID:
            got.append({"act": "speak", "lang": SAID[fold(to)]})
        elif a == "figure":
            got.append({"act": "go", "to": "figure?ask=" + _quote(t or text), "say": "draw"})
        elif a == "go" and fold(to) in PLACES:
            got.append({"act": "go", "to": PLACES[fold(to)]})
    return got


def do(sp, out, room, wish: dict, text: str, at: str, ctx: dict, T, speak: str):
    """Rows of events for the acts of this list. ctx: what goes from one step to the next: {draft, text, books, more}."""
    from . import drafts, forms, pen, post, talk
    act, tie = wish["act"], {"French": "fr", "Arabic": "ar"}.get(speak, "en")
    minded, body = bool(sp.choice()), str(wish.get("text") or "")
    if act == "thanks":
        yield {"say": T("You are welcome.", "Avec plaisir.", "على الرحب والسعة.")}
    elif act == "who":
        n = sp.about()["name"]
        yield {"say": T(f"I am {n}. I live in your library: I find files, answer from their pages, write and check texts, and keep your days. I send, move or delete nothing by myself.", f"Je suis {n}. J’habite ta bibliothèque : je trouve les fichiers, je réponds avec leurs pages, j’écris et je vérifie des textes, et je garde tes dates. Je n’envoie, ne déplace et n’efface rien de moi-même.", f"أنا {n}. أسكن مكتبتك: أجد الملفات، وأجيب من صفحاتها، وأكتب النصوص وأراجعها، وأحفظ مواعيدك. لا أرسل ولا أنقل ولا أحذف شيئا من تلقاء نفسي.")}
    elif act == "said":
        yield {"say": body}
    elif act == "speak":
        yield {"say": {"en": "The app speaks English now.", "fr": "L’application parle maintenant français.", "ar": "التطبيق يتكلم العربية الآن."}[wish["lang"]], "set": {"lang": wish["lang"]}}
    elif act == "recent":
        since = (dt.datetime.now() - dt.timedelta(days=wish["days"])).isoformat()[:10]
        l = sorted((m for m in room.books if not m.get("private") and str(m.get("added") or "") >= since), key=lambda m: str(m["added"]), reverse=True)
        yield {"say": T(f"{len(l)} came in the last {wish['days']} days." if wish["days"] > 2 else f"{len(l)} came since {since}.", f"{len(l)} sont arrivés ces {wish['days']} derniers jours.", f"وصل {len(l)} في آخر {wish['days']} أيام.") if l else T("Nothing new came in these days.", "Rien de nouveau ces jours-ci.", "لم يصل شيء جديد في هذه الأيام.")}
        yield {"books": [{k: m[k] for k in ("id", "title", "file", "kind")} for m in l[:8]]}
    elif act in ("email", "reply"):
        yield from _mail(sp, out, wish, text, ctx, T, tie, minded)
    elif act == "check":
        i = "" if body else ctx.get("draft") or (talk.draft(out) if wish.get("last") else "")
        now = re.match(r"#?/?writing/([0-9a-f]{8})", at or "")
        if body:
            d = {"title": "", "text": body, "lang": pen.language(body)}
            i = drafts.save(out, d)["id"]
        if i:
            ctx["draft"] = i
            yield {"go": f"writing/{i}", "say": T("I open it on the writing desk. Mistakes stand in red, the proposal in green; you can take them one by one or all at once.", "Je l’ouvre sur le bureau d’écriture. Les fautes sont en rouge, la proposition en vert ; prends-les une par une ou toutes à la fois.", "أفتحه على مكتب الكتابة. الأخطاء بالأحمر والاقتراح بالأخضر، ويمكنك قبولها واحدا واحدا أو كلها معا.")}
        elif now:
            yield {"say": T("Your text is open: what I doubt stands in red, with a proposal in green at the side.", "Ton texte est ouvert : ce dont je doute est en rouge, avec une proposition en vert à côté.", "نصك مفتوح: ما أشك فيه بالأحمر، ومعه اقتراح بالأخضر في الجانب.")}
        else:
            yield {"say": T("Paste your text here after “check this text:”, or open it on the writing desk. I take you there.", "Colle ton texte ici après « vérifie ce texte : », ou ouvre-le sur le bureau d’écriture. Je t’y emmène.", "ألصق نصك هنا بعد «صحح هذا النص:»، أو افتحه على مكتب الكتابة. سآخذك إليه."), "go": "writing"}
    elif act in ("change", "translate", "write", "quiz"):
        if not minded:
            yield {"say": T("For that I need a mind. It is a download that stays on this computer, or a service that you connect.", "Pour cela il me faut un esprit : un téléchargement qui reste sur cet ordinateur, ou un service que tu connectes.", "لهذا أحتاج إلى عقل: تنزيل يبقى على هذا الحاسوب، أو خدمة تربطها."), "mind": True}
            return
        yield from _write(sp, out, room, wish, text, at, ctx, T, tie)


def _shown(out, i) -> dict:
    from . import drafts
    d = drafts.load(out, i)
    return {"id": i, "title": d.get("title") or "", "text": d["text"]}


def _mail(sp, out, wish, text, ctx, T, tie, minded):
    from . import drafts, forms, post, talk
    who, say, answer, addr, to = wish.get("to") or "", wish.get("text") or "", "", "", None
    if wish["act"] == "reply":
        to = person(out, who)
        try:
            rows = post.listing(out, addr=to["addr"], n=1)["rows"] if to else post.listing(out, kind="", q="", n=1)["rows"] if not who else []
        except Exception:
            rows = []
        if rows:
            m = rows[0]
            answer, addr, who = m.get("subj") or "", m.get("addr") or "", m.get("name") or who
            yield {"mail": {"id": m["id"], "subj": answer, "name": who}}
        elif who and not to:
            yield {"say": T(f"I see no mail from “{who}”, so I write a new one. ", f"Je ne vois aucun mail de « {who} », j’en écris donc un nouveau. ", f"لا أرى أي بريد من «{who}»، لذلك أكتب رسالة جديدة. ")}
    if not say and not ctx.get("text"):
        talk.wait(out, {"act": wish["act"], "to": wish.get("to") or "", "wish": wish.get("wish") or text})
        yield {"say": T(f"What shall I answer{' to “' + answer + '”' if answer else ''}? Tell me in a few words." if wish["act"] == "reply" else "What must it say? Tell me in a few words.", f"Que dois-je répondre{' à « ' + answer + ' »' if answer else ''} ? Dis-le-moi en quelques mots." if wish["act"] == "reply" else "Que doit-il dire ? Dis-le-moi en quelques mots.", "ماذا أكتب فيها؟ قل لي ذلك بكلمات قليلة.")}
        return
    to = to or person(out, who)
    addr = addr or (to or {}).get("addr", "")
    words, name = wish.get("wish") or text, (forms.me(out)["facts"].get("name") or "")
    lang = asked_language(words) or language(words, tie)
    subject = body = ""
    note = ""
    if minded:
        yield {"act": "thinking"}
        try:
            subject, body = letter(sp, words + (f"\n\nThis text belongs in it:\n{ctx['text'][:5000]}" if ctx.get("text") else ""), who, say, lang, talk.past(out, False) if talk.leans(text, fold(text)) else [], answer)
        except ValueError as e:
            note = str(e)
    if not body:
        exact = _cut(words, say) if say else ""
        subject, body = skeleton(who, exact, lang)
    if answer:
        subject = answer if re.match(r"\s*re\s*:", answer, re.I) else f"Re: {answer}"
    body = signed(body, name, lang)
    subject = subject or " ".join(x for x in (T("Email", "E-mail", "رسالة"), who[:1].upper() + who[1:]) if x)
    i = drafts.save(out, {"title": subject, "text": body, "lang": lang})["id"]
    ctx |= {"draft": i, "text": body}
    talk.wait(out, None)
    first = T("Here is a first form. Nothing is sent: read it, change it, then send it yourself.", "Voici une première version. Rien n’est envoyé : relis, modifie, puis envoie-la toi-même.", "هذه صيغة أولى. لم يُرسل شيء: اقرأها وعدّلها ثم أرسلها بنفسك.")
    yield {"say": first if not note else T("My minds are full or silent now, so this is only a frame with your words. Nothing is sent.", "Mes esprits sont pleins ou muets pour l’instant : voici seulement un cadre avec tes mots. Rien n’est envoyé.", "عقولي ممتلئة أو صامتة الآن، فهذا إطار بكلماتك فقط. لم يُرسل شيء."), **({"note": note} if note else {})}
    yield {"draft": {"id": i, "title": subject, "text": body, "mail": True, "addr": addr, "who": (to or {}).get("name") or "", "box": gmail(out)}}


def _write(sp, out, room, wish, text, at, ctx, T, tie):
    from . import drafts, forms, pen, spirit, talk
    act, body, books, title, sign = wish["act"], str(wish.get("text") or ""), False, "", ""
    last = ctx.get("draft") or talk.draft(out)
    if act == "translate" and not body:
        pid, page = page_of(room, at)
        if wish.get("page") or pid and not last:
            if not pid:
                yield {"say": T("Open the book at that page first.", "Ouvre d’abord le livre à cette page.", "افتح الكتاب على تلك الصفحة أولا.")}
                return
            if room.of[pid].get("private"):
                yield {"say": T("This book is private, so I do not read it.", "Ce livre est privé, je ne le lis donc pas.", "هذا الكتاب خاص، فلا أقرؤه.")}
                return
            body, books, title = text_of(room, pid, page), True, f"{room.of[pid]['title'][:80]}, p. {page}"
            if not body:
                yield {"say": T("I can read no text on this page.", "Je ne peux lire aucun texte sur cette page.", "لا أستطيع قراءة نص في هذه الصفحة.")}
                return
    if act in ("translate", "change") and not body:
        if ctx.get("text"):
            body, books = ctx["text"], ctx.get("books", False)
        elif last:
            d = drafts.load(out, last)
            body, title = d["text"], d.get("title") or ""
        else:
            yield {"say": T("Which text? Paste it after a colon, for example “translate: …”.", "Quel texte ? Colle-le après deux-points, par exemple « traduis : … ».", "أي نص؟ ألصقه بعد نقطتين، مثلا «ترجم: …».")}
            return
    lang = pen.language(body) if body else tie
    if act == "translate":
        to = wish.get("to") or ("en" if lang != "en" else "fr")
        ask, most = f"Translate the text into {LANG[to]}. Keep names, numbers and line breaks. Write only the translation.", min(3000, 300 + len(body) // 2)
        lang = to
    elif act == "change":
        ask, most = f"Change the text as the reader asks, and nothing else. Keep its language ({LANG.get(lang, 'the same')}), its facts, its names and its line breaks. Write only the new text.", min(3000, 400 + len(body) // 2)
        name = forms.me(out)["facts"].get("name") or ""
        if name and body.rstrip().endswith(name):       # the name under a letter does not travel
            body, sign = body.rstrip()[:-len(name)].rstrip(), name
        body = f"What to change: {wish.get('wish') or text}\n\nThe text:\n{body}"
    elif act == "quiz":
        pid = page_of(room, at)[0]
        if body:
            pid = next((b["id"] for b in spirit.books(out, room, body, 1)), "")
        given = spirit.extract(room, pid, 7000) if pid and not room.of[pid].get("private") else ""
        if not given:
            yield {"say": T("Open a book, or name one: “a quiz from the course on pointers”.", "Ouvre un livre ou nomme-le : « un quiz du cours sur les pointeurs ».", "افتح كتابا أو سمّه: «أسئلة من درس المؤشرات».")}
            return
        books, title, lang = True, f"Quiz: {room.of[pid]['title'][:90]}", pen.language(given)
        n = next((int(x) for x in re.findall(r"\b(\d{1,2})\b", text) if 0 < int(x) <= 20), 6)
        ask, most, body = f"Write {n} quiz questions in {LANG.get(lang, 'the same language')} about the text, each with four choices A to D of which one is right. Use only what the text says. After all questions, write a line with the word Answers in that language and the right letters.", 1600, given
    else:
        ask, most, body = f"Write the text that the reader asks for, in {LANG[asked_language(text) or tie]}. Use only what the reader said; put what is missing in square brackets. Write only the text.", 1400, (wish.get("wish") or text) + (f"\n\n{body}" if body else "") + (f"\n\nUse this:\n{ctx['text'][:5000]}" if ctx.get("text") else "")
        books, lang = bool(ctx.get("books")), asked_language(text) or tie
    yield {"act": "thinking"}
    got = sp.whole([{"role": "system", "content": ask}, {"role": "user", "content": body[:9000]}], most, heat=.3 if act in ("write", "quiz") else .15, books=books)
    got = re.sub(r"^\s*```\w*\n|\n```\s*$", "", got).strip()
    if not got:
        yield {"say": T("I found no words for this. Say it a little differently.", "Je n’ai pas trouvé les mots. Dis-le un peu autrement.", "لم أجد الكلمات. قلها بطريقة أخرى.")}
        return
    if sign:
        got = signed(got, sign, lang if lang in LANG else "en")
    same = act == "change" and last and not ctx.get("text")
    old = drafts.load(out, last) if same else {}
    i = drafts.save(out, {**({"id": last, "mark": True} if same else {}), "title": old.get("title") or title or (" ".join(got.split()[:7]) if act == "write" else ""), "text": got, "lang": lang if lang in LANG else ""})["id"]
    ctx |= {"draft": i, "text": got, "books": books}
    yield {"say": {"change": T("Here is the new form. The one before is kept under “Earlier”.", "Voici la nouvelle version. L’ancienne est gardée dans les états précédents.", "هذه الصيغة الجديدة. والسابقة محفوظة ضمن الحالات السابقة."), "translate": T("Here is the translation.", "Voici la traduction.", "هذه هي الترجمة."), "quiz": T("Here is a quiz from the book. Check the answers before you give it to anybody.", "Voici un quiz tiré du livre. Vérifie les réponses avant de le donner.", "هذه أسئلة من الكتاب. تحقق من الأجوبة قبل أن تعطيها لأحد.")}.get(act, T("Here is a first form.", "Voici une première version.", "هذه صيغة أولى."))}
    yield {"draft": {"id": i, "title": old.get("title") or title, "text": got, "mail": bool(same and (sign or re.search(r"(?:regards|cordialement|تحيات)", got, re.I))), "addr": "", "who": "", "box": gmail(out) if same else ""}, **({"unsure": True} if act == "quiz" else {})}
