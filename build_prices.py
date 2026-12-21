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


def index_bars():
    """إغلاقات المؤشر اليومية من ملفات المستودع نفسه: index_history.json.

    ملف السوق (market.json) فيه قراءة مؤشر لحظية مش إغلاق جلسة، فمش بنستخدمها
    هنا: قراءة الساعة ١٠ صباحاً مش إغلاق، ومينفعش تتكتب كإنها إغلاق.
    الشكل المقبول: {"2026-12-20": 50302.88, ...} أو {"dates": [...], "closes": [...]}.
    لو الملف مش موجود أو شكله غير معروف، بنرجع فاضي وبنرفض النشر.
    """
    p = ROOT / "index_history.json"
    if not p.exists():
        return {}, "مفيش index_history.json في المستودع — مفيش إغلاق مؤشر نتحقق بيه"
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}, "index_history.json مش مقروء"
    out = {}
    if isinstance(doc, dict) and isinstance(doc.get("dates"), list) and isinstance(doc.get("closes"), list):
        for d, c in zip(doc["dates"], doc["closes"]):
            if c is None:
                continue
            day = str(d)[:10]
            if len(day) == 10:
                out[day] = round(float(c), 2)
    elif isinstance(doc, dict):
        for k, v in doc.items():
            day = str(k)[:10]
            if len(day) == 10 and day[4] == "-" and isinstance(v, (int, float)):
                out[day] = round(float(v), 2)
    if not out:
        return {}, "index_history.json مفيهوش إغلاقات بشكل معروف"
    return out, None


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
    split = " · ".join("%s: %d سهم" % (d, len(by_date[d])) for d in dates)

    # الجلسة اللي ننشرها: أحدث يوم مغطّي 95% من الأسهم اللي رجع لها سعر.
    # اليوم اللي لسه بيتداول بيدخل بسهم أو اتنين، فمش هو الجلسة اللي ننشرها،
    # وبنحتفظ بيه للتشغيل اللي بعده بدل ما نخلط جلسة كاملة بيوم نصّه.
    priced = len(prices)
    covered = [d for d in dates if len(by_date[d]) >= 0.95 * priced]
    if not covered:
        print("مفيش جلسة مغطّية — مش بنكتب prices.json: " + split)
        sys.exit(1)
    session = covered[-1]
    session_rows = {s: prices[s] for s in by_date[session]}
    later = {s: prices[s]["date"] for s, v in prices.items() if v["date"] > session}

    # شرط النشر: إغلاق المؤشر بتاع الجلسة دي بالذات، من ملف في المستودع.
    # مش قراءة لحظية، ومش إغلاق يوم تاني مدموج على الجلسة.
    bars, why = index_bars()
    if session not in bars:
        have = " · ".join(sorted(bars)[-5:]) if bars else "مفيش"
        print("مفيش إغلاق مؤشر لجلسة %s (%s). عندنا: %s. مش بنكتب."
              % (session, why or "الملف مفيهوش اليوم ده", have))
        sys.exit(1)
    index_close = {"symbol": INDEX_SYMBOL, "date": session, "level": bars[session]}

    prev = published_asof()
    if prev == session:
        print("مفيش جلسة جديدة: %s هو نفس اللي منشور بالفعل (%d سهم)." % (session, len(session_rows)))
        return
    if prev and session < prev:
        print("الجلسة اللي وصلت (%s) أقدم من المنشور (%s) — مش بنرجع لورا." % (session, prev))
        sys.exit(1)

    out = {
        "asof": session,
        "count": len(session_rows),
        "prices": session_rows,
        "missing": missing,
        "excluded_count": len(later),
        "not_in_session": later,
    }
    if index_close:
        out["index_close"] = index_close
    (ROOT / "prices.json").write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("prices.json: %s · %d سهم · %d من غير سعر · %d سهم برّه الجلسة"
          % (out["asof"], len(session_rows), len(missing), len(later)))
    if later:
        print("اتأجل للتشغيل الجاي (%d سهم ليهم شمعة أحدث): %s"
              % (len(later), " · ".join("%s %s" % (k, v) for k, v in sorted(later.items()))))
    if len(dates) > 1:
        print("توزيع الشموع عند المصدر: " + split)


if __name__ == "__main__":
    main()
