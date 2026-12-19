import datetime
import json
import os
import requests

API_KEY = os.environ.get("EODHD_API_KEY", "").strip()
EOD_BASE = "https://eodhd." + "com/api/eod/"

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


def load_previous():
    if not os.path.exists("daily_market.json"):
        return {}, []
    with open("daily_market.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    prev_stocks = {s["ticker"]: s for s in data.get("stocks", [])}
    return prev_stocks, data.get("corporate_actions", [])


def fetch_eod_history(ticker):
    url = f"{EOD_BASE}{ticker}.LUSE"
    resp = requests.get(
        url,
        params={"api_token": API_KEY, "fmt": "json", "period": "d"},
        timeout=15,
    )
    if resp.status_code != 200:
        print(f"HTTP {resp.status_code} for {ticker}: {resp.text[:120]}")
        return []
    rows = resp.json()
    if not isinstance(rows, list):
        return []
    return rows[-30:]


def main():
    if not API_KEY:
        raise RuntimeError("Missing EODHD_API_KEY secret in GitHub Actions.")

    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")
    previous, prev_actions = load_previous()
    stocks = []
    synced = 0

    for ticker, (name, sector) in sorted(COMPANY_INFO.items()):
        prev_stock = previous.get(ticker, {})
        rows = fetch_eod_history(ticker)

        if rows:
            synced += 1
            latest = rows[-1]
            price = float(latest.get("close", 0.0))
            prev_close = float(rows[-2].get("close", price)) if len(rows) >= 2 else price
            chg_pct = round(((price - prev_close) / prev_close) * 100, 2) if prev_close > 0 else 0.0
            history = [
                {"date": r["date"][5:], "price": float(r["close"])}
                for r in rows
                if r.get("close") is not None
            ]
            status_note = f"EOD close ({latest['date']}): ZMW {price:.2f}"
        else:
            price = float(prev_stock.get("price_zmw", 0.0))
            chg_pct = float(prev_stock.get("change_percent", 0.0))
            history = list(prev_stock.get("history", []))
            status_note = (
                f"Last recorded price: ZMW {price:.2f}"
                if price > 0
                else "Awaiting next LuSE trade session"
            )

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

    print(f"Synced {synced} / {len(COMPANY_INFO)} tickers with 30-day history")
    with open("daily_market.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "last_updated": now_cat,
                "stocks": stocks,
                "corporate_actions": prev_actions,
            },
            f,
            indent=2,
        )


if __name__ == "__main__":
    main()
