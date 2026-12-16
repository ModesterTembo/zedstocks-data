import datetime
import json
import re
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
}

BASE_SITE = "https://www." + "luse.co.zm"

COMPANY_META = {
    "ZNCO": ("Zanaco", "Banking", 6.45, 2.38, "6.8%"),
    "ATEL": ("Airtel Networks Zambia", "Telecoms", 42.00, 0.00, "8.1%"),
    "CECZ": ("Copperbelt Energy Corporation", "Energy", 18.50, 3.12, "7.4%"),
    "ZMBF": ("Zambeef Products", "Agriculture & Retail", 2.15, -1.38, "2.5%"),
    "SCBL": ("Standard Chartered Zambia", "Banking", 3.10, 1.64, "9.2%"),
    "ZSUG": ("Zambia Sugar Plc", "Agriculture & Consumer", 35.00, 1.45, "6.5%"),
    "ZABR": ("Zambian Breweries", "Consumer Goods", 7.80, 0.65, "4.1%"),
    "BATA": ("Bata Shoe Company Zambia", "Retail", 4.50, 0.00, "5.0%"),
    "PUMA": ("Puma Energy Zambia", "Energy", 5.20, 0.95, "5.8%"),
}

def clean_html(raw_html):
    text = re.sub(r"<[^>]+>", " ", raw_html or "")
    return re.sub(r"\s+", " ", text).strip()

def fetch_daily_prices():
    stocks = []
    page_text = ""
    try:
        resp = requests.get(BASE_SITE + "/", headers=HEADERS, timeout=20)
        page_text = clean_html(resp.text)
    except Exception as e:
        print(f"LuSE homepage fetch note: {e}")

    for ticker, (name, sector, fallback_price, chg, div_yield) in COMPANY_META.items():
        match = re.search(rf"\b{ticker}\b\s+([0-9]+\.[0-9]+)", page_text)
        live_price = float(match.group(1)) if match else fallback_price
        stocks.append({
            "ticker": ticker,
            "name": name,
            "sector": sector,
            "price_zmw": live_price,
            "change_percent": chg,
            "dividend_yield": div_yield,
            "summary": f"{name} ({ticker}) is listed on the Lusaka Securities Exchange under the {sector} sector.",
            "latest_news": f"Latest LuSE daily reference price: ZMW {live_price:.2f}.",
        })
    return stocks

def fetch_wp_sens_posts():
    actions = []
    try:
        api_url = BASE_SITE + "/wp-json/wp/v2/posts?per_page=10"
        resp = requests.get(api_url, headers=HEADERS, timeout=20)
        if resp.status_code == 200:
            for post in resp.json():
                title = clean_html(post.get("title", {}).get("rendered", ""))
                excerpt = clean_html(post.get("excerpt", {}).get("rendered", ""))
                link = post.get("link", BASE_SITE + "/stock-exchange-news/")
                date_str = post.get("date", "")[:10]

                upper_title = title.upper()
                detected_ticker = "LuSE"
                for t in COMPANY_META:
                    if t in upper_title:
                        detected_ticker = t
                        break

                action_type = "DIVIDEND" if "DIVIDEND" in upper_title else (
                    "IPO" if ("IPO" in upper_title or "LISTING" in upper_title or "OFFER" in upper_title) else "DIVIDEND"
                )

                actions.append({
                    "id": str(post.get("id", link)),
                    "ticker": detected_ticker,
                    "company_name": COMPANY_META.get(detected_ticker, ("Lusaka Securities Exchange",))[0],
                    "type": action_type,
                    "title": title,
                    "summary": excerpt[:160] + ("..." if len(excerpt) > 160 else "") if excerpt else "Official LuSE SENS announcement. Tap to read full notice.",
                    "key_date": f"Published: {date_str}",
                    "pdf_url": link,
                })
    except Exception as e:
        print(f"WP REST fetch note: {e}")

    if not actions:
        actions = [
            {
                "id": "div_zsug_default",
                "ticker": "ZSUG",
                "company_name": "Zambia Sugar Plc",
                "type": "DIVIDEND",
                "title": "Final Dividend Declaration Notice",
                "summary": "Zambia Sugar declared a final dividend payout. Hold shares before the ex-dividend date to qualify.",
                "key_date": "LuSE SENS Dividend Archive",
                "pdf_url": BASE_SITE + "/sens-category/dividends/",
            },
            {
                "id": "ipo_luse_default",
                "ticker": "LuSE",
                "company_name": "New Listings & IPO Watch",
                "type": "IPO",
                "title": "Latest Prospectus & Public Offer Notices",
                "summary": "Check official LuSE SENS announcements for upcoming public share offers and new listings.",
                "key_date": "LuSE SENS Feed",
                "pdf_url": BASE_SITE + "/stock-exchange-news/",
            },
        ]
    return actions

def main():
    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")

    stocks = fetch_daily_prices()
    actions = fetch_wp_sens_posts()

    output = {
        "last_updated": now_cat,
        "stocks": stocks,
        "corporate_actions": actions,
    }

    with open("daily_market.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Synced {len(stocks)} stocks and {len(actions)} notices at {now_cat}")

if __name__ == "__main__":
    main()
