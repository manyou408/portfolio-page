#!/usr/bin/env python3
"""Fetch daily closes for the preloaded holdings and write data.json for the page."""
import json, urllib.request, urllib.parse, datetime, pathlib
ROOT = pathlib.Path(__file__).resolve().parent
UA = "Mozilla/5.0 (portfolio page)"

def quote(sym):
    q = urllib.parse.quote(sym, safe="")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{q}?interval=1d&range=10d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.load(r)
        res = d["chart"]["result"][0]
        ts = res.get("timestamp") or []
        cl = res["indicators"]["quote"][0].get("close") or []
        last = None
        for t, c in zip(ts, cl):
            if c is not None:
                last = (round(float(c), 2), datetime.datetime.utcfromtimestamp(t).date().isoformat())
        return last
    except Exception:
        return None

def main():
    cfg = json.loads((ROOT / "holdings.json").read_text(encoding="utf-8"))
    prices, missing = {}, []
    for sym in cfg["holdings"]:
        got = quote(sym)
        if got: prices[sym] = {"price": got[0], "date": got[1]}
        else: missing.append(sym)
    dates = sorted({v["date"] for v in prices.values()})
    out = {"asof": dates[-1] if dates else None, "fetched_at": datetime.datetime.utcnow().date().isoformat(),
           "currency": cfg.get("currency", "EGP"), "cash": cfg.get("cash", 0),
           "holdings": cfg["holdings"], "prices": prices, "missing": missing}
    (ROOT / "data.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("data.json:", out["asof"], list(prices), "missing", missing)

if __name__ == "__main__":
    main()
