"""Validated UZS offers, historical promotion evidence and seller pricing."""
import csv
import io
import re
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from statistics import median
from urllib.parse import urlsplit

from model import PRODUCTS, ROOT
from qidiruv import label

PLATFORMS = {
    "uzum": "Uzum Market", "yandex": "Market Yandex Go", "olx": "OLX",
    "olcha": "Olcha", "asaxiy": "Asaxiy", "texnomart": "Texnomart",
    "mediapark": "Mediapark", "idea": "IDEA", "alif": "Alif Shop",
    "openshop": "OpenShop", "macbro": "MacBro", "mionline": "Mi Online",
}
FIELDS = ("sku", "name", "platform", "seller", "offer_id", "condition", "stock",
          "observed_on", "price_uzs", "source_url")
CONDITIONS = {"new": "Yangi", "used": "Ishlatilgan", "unknown": "Holati tekshirilmagan"}
STOCK = {"in_stock": "Mavjud", "out_of_stock": "Mavjud emas", "unknown": "Mavjudligi noma’lum"}
VARIANTS = {p["slug"]: p for p in PRODUCTS}
DB_PATH = ROOT / "data" / "narxdalil.sqlite3"


def today():
    return datetime.now(timezone(timedelta(hours=5))).date()


def source_url(value):
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or any(c.isspace() for c in value)):
            raise ValueError()
    except ValueError:
        raise ValueError("Manba havolasi https:// bilan boshlansin.") from None
    return value


def amount(value):
    if not re.fullmatch(r"[0-9]{1,13}", str(value)) or not 0 < int(value) <= 10**12:
        raise ValueError("Narxni butun so‘mda kiriting (1–1 000 000 000 000).")
    return int(value)


@contextmanager
def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS offers (
                sku TEXT, name TEXT, platform TEXT, seller TEXT, offer_id TEXT,
                condition TEXT, stock TEXT, observed_on TEXT, price_uzs INTEGER,
                source_url TEXT, PRIMARY KEY (sku, platform, seller, offer_id, condition, observed_on))""")
            db.execute("""CREATE TABLE IF NOT EXISTS rules (
                sku TEXT PRIMARY KEY, cost INTEGER, fee INTEGER, margin INTEGER,
                maximum INTEGER, platform TEXT, seller TEXT)""")
            yield db
    finally:
        db.close()


def import_csv(content):
    reader = csv.DictReader(io.StringIO(content.removeprefix("\ufeff"), newline=""))
    if not reader.fieldnames or len(reader.fieldnames) != len(FIELDS) or set(reader.fieldnames) != set(FIELDS):
        raise ValueError("CSV ustunlari namuna faylidagi ustunlarga mos bo‘lsin.")
    rows = []
    keys = set()
    names = {}
    for row in reader:
        try:
            if len(rows) >= 10000:
                raise ValueError("Bitta faylda 10 000 tagacha qator yuklang.")
            if None in row or any(value is None or not value.strip() for value in row.values()):
                raise ValueError("Barcha ustunlarni to‘ldiring.")
            sku, name, platform, seller, offer_id, condition, stock, day, price, url = (
                row[key].strip() for key in FIELDS)
            platform, seller = platform.lower(), seller.casefold()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,199}", sku):
                raise ValueError("SKU uchun kichik lotin harfi, raqam, chiziqcha yoki pastki chiziq ishlating.")
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", platform):
                raise ValueError("Platforma kodi 1–40 lotin harfi, raqam yoki chiziqchadan iborat bo‘lsin.")
            if any(len(value) > 200 for value in (name, seller, offer_id)) or len(url) > 2000:
                raise ValueError("Nom, sotuvchi, e’lon kodi yoki havola juda uzun.")
            if condition not in ("new", "used") or stock not in STOCK:
                raise ValueError("Holat new yoki used, mavjudlik in_stock, out_of_stock yoki unknown bo‘lsin.")
            if date.fromisoformat(day).isoformat() != day or day > today().isoformat():
                raise ValueError("Kuzatuv sanasini YYYY-MM-DD shaklida kiriting. Kelajak sanasi qabul qilinmaydi.")
            key = (sku, platform, seller, offer_id, condition, day)
            if key in keys:
                raise ValueError("Bu SKU, sotuvchi, e’lon, holat va sana takrorlangan.")
            keys.add(key)
            name = label(VARIANTS[sku]) if sku in VARIANTS else name
            if names.setdefault(sku, name) != name:
                raise ValueError("Bir SKU uchun bir xil variant nomini kiriting.")
            rows.append((sku, name, platform, seller, offer_id, condition, stock, day, amount(price), source_url(url)))
        except ValueError as error:
            raise ValueError(f"{reader.line_num}-qator. {error}") from None
    if not rows:
        raise ValueError("CSV faylda takliflar bo‘lsin.")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for sku, name in names.items():
            existing = db.execute("SELECT name FROM offers WHERE sku = ? LIMIT 1", (sku,)).fetchone()
            if existing and existing["name"] != name and sku not in VARIANTS:
                raise ValueError(f"{sku} kodi avval boshqa variant nomi bilan yuklangan.")
        db.executemany("""INSERT INTO offers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (sku, platform, seller, offer_id, condition, observed_on) DO UPDATE SET
            name=excluded.name, stock=excluded.stock, price_uzs=excluded.price_uzs,
            source_url=excluded.source_url""", rows)
    return len(rows)


def archived_offers():
    def rows(filename):
        with (ROOT / "data" / filename).open(encoding="utf-8-sig", newline="") as file:
            yield from csv.DictReader(file)

    def offer(sku, name, platform, seller, offer_id, day, price, url):
        return dict(zip(FIELDS, (sku, name, platform, seller, offer_id, "unknown",
                                 "unknown", day, int(price), url)), archive=True)

    for r in rows("bozor-takliflari.csv"):
        yield offer(r["product_slug"], r["product"], r["marketplace"], r["seller"],
                    r["source_url"], r["snapshot_as_of"], r["price_uzs"], r["source_url"])
    for r in rows("yandex.csv"):
        p = VARIANTS.get(r["slug"])
        if p:
            yield offer(r["slug"], label(p), "yandex", r["seller"], r["source"],
                        r["checked"], r["price_uzs"], r["source"])
    for r in rows("asaxiy.csv"):
        yield offer("asaxiy-" + r["sku"].lower(), r["name"], "asaxiy", "Asaxiy",
                    r["sku"], r["checked_date"], r["price_uzs"], r["source_url"])
    for r in rows("olx.csv"):
        # The source file explicitly marks some variant matches as uncertain.
        code = r["source_url"].rsplit("-ID", 1)[-1].split(".", 1)[0].lower()
        yield offer("olx-" + code, r["product"] + " · " + r["condition"], "olx", "OLX e’loni",
                    code, r["listing_date"], r["asking_price_uzs"], r["source_url"])
    for r in rows("ochiq-takliflar.csv"):
        row = offer(r["sku"], r["name"], r["platform"], r["seller"], r["offer_id"],
                    r["observed_on"], r["price_uzs"], r["source_url"])
        yield dict(row, condition=r["condition"], stock=r["stock"])


ARCHIVE = tuple(archived_offers())
ARCHIVE_BY_SKU = defaultdict(list)
for record in ARCHIVE:
    ARCHIVE_BY_SKU[record["sku"]].append(record)


def current_offers(history):
    latest = {}
    for row in history:
        key = (row["platform"], row["seller"], row["offer_id"], row["condition"])
        if key not in latest or latest[key]["observed_on"] < row["observed_on"]:
            latest[key] = row
    return list(latest.values())


def seller_history(sku):
    with connect() as db:
        return [dict(row, archive=False) for row in db.execute("SELECT * FROM offers WHERE sku = ?", (sku,))]


def catalog():
    products = {sku: dict(p) for sku, p in VARIANTS.items()}
    for sku, rows in ARCHIVE_BY_SKU.items():
        products.setdefault(sku, {"slug": sku, "sku": rows[0]["name"], "history": [], "category": "other-products"})
    with connect() as db:
        grouped = db.execute("SELECT sku, MIN(name) AS name, platform FROM offers GROUP BY sku, platform").fetchall()
    for row in grouped:
        products.setdefault(row["sku"], {"slug": row["sku"], "sku": row["name"], "history": [], "category": "other-products"})
    platforms = defaultdict(set)
    for row in (*ARCHIVE, *grouped):
        platforms[row["sku"]].add(row["platform"])
    for sku, item in products.items():
        item["marketplaces"] = sorted(set(item.get("marketplaces", ())) | platforms[sku])
    return products


def previous_minimum(history, offer, day):
    start = day - timedelta(days=30)
    rows = [row for row in history
            if all(row[k] == offer[k] for k in ("platform", "seller", "offer_id", "condition"))
            and start.isoformat() <= row["observed_on"] < day.isoformat()
            and row["stock"] == "in_stock"]
    coverage = {row["observed_on"] for row in rows}
    return len(coverage), min((row["price_uzs"] for row in rows), default=None)


def observed_market_series(history):
    days = defaultdict(dict)
    cutoff = (today() - timedelta(days=90)).isoformat()
    for row in history:
        if row["condition"] != "new" or row["stock"] != "in_stock" or row["observed_on"] < cutoff:
            continue
        daily = days[row["observed_on"]]
        seller = (row["platform"], row["seller"])
        daily[seller] = min(row["price_uzs"], daily.get(seller, row["price_uzs"]))
    usable = {day: median(prices.values()) for day, prices in days.items() if len(prices) >= 2}
    series = []
    if usable:
        end = date.fromisoformat(max(usable))
        while end.isoformat() in usable:
            key = end.isoformat()
            series.append(dict(date=key, price=usable[key]))
            end -= timedelta(days=1)
    return list(reversed(series)) if len(series) >= 30 else []


def rates(fee, margin):
    if not all(re.fullmatch(r"[0-9]{1,2}(?:[.,][0-9]{1,2})?", value) for value in (fee, margin)):
        raise ValueError("Komissiya va foyda ulushini 0 dan 99,99 gacha kiriting.")
    values = tuple(int(Decimal(value.replace(",", ".")) * 100) for value in (fee, margin))
    if sum(values) >= 10000:
        raise ValueError("Komissiya va foyda ulushi jami 100% dan past bo‘lsin.")
    return values


def pricing(history, cost, fee, margin, maximum, platform="", seller="", as_of=None):
    """Use the latest fresh offer from each competing seller, including stock updates."""
    day = as_of or today()
    cutoff = (day - timedelta(days=7)).isoformat()
    end = day.isoformat()
    lo = int((Decimal(cost) * 10000 / (10000 - fee - margin)).to_integral_value(rounding=ROUND_CEILING))
    if maximum < lo:
        return None, lo, None, 0, "Yuqori limit tannarx, komissiya va foyda talabini qoplamaydi."
    prices = {}
    for row in current_offers(history):
        identity = (row["platform"], row["seller"].casefold())
        if (row["archive"] or row["condition"] != "new" or row["stock"] != "in_stock"
                or not cutoff <= row["observed_on"] <= end
                or identity == (platform, seller.casefold())):
            continue
        price = row["price_uzs"]
        prices[identity] = min(prices.get(identity, price), price)
    if len(prices) < 2:
        return None, lo, None, len(prices), "Oxirgi 7 kundan kamida ikki raqib sotuvchining mavjud taklifi kerak."
    reference = median(prices.values())
    target = int(Decimal(reference).to_integral_value(rounding=ROUND_FLOOR))
    return min(maximum, max(lo, target)), lo, reference, len(prices), ""


def save_rule(sku, cost, fee, margin, maximum, platform, seller):
    with connect() as db:
        db.execute("""INSERT INTO rules VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(sku) DO UPDATE SET cost=excluded.cost, fee=excluded.fee,
            margin=excluded.margin, maximum=excluded.maximum,
            platform=excluded.platform, seller=excluded.seller""",
                   (sku, cost, fee, margin, maximum, platform, seller))


def rules():
    with connect() as db:
        return {row["sku"]: dict(row) for row in db.execute("SELECT * FROM rules ORDER BY sku")}


def export_prices():
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("sku", "platform", "price_uzs", "market_median_uzs", "competitor_count"))
    for sku, rule in rules().items():
        result, _, reference, count, _ = pricing(seller_history(sku), rule["cost"], rule["fee"],
                                                 rule["margin"], rule["maximum"], rule["platform"], rule["seller"])
        if result is not None:
            writer.writerow((sku, rule["platform"], result, reference, count))
    return output.getvalue()


if __name__ == "__main__":
    import argparse
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(description="CSV kuzatuvlarini NarxDalil bazasiga yuklash.")
    parser.add_argument("csv_files", nargs="*", type=Path)
    parser.add_argument("--export", action="store_true", help="Hisoblangan narxlar CSV faylini stdout ga chiqarish.")
    args = parser.parse_args()
    if not args.csv_files and not args.export:
        parser.error("CSV faylini yoki --export parametrini kiriting.")
    try:
        for file in args.csv_files:
            print(f"{file.name}: {import_csv(file.read_text(encoding='utf-8-sig'))} ta qator", file=sys.stderr)
        if args.export:
            sys.stdout.write(export_prices().replace("\r\n", "\n"))
    except (OSError, ValueError, csv.Error, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
