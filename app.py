"""NarxDalil's local buyer and seller dashboard."""
import csv
import errno
import hashlib
import json
import sqlite3
import sys
import webbrowser
from datetime import date, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import bozor
from maslahatchi import UNKNOWN, respond
from model import PRODUCTS, ROOT, analyze, fit_forecast, market_value
from qidiruv import analogues, label, search

MODEL = json.loads((ROOT / "trained.json").read_text(encoding="utf-8"))
CARDS = json.loads((ROOT / "manbalar.json").read_text(encoding="utf-8-sig"))
DISCOUNT_SOURCE = next(card["url"] for card in CARDS if card["id"] == "price")
DEFAULT = next(p for p in PRODUCTS if "rb6p-chern" in p["slug"])
STYLE = (ROOT / "style.css").read_text(encoding="utf-8")
PORT = 18769
TABS = {
    "catalog": ("Takliflar", "Manbasi ko‘rsatilgan narxlarni bir joyda ko‘ring."),
    "sale": ("Chegirmani tekshirish", "E’londagi eski narxni va aksiya narxini solishtiring."),
    "forecast": ("Narx prognozi", "Taklifni aynan shu variantning narx tarixi bilan baholang."),
    "pricing": ("Avto narx", "Tannarx, komissiya va yangi raqib takliflari asosida narx hisoblang."),
    "help": ("Maslahatchi", "Xarid muammosini o‘z so‘zlaringiz bilan yozing."),
    "data": ("Ma’lumotlar", "Platformalar qamrovini ko‘ring va yangi kuzatuvlarni yuklang."),
}


def url(tab, **params):
    return "/?" + urlencode(dict(tab=tab, **params))


def money(value):
    return f"{value:,.0f}".replace(",", " ") + " so‘m"


def hidden(name, value):
    return f'<input type="hidden" name="{name}" value="{escape(str(value))}">'


def link(source, title):
    try:
        bozor.source_url(source)
    except ValueError:
        return escape(title)
    return f'<a href="{escape(source)}" target="_blank" rel="noopener noreferrer">{escape(title)} ↗</a>'


def platform(code):
    return bozor.PLATFORMS.get(code, code)


def product_name(product):
    return label(product) if product["slug"] in bozor.VARIANTS else product["sku"]


def layout(tab, sku, content):
    name, intro = TABS[tab]
    navigation = []
    for key, (title, _) in TABS.items():
        current = ' aria-current="page"' if key == tab else ""
        navigation.append(f'<a href="{escape(url(key, sku=sku))}"{current}>{title}</a>')
    return f"""<!doctype html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} · NarxDalil</title><link rel="stylesheet" href="/style.css"></head>
<body><a class="skip" href="#main">Asosiy sahifaga o‘tish</a><header><div class="top container">
<a href="/?tab=catalog" class="brand"><span aria-hidden="true">N</span>NarxDalil</a>
<nav aria-label="Asosiy menyu">{''.join(navigation)}</nav></div></header>
<main id="main" class="container"><div class="heading"><h1>{name}</h1><p>{intro}</p></div>
{content}</main><footer class="container">NarxDalil · O‘zbekiston bozori</footer></body></html>"""


def search_panel(tab, query, market, products, anchor):
    choices = ['<option value="">Barcha platformalar</option>']
    used_platforms = {code for item in products.values() for code in item["marketplaces"]}
    for code in sorted(used_platforms, key=platform):
        selected = " selected" if code == market else ""
        choices.append(f'<option value="{escape(code)}"{selected}>{escape(platform(code))}</option>')
    return f"""<form class="search panel" role="search">{hidden("tab", tab)}
<label>Mahsulot yoki model<input type="search" name="item" maxlength="140" value="{escape(query)}"
placeholder="Masalan, Redmi Buds 6 Play yoki iPhone 17"></label>
<label>Platforma<select name="platform">{''.join(choices)}</select></label>
{hidden("anchor", anchor)}<button>Qidirish</button></form>"""


def search_results(query, market, products, tab, params):
    candidates = [p for p in products.values() if not market or market in p["marketplaces"]]
    matches = search(query, candidates) if query else candidates
    similar = bool(query and not matches)
    if similar:
        matches = analogues(query, candidates)
    if not matches:
        return '<section class="panel"><h2>Mos mahsulot topilmadi</h2><p>Brend, model kodi yoki xotira hajmi bilan qayta qidiring.</p></section>'
    title = "O‘xshash modellar" if similar else f"{len(matches)} ta variant"
    cards = []
    target = "sale" if tab == "catalog" else tab
    for p in matches[:48]:
        markets = " · ".join(platform(code) for code in p["marketplaces"])
        archive = bozor.ARCHIVE_BY_SKU.get(p["slug"], [])
        reference = p.get("offer")
        price = money(reference or min(r["price_uzs"] for r in archive)) if reference or archive else ""
        destination = url(target, sku=p["slug"], like=query if similar else "", anchor=params.get("anchor", [""])[0])
        cards.append(f'<a class="result panel" href="{escape(destination)}"><strong>{escape(product_name(p))}</strong>'
                     f'<small>{escape(markets)}</small><span>{escape(price)}{" · Arxiv" if price else ""}</span></a>')
    hint = "<p>Qidirilgan variant topilmadi. Har bir natija o‘z variantining narxlarini ko‘rsatadi.</p>" if similar else ""
    extra = "<p>48 ta natija ko‘rsatildi. Model kodi yoki platforma bilan qidiruvni toraytiring.</p>" if len(matches) > 48 else ""
    return f'<section><h2>{title}</h2>{hint}<div class="cards">{"".join(cards)}</div>{extra}</section>'


def offer_table(rows, comparison):
    if not rows:
        return '<section class="panel"><h2>Platformalardagi takliflar</h2><p>Bu variant uchun sotuvchi takliflari yuklanmagan.</p></section>'
    entries = []
    recent_since = (bozor.today() - timedelta(days=7)).isoformat()
    for row in sorted(rows, key=lambda r: (r["archive"], r["stock"] == "out_of_stock", r["price_uzs"])):
        day = row["observed_on"] or "Sana noma’lum"
        status = "Arxiv" if row["archive"] else bozor.STOCK[row["stock"]]
        if row["archive"] and row["stock"] == "out_of_stock":
            status += " · mavjud bo‘lmagan"
        elif not row["archive"] and day < recent_since:
            status += " · eski kuzatuv"
        savings = ""
        if (comparison and row["price_uzs"] < comparison and not row["archive"]
                and row["condition"] == "new" and row["stock"] == "in_stock"
                and row["observed_on"] >= recent_since):
            savings = f'<br><small>{money(comparison - row["price_uzs"])} arzonroq</small>'
        entries.append(f'<tr><td>{link(row["source_url"], platform(row["platform"]))}<br>'
                       f'<small>{escape(row["seller"])}</small></td><td>{money(row["price_uzs"])}{savings}</td>'
                       f'<td>{bozor.CONDITIONS[row["condition"]]}<br><small>{status}</small></td><td>{escape(day)}</td></tr>')
    return f"""<section class="panel"><h2>Platformalardagi takliflar</h2>
<p>Narx, mavjudlik va yetkazish haqini taklif sahifasida tekshiring.</p>
<div class="table-scroll" tabindex="0" aria-label="Platformalardagi takliflar jadvali">
<table><thead><tr><th>Manba</th><th>Narx</th><th>Holat</th><th>Sana</th></tr></thead>
<tbody>{''.join(entries)}</tbody></table></div></section>"""


def history_panel(product, imported=False):
    history = product["history"][-30:]
    if not history:
        return '<section class="panel"><h2>Bozor tarixi</h2><p>Bu variant uchun kunlik bozor arxivi hali yo‘q.</p></section>'
    low = min(r["price"] for r in history)
    high = max(r["price"] for r in history)
    bars = []
    rows = []
    for row in history:
        day, price = row["date"], row["price"]
        size = round(12 + 88 * (price - low) / (high - low)) if high != low else 50
        bars.append(f'<span title="{escape(day)} · {money(price)}" style="height:{size}%"></span>')
        rows.append(f'<tr><td>{escape(day)}</td><td>{money(price)}</td></tr>')
    title = "30 kunlik import tarixi" if imported else "30 kunlik bozor arxivi"
    provenance = ("Har kun uchun mavjud yangi takliflarning sotuvchilar bo‘yicha medianasi."
                  if imported else link(product["source"], "Narx tarixi manbasi"))
    return f"""<section class="panel"><h2>{title}</h2>
<p>{escape(history[0]["date"])} — {escape(history[-1]["date"])}</p><p><strong>{money(low)} – {money(high)}</strong></p>
<div class="chart" aria-hidden="true">{''.join(bars)}</div>
<details><summary>Kunlik narxlar</summary><table><thead><tr><th>Sana</th><th>Narx</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></details><p>{provenance}</p></section>"""


def evidence_key(row):
    identity = tuple(row[key] for key in ("platform", "seller", "offer_id", "condition"))
    return hashlib.sha256(json.dumps(identity).encode()).hexdigest()


def notice(message):
    return f'<p class="notice" role="status">{escape(message)}</p>'


def sale_panel(product, history, get):
    anchor, actual, pct = get("anchor"), get("actual"), get("pct")
    selected, sale_day = get("listing"), get("day", bozor.today().isoformat())
    options = ['<option value="">Bozor arxivi bilan solishtirish</option>']
    sellers = {}
    for row in bozor.current_offers(history):
        key = evidence_key(row)
        sellers[key] = row
        chosen = " selected" if key == selected else ""
        options.append(f'<option value="{key}"{chosen}>{escape(platform(row["platform"]))} · {escape(row["seller"])}'
                       f' · {escape(row["offer_id"])} · {bozor.CONDITIONS[row["condition"]]}</option>')
    today = bozor.today()
    out = f"""<form class="panel stack">{hidden("tab", "sale")}{hidden("sku", product["slug"])}
{hidden("like", get("like"))}<div class="grid">
<label>E’londagi eski narx<input name="anchor" type="number" min="1" max="1000000000000" placeholder="300000" value="{escape(anchor)}" required></label>
<label>Aksiya narxi<input name="actual" type="number" min="1" max="1000000000000" placeholder="225000" value="{escape(actual)}"></label>
<label>Yoki chegirma, %<input name="pct" type="number" min="0.01" max="99.99" step="0.01" placeholder="25" value="{escape(pct if pct != '0' else '')}"></label></div>
<details{" open" if selected else ""}><summary>Sotuvchining narx tarixidan foydalanish</summary><div class="grid">
<label>Import qilingan e’lon<select name="listing">{''.join(options)}</select></label>
<label>Aksiya boshlangan sana<input name="day" type="date" value="{escape(sale_day)}" max="{today}"></label></div></details>
<button>Chegirmani tekshirish</button></form>"""
    if not anchor:
        example = escape(url("sale", sku=DEFAULT["slug"], anchor=300000, actual=225000))
        return out + (f'<p><a href="{example}">Redmi Buds 6 Play misolini ko‘rish</a></p>'
                      if product["slug"] == DEFAULT["slug"] else "")
    try:
        old = bozor.amount(anchor)
        pct = pct or "0"
        if actual and pct != "0":
            raise ValueError("Aksiya narxi yoki foizidan birini kiriting.")
        rate = bozor.rates("0", pct)[1]
        sale = bozor.amount(actual) if actual else (old * (10000 - rate) + 5000) // 10000
        if sale <= 0 or sale > old or (not actual and pct != "0" and rate == 0):
            raise ValueError("Aksiya narxi 1 so‘mdan kam va eski narxdan yuqori bo‘lmasin.")
        day = date.fromisoformat(sale_day)
        if day.isoformat() != sale_day or not date(2000, 1, 1) <= day <= today:
            raise ValueError("Aksiya sanasini tekshiring.")
        if selected and selected not in sellers:
            raise ValueError("Sotuvchi taklifini qayta tanlang.")
    except ValueError as error:
        return out + notice(str(error))
    if not actual and rate == 0:
        return out + notice("Aksiya narxini yoki chegirma foizini kiriting.")
    savings = (old - sale) * 100 / old
    out += f'<section class="panel highlight"><h2>{money(sale)}</h2><p>E’londagi eski narx {money(old)} · E’londagi chegirma {savings:.1f}%</p></section>'
    if selected:
        count, low = bozor.previous_minimum(history, sellers[selected], day)
        if count == 30:
            verdict = ("E’londagi eski narx sotuvchining minimumidan yuqori" if old > low else
                       "E’londagi eski narx sotuvchining minimumidan past" if old < low else
                       "E’londagi eski narx sotuvchining minimumiga teng")
            result = f'<h2>{verdict}</h2><p>30/30 kun kuzatilgan · Eng past narx {money(low)}.</p>'
            if sale >= low:
                result += "<p>Aksiya narxi shu davrdagi eng past narxdan arzon emas.</p>"
        else:
            result = f'<h2>Sotuvchi tarixi to‘liq emas</h2><p>Aksiya boshlanishidan oldingi 30 kundan {count} kun uchun narx bor.</p>'
            if low is not None:
                result += f'<p>Kuzatilgan kunlardagi eng past narx {money(low)}.</p>'
        return out + f'<section class="panel">{result}<p>{link(DISCOUNT_SOURCE, "Raqobat qo‘mitasining chegirma qoidalari")}</p></section>'
    if product["history"] and not get("like"):
        end = date.fromisoformat(product["history"][-1]["date"])
        if end >= day:
            return out + notice("Bozor arxivi aksiya sanasidan oldingi davrga mos kelmaydi.")
        review = analyze(product, float(old), savings, MODEL)
        verdict = "Bozor arxivida shubhali tafovut" if review["flagged"] else "Bozor arxivida kuchli signal topilmadi"
        return out + f"""<section class="panel"><h2>{verdict}</h2>
<p>Arxivdagi 30 kunlik minimum {money(review["minimum"])} · O‘rtacha {money(review["average"])}.</p>
<p>Arxiv {end} sanasida tugaydi. Signal bozor narxlari va simulyatsiyada o‘qitilgan modelga asoslanadi.</p>
<p>Sotuvchining 30 kunlik yozuvlarini yuklasangiz, aksiyani uning o‘z narxlari bilan tekshirish mumkin.</p></section>"""
    return out + notice("Bu taklif uchun sotuvchining 30 kunlik narx tarixi kerak.")


def forecast_panel(product, get, imported):
    history = product["history"]
    if not history:
        return notice("Prognoz uchun ushbu variantning kunlik bozor tarixi yetarli emas.")
    anchor = get("anchor") or str(round(history[-1]["price"]) if imported else product["offer"])
    out = f"""<form class="panel search compact">{hidden("tab", "forecast")}{hidden("sku", product["slug"])}
{hidden("like", get("like"))}<label>Ko‘rgan narxingiz, so‘m<input name="anchor" type="number"
min="1" max="1000000000000" value="{escape(anchor)}" required></label><button>Baholash</button></form>"""
    try:
        value = market_value(product, bozor.amount(anchor))
    except ValueError as error:
        return out + notice(str(error))
    end = date.fromisoformat(history[-1]["date"])
    forecasts = ({str(h): fit_forecast([row["price"] for row in history], h) for h in (1, 7)}
                 if imported else MODEL["forecasts"][product["slug"]])
    periods = "".join(f'<div class="panel metric"><small>{h} kun · {end + timedelta(days=int(h))}</small>'
                      f'<strong>{money(f["price"])}</strong><span>{money(f["low"])} – {money(f["high"])}</span></div>'
                      for h, f in forecasts.items())
    title = "Import qilingan narxlardan prognoz" if imported else "Arxivdan hisoblangan prognoz"
    return out + f"""<section class="panel highlight"><h2>{value["verdict"]}</h2>
<p>30 kunlik mediana {money(value["reference"])} · Farq {value["percent"]:+.1f}%</p></section>
<section><h2>{title}</h2><p>Hisob boshlanishi {end}. Sanalar oxirgi kuzatuvdan boshlab hisoblangan.</p>
<div class="grid">{periods}</div></section>"""


def pricing_panel(product, history, get, is_post):
    sku = product["slug"]
    stored = bozor.rules()
    record = stored.get(sku, {})
    error = ""
    saved = False
    keys = ("cost", "fee", "margin", "maximum", "own_platform", "seller")
    values = {key: get(key) for key in keys}
    if not is_post:
        values = dict(cost=record.get("cost", ""), fee=record.get("fee", 0) / 100,
                      margin=record.get("margin", 0) / 100, maximum=record.get("maximum", ""),
                      own_platform=record.get("platform", ""), seller=record.get("seller", ""))
    if is_post:
        try:
            cost, maximum = (bozor.amount(values[key]) for key in ("cost", "maximum"))
            fee, margin = bozor.rates(values["fee"], values["margin"])
            own_platform, seller = values["own_platform"].strip().lower(), values["seller"].strip().casefold()
            if not own_platform or not seller or len(own_platform) > 40 or len(seller) > 200:
                raise ValueError("Platforma kodi va o‘z sotuvchi nomingizni to‘ldiring.")
            bozor.save_rule(sku, cost, fee, margin, maximum, own_platform, seller)
            record = dict(cost=cost, fee=fee, margin=margin, maximum=maximum, platform=own_platform, seller=seller)
            saved = True
        except ValueError as exc:
            error = str(exc)
    fields = []
    for key, title, placeholder in (
        ("cost", "Tannarx, so‘m", "120000"), ("fee", "Komissiya, %", "10"),
        ("margin", "Sof foyda ulushi, %", "8"), ("maximum", "Eng yuqori narx, so‘m", "220000"),
        ("own_platform", "Platforma kodi", "uzum"), ("seller", "Sotuvchi nomingiz", "do‘kon nomi"),
    ):
        fields.append(f'<label>{title}<input name="{key}" value="{escape(str(values[key]))}"'
                      f' placeholder="{placeholder}" maxlength="200" required></label>')
    out = f"""<form class="panel stack" method="post">{hidden("tab", "pricing")}{hidden("sku", sku)}
<div class="grid">{''.join(fields)}</div><p>Tannarxga qadoqlash va boshqa doimiy xarajatlarni ham kiriting. Komissiya va foyda sotuv narxidan foizda hisoblanadi.</p>
<div class="actions"><button>Qoidani saqlash</button><a href="/narxlar.csv">Hisoblangan narxlarni yuklash</a></div></form>"""
    if error:
        return out + notice(error)
    if saved:
        out += notice("Narx qoidasi saqlandi.")
    if record:
        result, floor, reference, count, reason = bozor.pricing(
            history, record["cost"], record["fee"], record["margin"], record["maximum"], record["platform"], record["seller"])
        if result is None:
            out += f'<section class="panel"><h2>Narx taklifi kutilmoqda</h2><p>{escape(reason)}</p><p>Minimal narx {money(floor)}.</p></section>'
        else:
            out += f"""<section class="panel highlight"><h2>Tavsiya etilgan narx {money(result)}</h2>
<p>{count} ta raqib sotuvchi medianasi {money(reference)} · Minimal narx {money(floor)}.</p></section>"""
    if stored:
        products = bozor.catalog()
        links = "".join(f'<li><a href="{escape(url("pricing", sku=key))}">{escape(product_name(products[key]))}</a></li>'
                        for key in stored)
        out += f'<section class="panel"><h2>Saqlangan qoidalar</h2><ul>{links}</ul></section>'
    return out


def advisor_panel(get):
    lang = get("lang", "uz")
    if lang not in UNKNOWN:
        lang = "uz"
    question = get("q").strip()[:1200]
    options = "".join(f'<option value="{k}"{" selected" if k == lang else ""}>{v}</option>'
                      for k, v in (("uz", "O‘zbekcha"), ("ru", "Русский"), ("en", "English")))
    out = f"""<form class="panel stack" method="post">{hidden("tab", "help")}
<label>Javob tili<select name="lang">{options}</select></label>
<label>Savolingiz<textarea name="q" rows="4" maxlength="1200" required
placeholder="Masalan, buyurtmam yetib kelmadi. Nima qilaman?">{escape(question)}</textarea></label>
<button>Javob olish</button></form>"""
    if not question:
        questions = ("Yangi telefonim ishlamayapti", "Buyurtmam yetib kelmadi", "Aksiya narxi kassada o‘zgardi", "Ariza namunasi")
        shortcuts = "".join(f'<a class="chip" href="{escape(url("help", q=q, lang=lang))}">{q}</a>' for q in questions)
        return out + f'<div class="actions">{shortcuts}</div>'
    mode, answers = respond(question, lang, CARDS)
    contents = []
    for title, summary, source, articles in answers:
        if title:
            contents.append(f'<h2>{escape(title)}</h2>')
        contents.append(f'<p>{escape(summary).replace(chr(92) + "n", "<br>")}</p>')
        if source:
            contents.append(f'<p>{link(source, title)}</p>')
        if articles:
            details = {"uz": "Rasmiy modda matni", "ru": "Текст статьи на узбекском", "en": "Official text in Uzbek"}[lang]
            paragraphs = "".join(f'<p>{escape(p)}</p>' for p in articles)
            contents.append(f'<details><summary>{details}</summary>{paragraphs}</details>')
    return out + f'<section class="panel" aria-live="polite"><small>{escape(mode)}</small>{"".join(contents) or escape(UNKNOWN[lang])}</section>'


def data_panel(products, get, is_post):
    message = ""
    if is_post:
        try:
            total = bozor.import_csv(get("csv"))
            message = f"{total} ta qator saqlandi. Narx qoidalari yangi kuzatuvlardan qayta hisoblanadi."
            products = bozor.catalog()
        except (ValueError, csv.Error, sqlite3.Error) as exc:
            message = "Import bajarilmadi. " + str(exc)
    with bozor.connect() as db:
        counts = {row["platform"]: row["total"] for row in
                  db.execute("SELECT platform, COUNT(*) AS total FROM offers GROUP BY platform")}
    platforms = set(counts) | {code for p in products.values() for code in p["marketplaces"]}
    archive_counts = {}
    for row in bozor.ARCHIVE:
        key = row["platform"]
        archive_counts[key] = archive_counts.get(key, 0) + 1
    rows = "".join(f'<tr><td>{escape(platform(code))}</td><td>{archive_counts.get(code, 0)}</td>'
                   f'<td>{counts.get(code, 0)}</td></tr>' for code in sorted(platforms, key=platform))
    return (notice(message) if message else "") + f"""<div class="grid"><div class="panel metric">
<small>Qidiruvdagi variantlar</small><strong>{len(products)}</strong></div><div class="panel metric">
<small>Bozor tarixi bor variantlar</small><strong>{len(PRODUCTS)}</strong></div>
<div class="panel metric"><small>Kunlik bozor narxlari</small><strong>{sum(len(p["history"]) for p in PRODUCTS)}</strong></div></div>
<form class="panel stack" method="post">{hidden("tab", "data")}<h2>CSV import</h2>
<p><a href="/namuna.csv">CSV ustunlari namunasini yuklash</a></p>
<p>Bir variantga barcha platformalarda bir xil SKU, har bir sotuvchi e’loniga barqaror e’lon kodi bering. Narxni to‘liq UZS summasida kiriting.</p>
<label>CSV fayl<input type="file" accept=".csv,text/csv" id="csv-file"></label>
<label>CSV matni<textarea name="csv" id="csv-text" rows="5" required placeholder="Fayl tanlang yoki CSV matnini shu yerga qo‘ying"></textarea></label>
<button>Ma’lumotlarni yuklash</button></form><script src="/upload.js" defer></script>
<section class="panel"><h2>Platformalar qamrovi</h2>
<div class="table-scroll"><table><thead><tr><th>Platforma</th><th>Arxiv takliflari</th><th>Import kuzatuvlari</th></tr></thead>
<tbody>{rows}</tbody></table></div></section>"""


def page(params, is_post=False):
    def get(key, default=""):
        return params.get(key, [default])[0]

    tab = get("tab", "sale")
    if tab not in TABS:
        tab = "sale"
    products = bozor.catalog()
    sku = get("sku", DEFAULT["slug"])
    product = products.get(sku)
    if tab == "help":
        return layout(tab, sku, advisor_panel(get))
    if tab == "data":
        return layout(tab, sku, data_panel(products, get, is_post))
    query, market = get("item").strip()[:140], get("platform")
    out = search_panel(tab, query, market, products, get("anchor"))
    if tab == "catalog" or "item" in params or market:
        if query:
            candidates = [p for p in products.values() if not market or market in p["marketplaces"]]
            hits = search(query, candidates)
            if len(hits) == 1 and tab != "catalog":
                clean = {key: val for key, val in params.items() if key not in ("item", "platform")}
                return page(dict(clean, sku=[hits[0]["slug"]]))
        return layout(tab, sku, out + search_results(query, market, products, tab, params))
    if not product:
        return layout(tab, sku, out + notice("Mahsulot topilmadi. Katalogdan variant tanlang."))
    history = bozor.seller_history(sku)
    heading = escape(product_name(product))
    out += f'<section class="panel product"><h2>{heading}</h2><details><summary>Variant kodi (SKU)</summary><code>{escape(sku)}</code></details></section>'
    if get("like"):
        out += notice(f'“{get("like")[:140]}” uchun o‘xshash variant. Hisob {product_name(product)}ga tegishli.')
    latest = []
    if tab == "sale":
        out += sale_panel(product, history, get)
    elif tab == "forecast":
        latest = bozor.observed_market_series(history)
        if latest and (not product["history"] or latest[-1]["date"] >= product["history"][-1]["date"]):
            product = dict(product, history=latest)
        else:
            latest = []
        out += forecast_panel(product, get, bool(latest))
    else:
        return layout(tab, sku, out + pricing_panel(product, history, get, is_post and product is not None))
    comparison = None
    if not get("like"):
        try:
            if tab == "forecast" and get("anchor"):
                comparison = bozor.amount(get("anchor"))
        except ValueError:
            pass
    offers = bozor.current_offers(history) + bozor.ARCHIVE_BY_SKU.get(sku, [])
    return layout(tab, sku, out + offer_table(offers, comparison) + history_panel(product, bool(latest)))


UPLOAD = """const input = document.querySelector('#csv-file');
const text = document.querySelector('#csv-text');
input.addEventListener('change', async () => {
    if (!input.files.length) return;
    const file = input.files[0];
    if (file.size > 4_000_000) {
        input.setCustomValidity('4 MB gacha bo‘lgan CSV fayl tanlang.');
        input.reportValidity();
        return;
    }
    input.setCustomValidity('');
    text.value = await file.text();
});"""


class Handler(BaseHTTPRequestHandler):
    def respond(self, content, content_type="text/html; charset=utf-8", filename=None):
        body = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self'; form-action 'self'; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.local_host():
            return self.send_error(403)
        parsed = urlsplit(self.path)
        path = parsed.path
        if path == "/":
            self.respond(page(parse_qs(parsed.query)))
        elif path == "/style.css":
            self.respond(STYLE, "text/css; charset=utf-8")
        elif path == "/upload.js":
            self.respond(UPLOAD, "text/javascript; charset=utf-8")
        elif path == "/namuna.csv":
            self.respond(",".join(bozor.FIELDS) + "\r\n", "text/csv; charset=utf-8", "namuna.csv")
        elif path == "/narxlar.csv":
            self.respond(bozor.export_prices(), "text/csv; charset=utf-8", "narxlar.csv")
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.local_host():
            return self.send_error(403)
        if urlsplit(self.path).path != "/":
            return self.send_error(404)
        origin = self.headers.get("Origin")
        port = self.server.server_port
        if self.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin not in
                (f"http://127.0.0.1:{port}", f"http://localhost:{port}")):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 12_000_000:
                return self.send_error(413)
            params = parse_qs(self.rfile.read(size).decode("utf-8"), max_num_fields=30)
        except (ValueError, UnicodeError):
            return self.send_error(400)
        self.respond(page(params, is_post=True))

    def local_host(self):
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")


if __name__ == "__main__":
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as error:
        if error.errno not in (errno.EADDRINUSE, 10048):
            raise
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    with server:
        address = f"http://127.0.0.1:{server.server_port}/"
        if "--open" in sys.argv:
            webbrowser.open(address)
        print(address, flush=True)
        server.serve_forever()
