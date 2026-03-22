#!/usr/bin/env python3
"""
Парсер велосипедов для GitHub Actions.
Собирает данные с площадок → сохраняет в data.json → коммитит в репо.
GitHub Pages подхватывает обновлённый JSON.
"""
import json
import logging
import os
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup
from fake_useragent import UserAgent

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ua = UserAgent()

MAX_PRICE = int(os.getenv("MAX_PRICE", "100000"))
MIN_DISCOUNT = int(os.getenv("MIN_DISCOUNT", "5"))
OUTPUT_PATH = Path(os.getenv("OUTPUT_PATH", "data.json"))

# ─── HTTP helpers ───────────────────────────────────────────────

def get_client() -> httpx.Client:
    return httpx.Client(
        timeout=15,
        follow_redirects=True,
        headers={
            "User-Agent": ua.random,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
        },
    )


def safe_get(client: httpx.Client, url: str, params=None, retries=3, **kw) -> httpx.Response | None:
    for attempt in range(retries):
        try:
            time.sleep(random.uniform(1.5, 4.0))
            client.headers["User-Agent"] = ua.random
            resp = client.get(url, params=params, **kw)
            resp.raise_for_status()
            return resp
        except Exception as e:
            logger.warning(f"Attempt {attempt+1}/{retries} failed for {url}: {e}")
            if attempt < retries - 1:
                time.sleep(random.uniform(3, 7))
    return None


def parse_price(text: str) -> int | None:
    text = text.replace("\u2009", "").replace("\xa0", "").replace(" ", "")
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits and len(digits) <= 7 else None


# ─── Avito ──────────────────────────────────────────────────────

def scrape_avito(client: httpx.Client) -> list[dict]:
    logger.info("[Avito] Searching...")
    deals = []

    for query in ["велосипед", "велосипед горный", "велосипед складной"]:
        try:
            resp = safe_get(client, "https://www.avito.ru/ufa/velosipedy", params={
                "q": query, "s": 104, "pmax": MAX_PRICE,
            })
            if not resp:
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            items = soup.select('[data-marker="item"]')

            for item in items[:15]:
                try:
                    title_el = item.select_one('[itemprop="name"]') or item.select_one("h3")
                    link_el = item.select_one("a[href]")
                    if not title_el or not link_el:
                        continue

                    title = title_el.get_text(strip=True)
                    url = "https://www.avito.ru" + link_el["href"]

                    price_el = item.select_one('[itemprop="price"]')
                    if price_el and price_el.get("content"):
                        price = int(price_el["content"])
                    else:
                        pt = item.select_one('[data-marker="item-price"]')
                        price = parse_price(pt.get_text()) if pt else None

                    if not price or price > MAX_PRICE:
                        continue

                    location = ""
                    geo = item.select_one('[data-marker="item-address"]')
                    if geo:
                        location = geo.get_text(strip=True)

                    deals.append({
                        "title": title,
                        "price": price,
                        "old_price": None,
                        "discount": 0,
                        "platform": "avito",
                        "url": url.split("?")[0],
                        "condition": "used",
                        "location": location or "Уфа",
                        "seller": "",
                        "promo": None,
                        "cashback": None,
                        "category": guess_category(title),
                    })
                except Exception as e:
                    logger.debug(f"[Avito] Item error: {e}")
            time.sleep(random.uniform(2, 5))
        except Exception as e:
            logger.error(f"[Avito] Query '{query}' error: {e}")

    logger.info(f"[Avito] Found {len(deals)}")
    return deals


# ─── Wildberries ────────────────────────────────────────────────

def scrape_wildberries(client: httpx.Client) -> list[dict]:
    logger.info("[WB] Searching...")
    deals = []

    for query in ["велосипед", "велосипед горный", "велосипед городской", "велосипед складной"]:
        try:
            resp = safe_get(client, "https://search.wb.ru/exactmatch/ru/common/v7/search", params={
                "ab_testing": "false", "appType": 1, "curr": "rub",
                "dest": -1221148, "query": query,
                "resultset": "catalog", "sort": "popular", "spp": 30,
                "suppressSpellcheck": "false",
            })
            if not resp:
                continue

            data = resp.json()
            products = data.get("data", {}).get("products", [])

            for p in products[:20]:
                try:
                    pid = p.get("id")
                    if not pid:
                        continue

                    name = p.get("name", "")
                    brand = p.get("brand", "")
                    title = f"{brand} {name}".strip() if brand else name

                    sale_price = p.get("salePriceU", 0) // 100
                    orig_price = p.get("priceU", 0) // 100
                    discount = p.get("sale", 0)

                    if sale_price <= 0 or sale_price > MAX_PRICE:
                        continue

                    rating = p.get("rating", 0)
                    feedbacks = p.get("feedbacks", 0)
                    seller = f"⭐ {rating} ({feedbacks})" if rating else ""

                    deals.append({
                        "title": title,
                        "price": sale_price,
                        "old_price": orig_price if orig_price > sale_price else None,
                        "discount": discount,
                        "platform": "wildberries",
                        "url": f"https://www.wildberries.ru/catalog/{pid}/detail.aspx",
                        "condition": "new",
                        "location": "Доставка в Уфу",
                        "seller": seller,
                        "promo": None,
                        "cashback": None,
                        "category": guess_category(title),
                    })
                except Exception as e:
                    logger.debug(f"[WB] Product error: {e}")
            time.sleep(random.uniform(1, 3))
        except Exception as e:
            logger.error(f"[WB] Query '{query}' error: {e}")

    logger.info(f"[WB] Found {len(deals)}")
    return deals


# ─── Ozon ───────────────────────────────────────────────────────

def scrape_ozon(client: httpx.Client) -> list[dict]:
    logger.info("[Ozon] Searching...")
    deals = []

    for query in ["велосипед", "велосипед горный"]:
        try:
            client.headers.update({
                "sec-ch-ua": '"Chromium";v="122"',
                "sec-fetch-dest": "document",
                "sec-fetch-mode": "navigate",
            })
            resp = safe_get(client, "https://www.ozon.ru/search/", params={
                "text": f"{query} Уфа", "from_global": "true", "sorting": "discount",
            })
            if not resp:
                continue

            soup = BeautifulSoup(resp.text, "lxml")

            # Try __NEXT_DATA__
            script = soup.select_one("script#__NEXT_DATA__")
            if script and script.string:
                try:
                    jd = json.loads(script.string)
                    items = find_items_recursive(jd)
                    for item in items[:15]:
                        title = item.get("title") or item.get("name", "")
                        price_val = extract_nested_price(item, "price")
                        old_val = extract_nested_price(item, "oldPrice") or extract_nested_price(item, "basePrice")
                        link = item.get("link", "")

                        if not title or not price_val or price_val > MAX_PRICE:
                            continue

                        discount = round((1 - price_val / old_val) * 100) if old_val and old_val > price_val else 0
                        url = f"https://www.ozon.ru{link}" if link.startswith("/") else link

                        deals.append({
                            "title": title[:120],
                            "price": price_val,
                            "old_price": old_val if old_val and old_val > price_val else None,
                            "discount": discount,
                            "platform": "ozon",
                            "url": url.split("?")[0],
                            "condition": "new",
                            "location": "Доставка в Уфу",
                            "seller": "",
                            "promo": None,
                            "cashback": None,
                            "category": guess_category(title),
                        })
                except json.JSONDecodeError:
                    pass

            time.sleep(random.uniform(2, 5))
        except Exception as e:
            logger.error(f"[Ozon] Query '{query}' error: {e}")

    logger.info(f"[Ozon] Found {len(deals)}")
    return deals


# ─── Yandex Market ──────────────────────────────────────────────

def scrape_yandex_market(client: httpx.Client) -> list[dict]:
    logger.info("[YM] Searching...")
    deals = []

    for query in ["велосипед", "велосипед горный"]:
        try:
            client.cookies.set("lr", "172", domain="market.yandex.ru")
            resp = safe_get(client, "https://market.yandex.ru/search", params={
                "text": query, "lr": 172, "onstock": 1,
                "local-offers-first": 1, "how": "discount_p",
            })
            if not resp:
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            script = soup.select_one("script#__NEXT_DATA__")
            if script and script.string:
                try:
                    jd = json.loads(script.string)
                    items = find_items_recursive(jd)
                    for item in items[:15]:
                        title = item.get("title") or item.get("name", "")
                        price_val = extract_nested_price(item, "price") or extract_nested_price(item, "currentPrice")
                        old_val = extract_nested_price(item, "oldPrice") or extract_nested_price(item, "basePrice")

                        if not title or not price_val or price_val > MAX_PRICE:
                            continue

                        slug = item.get("slug", "") or item.get("link", "")
                        sku = item.get("skuId", "") or item.get("id", "")
                        url = f"https://market.yandex.ru/product/{slug}/{sku}" if slug else f"https://market.yandex.ru/product/{sku}"

                        discount = round((1 - price_val / old_val) * 100) if old_val and old_val > price_val else 0

                        cashback = None
                        cb = item.get("cashback") or item.get("yandexPlusPromo")
                        if cb:
                            cashback = f"{cb.get('value', cb)} баллов Плюса" if isinstance(cb, dict) else str(cb)

                        deals.append({
                            "title": title[:120],
                            "price": int(price_val),
                            "old_price": int(old_val) if old_val and old_val > price_val else None,
                            "discount": discount,
                            "platform": "yandex",
                            "url": url,
                            "condition": "new",
                            "location": "Уфа",
                            "seller": "",
                            "promo": None,
                            "cashback": cashback,
                            "category": guess_category(title),
                        })
                except json.JSONDecodeError:
                    pass

            time.sleep(random.uniform(2, 5))
        except Exception as e:
            logger.error(f"[YM] Query '{query}' error: {e}")

    logger.info(f"[YM] Found {len(deals)}")
    return deals


# ─── Utilities ──────────────────────────────────────────────────

def guess_category(title: str) -> str:
    t = title.lower()
    if any(w in t for w in ["горный", "mountain", "mtb", "хардтейл", "двухподвес"]):
        return "горный"
    if any(w in t for w in ["шоссе", "road", "гравел", "gravel"]):
        return "шоссейный"
    if any(w in t for w in ["складн", "fold"]):
        return "складной"
    if any(w in t for w in ["город", "urban", "city", "comfort", "дорожн"]):
        return "городской"
    if any(w in t for w in ["детск", "kid", "подростк", "16\"", "18\"", "20\""]):
        return "детский"
    return "горный"


def find_items_recursive(data, depth=0) -> list:
    if depth > 10:
        return []
    if isinstance(data, dict):
        for key in ("items", "offers", "products", "searchResults"):
            if key in data and isinstance(data[key], list) and len(data[key]) > 0:
                first = data[key][0]
                if isinstance(first, dict) and ("title" in first or "name" in first):
                    return data[key]
        for value in data.values():
            result = find_items_recursive(value, depth + 1)
            if result:
                return result
    elif isinstance(data, list) and depth < 5:
        for item in data[:5]:
            result = find_items_recursive(item, depth + 1)
            if result:
                return result
    return []


def extract_nested_price(item: dict, key: str) -> int | None:
    val = item.get(key)
    if val is None:
        return None
    if isinstance(val, dict):
        val = val.get("value") or val.get("amount")
    if val is None:
        return None
    try:
        return int(float(str(val)))
    except (ValueError, TypeError):
        return None


def deduplicate(deals: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for d in deals:
        key = d["url"]
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


# ─── Main ───────────────────────────────────────────────────────

def main():
    logger.info("=" * 50)
    logger.info(f"🚲 Bike Deals Ufa — запуск парсера | {datetime.now():%Y-%m-%d %H:%M}")

    client = get_client()
    all_deals = []

    # Собираем со всех площадок
    for scraper in [scrape_avito, scrape_wildberries, scrape_ozon, scrape_yandex_market]:
        try:
            deals = scraper(client)
            all_deals.extend(deals)
        except Exception as e:
            logger.error(f"Scraper error: {e}")

    client.close()

    # Дедупликация
    all_deals = deduplicate(all_deals)

    # Считаем скидки где не посчитаны
    for d in all_deals:
        if d["old_price"] and d["old_price"] > d["price"] and d["discount"] == 0:
            d["discount"] = round((1 - d["price"] / d["old_price"]) * 100)

    # Сортируем по скидке
    all_deals.sort(key=lambda d: (-d["discount"], d["price"]))

    # Добавляем id и timestamp
    for i, d in enumerate(all_deals):
        d["id"] = i + 1
        d["updated"] = datetime.now(timezone.utc).isoformat()

    # Сохраняем
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(all_deals),
        "deals": all_deals,
    }

    OUTPUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"✅ Saved {len(all_deals)} deals to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
