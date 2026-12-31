"""Which town does an address mean? People write “jerba houmt souk”, “جربة حومة السوق” and “7oumet essouk djerba”: all of them are one place.

A name is brought to the sounds that all spellings share: “9lib ya”, “kélibia” and “قليبية” become the same key. An address is then looked at as a whole: the
governorate that most of its words speak for wins, and inside of it the smallest place that is named. What no list knows is learnt from the
other addresses, because “mourouj 4” stands beside “ben arous” often enough. So much is said as is sure, and no more.

The names, the borders and the numbers of people come from the open Map Tunisia (OpenStreetMap contributors, ODbL) and the census of 2024.
"""
from __future__ import annotations

import difflib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("tunisia.json")
_AR = {"ا": "a", "أ": "a", "إ": "a", "آ": "a", "ٱ": "a", "ع": "a", "ء": "", "ئ": "", "ؤ": "", "ى": "", "ب": "b", "پ": "b", "ت": "t", "ث": "t", "ط": "t", "ج": "j", "چ": "j", "ح": "h", "ه": "h", "ة": "", "خ": "x", "د": "d", "ذ": "d", "ض": "d", "ظ": "d", "ر": "r", "ز": "z", "س": "s", "ص": "s", "ش": "c",
       "ق": "k", "ك": "k", "ڤ": "k", "ڨ": "k", "گ": "k", "غ": "g", "ف": "f", "ل": "l", "م": "m", "ن": "n", "و": "w", "ي": "y", "ی": "y", "ک": "k"}
_LA = {"b": "b", "p": "b", "t": "t", "j": "j", "h": "h", "d": "d", "r": "r", "z": "z", "s": "s", "k": "k", "q": "k", "c": "k", "g": "k", "x": "x", "f": "f", "v": "f", "l": "l", "m": "m", "n": "n", "w": "w", "y": "y", "a": "a", "e": "e", "i": "y", "o": "w", "u": "w"}
MARKS = re.compile("[\u0640\u064b-\u0652\u0670]")


def bare(t: str) -> str:
    """Lower case, no accents, and the figures that stand for Arabic letters written as letters: 7ay, 9sar, chaa3ben."""
    t = MARKS.sub("", unicodedata.normalize("NFKD", str(t or "")).lower())
    t = "".join(c for c in t if not unicodedata.combining(c) or c == "\u0651").replace("œ", "oe").replace("æ", "ae").replace("đ", "d").replace("ł", "l").replace("ø", "o").replace("’", "'")
    t = re.sub(r"(?<=[a-z])[378592](?=[a-z])|(?<![\da-z])[37895](?=[a-z]{2})|(?<=[a-z]{2})[3795](?![\da-z])", lambda m: {"8": "gh", "3": "a", "7": "h", "9": "q", "5": "kh", "2": ""}[m[0]], t)
    return re.sub(r"(?<=[\u0621-\u064a]{2})ه(?![\u0621-\u064a])", "ة", t)


@lru_cache(maxsize=200_000)
def key(word: str) -> str:
    """The sounds of a name that every spelling shares."""
    w = bare(word)
    w = re.sub(r"^(?:ال|لل|و?ال)(?=..)|^(?:el|al|es|ez|er|en|et|ed|l)[-' ](?=.)|^(?:l')", "", w)
    if re.search("[\u0600-\u06ff]", w):
        s = "".join(_AR.get(c, "") if not c.isdigit() else c for c in w)
    else:
        w = re.sub(r"tch|ch|sh|sch", "C", w)
        w = re.sub(r"kh", "X", w)
        w = re.sub(r"gh", "G", w)
        w = re.sub(r"dj|j", "J", w)
        w = re.sub(r"th", "t", w)
        w = re.sub(r"dh", "d", w)
        w = re.sub(r"ph", "f", w)
        w = re.sub(r"c(?=[eiy])|ç|ss", "s", w)
        w = re.sub(r"ou|oo", "w", w)
        s = "".join({"C": "c", "X": "x", "G": "g", "J": "j"}.get(c) or (c if c.isdigit() else _LA.get(c, "")) for c in w)
    first, rest = s[:1], s[1:]
    first = "a" if first in ("a", "e") else first
    s = first + re.sub(r"[aewy]", "", rest)
    s = re.sub(r"(.)\1+", r"\1", s)
    return re.sub(r"(?<=..)h$", "", s)


@lru_cache(maxsize=200_000)
def sound(word: str) -> str:
    """The same with its vowels, to see how near two spellings are."""
    w = bare(word)
    w = re.sub(r"^(?:ال|لل)(?=..)|^(?:el|al|es|ez|er|en|l)[-' ](?=.)", "", w)
    if re.search("[\u0600-\u06ff]", w):
        s = "".join({**_AR, "ة": "a", "ى": "a", "و": "u", "ي": "i", "ش": "c", "خ": "x"}.get(c, c if c.isdigit() else "") for c in w)
    else:
        w = re.sub(r"tch|ch|sh", "C", w).replace("kh", "X").replace("gh", "G").replace("dj", "j").replace("th", "t").replace("dh", "d")
        w = re.sub(r"ou|oo|w|o", "u", w)
        w = re.sub(r"[ye]", "i", w).replace("q", "k").replace("g", "k").replace("c", "k").replace("v", "f").replace("p", "b")
        s = re.sub(r"[^a-z\d]", "", w.replace("C", "c").replace("X", "x").replace("G", "g"))
    return re.sub(r"(.)\1+", r"\1", s)


def alike(a: str, b: str) -> float:
    return _near(sound(a), sound(b))


@lru_cache(maxsize=300_000)
def _near(a: str, b: str) -> float:
    return 1.0 if a == b else difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


# What the people say, and no list of towns has. (name, governorate, the delegation it lies in)
SAID = """Tunis: Omrane Superieur>El Omrane Supérieur|Manar 3>El Menzah|Manar City>El Menzah|Bab El Assal>Bab Souika|Bab Bnet>Médina|Bab Fella>Bab Bhar|Centre Urbain Nord>Cité El Khadra|Halq El Oued>La Goulette|حلق الوادي>La Goulette|Lac>La Marsa|Tounes>*|Tounis>*|العاصمة>*|Capitale>*|Charguia>Cité El Khadra|Charguia 1>Cité El Khadra|Charguia 2>Cité El Khadra|Laouina>La Marsa|Lac 1>La Marsa|Lac 2>La Marsa|Berges du Lac>La Marsa|Bab Souika>Bab Souika|Bab Saadoun>Bab Souika|Bab El Khadra>Bab Bhar|Bab Jedid>Médina|Bab Menara>Médina|Beb Mnara>Médina|Bab Aioua>Sidi El Béchir|Lafayette>Bab Bhar|Passage>Bab Bhar|Avenue Bourguiba>Bab Bhar|Barcelone>Bab Bhar|Belvedere>El Omrane|Cité Olympique>Cité El Khadra|Cité Khadra>Cité El Khadra|Montfleury>Sidi El Béchir|Montplaisir>Cité El Khadra|Ibn Khaldoun>El Omrane Supérieur|Ettahrir>Ettahrir|Zahrouni>Sidi Hassine|Hrairia>El Hrairia|Mellassine>Séjoumi|Jayara>Sidi Hassine|Jebel Lahmar>El Omrane|Jbel Jloud>Djebel Djelloud|Ouardia>El Ouardia|Kabaria>El Kabaria|Ain Zaghouan>La Marsa|Aouina>La Marsa|Gammarth>La Marsa|Bhar Lazreg>La Marsa|Sidi Daoud>La Marsa|Khaireddine>La Goulette|Salammbo>Carthage|El Manar>El Menzah|Manar 1>El Menzah|Manar 2>El Menzah|Menzah 1>El Menzah|Menzah 4>El Menzah|Menzah 9>El Menzah|Mutuelleville>El Menzah|Kram>Le Kram|Bardo>Le Bardo|Marsa>La Marsa|Goulette>La Goulette
Ariana: Ennasr>Ariana Ville|Ennasr 1>Ariana Ville|Ennasr 2>Ariana Ville|Riadh El Andalous>Ariana Ville|Ariana Superieure>Ariana Ville|Nasr 2>Ariana Ville|Hay Nasr>Ariana Ville|Menzah 5>Ariana Ville|Menzah 6>Ariana Ville|Menzah 7>Ariana Ville|Menzah 8>Ariana Ville|Borj Louzir>La Soukra|Ghazela>Raoued|Cité Ghazela>Raoued|Riadh Andalous>Ariana Ville|Jardins El Menzah>Raoued|Chotrana>La Soukra|Dar Fadhal>La Soukra|Sidi Fraj>La Soukra|Intilaka>Ettadhamen|Tadhamen>Ettadhamen|Mnihla>El Mnihla|Bakri>El Mnihla|Kalaat Andalous>Kalâat el-Andalous|Sidi Thabet>Sidi Thabet|Soukra>La Soukra|Rawed>Raoued|Jaafer>Raoued|Borj Touil>Raoued|Enkhilet>Raoued
Ben Arous: Ben 3rous>*|Azur City>El Mourouj|Zahra>Ezzahra|Mourouj>El Mourouj|Mourouj 1>El Mourouj|Mourouj 2>El Mourouj|Mourouj 3>El Mourouj|Mourouj 4>El Mourouj|Mourouj 5>El Mourouj|Mourouj 6>El Mourouj|Medina Jadida>La Nouvelle Médina|Nouvelle Medina>La Nouvelle Médina|Fouchana>Fouchana|Mghira>Fouchana|Naassen>Fouchana|Boumhal>Boumhel Bassatine|Bassatine>Boumhel Bassatine|Ezzahra>Ezzahra|Borj Cedria>Hammam Chott|Hammam Chatt>Hammam Chott|Hammam Lif>Hammam Lif|Hammam Lanf>Hammam Lif|حمام الانف>Hammam Lif|Rades Meliane>Radès|Megrine>Mégrine|Sidi Rzig>Mégrine|Khlidia>Mornag|Yasminette>Ben Arous|Bir El Kassaa>Ben Arous|Borj Khadija>Boumhel Bassatine|Mhamdia>Mohamedia
Manouba: Mannouba>*|Denden>La Manouba|Khaznadar>La Manouba|Ksar Said>La Manouba|Oued Ellil>Oued Ellil|Douar Hicher>Douar Hicher|Dawar Hicher>Douar Hicher|Khaled Ibn Walid>Douar Hicher|Chabbaou>Oued Ellil|Sanhaja>Oued Ellil|Jedaida>Djedeida|Tebourba>Tebourba|Mornaguia>Mornaguia|Mornagia>Mornaguia|Battan>El Battan|Borj Amri>Borj El Amri
Nabeul: Cap Bon>*|Nabel>*|Wilaya Nabeul>*|Hawaria>El Haouaria|Yasmine Hammamet>Hammamet|Barraket Sahel>Hammamet|Mrezga>Hammamet|Dar Chaabane>Dar Chaabane|Dar Chaabane Fehri>Dar Chaabane|Beni Khiar>Beni Khiar|Maamoura>Beni Khiar|Somaa>Beni Khiar|Korba>Korba|Tazarka>Korba|Diar El Hojjaj>Korba|Lebna>El Mida|Haouaria>El Haouaria|Zaouiet Djedidi>Beni Khalled|Beni Khalled>Beni Khalled|Turki>Grombalia|Fondok Jedid>Grombalia|Khanguet Hojjaj>Grombalia|Bouargoub>Bou Argoub|Belli>Bou Argoub|Soliman Plage>Soliman|Slimen>Soliman|Kelibia>Kélibia|Hammam Ghezaz>Hammam Ghezèze|Hammam El Aghzaz>Hammam Ghezèze|Azmour>Kélibia|Takelsa>Takelsa
Sousse: Hay Riadh Sousse>Sousse Erriadh|Taamir>Sousse Erriadh|Kalaa Kbira>Kalaa Kebira|Kala Lkbir>Kalaa Kebira|Kalaa Sghira>Kalaa Sghira|Soussa>*|Sousa>*|Sussa>*|Khezema>Sousse Jaouhara|Sahloul>Hammam Sousse|Khezama>Sousse Jaouhara|Kantaoui>Hammam Sousse|Chott Meriem>Akouda|Kalaa Kebira>Kalâa Kebira|Kalaa Seghira>Kalâa Seghira|Enfidha>Enfidha|Bouficha>Bouficha|Msaken>M'saken|Zaouiet Sousse>Zaouiet-Ksibet-Thrayet|Ksibet Sousse>Zaouiet-Ksibet-Thrayet|Thrayet>Zaouiet-Ksibet-Thrayet|Hammam Sousse>Hammam Sousse|Riadh Sousse>Sousse Riadh|Boukhzar>Sousse Medina|Trocadero>Sousse Medina|Kondar>Kondar|Hergla>Hergla|Dar Belouaer>Enfidha
Monastir: Mestir>*|Mistir>*|Jammel>Jemmal|Jemmel>Jemmal|Moknine>Moknine|Ksar Hellal>Ksar Hellal|Ksibet Mediouni>Ksibet el-Médiouni|Teboulba>Téboulba|Bekalta>Bekalta|Sayada>Sayada-Lamta-Bou Hajar|Lamta>Sayada-Lamta-Bou Hajar|Bouhjar>Sayada-Lamta-Bou Hajar|Zeramdine>Zéramdine|Beni Hassen>Beni Hassen|Ouerdanine>Ouerdanine|Sahline>Sahline|Bembla>Bembla|Menara Monastir>Bembla|Khniss>Monastir|Touza>Ksar Hellal|Skanes>Monastir|Amirat>Moknine
Mahdia: Eljem>El Jem|Jem>El Jem|Ksour Essef>Ksour Essef|Chebba>La Chebba|Souassi>Souassi|Boumerdes>Boumerdès|Sidi Alouane>Sidi Alouane|Melloulech>Melloulech|Hbira>Hebira|Ouled Chamekh>Ouled Chamekh|Hiboun>Mahdia|Rejiche>Mahdia|Salakta>Ksour Essef|Zouila>Mahdia
Sfax: Safakis>*|Sakiet Ezzit>Sakiet Ezzit|Sakiet Eddaier>Sakiet Eddaïer|Sakiet>Sakiet Ezzit|Thyna>Thyna|Gremda>Sfax Ouest|Route Gremda>Sfax Ouest|Route Teniour>Sfax Ouest|Route El Ain>Sfax Sud|Route Lafrane>Sfax Ouest|Route Menzel Chaker>Sfax Sud|Route Soukra>Sfax Sud|Route Saltnia>Sakiet Eddaïer|Route Mahdia>Sakiet Eddaïer|Route Matar>Sfax Sud|Route Aeroport>Sfax Sud|Sfax Jadida>Sfax Ville|Cité El Habib>Sfax Sud|Moulinville>Sfax Ville|Mahres>Mahrès|Skhira>Skhira|Graiba>Graïba|Jebeniana>Jebiniana|Agareb>Agareb|Bir Ali>Bir Ali Ben Khalifa|Kerkennah>Kerkennah|Hencha>El Hencha|Chihia>Sakiet Ezzit|Nakta>Thyna|Amra>El Amra|Gandour>Sfax Ville|Hzag>Sfax Ville
Médenine: Mednine>*|جرجيس>Zarzis|Jarjis>Zarzis|حومة السوق>Djerba Houmet Souk|بن قردان>Ben Gardane|Bengerden>Ben Gardane|Ben Guerdane>Ben Gardane|Jerba>Djerba - Houmt Souk|Houmt Souk>Djerba - Houmt Souk|Houmet Souk>Djerba - Houmt Souk|Midoun>Djerba - Midoun|Ajim>Djerba - Ajim|Erriadh Jerba>Djerba - Houmt Souk|Mellita Jerba>Djerba - Houmt Souk|Mezraya>Djerba - Houmt Souk|Guellala>Djerba - Ajim|El May>Djerba - Midoun|Mahboubine>Djerba - Midoun|Zarzis>Zarzis|Ben Gardane>Ben Gardane|Beni Khedache>Beni Khedache|Sidi Makhlouf>Sidi Makhlouf|Mouensa>Zarzis|Bouhamed>Zarzis|Souihel>Zarzis
Gabès: Gebes>*|Mareth>Mareth|Matmata>Matmata|Hamma Gabes>El Hamma|Metouia>El Métouia|Ghannouch>Ghannouch|Chenini Gabes>Gabès Ouest|Teboulbou>Gabès Sud|Bouchemma>Gabès Ouest|Oudhref>El Métouia|Menzel Gabes>Gabès Médina|Jara>Gabès Médina|Zrig>Gabès Sud|Kettana>Mareth
Gafsa: المظيلة>Mdhila|Gafsa>*|Metlaoui>Métlaoui|Redeyef>Redeyef|Moulares>Oum El Araies|Om Larayes>Oum El Araies|Mdhilla>El Mdhilla|Guetar>El Guettar|Ksar Gafsa>El Ksar|Sned>Sned|Belkhir>Belkhir|Zannouch>Zannouch|Sidi Aich>Sidi Aïch
Kasserine: Gasrine>*|Gasserine>*|Sbeitla>Sbeïtla|Feriana>Feriana|Thala>Thala|Sbiba>Sbiba|Foussana>Foussana|Majel Bel Abbes>Majel Bel Abbès|Jedelienne>Jedelienne|Hidra>Haïdra|Hay Ezzouhour Kasserine>Ezzouhour
Sidi Bouzid: Meknassy>Meknassy|Regueb>Regueb|Jelma>Jilma|Bir El Hafey>Bir El Hafey|Sidi Ali Ben Aoun>Sidi Ali Ben Aoun|Menzel Bouzaiene>Menzel Bouzaiane|Mazzouna>Mezzouna|Cebbala>Cebbala Ouled Asker|Lessouda>Sidi Bouzid Ouest|Faidh>Sidi Bouzid Est
Bizerte: Benzart>*|Binzert>*|بنزرت>*|Menzel Bourguiba>Menzel Bourguiba|Mateur>Mateur|Ras Jebel>Ras Jebel|Rafraf>Ras Jebel|Ghar El Melh>Ghar El Melh|Sejnane>Sejenane|Tinja>Tinja|Menzel Jemil>Menzel Jemil|Menzel Abderrahmane>Menzel Jemil|El Alia>El Alia|Alia>El Alia|Utique>Utique|Zarzouna>Zarzouna|Corniche Bizerte>Bizerte Nord|Metline>Ras Jebel|Sounine>Ras Jebel|Joumine>Joumine|Ghezala>Ghezala|Zouaouine>Ghar El Melh
Béja: Mjez>Medjez El Bab|Mjez Lbeb>Medjez El Bab|Beja>*|Baja>*|Medjez El Bab>Medjez el-Bab|Mjez El Beb>Medjez el-Bab|Testour>Testour|Teboursouk>Téboursouk|Nefza>Nefza|Goubellat>Goubellat|Amdoun>Amdoun|Oued Zarga>Testour|Thibar>Thibar
Jendouba: Jandouba>*|Tabarka>Tabarka|Ain Draham>Aïn Draham|Bou Salem>Bou Salem|Ghardimaou>Ghardimaou|Fernana>Fernana|Oued Meliz>Oued Meliz|Balta>Balta-Bou Aouane
Le Kef: Kef>*|El Kef>*|Dahmani>Dahmani|Tajerouine>Tajerouine|Sers>Sers|Kalaat Senan>Kalâat Senan|Kalaa Khasba>Kalaat Khasba|Nebeur>Nebeur|Jerissa>Djerissa|Ksour Kef>El Ksour|Sakiet Sidi Youssef>Sakiet Sidi Youssef
Siliana: Makthar>Makthar|Bou Arada>Bou Arada|Gaafour>Gaâfour|Krib>El Krib|Rouhia>Rouhia|Bargou>Bargou|Kesra>Kesra|Aroussa>El Aroussa
Zaghouan: Zaghwen>*|Zagwen>*|Fahs>El Fahs|Zriba>Zriba|Bir Mcherga>Bir Mcherga|Nadhour>Nadhour|Saouaf>Saouaf|Jbal Oust>Bir Mcherga|Jebel El Oust>Bir Mcherga|Mograne>Zaghouan|Hammam Zriba>Zriba|Bir Halima>Zriba
Kairouan: Qorwen>*|Kairwen>*|Kirouan>*|Sbikha>Sbikha|Haffouz>Haffouz|Oueslatia>Oueslatia|Hajeb El Ayoun>Hajeb El Ayoun|Nasrallah>Nasrallah|Bouhajla>Bouhajla|Chebika>Chebika|Cherarda>Echrarda|Raqqada>Kairouan Sud|Hajeb>Hajeb El Ayoun|Mansoura Kairouan>Kairouan Nord
Tozeur: Nefta>Nefta|Degache>Degache|Tamerza>Tamerza|Hezoua>Hazoua|Hamma Jerid>Hamma Jerid
Kébili: Gbelli>*|Kbeli>*|Douz>Douz Nord|Souk Lahad>Souk Lahad|Faouar>Faouar|Fatnassa>Souk Lahad|Bechli>Kébili Sud|Jemna>Kébili Sud
Tataouine: Tatawin>*|Remada>Remada|Ghomrassen>Ghomrassen|Dhehiba>Dehiba|Bir Lahmar>Bir Lahmar|Smar>Smâr|Chenini Tataouine>Tataouine Sud|Ksar Ouled Soltane>Tataouine Sud"""
WEIGHT = {"g": 10.0, "d": 8.0, "a": 8.0, "m": 7.0, "c": 7.0, "s": 4.0}
# Words of an address that say nothing about where it is.
EMPTY = {w for w in "rue avenue av bloc block immeuble imm appartement app apt etage residence res route rte km n num numero code postal cp pres de du des la le les en face a au cote derriere devant ecole lycee college hopital poste mosquee cafe pharmacie banque municipalite station centre ville maison dar magasin boutique restaurant hotel usine bureau marche "
         "نهج شارع عدد رقم طريق عمارة شقة اقامة قرب امام مقابل بجانب خلف وراء مدرسة معهد مستشفى بريد جامع مقهى صيدلية بنك بلدية محطة وسط المدينة في من و على ولاية معتمدية منطقة عمادة gouvernorat delegation wilaya wileya zone quartier tunisie tunisia تونسية bjanb 9odem qoddam jnab wra mta3 el al ben bin".split()}
EMPTY |= {"ال" + w for w in EMPTY if re.match("[\u0600-\u06ff]", w)}
HOOD = {"cite", "hay", "hai", "حي", "حى", "quartier", "lotissement", "city"}
ROAD = set("route rte triq tariq tri طريق ثنية".split())
STREET = set("rue r avenue av nahj nhj nahaj boulevard bd ecole lycee college cafe mosquee نهج شارع مدرسة معهد جامع مسجد مقهى قهوة اعدادية".split())


@lru_cache(maxsize=1)
def book() -> dict:
    d = json.loads(FILE.read_text(encoding="utf-8"))
    place = []                                   # (name, name in Arabic, governorate, delegation, sort)
    for n, g in enumerate(d["gov"]):
        place.append((g[0], g[1], n, -1, "g"))
    for n, x in enumerate(d["del"]):
        place += [(x[0], x[1], x[2], n, "d")] + ([(x[4], "", x[2], n, "d")] if x[4] else [])
    place += [(f, a, g, de, k) for f, a, g, de, k in d["more"]]
    govs = {key(g[0]): n for n, g in enumerate(d["gov"])}
    near = {(x[2], key_all(x[0])): n for n, x in enumerate(d["del"])}
    for line in SAID.split("\n"):
        g, l = line.split(": ", 1)
        gn = govs[key(g)]
        for x in l.split("|"):
            name, _, de = x.partition(">")
            n = near.get((gn, key_all(de)), -1)
            if de == "*":
                place.append((name, "", gn, -1, "g"))
                continue
            if n < 0:
                top = max(((max(alike(de, x[0]), alike(de, x[4]) if x[4] else 0), i) for i, x in enumerate(d["del"]) if x[2] == gn), default=(0, -1))
                n = top[1] if top[0] > .74 else -1
            place.append((name, "", gn, n, "a"))
    town = {(x[2], key_all(t).replace(" ", "")): n for n, x in reversed(list(enumerate(d["del"]))) for t in (x[0], x[1], x[4]) if t}
    town |= {(p[2], key_all(p[0]).replace(" ", "")): p[3] for p in place if p[4] == "a" and p[3] >= 0}
    place = [p if p[3] >= 0 or p[4] == "g" else (*p[:3], town.get((p[2], key_all(p[0]).replace(" ", "")), town.get((p[2], key_all(p[1]).replace(" ", "")), -1)), p[4]) for p in place]
    index: dict = defaultdict(set)
    for n, p in enumerate(place):
        if re.fullmatch(r"[\d ]+", p[0]):
            continue
        for t in {p[0], p[1]} - {""}:
            ws = [w for w in words(t)]
            index[" ".join(k for w in ws if (k := key(w)))].add(n)
            index["".join(k for w in ws if (k := key(w)))].add(n)
            if len(ws) > 1 and ws[0] in HOOD:
                index[" ".join(k for w in ws[1:] if (k := key(w)))].add(n)
    index.pop("", None)
    short: dict = defaultdict(set)               # keys with one sound left out, for spellings that are nearly right
    for k in index:
        if len(k) > 4:
            for i in range(len(k)):
                if k[i] != " ":
                    short[k[:i] + k[i + 1:]].add(k)
    return {**d, "sounds": [tuple(sound("".join(words(t))) for t in p[:2] if t) for p in place], "place": place, "index": dict(index), "short": dict(short)}


def key_all(t: str) -> str:
    return " ".join(k for w in words(t) if (k := key(w)))


def words(t: str) -> list[str]:
    t = bare(t)
    t = re.sub(r"(?<=[a-z\u0621-\u064a])(?=\d)|(?<=\d)(?=[a-z\u0621-\u064a]{3})", " ", t)
    return re.findall(r"[a-z\u0621-\u064a\u0671-\u06d3']+|\d+", t)


def govs() -> list[str]:
    return [g[0] for g in book()["gov"]]


def _matches(ws: list[str]) -> list[tuple]:
    """(from, to, places, how alike, on a road?) of every part of the address that is called like a place."""
    B, ks = book(), [key(w) for w in ws]
    got = []
    for i in range(len(ws)):
        for n in range(min(4, len(ws) - i), 0, -1):
            part = ks[i:i + n]
            if not part[0] or not part[-1] or ws[i] in HOOD and n == 1 or all(w in EMPTY or w.isdigit() for w in ws[i:i + n]) or "".join(ws[i:i + n]) in EMPTY:
                continue
            k = " ".join(x for x in part if x)
            glued = k.replace(" ", "")
            names = {x: 1.0 for x in (k, glued) if x in B["index"]}
            if n == 1 and not names and (m := re.match(r"(?:el|al|l'?|la)(?=..)", ws[i])) and key(ws[i][m.end():]) in B["index"]:
                names[key(ws[i][m.end():])] = .97          # “lkram”, “elmourouj”: the article is part of the word
            if not names and len(glued) > 4:
                for x in {*B["short"].get(k, ()), *(y for j in range(len(k)) for y in ([k[:j] + k[j + 1:]] if k[:j] + k[j + 1:] in B["index"] else [])), *(y for j in range(len(k)) if k[j] != " " for y in B["short"].get(k[:j] + k[j + 1:], ()))}:
                    names[x] = .8
            if not names:
                continue
            said, best = "".join(ws[i:i + n]), []
            both = {sound(x) for x in {said, re.sub(r"^(?:el|al|l'?|la)(?=...)", "", said)}}
            for x, w in names.items():
                for p in B["index"][x]:
                    a = max(_near(v, t) for v in both for t in B["sounds"][p])
                    if a > (.55 if n == 1 else .72) + (.15 if w < .9 else 0):
                        best.append((p, w * a))
            if best:
                before = ws[max(0, i - 3 if i > 2 and ws[i - 1] in ("de", "du", "la", "el", "al") else i - 2):i]
                road = any(x in ROAD for x in before) or i > 0 and bool({ws[i - 1], ws[i - 2] if i > 1 and ws[i - 1] in ("de", "du", "la", "el", "al") else ""} & STREET)
                got.append((i, i + n, best, k, road))
    # the longest good reading of the same words is the right one
    got.sort(key=lambda m: -(m[1] - m[0]) * max(w for _, w in m[2]) ** 2)
    out, used = [], set()
    for m in got:
        if not used & set(range(m[0], m[1])):
            used |= set(range(m[0], m[1]))
            out.append(m)
    return out


def _worth(k: str) -> float:
    """A short name proves little."""
    n = len(k.replace(" ", ""))
    return .35 if n < 2 else .6 if n == 2 else .85 if n == 3 else 1


@lru_cache(maxsize=60_000)
def find(text: str, hint: str = "") -> dict:
    """{gov, town, place, sure}: the governorate, the delegation, the smallest place that is named, and how sure it is (0 to 1)."""
    B, ws = book(), words(text)[:24]
    score, by = Counter(), defaultdict(list)
    for i, j, places, k, road in _matches(ws):
        tops: dict = {}
        for p, a in places:
            name, _, g, de, sort_ = B["place"][p]
            s = WEIGHT[sort_] * (1 if sort_ in "gda" and a > .8 else _worth(k)) * a ** 4 * (.3 if road and sort_ in "gd" else 1) * (1 + .25 * (j - i - 1))
            if s > tops.get(g, (0,))[0]:
                tops[g] = (s, name, de, sort_, a, i)
        for g, t in tops.items():
            score[g] += t[0]
            by[g].append(t)
    if hint:
        g = next((n for n, x in enumerate(B["gov"]) if x[0] == hint), None)
        if g is not None:
            score[g] += 12
    if not score:
        return {"gov": "", "town": "", "place": "", "sure": 0.0}
    (g, best), *rest = score.most_common(2)
    sure = best / (best + (rest[0][1] if rest else 0)) * min(1.0, best / 3.2)
    inner = [t for t in by[g] if t[3] != "g"]
    town = Counter()
    for s, name, de, sort_, a, _ in inner:
        if de >= 0:
            town[de] += s
    de = town.most_common(1)[0][0] if town else -1
    small = max((t for t in inner if t[3] in "scma" and (t[2] == de or t[2] < 0)), key=lambda t: (t[3] in "sa", t[0]), default=None)
    name = small[1] if small else ""
    dele = B["del"][de][0] if de >= 0 else ""
    return {"gov": B["gov"][g][0], "town": dele, "place": name if name and key_all(name) not in (key_all(dele), key_all(B["gov"][g][0])) and (not dele or alike(name.split()[-1], dele.split()[-1]) < .85 or re.search(r"\d", name)) else "", "sure": round(sure, 2)}


def exact(text: str) -> bool:
    """Whether an address leads to one door, and not only to a town or a quarter."""
    ws, used = words(text), set()
    for i, j, *_ in _matches(ws[:24]):
        used |= set(range(i, j))
    left = [w for i, w in enumerate(ws) if i not in used and w not in HOOD and w not in ROAD]
    name = [w for w in left if len(w) > 2 and not w.isdigit() and w not in EMPTY and w not in STREET]
    return len(name) > 3 or len(name) > 1 and any(w.isdigit() and len(w) < 4 for w in left) and not {"km", "كم", "كلم"} & set(ws)


class Learnt:
    """What the sure addresses teach about the words that no list knows."""

    def __init__(self):
        self.word: dict = defaultdict(Counter)
        self.town: dict = defaultdict(Counter)

    def bits(self, text: str) -> set[str]:
        ks = [k for w in words(text) if w not in EMPTY and w not in HOOD and (k := key(w)) and not k.isdigit() and len(k) > 1]
        return {*ks, *(f"{a} {b}" for a, b in zip(ks, ks[1:]))}

    def see(self, text: str, gov: str, town: str) -> None:
        for b in self.bits(text):
            self.word[b][gov] += 1
            if town:
                self.town[b][gov, town] += 1

    def guess(self, text: str) -> tuple[str, str, float]:
        total, n = Counter(), 0
        bits = [b for b in self.bits(text) if sum(self.word[b].values()) > 2] if text else []
        if not bits:
            return "", "", 0.0
        every = govs()
        for g in every:
            total[g] = sum(math.log((self.word[b][g] + .15) / (sum(self.word[b].values()) + .15 * len(every))) for b in bits)
        (g, a), (_, b) = total.most_common(2)
        sure = 1 / (1 + math.exp(max(-50, b - a)))
        if not any(self.word[x][g] >= 3 and self.word[x][g] > .75 * sum(self.word[x].values()) for x in bits):
            sure *= .5
        towns = Counter()
        for x in bits:
            for (q, t), c in self.town[x].items():
                if q == g:
                    towns[t] += c / (1 + sum(self.town[x].values()))
        top = towns.most_common(1)
        return g, top[0][0] if top and top[0][1] > .55 else "", round(sure, 2)
