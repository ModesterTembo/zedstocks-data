import datetime
import json
import os
import re
from playwright.sync_api import sync_playwright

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

def load_previous_prices():
    if not os.path.exists("daily_market.json"):
        return {}
    try:
        with open("daily_market.json", "r", encoding="utf-8") as f:
            data = json.load(f)
            return {s["ticker"]: s for s in data.get("stocks", [])}
    except Exception:
        return {}

def scrape_rendered_luse():
    rendered_text = ""
    sens_links = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        # 1. Load LuSE homepage quickly and give JS ticker bar 5 seconds to render
        try:
            page.goto(BASE_SITE + "/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(5000)
            rendered_text += " " + page.inner_text("body")
        except Exception as e:
            print(f"Homepage load note: {e}")

        # 2. Load SENS News & Dividends page for latest notices
        try:
            page.goto(BASE_SITE + "/stock-exchange-news/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
            for a in page.query_selector_all("a[href]"):
                title = (a.inner_text() or "").strip()
                href = a.get_attribute("href") or ""
                if len(title) > 12 and ("sens" in href.lower() or "dividend" in title.lower() or "offer" in title.lower() or "notice" in title.lower()):
                    sens_links.append((title, href))
        except Exception as e:
            print(f"SENS page warning: {e}")

        browser.close()

    return rendered_text, sens_links


def main():
    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")
    today_label = datetime.datetime.now(cat_tz).strftime("%d %b")

    previous = load_previous_prices()
    rendered_text, sens_links = scrape_rendered_luse()

    # Match "TICKER PRICE CHANGE" from rendered ticker bar (e.g., "CECZ 13.28 +0.72")
    live_matches = {}
    for m in re.finditer(r"\b([A-Z]{4})\s+([0-9]+\.[0-9]{2})\s+([+-]?[0-9]+\.[0-9]{2})\b", rendered_text):
        tkr = m.group(1)
        if tkr not in {"ZMWK", "HTTP", "HTML", "LUSE", "SENS"}:
            live_matches[tkr] = (float(m.group(2)), float(m.group(3)))

    print(f"Extracted {len(live_matches)} live tickers from rendered LuSE page: {live_matches}")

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
                f"Last recorded LuSE price: ZMW {price:.2f}"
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

    # Deduplicate SENS notices
    seen_urls = set()
    actions = []
    for title, href in sens_links:
        if href in seen_urls:
            continue
        seen_urls.add(href)
        upper_title = title.upper()
        detected_ticker = next((t for t in COMPANY_INFO if t in upper_title), "LuSE")
        action_type = "IPO" if any(k in upper_title for k in ("IPO", "LISTING", "PROSPECTUS", "OFFER")) else "DIVIDEND"
        actions.append({
            "id": href,
            "ticker": detected_ticker,
            "company_name": COMPANY_INFO.get(detected_ticker, ("Lusaka Securities Exchange",))[0],
            "type": action_type,
            "title": title,
            "summary": "Official LuSE SENS announcement. Tap to open full notice.",
            "key_date": f"Synced {today_label}",
            "pdf_url": href if href.startswith("http") else BASE_SITE + href,
        })
        if len(actions) >= 12:
            break

    output = {
        "last_updated": now_cat,
        "stocks": stocks,
        "corporate_actions": actions,
    }

    with open("daily_market.json", "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

if __name__ == "__main__":
    main()
