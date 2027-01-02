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


def _avg_volume(vols, n, min_bars):
    """متوسط الحجم على آخر n شمعة، من الشموع اللي ليها رقم بس.

    لو عدد الشموع اللي فيها رقم أقل من min_bars، مفيش متوسط: خانة فاضية أصدق
    من صفر، وأصدق من متوسط مبني على ثلاث شموع بيتقال عليه "متوسط ٣٠ يوم".
    """
    window = [float(v) for v in vols[-n:] if v is not None]
    if len(window) < min_bars:
        return None, len(window)
    return int(round(sum(window) / len(window))), len(window)


# رموز ياهو اللي اتقفلت والشركة لسه موجودة برمز تاني (ISIN). الرمز اللي بنعرضه
# بيفضل زي ما هو، اللي بيتغيّر هو اللي بيتطلب من ياهو بس. ORAS اتقفل واتفتح
# تاني على EGS95001C011.CA — نفس الشركة، نفس الـISIN اللي عندنا في names.json.
YAHOO_SYMBOL = {
    "ORAS.CA": "EGS95001C011.CA",
}


def chart(sym, rng="1y"):
    ysym = YAHOO_SYMBOL.get(sym, sym)
    u = ("https://query1.finance.yahoo.com/v8/finance/chart/"
         + urllib.parse.quote(ysym, safe="") + "?interval=1d&range=" + rng)
    r = urllib.request.Request(u, headers={"User-Agent": UA})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)["chart"]["result"][0]


FLAT = {}


def quote(sym):
    """آخر إغلاق، والإغلاق اللي قبله، والحركة والكمية — من نفس النداء الواحد.

    prev من الشمعة اللي قبل الأخيرة في نفس النافذة. لو مفيش شمعة قبلها،
    prev = None و pct = None، ومش بنخترع صفر.

    سلسلة سعرها ما اتغيّرش ولا مرة على مدى سنة مش سلسلة سعر — دي حاجة تانية
    خالص بتتلبس شكل السعر. الرمز اللي زي ده بيتسجّل في FLAT ومش بياخد رقم،
    لأن رقم ثابت معروض كأنه سعر هو أسوأ من خانة فاضية: بيبان طبيعي تمامًا.
    """
    try:
        res = chart(sym)
        ts = res.get("timestamp") or []
        q = res["indicators"]["quote"][0]
        cl = q.get("close") or []
        vol = q.get("volume") or []
        pts = [(t, c, (vol[i] if i < len(vol) else None)) for i, (t, c) in enumerate(zip(ts, cl)) if c is not None]
        if not pts:
            return sym, None
        # شمعة واحدة بس مش «سلسلة ميتة»: دي إغلاق واحد حقيقي ليوم واحد، وليه رقم.
        # المرض هو كذا شمعة بنفس القيمة بالظبط — دي حاجة بتتلبس شكل سعر.
        if len(pts) > 1 and len({round(float(p[1]), 4) for p in pts}) <= 1:
            FLAT[sym] = {
                "reason": "السعر ثابت في كل شموع السنة — مفيش سلسلة سعر",
                "value": round(float(pts[-1][1]), 2),
                "from": datetime.datetime.utcfromtimestamp(pts[0][0]).date().isoformat(),
                "to": datetime.datetime.utcfromtimestamp(pts[-1][0]).date().isoformat(),
                "bars": len(pts),
            }
            return sym, None
        t, c, v = pts[-1]
        price = round(float(c), 2)
        prev = round(float(pts[-2][1]), 2) if len(pts) > 1 else None
        change = round(price - prev, 2) if prev is not None else None
        pct = round((price / prev - 1) * 100, 2) if prev else None
        # آخر يوم السعر فيه اتغيّر فعلًا — عشان الصفحة تقدر تقول للقارئ الرقم ده
        # قديم من امتى، بدل ما تاريخه يبان تاريخ الجلسة اللي النهاردة.
        last_moved = None
        for before, after in zip(pts, pts[1:]):
            if round(float(after[1]), 2) != round(float(before[1]), 2):
                last_moved = datetime.datetime.utcfromtimestamp(after[0]).date().isoformat()
        row = {"price": price, "date": datetime.datetime.utcfromtimestamp(t).date().isoformat()}
        if last_moved:
            row["last_moved"] = last_moved
        if prev is not None:
            row["prev"] = prev
            row["change"] = change
            row["pct"] = pct
        if v is not None:
            row["volume"] = int(v)
        # متوسط الحجم اللي صفحة السهم محتاجاه. نفس الشموع اللي جابت السعر،
        # من غير نداء تاني ومن غير مصدر تاني.
        vols = [p[2] for p in pts]
        avg30, bars30 = _avg_volume(vols, 30, 20)
        avg90, bars90 = _avg_volume(vols, 90, 60)
        if avg30 is not None:
            row["vol_avg_30"] = avg30
            row["vol_bars_30"] = bars30
        if avg90 is not None:
            row["vol_avg_90"] = avg90
            row["vol_bars_90"] = bars90
        return sym, row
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


def report_index(session: str):
    """إغلاق المؤشر من تقرير البورصة للجلسة نفسها — report/<session>.json.

    السبب: index_history.json ملف بيوصله حد بيده، ومفيش حاجة بتكتبه في خط
    البناء. التقرير بيوصل أصلاً للصفوف، وفيه إغلاق المؤشر ونسبته (اتفحص
    حسابه وقت ما اتكتب: index_arithmetic.ok). فبنقرا المؤشر من نفس الملف
    اللي الصفوف جاية منه، بدل ما نعتمد على ملف تاني بيوصل بالطريقة نفسها.

    بيرجع None لو الملف مش موجود أو مفيهوش إغلاق للجلسة دي.
    """
    p = ROOT / "report" / (str(session)[:10] + ".json")
    if not p.exists():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(doc, dict):
        return None
    lvl = doc.get("index_close")
    if not isinstance(lvl, (int, float)):
        return None
    pct = doc.get("index_chg_pct")
    return {"level": round(float(lvl), 2), "pct": pct if isinstance(pct, (int, float)) else None}


def published_asof():
    p = ROOT / "prices.json"
    if not p.exists():
        return None
    try:
        return (json.loads(p.read_text(encoding="utf-8")) or {}).get("asof")
    except Exception:
        return None


REPORT_DIR = ROOT / "report"


def report_rows():
    """صفوف تقرير البورصة لكل جلسة عندنا: {session: {"rows": {symbol: row}}}.

    الصفحة بتقرا الملف ده عشان أي سهم سلسلته في المصدر التاني ميتيمة — سعر ثابت
    طول السنة مش سلسلة — ياخد رقم البورصة نفسه للجلسة، بدل ما ياخد رقم من مصدر
    تاني بتاريخ جديد. مفيش حساب هنا: الملف فيه الصفوف زي ما التقرير طبعها.
    """
    out = {}
    if not REPORT_DIR.is_dir():
        return out
    for path in sorted(REPORT_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        session = str(data.get("session") or path.stem)
        rows = data.get("rows") or {}
        if rows:
            out[session] = {"rows": rows, "source_file_sha256": data.get("source_file_sha256")}
    return out


def report_price(sym, session, reports):
    """رقم السهم من التقرير للجلسة، لو موجود ومتحقَّق ضد الجلسة اللي قبلها.

    الشرط: صف الجلسة موجود، وصف الجلسة السابقة موجود، والنسبة بينهم في حدود
    معقولة (±60%). ده مش تقدير — ده فحص إن الصفين بتوع نفس السهم فعلًا.
    """
    ticker = str(sym).replace(".CA", "")
    if session not in reports:
        return None, "مفيش ملف تقرير للجلسة"
    row = (reports[session]["rows"] or {}).get(ticker)
    if not row or not row.get("close"):
        return None, "التقرير مفيهوش صف للسهم"
    close = float(row["close"])
    prevs = [s for s in sorted(reports) if s < session]
    prev = None
    if prevs:
        prev_row = (reports[prevs[-1]]["rows"] or {}).get(ticker)
        if prev_row and prev_row.get("close"):
            prev = float(prev_row["close"])
    # لو مفيش ملف تقرير لجلسة أقدم في المستودع، بنقارن بالإغلاق السابق اللي
    # الصف نفسه بيحمله — وهو من نفس تقرير البورصة، مش رقم مكتوب بإيد. نفس
    # الفحص بالظبط (لازم يكون فيه إغلاق سابق، والمسافة أقل من ٦٠٪)، عشان
    # السطر يفضل متحقَّق ضده حاجة، مش مقبول على الثقة.
    if prev is None and row.get("prev"):
        prev = float(row["prev"])
    if prev is None:
        return None, "مفيش إغلاق سابق للمقارنة (لا جلسة تقرير أقدم ولا prev في الصف)"
    if prev <= 0 or abs(close / prev - 1) > 0.60:
        return None, "الصف مش متسق مع الجلسة السابقة"
    return {"price": round(close, 2), "prev": round(prev, 2),
            "change": round(close - prev, 2),
            "pct": round((close / prev - 1) * 100, 2),
            "date": session, "source": "exchange_report"}, ""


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
    # الجلسة اللي بنبنيها مش بالضرورة جلسة المصدر التاني: التقرير الرسمي ممكن
    # يكون فيه جلسة أحدث من آخر شمعة عند المصدر. بناخد الأحدث من الاتنين،
    # وبعدها كل سهم بياخد شمعته بس لو تاريخها هو تاريخ الجلسة دي.
    reports = report_rows()
    report_sessions = sorted(d for d in reports if d)
    candidates_days = ([covered[-1]] if covered else []) + report_sessions
    if not candidates_days:
        print("مفيش جلسة مغطّية ولا ملف تقرير — مش بنكتب prices.json: " + split)
        sys.exit(1)
    session = max(candidates_days)
    if not covered:
        print("مفيش جلسة مغطّية من المصدر التاني؛ بنبني %s من التقرير: %s" % (session, split))
    session_rows = {s: prices[s] for s in by_date.get(session, [])}
    later = {s: prices[s]["date"] for s, v in prices.items() if v["date"] > session}

    # سهم سلسلته في المصدر التاني ميتيمة (سعر ثابت طول السنة) بياخد رقمه من
    # تقرير البورصة للجلسة نفسها، لو الصف موجود ومتحقَّق ضد الجلسة اللي قبلها.
    # اللي مفيش له صف بيفضل في unavailable بسببه الحقيقي. وبنطبع العدد، عشان
    # يبقى واضح كل يوم قد إيه من الأرقام دي مصدرها البورصة مش المصدر التاني.
    from_report = []
    # المصدر التاني بيفوز بس لما يكون عنده شمعة بتاريخ الجلسة اللي بنبنيها.
    # شمعة من يوم أقدم مش «عندنا سعر» — دي رقم جلسة تانية، وتقرير البورصة
    # للجلسة دي أدق منها. فالتقرير بيدخل على أي سهم شمعته أقدم من الجلسة،
    # بنفس الفحصين اللي في report_price: جلسة تقرير سابقة، ومسافة أقل من ٦٠٪.
    stale = [s for s, v in prices.items() if str(v.get("date")) < session]
    candidates = list(FLAT) + [s for s in stale if s not in FLAT]
    for sym in candidates:
        got, why_not = report_price(sym, session, reports)
        if got:
            session_rows[sym] = got
            if sym in FLAT:
                del FLAT[sym]
            from_report.append(sym)
        elif sym in FLAT:
            FLAT[sym]["report_fallback"] = why_not

    # شرط النشر: إغلاق المؤشر بتاع الجلسة دي بالذات، من ملف في المستودع.
    # مش قراءة لحظية، ومش إغلاق يوم تاني مدموج على الجلسة.
    # المصدر الأول: تقرير البورصة للجلسة نفسها (بيوصل مع الصفوف أصلاً).
    # المصدر التاني: index_history.json، لو التقرير مش موجود.
    rep = report_index(session)
    bars, why = index_bars()
    if rep is None and session not in bars:
        have = " · ".join(sorted(bars)[-5:]) if bars else "مفيش"
        print("مفيش إغلاق مؤشر لجلسة %s — لا في report/%s.json ولا في index_history.json (%s). عندنا: %s. مش بنكتب."
              % (session, session, why or "الملف مفيهوش اليوم ده", have))
        sys.exit(1)
    if rep is not None:
        # المستوى والنسبة من التقرير نفسه — أرقام منشورة، مش محسوبة هنا.
        index_close = {"symbol": INDEX_SYMBOL, "date": session, "level": rep["level"],
                       "source": "exchange_report", "from": "report/%s.json" % session}
        if rep["pct"] is not None:
            index_close["pct"] = round(float(rep["pct"]), 2)
        # اللي قبله: من index_history.json لو فيه الجلسة اللي قبله. مابنستنتجوش
        # من نسبة مقرّبة: 0.58% مش كفاية نطلع منها إغلاق اليوم اللي فات بالقرش،
        # والفرق هنا 2.17 نقطة. مفيش رقم نطلعه بالتقريب.
        prev_days = [d for d in bars if d < session]
        if prev_days:
            prev_day = max(prev_days)
            idx_prev = bars[prev_day]
            index_close["prev"] = idx_prev
            index_close["change"] = round(rep["level"] - idx_prev, 2)
            index_close["prev_date"] = prev_day
        print("المؤشر: %s من تقرير البورصة (report/%s.json)%s"
              % (rep["level"], session, "" if prev_days else " — من غير إغلاق اليوم اللي قبله، فمفيش تغيّر منشور"))
    else:
        # حركة المؤشر للجلسة نفسها اللي الأسهم منها: المستوى من index_history.json،
        # واللي قبله من آخر جلسة قبله في نفس الملف. مفيش رقم من مصدر تاني.
        prev_days = [d for d in bars if d < session]
        prev_day = max(prev_days) if prev_days else None
        idx_prev = bars[prev_day] if prev_day else None
        index_close = {"symbol": INDEX_SYMBOL, "date": session, "level": bars[session]}
        if idx_prev:
            index_close["prev"] = idx_prev
            index_close["change"] = round(bars[session] - idx_prev, 2)
            index_close["pct"] = round((bars[session] / idx_prev - 1) * 100, 2)
            index_close["prev_date"] = prev_day
        print("المؤشر: %s من index_history.json" % bars[session])

    prev = published_asof()
    if "--force" not in sys.argv[1:]:
        # بوابة «مفيش جديد»: البناء اللي معملش حاجة لازم يبان إنه معملش حاجة.
        # قبل كده كان بيطبع سطر وبيخرج بصفر، فشغلتين ورا بعض على ٢٩ ديسمبر
        # طلعوا أخضر ومكتوبوش حاجة، والجلسة كانت ناقصة من غير ما حد يشوف.
        if prev and session < prev:
            print("::error::الجلسة اللي وصلت (%s) أقدم من المنشور (%s) — مش بنرجع لورا." % (session, prev))
            sys.exit(2)
        if prev == session:
            today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).weekday()
            weekend = today in (4, 5)  # الجمعة والسبت: البورصة مقفولة
            msg = ("مفيش جلسة أحدث من المنشور: المصدر رجّع %s، والمنشور %s (%d سهم). "
                   "البناء ده معملش حاجة." % (session, prev, len(session_rows)))
            if weekend:
                print("::warning::" + msg + " النهاردة ويكند — ده متوقع.")
                return
            print("::error::" + msg + " النهاردة يوم تداول، فالجلسة ناقصة.")
            sys.exit(2)

    out = {
        "schema": 2,
        "asof": session,
        "count": len(session_rows),
        "from_exchange_report": sorted(from_report),
        "prices": session_rows,
        "missing": missing,
        "unavailable": FLAT,
        "excluded_count": len(later),
        "not_in_session": later,
    }
    if index_close:
        out["index_close"] = index_close
    (ROOT / "prices.json").write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if FLAT:
        print("مفيش سعر خالص (%d): %s" % (len(FLAT), " · ".join(sorted(FLAT))))
    print("prices.json: %s · %d سهم · %d من غير سعر · %d سهم برّه الجلسة"
          % (out["asof"], len(session_rows), len(missing), len(later)))
    print("من تقرير البورصة: %d سهم%s"
          % (len(from_report), (" — " + " · ".join(sorted(from_report))) if from_report else " (مفيش)"))
    if later:
        print("اتأجل للتشغيل الجاي (%d سهم ليهم شمعة أحدث): %s"
              % (len(later), " · ".join("%s %s" % (k, v) for k, v in sorted(later.items()))))
    if len(dates) > 1:
        print("توزيع الشموع عند المصدر: " + split)


if __name__ == "__main__":
    main()
