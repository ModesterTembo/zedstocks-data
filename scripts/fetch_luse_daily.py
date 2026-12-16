import datetime
import json
import re
import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "ZedStocks-DailyDigest/1.0"}

COMPANY_META = {
    "ZNCO": ("Zanaco", "Banking", "6.8%"),
    "ATEL": ("Airtel Networks Zambia", "Telecoms", "8.1%"),
    "CECZ": ("Copperbelt Energy Corporation", "Energy", "7.4%"),
    "ZMBF": ("Zambeef Products", "Agriculture & Retail", "2.5%"),
    "SCBL": ("Standard Chartered Zambia", "Banking", "9.2%"),
    "ZSUG": ("Zambia Sugar Plc", "Agriculture & Consumer", "6.5%"),
    "ZABR": ("Zambian Breweries", "Consumer Goods", "4.1%"),
    "BATA": ("Bata Shoe Company Zambia", "Retail", "5.0%"),
    "PUMA": ("Puma Energy Zambia", "Energy", "5.8%"),
}

def fetch_daily_prices():
    stocks = []
    try:
        resp = requests.get("https://luse.co.zm", headers=HEADERS, timeout=20)
        soup = BeautifulSoup(resp.text, "html.parser")
        text_blocks = soup.get_text(" ", strip=True)

        for ticker, (name, sector, div_yield) in COMPANY_META.items():
            match = re.search(rf"\b{ticker}\b\s+([0-9]+\.[0-9]+)", text_blocks)
            price = float(match.group(1)) if match else 0.0
            if price > 0:
                stocks.append({
                    "ticker": ticker,
                    "name": name,
                    "sector": sector,
                    "price_zmw": price,
                    "change_percent": 0.0,
                    "dividend_yield": div_yield,
                    "summary": f"{name} ({ticker}) is listed on the Lusaka Securities Exchange under the {sector} sector.",
                    "latest_news": f"Latest LuSE daily price: ZMW {price:.2f}.",
                })
    except Exception as e:
        print(f"Price fetch warning: {e}")
    return stocks

def fetch_sens_notices(url, category_type):
    notices = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        soup = BeautifulSoup(resp.text, "html.parser")
        for item in soup.select("article, .post, .news-item")[:8]:
            link = item.select_one("a[href]")
            if not link:
                continue
            title = link.get_text(strip=True)
            href = link["href"]
            if not title or len(title) < 6:
                continue

            detected_ticker = "LuSE"
            for t in COMPANY_META:
                if t in title.upper():
                    detected_ticker = t
                    break

            time_el = item.select_one("time, .date, .entry-date")
            date_str = time_el.get_text(strip=True) if time_el else "Recent SENS Notice"

            notices.append({
                "id": href,
                "ticker": detected_ticker,
                "company_name": COMPANY_META.get(detected_ticker, ("Lusaka Securities Exchange",))[0],
                "type": "IPO" if "IPO" in title.upper() or "LISTING" in title.upper() else category_type,
                "title": title,
                "summary": "Official LuSE SENS announcement. Tap to view full notice.",
                "key_date": date_str,
                "pdf_url": href,
            })
    except Exception as e:
        print(f"SENS fetch warning ({category_type}): {e}")
    return notices

def main():
    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")

    stocks = fetch_daily_prices()
    dividends = fetch_sens_notices("https://luse.co.zm", "DIVIDEND")
    general = fetch_sens_notices("https://luse.co.zm", "IPO")

    output = {
        "last_updated": now_cat,
        "stocks": stocks,
        "corporate_actions": dividends + general,
    }

    with open("daily_market.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Synced {len(stocks)} stocks and {len(dividends) + len(general)} notices at {now_cat}")

if __name__ == "__main__":
    main()
