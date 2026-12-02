"""Offline retrieval over the two official Uzbek legal texts."""
import json
import math
import re
from collections import Counter
from pathlib import Path

ARTICLES = json.loads(Path(__file__).with_name("huquq.json").read_text(encoding="utf8"))
INDEX = {(a["doc"], a["num"]): a for a in ARTICLES}
TITLES = {"rights": "Iste’molchilarning huquqlarini himoya qilish to‘g‘risidagi qonun",
          "constitution": "O‘zbekiston Respublikasi Konstitutsiyasi"}

def norm(s):
    return re.sub(r"['ʻʼ‘’\x60\-]", "", s.casefold())

# Terms include the way a buyer describes the issue at the counter.
TOPICS = [
    ("rights","13","ishlamay|ishlamadi|buzuq|buzil|nuqson|nosoz|brak|singan|sifatsiz|сломал|брак|не работает|defective|broken|faulty"),
    ("rights","18","razmer|olcham|mos kelmadi|yoqmadi|kiyib|almashtir|обмен|не подош|wrong size|exchange|changed my mind"),
    ("rights","12^1","yetkazib bermadi|yetib kelmadi|kechik|yetkazish muddat|доставк|late delivery"),
    ("rights","15","tamir|ремонт|repair"), ("rights","11","kafolat|гаранти|warranty"),
    ("rights","6","soxta chegirma|aksiya|chegirma|narx|skidka|скидк|discount|price"),
    ("rights","22","manaviy zarar|моральн|moral damage"),
    ("constitution","65","halol raqobat|bozor iqtisod|конкуренц|competition"),
    ("constitution","50","talim|oqish huquq|образован|education"),
    ("constitution","55","sud orqali|sudga|судебн|court"),
    ("constitution","40","davlat organiga murojaat|petitsiya|петици|petition"),
    ("rights","4","huquqlarim|istemolchi huquq|istemolchilarning huquq|права потребител|consumer rights")
]
SUMMARIES = {
    ("rights","4"): ["Xaridor mahsulot va sotuvchi haqida ishonchli ma’lumot olish, erkin tanlash, sifat va xavfsizlikni talab qilish huquqiga ega. Huquqingiz buzilsa, sud yoki vakolatli organga murojaat qilishingiz mumkin.",
        "Покупатель вправе получить достоверную информацию, выбирать товар, требовать качества и безопасности и обращаться за защитой в суд или уполномоченный орган.",
        "Consumers have rights to reliable information, free choice, quality and safety. They can seek protection from a court or a competent authority."],
    ("rights","13"): ["Agar nuqson xarid paytida aytilmagan bo‘lsa, almashtirish, bepul ta’mir, narxni kamaytirish yoki shartnomani bekor qilish kabi talablardan birini tanlashingiz mumkin. Sotuvchiga nuqsonni va tanlagan talabingizni yozing. Muddat va xaridni tasdiqlash shartlari quyida keltirilgan.",
        "Если о дефекте не предупредили при покупке, можно выбрать требование, например замену, бесплатный ремонт, снижение цены или расторжение договора. Укажите продавцу дефект и выбранное требование.",
        "If the defect was not disclosed at purchase, you can request a remedy such as replacement, free repair, a price reduction or cancellation. Describe the fault and your chosen remedy to the seller."],
    ("rights","18"): ["Sifatli nooziq-ovqat tovari mos kelmasa, xarid kunidan boshlab o‘n kun ichida sotuvchidan almashtirishni so‘rashingiz mumkin. Mos tovar sotuvda bo‘lmasa, pulni qaytarishni so‘rang. Tovar ishlatilmagan, shikastlanmagan, qadog‘i va iste’mol xususiyatlari saqlangan bo‘lishi hamda xaridni tasdiqlash imkoni bo‘lishi kerak. Ayrim tovarlar istisno ro‘yxatiga kiradi.",
        "Для качественного непродовольственного товара закон предусматривает обмен в течение десяти дней со дня покупки. Если аналога нет, можно запросить возврат денег. Учитываются упаковка, сохранность, отсутствие использования, подтверждение покупки и перечень исключений.",
        "For eligible non-food goods, you may request an exchange within ten days of purchase. If no equivalent is available, you may request a refund. The item must be unused, undamaged, with packaging and consumer properties preserved, and you need evidence of purchase. Some goods are excluded."],
    ("constitution","65"): ["Davlat halol raqobat uchun sharoit yaratadi. Iqtisodiy faoliyat erkinligini kafolatlashda iste’molchilar huquqlarining ustuvorligi hisobga olinadi.",
        "Государство создаёт условия для добросовестной конкуренции и учитывает приоритет прав потребителей, гарантируя свободу экономической деятельности.",
        "The state creates conditions for fair competition and takes consumers’ rights into account as a priority when guaranteeing freedom of economic activity."],
    ("rights","6"): ["Sotuvchi mahsulot haqida zarur va ishonchli ma’lumot, jumladan narx va sotib olish shartlarini berishi kerak. Aksiyadagi raqamlar mos kelmasa, e’lon va yakuniy to‘lov summasini saqlab, sotuvchidan farqni tushuntirishni so‘rang.",
        "Продавец должен предоставить достоверные сведения, включая цену и условия покупки. Сохраните объявление и итоговую цену и попросите объяснить расхождение.",
        "The seller must provide reliable information, including the price and purchase terms. Save the listing and final price and ask the seller to explain any difference."],
}
STOP = set("nima qanday haqida boyicha kerak mumkin qaysi menga men uchun javob bering huquq huquqi modda konstitutsiya qonun nima deydi the what about".split())
def words(s):
    return {w[:6] for w in re.findall(r"[^\W\d_]+",norm(s)) if len(w)>3 and w not in STOP}

VOCAB = [(a,words(a["heading"]),words(" ".join(a["paragraphs"]))) for a in ARTICLES]
FREQ = Counter(w for _,h,b in VOCAB for w in h|b)

def lookup(question):
    q=norm(question)
    con=any(x in q for x in ("konstit","konstut","constitution","конститу"))
    rights=any(x in q for x in ("istemol","потребител","consumer"))
    ref=re.search(r"(\d+(?:\^\d+)?)\s*(?:modda|модда)|(?:article|статья|статьи|modda)\s*(\d+(?:\^\d+)?)",q)
    if ref:
        n=ref[1] or ref[2]
        docs=["constitution"] if con else ["rights"] if rights else list(TITLES)
        return [INDEX[(d,n)] for d in docs if (d,n) in INDEX]
    if con and rights and not any(t in q for t in ("sud","court","суд")):return [INDEX["constitution","65"]]
    for doc,n,terms in TOPICS:
        if (not con or doc=="constitution") and any(t in q for t in terms.split("|")):
            return [INDEX[doc,n]]
    if con and not words(q)-{"ozbeki","respub","konsti","tushun","qisqac"}:return [INDEX["constitution","1"]]
    terms=words(q)
    results=[]
    for a,h,b in VOCAB:
        if con and a["doc"]!="constitution":continue
        common=terms & (h|b)
        weights={w:math.log((1+len(ARTICLES))/(1+FREQ[w])) for w in common}
        score=sum(v*(2 if w in h else 1) for w,v in weights.items())
        if score>=4 and (len(common)>=2 or (len(terms)==1 and common)):
            results.append((score,a))
    return [a for _,a in sorted(results,key=lambda p:-p[0])[:1]]

