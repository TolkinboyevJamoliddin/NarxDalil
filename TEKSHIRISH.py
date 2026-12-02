"""Test NarxDalil with a temporary database and a local HTTP server."""
import csv
import io
import unittest
from contextlib import ExitStack
from datetime import timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import urlopen

import bozor
from app import DEFAULT, MODEL, Handler, evidence_key
from model import PRODUCTS, analyze
from qidiruv import search
from uzum_narx import plan


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        folder = stack.enter_context(TemporaryDirectory())
        stack.enter_context(patch.object(bozor, "DB_PATH", Path(folder) / "test.sqlite3"))
        server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        cls.address = f"http://127.0.0.1:{server.server_port}/"
        Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)

    def request(self, query="", data=None):
        with urlopen(self.address + query, None if data is None else urlencode(data).encode(), timeout=10) as reply:
            return reply.read().decode()

    def test_search(self):
        self.assertGreaterEqual(len(PRODUCTS), 200)
        self.assertIn(DEFAULT, search("redmi buds 6 qora", PRODUCTS))
        self.assertIn(DEFAULT, search("редми buds 6 black", PRODUCTS))
        self.assertEqual(search("zyxx999999 nomaalum", PRODUCTS), [])

    def test_models(self):
        for product in PRODUCTS:
            result = analyze(product, 200000, 20, MODEL)
            self.assertEqual(result["offer"], 160000)
            self.assertGreater(result["forecast"]["7"]["price"], 0)

    def test_discount(self):
        ordinary = analyze(DEFAULT, 169000, 10, MODEL)
        raised = analyze(DEFAULT, 300000, 25, MODEL)
        self.assertGreater(raised["risk"], ordinary["risk"])
        self.assertTrue(raised["flagged"])
        self.assertFalse(analyze(DEFAULT, 300000, 0, MODEL)["flagged"])

    def test_browser_routes(self):
        for query, text in [
            ("", "Chegirmani tekshirish"),
            ("?anchor=200000&pct=20", "160 000"),
            ("?tab=forecast", "169 000"),
            ("?anchor=200000&pct=130", "99,99"),
            ("?tab=catalog&item=LG+F2V5PS2S&platform=mediapark", "7 499 000"),
        ]:
            with self.subTest(query=query):
                self.assertIn(text, self.request(query))

    def test_advisor(self):
        for lang, question, expected in [
            ("uz", "Ariza namunasi", "Jamoa"),
            ("ru", "Образец письма", "Пример"),
            ("en", "Sample letter", "Sample letter"),
        ]:
            html = self.request(data=dict(tab="help", lang=lang, q=question))
            self.assertIn(expected, html)
            self.assertIn("https://raqobat.gov.uz/", html)
        html = self.request(data={"tab": "help", "q": "Kartamdan ikki marta yechildi"})
        self.assertIn("https://cbu.uz/", html)

    def test_import_sale_forecast_and_pricing(self):
        day = bozor.today()
        sku = "sinov-mahsuloti-256"
        name, source = "Sinov mahsuloti 256", "https://example.com/item"
        content = io.StringIO()
        writer = csv.writer(content)
        writer.writerow(bozor.FIELDS)
        for offset in range(1, 31):
            for platform, seller, offer_id, price in (
                ("uzum", "mening dokonim", "own", 100000),
                ("yandex", "raqib", "one", 110000),
                ("asaxiy", "raqib", "two", 130000),
            ):
                writer.writerow((sku, name, platform, seller, offer_id, "new", "in_stock",
                                 day - timedelta(days=offset), price, source))
        writer.writerow((sku, name, "olx", "elon", "three", "used", "in_stock", day, 60000, source))

        def browse(**params):
            return self.request("?" + urlencode(params))

        csv_text = content.getvalue()
        for _ in range(2):
            self.assertIn("91 ta qator", self.request(data=dict(tab="data", csv=csv_text)))
        self.assertIn("Import bajarilmadi", self.request(data=dict(tab="data", csv=csv_text.replace("https://", "http://"))))
        history = bozor.seller_history(sku)
        self.assertEqual(len(history), 91)
        key = evidence_key(next(row for row in history if row["offer_id"] == "own"))
        analysis = browse(tab="sale", sku=sku, anchor=150000, actual=120000, listing=key, day=day)
        self.assertIn("30/30 kun", analysis)
        self.assertIn("sotuvchining minimumidan yuqori", analysis)
        self.assertIn("Import qilingan narxlardan prognoz", browse(tab="forecast", sku=sku))
        self.assertIn("Tavsiya etilgan narx 120 000", self.request(data=dict(
            tab="pricing", sku=sku, cost=90000, fee=10, margin=10, maximum=150000,
            own_platform="uzum", seller="Mening Dokonim")))
        self.assertIn(f"{sku},uzum,120000", self.request("narxlar.csv"))
        price, payload = plan(sku, 12, 34)
        self.assertEqual(price, 120000)
        self.assertEqual(payload["skuList"], [{"skuId": 34, "fullPrice": price, "sellPrice": price}])

        writer.writerow((sku, name, "asaxiy", "raqib", "two", "new", "out_of_stock", day, 130000, source))
        self.assertIn("92 ta qator", self.request(data=dict(tab="data", csv=content.getvalue())))
        self.assertIn("Narx taklifi kutilmoqda", browse(tab="pricing", sku=sku))
        self.assertNotIn(sku, self.request("narxlar.csv"))


if __name__ == "__main__":
    unittest.main()
