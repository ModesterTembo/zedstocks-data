import datetime
import json
import os
import re
from playwright.sync_api import sync_playwright

BASE_SITE = "https://www.luse.co.zm"
MARKET_DATA_URL = BASE_SITE + "/trading/market-data/"
JSON_PATH = "daily_market.json"
DOCS_JSON_PATH = os.path.join("docs", "daily_market.json")

COMPANY_INFO = {
    "AECI": ("AECI Mining Explosives", "Industrial & Mining Supply"),
    "ATEL": ("Airtel Networks Zambia", "Telecoms"),
    "BATA": ("Zambia Bata Shoe Company", "Retail & Manufacturing"),
    "BATZ": ("British American Tobacco Zambia", "Consumer Goods"),
    "CCAF": ("CEC Africa Investments", "Energy & Investments"),
    "CECZ": ("Copperbelt Energy Corporation", "Energy"),
    "CHIL": ("Chilanga Cement (Lafarge)", "Construction & Materials"),
    "DCZM": ("Dot Com Zambia", "Technology & Logistics"),
    "FARM": ("Zambeef / Farm Sector Listing", "Agriculture"),
    "FQMZ": ("First Quantum Minerals (ZDR)", "Mining"),
    "IZWE": ("Izwe Loans Zambia", "Financial Services"),
    "KLRE": ("KLRE (LuSE Listed)", "Real Estate & Investments"),
    "MAFS": ("Madison Financial Services", "Insurance & Finance"),
    "NATB": ("National Breweries", "Consumer Goods"),
    "OSKP": ("Oskp Plc", "LuSE Listed"),
    "PMDZ": ("Pamodzi Hotels", "Hospitality"),
    "PUMA": ("Puma Energy Zambia", "Energy & Fuel"),
    "REIZUSD": ("Real Estate Investments Zambia (USD)", "Real Estate"),
    "SCBL": ("Standard Chartered Zambia", "Banking"),
    "SHOP": ("Shoprite Holdings (ZDR)", "Retail"),
    "ZABR": ("Zambian Breweries", "Consumer Goods"),
    "ZAMBIA RE": ("Zambia Reinsurance Plc", "Insurance & Finance"),
    "ZCCM-IH": ("ZCCM Investments Holdings", "Mining & Investments"),
    "ZFCO": ("ZAFFICO Plc", "Forestry & Agriculture"),
    "ZMBF": ("Zambeef Products", "Agriculture & Retail"),
    "ZMFA": ("Metal Fabricators of Zambia (ZAMEFA)", "Manufacturing"),
    "ZNCO": ("Zanaco", "Banking"),
    "ZSUG": ("Zambia Sugar Plc", "Agriculture & Consumer"),
}

ISSUED_SHARES = {
    "AECI": 20406600, "ATEL": 104000000, "BATA": 76108000, "BATZ": 212456340,
    "CCAF": 1625000597, "CECZ": 1625000597, "CHIL": 200039904, "DCZM": 100000000,
    "FQMZ": 135000000, "IZWE": 52794808, "KLRE": 50000000, "MAFS": 50000000,
    "NATB": 63000000, "OSKP": 100000000, "PMDZ": 100000000, "PUMA": 500000000,
    "REIZUSD": 65693622, "SCBL": 1666979680, "SHOP": 591338502, "ZABR": 546000000,
    "ZAMBIA RE": 45000000, "ZCCM-IH": 160800286, "ZFCO": 400000000,
    "ZMBF": 300579630, "ZMFA": 27090100, "ZNCO": 1443750531, "ZSUG": 316571385,
}

def format_mkt_cap(ticker, price):
    sh = ISSUED_SHARES.get(ticker)
    if not sh or price <= 0:
        return "See LuSE"
    val = sh * price
    if val >= 1e9:
        return f"ZMW {val / 1e9:.2f}B"
    if val >= 1e6:
        return f"ZMW {val / 1e6:.1f}M"
    return f"ZMW {val:,.0f}"

def parse_num(val_str):
    cleaned = re.sub(r"[^0-9.-]", "", val_str or "")
    if cleaned in {"", "-", "."}:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0

def main():
    prev_history = {}
    prev_summaries = {}
    prev_lasi = {"date": "", "value": "", "change": "0.00", "percent": "0.00"}
    if os.path.exists(JSON_PATH):
        try:
            old = json.load(open(JSON_PATH, "r", encoding="utf-8"))
            if isinstance(old.get("lasi"), dict):
                prev_lasi = old["lasi"]
            for s in old.get("stocks", []):
                prev_history[s["ticker"]] = list(s.get("history", []))
                if s.get("summary"):
                    prev_summaries[s["ticker"]] = s["summary"]
        except Exception:
            pass

    table_rows = []
    all_text = ""
    sens_cards = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        try:
            page.goto(MARKET_DATA_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(6000)
            all_text += "\n" + page.inner_text("body")
            for frame in [page] + list(page.frames):
                try:
                    rows = frame.evaluate("""() => {
                        const out = [];
                        const trs = Array.from(document.querySelectorAll("table tr"));
                        for (const tr of trs) {
                            const cells = Array.from(tr.querySelectorAll("td")).map(td => td.innerText.trim());
                            if (cells.length >= 6) out.push(cells);
                        }
                        return out;
                    }""")
                    if len(rows) > len(table_rows):
                        table_rows = rows
                except Exception:
                    pass
        except Exception as e:
            print("Market data subpage note:", e)

        page.goto(BASE_SITE + "/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(6000)
        all_text += "\n" + page.inner_text("body")
        for frame in page.frames:
            try:
                all_text += "\n" + frame.inner_text("body")
            except Exception:
                pass

        sens_cards = page.evaluate("""() => {
            const results = [];
            for (const a of Array.from(document.querySelectorAll("a"))) {
                if ((a.innerText || "").trim().toLowerCase() === "download") {
                    const card = a.closest("div, article, li, section") || a.parentElement;
                    const lines = (card ? card.innerText : "")
                        .splitlines().map(s => s.trim()).filter(s => s && s.toLowerCase() !== "download");
                    if (lines.length >= 1) {
                        results.push({
                            title: lines[0],
                            category: lines[1] || "SENS Notice",
                            date: lines[2] || "Latest SENS",
                            url: a.href || ""
                        });
                    }
                }
            }
            return results;
        }""")
        browser.close()

    flat = re.sub(r"\s+", " ", all_text)

    if len(table_rows) < 5:
        ignore = {"LUSE", "SENS", "ZMW", "USD", "VALUE", "CHANGE", "INDEX", "LASI", "OPEN", "HIGH", "LOW", "CLOSE", "VOLUME", "PRICE", "DATE", "HOME"}
        for m in re.finditer(r"\b([A-Z]{3,10}(?:-[A-Z]{2,4}|\s+RE)?)\s+([0-9]+\.[0-9]{2})\s+([+-]?[0-9]+\.[0-9]{2})\b", flat):
            tkr = m.group(1).strip()
            if tkr in ignore or any(w in ignore for w in tkr.split()):
                continue
            table_rows.append([tkr, "LuSE", m.group(2), m.group(3), "-", "-", "-"])

    print(f"Total rows collected: {len(table_rows)}")
    if len(table_rows) < 5:
        print("Cloudflare blocked cloud runner on this attempt; keeping last valid snapshot.")
        return

    cat_tz = datetime.timezone(datetime.timedelta(hours=2))
    now_cat = datetime.datetime.now(cat_tz).strftime("%d %b %Y, %H:%M CAT")
    today_label = datetime.datetime.now(cat_tz).strftime("%d %b")

    stocks = []
    for cells in table_rows:
        ticker = cells[0].strip()
        if not ticker or ticker.lower() == "security":
            continue
        price = parse_num(cells[2])
        chg_val = parse_num(cells[3])
        trades_str = cells[4].strip() if len(cells) > 4 and cells[4].strip() not in {"", "-"} else "0"
        vol_str = cells[5].strip() if len(cells) > 5 and cells[5].strip() not in {"", "-"} else "0"
        val_traded = cells[6].strip() if len(cells) > 6 and cells[6].strip() not in {"", "-"} else "0.00"

        name, sector = COMPANY_INFO.get(ticker, (f"{ticker} Plc", "LuSE Listed"))
        prev_close = price - chg_val
        chg_pct = round((chg_val / prev_close) * 100, 2) if prev_close > 0 else 0.0
        vol_label = f"{vol_str} shares ({trades_str} trades)" if vol_str != "0" else "See LuSE Summary"
        note = f"Close: ZMW {price:.2f} • Vol: {vol_str} shares • Value: ZMW {val_traded}"

        history = prev_history.get(ticker, [])
        if price > 0:
            day_open = round(prev_close, 2)
            if not history or history[-1].get("date") != today_label:
                history.append({
                    "date": today_label,
                    "price": price,
                    "open": day_open,
                    "high": round(max(day_open, price), 2),
                    "low": round(min(day_open, price), 2),
                    "close": price,
                })
            else:
                entry = history[-1]
                entry["price"] = price
                entry["open"] = float(entry.get("open", day_open))
                entry["high"] = round(max(float(entry.get("high", price)), day_open, price), 2)
                entry["low"] = round(min(float(entry.get("low", price)), day_open, price), 2)
                entry["close"] = price
            history = history[-365:]

        stocks.append({
            "ticker": ticker,
            "name": name,
            "sector": sector,
            "price_zmw": price,
            "change_percent": chg_pct,
            "dividend_yield": "See SENS",
            "market_cap": format_mkt_cap(ticker, price),
            "volume": vol_label,
            "summary": prev_summaries.get(ticker, f"{name} ({ticker}) is listed on the Lusaka Securities Exchange (LuSE) in the {sector} sector."),
            "latest_news": note,
            "history": history,
        })

    # Flexible LASI extraction across both pages and iframes
    lasi_m = re.search(
        r"LASI\s*(?:([0-9]{2}/[0-9]{2}/[0-9]{4})\s*)?(?:Current Value|Index Value|Value)?\s*([0-9]{2},[0-9]{3}\.[0-9]{2})\s*(?:Change\s*([+-]?[0-9,]+\.[0-9]{2})\s*)?(?:%?\s*Change\s*([+-]?[0-9]+\.[0-9]{2}))?",
        flat,
        re.I,
    )
    if lasi_m:
        lasi_data = {
            "date": lasi_m.group(1) or prev_lasi.get("date", ""),
            "value": lasi_m.group(2),
            "change": lasi_m.group(3) or prev_lasi.get("change", "0.00"),
            "percent": lasi_m.group(4) or prev_lasi.get("percent", "0.00"),
        }
        print("Scraped live LASI:", lasi_data)
    else:
        lasi_idx = flat.upper().find("LASI")
        if lasi_idx != -1:
            print("LASI context found:", flat[lasi_idx:lasi_idx + 140])
        lasi_data = prev_lasi

    actions = []
    seen = set()
    live_tickers = {s["ticker"] for s in stocks}
    for idx, c in enumerate(sens_cards, start=1):
        title = c["title"]
        pdf_link = c["url"]
        if (title, pdf_link) in seen:
            continue
        seen.add((title, pdf_link))
        up = title.upper()
        det = next((t for t in live_tickers if t in up), "LuSE")
        atype = "IPO" if any(k in up for k in ("IPO", "LISTING", "PROSPECTUS", "OFFER")) else "DIVIDEND"
        actions.append({
            "id": f"sens_{idx}_{title[:20]}",
            "ticker": det,
            "company_name": COMPANY_INFO.get(det, (f"{det} Plc",))[0],
            "type": atype,
            "title": title,
            "summary": f"{c['category']} • Official LuSE SENS filing.",
            "key_date": c["date"],
            "pdf_url": pdf_link or (BASE_SITE + "/sens/"),
        })

    payload = {
        "last_updated": now_cat,
        "lasi": lasi_data,
        "stocks": stocks,
        "corporate_actions": actions,
    }
    open(JSON_PATH, "w", encoding="utf-8").write(json.dumps(payload, indent=2))
    os.makedirs("docs", exist_ok=True)
    open(DOCS_JSON_PATH, "w", encoding="utf-8").write(json.dumps(payload, indent=2))
    print(f"Updated JSON cleanly at {now_cat} with {len(stocks)} stocks!")

if __name__ == "__main__":
    main()
