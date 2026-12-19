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
    chunks = []
    api_hits = []
    sens_links = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        def on_response(resp):
            try:
                ctype = resp.headers.get("content-type", "").lower()
                if resp.status == 200 and ("json" in ctype or "text" in ctype):
                    body = resp.text()
                    if any(t in body for t in ("CECZ", "CHIL", "CCAF", "ZNCO")):
                        api_hits.append((resp.url, body[:1200]))
                        chunks.append(body)
            except Exception:
                pass

        page.on("response", on_response)

        try:
            page.goto(BASE_SITE + "/", wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(8000)
            chunks.append(page.inner_text("body"))
            chunks.append(page.content())
            for frame in page.frames:
                try:
                    chunks.append(frame.inner_text("body"))
                except Exception:
                    pass
        except Exception as e:
            print(f"Homepage load note: {e}")

        try:
            page.goto(BASE_SITE + "/stock-exchange-news/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)
            for a in page.query_selector_all("a[href]"):
                title = (a.inner_text() or "").strip()
                href = a.get_attribute("href") or ""
                if len(title) > 12 and any(
                    k in (href + " " + title).lower()
                    for k in ("sens", "dividend", "offer", "notice", "cautionary")
                ):
                    sens_links.append((title, href))
        except Exception as e:
            print(f"SENS page warning: {e}")

        browser.close()

    return "\n".join(chunks), api_hits, sens_links


def extract_live_prices(raw_text):
    flat = re.sub(r"<[^>]+>", " ", raw_text)
    flat = re.sub(r"\s+", " ", flat)
    matches = {}

    for ticker in COMPANY_INFO:
        for m in re.finditer(rf"\b{ticker}\b", flat):
            window = flat[m.start() : m.start() + 55]
            p_match = re.search(
                rf"\b{ticker}\b[^0-9]{{0,18}}?([0-9]+(?:\.[0-9]{{1,2}})?)(?:\s+([+-]?[0-9]+(?:\.[0-9]{{1,2}})?))?",
                window,
            )
            if p_match:
                price = float(p_match.group(1))
                chg = float(p_match.group(2)) if p_match.group(2) is not None else 0.0
                if price > 0:
                    matches[ticker] = (price, chg)
                    print(f"MATCH {ticker}: price={price}, chg={chg} | raw='{window}'")
                    break
    return matches


def main():
    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")
    today_label = datetime.datetime.now(cat_tz).strftime("%d %b")

    previous = load_previous_prices()
    rendered_text, api_hits, sens_links = scrape_rendered_luse()

    print(f"Network responses containing tickers: {len(api_hits)}")
    for url, sample in api_hits[:3]:
        print(f"NET {url} -> {sample[:220]}")

    live_matches = extract_live_prices(rendered_text)
    print(f"Total live tickers matched: {len(live_matches)}")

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

    seen_urls = set()
    actions = []
    for title, href in sens_links:
        if href in seen_urls:
            continue
        seen_urls.add(href)
        upper_title = title.upper()
        detected_ticker = next((t for t in COMPANY_INFO if t in upper_title), "LuSE")
        action_type = (
            "IPO"
            if any(k in upper_title for k in ("IPO", "LISTING", "PROSPECTUS", "OFFER"))
            else "DIVIDEND"
        )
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
