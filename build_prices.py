#!/usr/bin/env python3
"""Fetch daily closes for the listed EGX symbols and write prices.json.
No personal data: the symbol list is the public market list.

بوابة الجلسة: الملف ما بيتكتبش غير لما كل الأسهم تكون من نفس يوم التداول،
والمؤشر (EGX30) يكون إغلاقه من نفس اليوم ده. الأسهم المتفرقة على أكتر من يوم،
أو أسهم من يوم والمؤشر من يوم تاني، معناها إن المصدر لسه ما نزّلش الجلسة —
فبنطلع من غير ما نكتب، والـ run بيفشل عشان الحالة تبان بدل ما تعدي بصمت.

الخروج بكود ١ معناه "لسه مفيش جلسة متسقة" مش "الكود بايظ"، وبيبان في
Actions عشان الجلسة اللي ما نزلتش تتعرف في نفس يومها.
"""
import json
import sys
import urllib.request
import urllib.parse
import datetime
import pathlib
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent
UA = "Mozilla/5.0 (portfolio page)"
INDEX_SYMBOL = "^CASE30"


def chart(sym, rng="5d"):
    u = ("https://query1.finance.yahoo.com/v8/finance/chart/"
         + urllib.parse.quote(sym, safe="") + "?interval=1d&range=" + rng)
    r = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)["chart"]["result"][0]


def quote(sym):
    try:
        res = chart(sym)
        ts = res.get("timestamp") or []
        cl = res["indicators"]["quote"][0].get("close") or []
        pts = [(t, c) for t, c in zip(ts, cl) if c is not None]
        if not pts:
            return sym, None
        t, c = pts[-1]
        return sym, {"price": round(float(c), 2),
                     "date": datetime.datetime.utcfromtimestamp(t).date().isoformat()}
    except Exception:
        return sym, None


def index_session():
    """تاريخ إغلاق المؤشر من نفس المصدر، أو None لو ما قدرناش نقراه."""
    try:
        res = chart(INDEX_SYMBOL)
        ts = res.get("timestamp") or []
        cl = res["indicators"]["quote"][0].get("close") or []
        pts = [(t, c) for t, c in zip(ts, cl) if c is not None]
        if not pts:
            return None
        return datetime.datetime.utcfromtimestamp(pts[-1][0]).date().isoformat()
    except Exception:
        return None


def published_asof():
    p = ROOT / "prices.json"
    if not p.exists():
        return None
    try:
        return (json.loads(p.read_text(encoding="utf-8")) or {}).get("asof")
    except Exception:
        return None


def main():
    syms = json.loads((ROOT / "symbols.json").read_text(encoding="utf-8"))
    prices, missing = {}, []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for sym, got in ex.map(quote, syms):
            if got:
                prices[sym] = got
            else:
                missing.append(sym)

    if not prices:
        print("مفيش ولا سعر رجع من المصدر — مش بنكتب حاجة.")
        sys.exit(1)

    by_date = {}
    for sym, got in prices.items():
        by_date.setdefault(got["date"], []).append(sym)
    dates = sorted(by_date)

    if len(dates) > 1:
        split = " · ".join("%s: %d سهم" % (d, len(by_date[d])) for d in dates)
        print("جلسة مخلوطة — مش بنكتب prices.json: " + split)
        sys.exit(1)

    session = dates[0]
    idx = index_session()
    if idx is None:
        print("مفيش قراءة للمؤشر (%s) — مش بنكتب جلسة %s من غير ما نتأكد إن المؤشر معاها."
              % (INDEX_SYMBOL, session))
        sys.exit(1)
    if idx != session:
        print("الأسهم جلسة %s والمؤشر جلسة %s — الاتنين مش من نفس اليوم، مش بنكتب."
              % (session, idx))
        sys.exit(1)

    prev = published_asof()
    if prev == session:
        print("مفيش جلسة جديدة: %s هو نفس اللي منشور بالفعل (%d سهم)." % (session, len(prices)))
        return
    if prev and session < prev:
        print("الجلسة اللي وصلت (%s) أقدم من المنشور (%s) — مش بنرجع لورا." % (session, prev))
        sys.exit(1)

    out = {"asof": session, "count": len(prices), "prices": prices, "missing": missing}
    (ROOT / "prices.json").write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("prices.json: %s · %d سهم · %d من غير سعر · المؤشر %s"
          % (out["asof"], len(prices), len(missing), idx))


if __name__ == "__main__":
    main()
