import datetime
import json
import os
import re
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

BASE_SITE = "https://www." + "luse.co.zm"

COMPANY_INFO = {
    "AECI": ("AECI Mining Explosives", "Industrial & Mining Supply"),
    "ATEL": ("Airtel Networks Zambia", "Telecoms"),
    "BATA": ("Zambia Bata Shoe Company", "Retail & Manufacturing"),
    "BATZ": ("British American Tobacco Zambia", "Consumer Goods"),
    "CCAF": ("CEC Africa Investments", "Energy & Investments"),
    "CECZ": ("Copperbelt Energy Corporation", "Energy"),
    "CHIL": ("Chilanga Cement (Lafarge)", "Construction & Materials"),
    "DCZM": ("Dot Com Zambia", "Technology & Logistics"),
    "FQMZ": ("First Quantum Minerals (ZDR)", "Mining"),
    "IZWE": ("Izwe Loans Zambia", "Financial Services"),
    "KLRE": ("KLRE (LuSE Listed)", "Real Estate & Investments"),
    "MAFS": ("Madison Financial Services", "Insurance & Finance"),
    "MFIN": ("Metal Fabricators of Zambia", "Manufacturing"),
    "NATB": ("National Breweries", "Consumer Goods"),
    "PMDZ": ("Pamodzi Hotels", "Hospitality"),
    "PUMA": ("Puma Energy Zambia", "Energy & Fuel"),
    "REIZ": ("Real Estate Investments Zambia", "Real Estate"),
    "SCBL": ("Standard Chartered Zambia", "Banking"),
    "SHOP": ("Shoprite Holdings (ZDR)", "Retail"),
    "ZABR": ("Zambian Breweries", "Consumer Goods"),
    "ZCCM": ("ZCCM Investments Holdings", "Mining & Investments"),
    "ZMBF": ("Zambeef Products", "Agriculture & Retail"),
    "ZNCO": ("Zanaco", "Banking"),
    "ZSUG": ("Zambia Sugar Plc", "Agriculture & Consumer"),
}

def clean_html(raw_html):
    text = re.sub(r"<[^>]+>", " ", raw_html or "")
    return re.sub(r"\s+", " ", text).strip()

def load_previous_prices():
    if not os.path.exists("daily_market.json"):
        return {}
    try:
        with open("daily_market.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            return {s["ticker"]: s for s in data.get("stocks", [])}
    except Exception:
        return {}

def fetch_live_prices():
    previous = load_previous_prices()
    scraped_corpus = ""

    try:
        resp = requests.get(BASE_SITE + "/", headers=HEADERS, timeout=20)
        if resp.status_code == 200:
            scraped_corpus += " " + clean_html(resp.text)
    except Exception as e:
        print(f"Homepage fetch warning: {e}")

    posts = []
    try:
        api_url = BASE_SITE + "/wp-json/wp/v2/posts?per_page=15"
        resp = requests.get(api_url, headers=HEADERS, timeout=20)
        if resp.status_code == 200:
            posts = resp.json()
            for post in posts:
                scraped_corpus += " " + clean_html(post.get("content", {}).get("rendered", ""))
    except Exception as e:
        print(f"WP posts fetch warning: {e}")

    live_matches = {}
    for m in re.finditer(r"\b([A-Z]{4})\s+([0-9]+\.[0-9]{2})\s+([+-]?[0-9]+\.[0-9]{2})\b", scraped_corpus):
        tkr = m.group(1)
        if tkr not in {"ZMWK", "HTTP", "HTML", "LUSE", "SENS"}:
            live_matches[tkr] = (float(m.group(2)), float(m.group(3)))

    today_label = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).strftime("%d %b")
    all_tickers = sorted(set(COMPANY_INFO.keys()) | set(live_matches.keys()) | set(previous.keys()))
    stocks = []

    for ticker in all_tickers:
        name, sector = COMPANY_INFO.get(ticker, (f"{ticker} Plc", "LuSE Listed"))
        prev_stock = previous.get(ticker, {})
        history = list(prev_stock.get("history", []))

        if ticker in live_matches:
            price, chg_val = live_matches[ticker]
            prev_close = price - chg_val
            chg_pct = round((chg_val / prev_close) * 100, 2) if prev_close > 0 else 0.0
            status_note = f"Live LuSE ticker: ZMW {price:.2f} ({chg_val:+.2f})"
        else:
            price = float(prev_stock.get("price_zmw", 0.0))
            chg_pct = float(prev_stock.get("change_percent", 0.0))
            status_note = (
                f"Last recorded price: ZMW {price:.2f}"
                if price > 0
                else "Awaiting next LuSE trade session"
            )

        if price > 0:
            if not history or history[-1].get("date") != today_label:
                history.append({"date": today_label, "price": price})
            else:
                history[-1]["price"] = price
            history = history[-30:]

        stocks.append({
            "ticker": ticker,
            "name": name,
            "sector": sector,
            "price_zmw": price,
            "change_percent": chg_pct,
            "dividend_yield": prev_stock.get("dividend_yield", "See SENS"),
            "summary": f"{name} ({ticker}) is listed on the Lusaka Securities Exchange in the {sector} sector.",
            "latest_news": status_note,
            "history": history,
        })

    return stocks, posts

def build_corporate_actions(posts):
    actions = []
    for post in posts:
        title = clean_html(post.get("title", {}).get("rendered", ""))
        excerpt = clean_html(post.get("excerpt", {}).get("rendered", ""))
        link = post.get("link", BASE_SITE + "/stock-exchange-news/")
        date_str = post.get("date", "")[:10]

        upper_title = title.upper()
        detected_ticker = "LuSE"
        for t in COMPANY_INFO:
            if t in upper_title:
                detected_ticker = t
                break

        action_type = (
            "IPO"
            if any(k in upper_title for k in ("IPO", "LISTING", "PROSPECTUS", "OFFER"))
            else "DIVIDEND"
        )

        actions.append({
            "id": str(post.get("id", link)),
            "ticker": detected_ticker,
            "company_name": COMPANY_INFO.get(detected_ticker, ("Lusaka Securities Exchange",))[0],
            "type": action_type,
            "title": title,
            "summary": excerpt[:160] + ("..." if len(excerpt) > 160 else "")
            if excerpt
            else "Official LuSE SENS announcement. Tap to read full notice.",
            "key_date": f"Published: {date_str}",
            "pdf_url": link,
        })
    return actions

def main():
    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")

    stocks, posts = fetch_live_prices()
    actions = build_corporate_actions(posts)

    output = {
        "last_updated": now_cat,
        "stocks": stocks,
        "corporate_actions": actions,
    }

    with open("daily_market.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Synced {len(stocks)} stocks with history at {now_cat}")

if __name__ == "__main__":
    main()
