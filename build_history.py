"""History files for the chart: history/<TICKER>.json — dates, closes, volumes.

Contract (fixed by the page):
- three arrays of the same length: dates, closes, volumes
- volumes in shares traded, not value
- no padding, no trimming the dates to match a shorter array
- if a symbol cannot give all three at the same length, it is published
  without volumes and listed in history/_summary.json, so the chart draws
  the price and leaves the volume panel off

Source: same free source as prices.json (Yahoo chart API). Nothing else.
"""

from __future__ import annotations

import json
import os
import statistics
import time
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

HOSTS = ("https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
CAIRO = ZoneInfo("Africa/Cairo")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "history")
RANGE = "5y"
PAUSE = 0.6


def _get(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch(symbol: str, retries: int = 3):
    params = urllib.parse.urlencode(
        {"range": RANGE, "interval": "1d", "events": "div,split", "includeAdjustedClose": "false"}
    )
    last = "unknown"
    for attempt in range(retries):
        host = HOSTS[attempt % len(HOSTS)]
        url = f"{host}/v8/finance/chart/{urllib.parse.quote(symbol)}?{params}"
        try:
            payload = json.loads(_get(url))
        except Exception as exc:  # network, 429, bad JSON
            last = f"{type(exc).__name__}: {exc}"
            time.sleep(2 + attempt * 3)
            continue
        chart = payload.get("chart") or {}
        result = chart.get("result")
        if not result:
            err = chart.get("error") or {}
            raise RuntimeError(f"{symbol}: {err.get('description') or err.get('code') or 'empty result'}")
        row = result[0]
        meta = row.get("meta") or {}
        returned = meta.get("symbol")
        if returned and str(returned).upper() != symbol.upper():
            raise RuntimeError(f"{symbol}: feed returned {returned}")
        ts = row.get("timestamp") or []
        quote = ((row.get("indicators") or {}).get("quote") or [{}])[0] or {}
        closes = quote.get("close") or []
        volumes = quote.get("volume") or []

        dates, out_closes, out_volumes = [], [], []
        missing_volume = 0
        for i, stamp in enumerate(ts):
            close = closes[i] if i < len(closes) else None
            if close is None:
                continue
            try:
                close = float(close)
            except (TypeError, ValueError):
                continue
            if not (close > 0):
                continue
            day = datetime.fromtimestamp(int(stamp), CAIRO).date().isoformat()
            volume = volumes[i] if i < len(volumes) else None
            if volume is None:
                missing_volume += 1
            else:
                try:
                    volume = int(volume)
                except (TypeError, ValueError):
                    volume = None
                if volume is not None and volume < 0:
                    volume = None
                if volume is None:
                    missing_volume += 1
            dates.append(day)
            out_closes.append(round(close, 4))
            out_volumes.append(volume)
        return dates, out_closes, out_volumes, missing_volume
    raise RuntimeError(f"{symbol}: fetch failed after {retries} attempts ({last})")


NON_TRADING_RULE = (
    "run of 30+ consecutive sessions at an identical close where volume during the run "
    "is under a tenth of the symbol's normal, normal = median of its non-zero volumes"
)
NON_TRADING_MIN_SESSIONS = 30
NON_TRADING_VOLUME_FRACTION = 0.1


def non_trading_spans(dates, closes, volumes):
    """جلسات الركود: السعر واقف على نفس الإغلاق والحجم تحت عُشر الطبيعي.

    القاعدة مكتوبة هنا مرة واحدة، والصفحة بتقرا الناتج بدل ما تعيد حسابها
    بخط أساس تاني — رقمين لنفس الحقيقة هو اللي بيعمل المشاكل.
    الطبيعي = وسيط الأحجام غير الصفرية، عشان السهم اللي نص تاريخه ميت
    مايتقاسش على موته.
    """
    live = [v for v in volumes if v and v > 0]
    normal = statistics.median(live) if live else 0
    threshold = normal * NON_TRADING_VOLUME_FRACTION
    spans = []
    index = 0
    count = len(dates)
    while index < count:
        end = index
        while (
            end + 1 < count
            and closes[end + 1] == closes[index]
            and (volumes[end + 1] or 0) < threshold
        ):
            end += 1
        sessions = end - index + 1
        if sessions >= NON_TRADING_MIN_SESSIONS:
            spans.append({"start": dates[index], "end": dates[end], "sessions": sessions})
        index = end + 1
    return spans, normal


def main() -> int:
    prices_path = os.path.join(HERE, "prices.json")
    with open(prices_path, encoding="utf-8") as handle:
        prices = json.load(handle)
    symbols = sorted(prices.get("prices", {}).keys())
    os.makedirs(OUT_DIR, exist_ok=True)

    complete, without_volumes, failed = [], [], []
    spans_with_symbols = []
    bar_counts = []
    for index, symbol in enumerate(symbols, start=1):
        try:
            dates, closes, volumes, missing_volume = fetch(symbol)
        except Exception as exc:
            failed.append({"symbol": symbol, "error": str(exc)})
            print(f"[{index}/{len(symbols)}] {symbol}: FAILED — {exc}")
            time.sleep(PAUSE)
            continue
        if not dates:
            failed.append({"symbol": symbol, "error": "no bars"})
            print(f"[{index}/{len(symbols)}] {symbol}: no bars")
            time.sleep(PAUSE)
            continue
        doc = {"symbol": symbol, "source": "Yahoo Finance chart API", "range": RANGE, "asof": dates[-1], "dates": dates, "closes": closes}
        if missing_volume == 0:
            doc["volumes"] = volumes
            complete.append(symbol)
            spans, normal = non_trading_spans(dates, closes, volumes)
            doc["non_trading_spans"] = spans
            doc["non_trading_rule"] = NON_TRADING_RULE
            if spans:
                spans_with_symbols.append(
                    {
                        "symbol": symbol,
                        "spans": len(spans),
                        "longest": max(span["sessions"] for span in spans),
                    }
                )
        else:
            without_volumes.append({"symbol": symbol, "bars": len(dates), "bars_without_volume": missing_volume})
        with open(os.path.join(OUT_DIR, f"{symbol}.json"), "w", encoding="utf-8") as handle:
            json.dump(doc, handle, ensure_ascii=False, separators=(",", ":"))
        bar_counts.append(len(dates))
        print(
            f"[{index}/{len(symbols)}] {symbol}: {len(dates)} bars "
            f"{'with volume' if missing_volume == 0 else f'no volume ({missing_volume} missing)'} "
            f"{dates[0]}..{dates[-1]}"
        )
        time.sleep(PAUSE)

    summary = {
        "built_at": datetime.now(CAIRO).isoformat(timespec="seconds"),
        "range": RANGE,
        "symbols": len(symbols),
        "complete": len(complete),
        "without_volumes_count": len(without_volumes),
        "without_volumes": without_volumes,
        "failed": failed,
        "bars_min": min(bar_counts) if bar_counts else None,
        "bars_max": max(bar_counts) if bar_counts else None,
        "non_trading_rule": NON_TRADING_RULE,
        "symbols_with_non_trading_spans": len(spans_with_symbols),
        "non_trading_spans": sorted(spans_with_symbols, key=lambda row: row["longest"], reverse=True),
    }
    with open(os.path.join(OUT_DIR, "_summary.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, ensure_ascii=False, indent=1)
    print(
        f"summary: {len(symbols)} symbols, {len(complete)} complete, "
        f"{len(without_volumes)} without volumes, {len(failed)} failed, "
        f"{len(spans_with_symbols)} with non-trading spans"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
