"""Preview or send a regular price for an explicitly mapped Uzum seller SKU."""
import argparse
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bozor import pricing, rules, seller_history

API = "https://api-seller.uzum.uz/api/seller-openapi"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def plan(sku, product_id, sku_id):
    rule = rules().get(sku)
    if not rule or rule["platform"] != "uzum":
        raise ValueError("Shu SKU uchun uzum platformasida narx qoidasini saqlang.")
    price, _, _, _, reason = pricing(
        seller_history(sku), rule["cost"], rule["fee"], rule["margin"], rule["maximum"], rule["platform"], rule["seller"])
    if price is None:
        raise ValueError(reason)
    if price > 999999000:
        raise ValueError("Hisoblangan narx Uzum API chegarasidan yuqori.")
    return price, {"productId": product_id, "skuList": [{"skuId": sku_id, "fullPrice": price, "sellPrice": price}]}


def send(shop_id, payload, token):
    request = Request(f"{API}/v1/product/{shop_id}/sendPriceData",
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Authorization": token, "Content-Type": "application/json", "Accept": "application/json"},
                      method="POST")
    with build_opener(NoRedirect()).open(request, timeout=15) as response:
        body = response.read(65537)
        if body:
            reply = json.loads(body)
            if not isinstance(reply, dict) or reply.get("errors") or reply.get("error") or reply.get("success") is False:
                raise ValueError("Uzum narx so‘rovi bajarilganini tasdiqlamadi.")


def positive_id(value):
    number = int(value)
    if not 0 < number < 2**63:
        raise argparse.ArgumentTypeError("Musbat ID kiriting.")
    return number


def main():
    parser = argparse.ArgumentParser(description="Uzum’da oddiy sotuv narxini ko‘rish yoki yuborish.")
    parser.add_argument("sku", help="NarxDalil variant kodi")
    parser.add_argument("--shop-id", required=True, type=positive_id)
    parser.add_argument("--product-id", required=True, type=positive_id)
    parser.add_argument("--sku-id", required=True, type=positive_id)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expected-price", type=positive_id, help="Oldindan ko‘rilgan narx, so‘m")
    args = parser.parse_args()
    try:
        price, payload = plan(args.sku, args.product_id, args.sku_id)
        if not args.apply:
            print(json.dumps({"shopId": args.shop_id, **payload}, indent=2))
            return
        if args.expected_price != price:
            raise ValueError("Tasdiqlangan narx hisoblangan narxga mos kelmadi. So‘rov yuborilmadi.")
        token = os.getenv("NARXDALIL_UZUM_TOKEN")
        if not token or not token.strip():
            raise ValueError("NARXDALIL_UZUM_TOKEN muhit o‘zgaruvchisida API kaliti kerak.")
        send(args.shop_id, payload, token.strip())
        print(f"Uzum {price} so‘mlik narx so‘rovini qabul qildi. Natijani sotuvchi kabinetida tekshiring.")
    except HTTPError as error:
        parser.exit(1, f"Uzum API javobi HTTP {error.code}. Sotuvchi kabinetidagi holatni tekshiring.\n")
    except (URLError, TimeoutError):
        parser.exit(1, "Uzum API tasdig‘i olinmadi. Qayta yuborishdan oldin kabinetdagi narxni tekshiring.\n")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
