#!/usr/bin/env python3
"""Build names.json: Arabic name, English name and sector per symbol, from the exchange's own list.

Sources (both fetched from egx.com.eg):
  egx_official.json  - isin -> {en, en_sector, ar, ar_sector}   from ListedStocks.aspx (EN + AR)
  egx_tickers.json   - [{isin, ar, reuters}]                    from StocksData.aspx?ISIN=... per company
Second check, used only to report agreement, never to fill a name:
  ipf_names.json     - isin -> Arabic name                      from ipf.eg (Investor Protection Fund)

A symbol is verified only when the exchange's own list gives it a Reuters code that matches
our ticker and the same ISIN carries both an Arabic and an English name. Anything else stays
unverified and the page shows the ticker instead of a guessed name.
"""
import json, os, re, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
def load(name, default=None):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return default
    return json.load(open(p, encoding="utf-8"))

def norm(x):
    x = (x or "").strip()
    x = re.sub(r"[\u064B-\u0652\u0640]", "", x)
    x = x.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    x = re.sub(r"[^\w\u0600-\u06FF]+", " ", x)
    return re.sub(r"\s+", " ", x).strip()

def main():
    symbols = load("symbols.json", [])
    official = load("egx_official.json", {})
    tickers = load("egx_tickers.json", [])
    ipf = load("ipf_names.json", {})
    by_ticker = {}
    for t in tickers:
        r = (t.get("reuters") or "").strip().upper()
        if r and t.get("isin"):
            by_ticker[r] = t["isin"]
    out, unverified = {}, []
    for sym in symbols:
        key = sym.strip().upper()
        isin = by_ticker.get(key)
        o = official.get(isin) if isin else None
        rec = {"isin": isin, "ar": None, "en": None, "sector_ar": None, "sector_en": None,
               "verified": False, "source": None, "second_check": None}
        if o and o.get("ar") and o.get("en"):
            rec.update({"ar": o["ar"], "en": o["en"],
                        "sector_ar": o.get("ar_sector"), "sector_en": o.get("en_sector"),
                        "verified": True,
                        "source": "egx.com.eg ListedStocks.aspx + StocksData.aspx"})
            ip = ipf.get(isin)
            if ip:
                rec["second_check"] = "agree" if norm(ip) == norm(o["ar"]) else "differs"
                rec["second_name"] = ip
            else:
                rec["second_check"] = "absent"
        else:
            unverified.append(key)
        out[key] = rec
    verified = [k for k, v in out.items() if v["verified"]]
    payload = {
        "generated": datetime.date.today().isoformat(),
        "exchange_list_published": load("egx_meta.json", {}).get("listed_asof"),
        "total": len(out),
        "verified": len(verified),
        "unverified": len(unverified),
        "match_rate": round(100.0 * len(verified) / len(out), 1) if out else 0.0,
        "second_check": {
            "agree": sum(1 for v in out.values() if v.get("second_check") == "agree"),
            "differs": sum(1 for v in out.values() if v.get("second_check") == "differs"),
            "absent": sum(1 for v in out.values() if v.get("second_check") == "absent"),
        },
        "unverified_symbols": unverified,
        "sources": {
            "names_en_ar_sector": "https://www.egx.com.eg/en/ListedStocks.aspx and /ar/ListedStocks.aspx",
            "ticker_to_isin": "https://www.egx.com.eg/ar/StocksData.aspx?ISIN=... (كود رويترز)",
            "second_check": "https://ipf.eg (Egyptian Investor Protection Fund) by ISIN, report only",
        },
        "names": out,
    }
    json.dump(payload, open(os.path.join(HERE, "names.json"), "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    print("total %d verified %d unverified %d rate %.1f%% second_check %s"
          % (payload["total"], payload["verified"], payload["unverified"],
             payload["match_rate"], payload["second_check"]))
    if unverified:
        print("unverified:", ", ".join(unverified[:40]), ("..." if len(unverified) > 40 else ""))
    return 0

if __name__ == "__main__":
    sys.exit(main())
