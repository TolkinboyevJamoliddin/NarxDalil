"""Catalogue display labels and multilingual, variant-aware search."""
import re
from difflib import SequenceMatcher

TERMS = {
    "беспроводные":"simsiz", "наушники":"quloqchin", "смартфон":"telefon",
    "мобильный телефон":"telefon", "ноутбук":"noutbuk", "планшет":"planshet",
    "монитор":"monitor", "пылесос":"changyutgich", "телевизор":"televizor",
    "холодильник":"muzlatgich", "стиральная машина":"kir yuvish mashinasi",
    "кондиционер":"konditsioner", "черный":"qora","черные":"qora","черная":"qora",
    "белый":"oq","белые":"oq","белая":"oq","серый":"kulrang","синий":"ko‘k",
    "серебристый":"kumushrang","глобальная версия":"Global","футболка":"futbolka",
    "рюкзак":"ryukzak","эпилятор":"epilyator","игровой":"o‘yin uchun",
}
ALIASES={"black":"qora","white":"oq","phone":"telefon","smartfon":"telefon","headphones":"quloqchin",
         "naushnik":"quloqchin","quloqchinlar":"quloqchin","айфон":"iphone","ayfon":"iphone",
         "самсунг":"samsung","самсунга":"samsung","редми":"redmi","сяоми":"xiaomi","хонор":"honor",
         "gb":"gb","гб":"gb","laptop":"noutbuk"}
SHORT_NAMES = {
    "SALEMK": "Shovqinga qarshi quloq tiqini · g‘ilofli, 1 juft",
    "GILAMCA": "Dahliz uchun gilamcha", "HUGME": "Chaqaloq uchun kiyim to‘plami",
    "ARTERY": "ARTERY «Mushuklar» devor posteri · A3", "KIUBOK": "Sumka uchun yelka tasmasi",
    "RIEKER": "Rieker ayollar yarim etigi", "MALIUZ": "Naqshli dasturxon · 170 × 40",
    "FUNKIDS": "Yulduzchali maktab ryukzagi", "WILL": "T-Sod keng bichimli futbolka",
    "VOTONIA": "Leratutti maktab polo futbolkasi", "LVSHOES": "Kuzgi va qishki kurtka",
    "LIONCOL": "Ayollar sun’iy charm kurtkasi", "LADYXON": "Ayollar taqinchoqlari · 4 buyum",
    "SBOPTIK": "Ayollar quyosh ko‘zoynagi", "JEWSTR": "Ayollar taqinchoqlari",
    "SOULCOL": "Emalli po‘lat bilaguzuk", "ZEBU": "Toshli bilaguzuk",
    "FAMSH0P": "Tasmali ayollar tuflisi", "JUM": "JUM Espresso Vending donli qahva · 1 kg",
    "DINA000": "Mary Jane yaltiroq tufli", "WISHLI": "Stol uchun metall «Reserved» belgisi",
    "DEM0712": "Love Bear yumshoq ayiqcha", "CABANI0": "CABANI erkaklar oq kedasi",
    "224022": "Erkaklar charm krossovkasi", "JOSOCKS": "Erkaklar sport paypog‘i",
    "ZAKOLKY": "Soch uchun taqinchoqlar to‘plami", "SMIXMAR": "Bayram uchun havo sharlari",
    "KANSTUZ": "502 tez qotuvchi yelim", "DESKFOR": "BG Mix-12 chiziqli daftar · 18 varaq",
    "XXX0102": "USB 3.0 uzaytirgich kabeli", "IRRSHOP": "Ayollar mokasini",
}

def label(p):
    name, _, variant=p["sku"].rpartition(" — ")
    if not name:
        name=p["sku"]
    key=variant.split("-")[0]
    if key in SHORT_NAMES:
        sizes=re.findall(r"(?:^|-)(XXXL|XXL|XL|L|M|S|3[6789]|4[0-5])(?=-|$)",variant)
        return SHORT_NAMES[key]+(" · "+sizes[-1] if sizes else "")
    name=name.replace("ё","е").replace("Ё","Е")
    for term,uz in TERMS.items():
        name=re.sub(r"\b"+term+r"\b",uz,name,flags=re.I)
    if "rb6p-chern" in p["slug"]:return "Redmi Buds 6 Play · qora, Global"
    return name[0].upper()+name[1:]

def tokens(s):
    s=s.casefold().replace("ё","е")
    bits=re.findall(r"[a-zа-яўқғҳ]+|\d+",s)
    return [ALIASES.get(b,b) for b in bits if b not in ("men","menga","uchun","kerak","narxi","qancha","narx","prognoz","qiling")]

def search(query,products):
    wanted=set(tokens(query))
    if not wanted:return []
    hits=[]
    for p in products:
        words=set(tokens(label(p)+" "+p["sku"]+" "+p["slug"]))
        score=0
        for term in wanted:
            if term in words:score+=1
            elif len(term)>=4 and term.isalpha() and any(w.isalpha() and SequenceMatcher(None,term,w).ratio()>=.84 for w in words):score+=.7
            else:break
        else:hits.append((-score,len(label(p)),p["slug"],p))
    return [h[-1] for h in sorted(hits)]

def analogues(query, products):
    """Require an identifiable family name before suggesting a substitute."""
    families={"iphone","ipad","macbook","galaxy","redmi","poco","buds","airpods",
              "thinkpad","vivobook","rog","honor","artel"}
    words=set(tokens(query))
    ranked=[]
    for p in products:
        other=set(tokens(label(p)+" "+p["slug"]))
        shared=words & other
        if not shared & families or len(shared)<2:continue
        if len(shared)/len(words)<.5:continue
        ranked.append((-len(shared),len(other-words),p["slug"],p))
    return [r[-1] for r in sorted(ranked)[:5]]

