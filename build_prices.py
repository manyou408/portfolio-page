#!/usr/bin/env python3
"""Fetch daily closes for the listed EGX symbols and write prices.json.
No personal data: the symbol list is the public market list."""
import json, urllib.request, urllib.parse, datetime, pathlib
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent
UA = "Mozilla/5.0 (portfolio page)"

def quote(sym):
    try:
        u = "https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(sym, safe="") + "?interval=1d&range=5d"
        r = urllib.request.Request(u, headers={"User-Agent": UA})
        with urllib.request.urlopen(r, timeout=20) as f:
            d = json.load(f)
        res = d["chart"]["result"][0]
        ts = res.get("timestamp") or []
        cl = res["indicators"]["quote"][0].get("close") or []
        pts = [(t, c) for t, c in zip(ts, cl) if c is not None]
        if not pts:
            return sym, None
        t, c = pts[-1]
        return sym, {"price": round(float(c), 2), "date": datetime.datetime.utcfromtimestamp(t).date().isoformat()}
    except Exception:
        return sym, None

def main():
    syms = json.loads((ROOT / "symbols.json").read_text(encoding="utf-8"))
    prices, missing = {}, []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for sym, got in ex.map(quote, syms):
            if got: prices[sym] = got
            else: missing.append(sym)
    dates = sorted({v["date"] for v in prices.values()})
    out = {"asof": dates[-1] if dates else None, "count": len(prices), "prices": prices, "missing": missing}
    (ROOT / "prices.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("prices.json:", out["asof"], len(prices), "missing", len(missing))

if __name__ == "__main__":
    main()
