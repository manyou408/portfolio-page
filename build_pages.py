import subprocess
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_pages.py — بيبني صفحات الأسهم والقطاعات ثابتة (HTML فيه الأرقام نفسها).

القاعدة اللي الملف ده مبني عليها: الأرقام بتتكتب في الـHTML وقت البناء، مش بتتجاب
بالجافاسكريبت. لو رقم مش موجود في ملف من ملفات المستودع، مش بيتكتب — مفيش تخمين.

المصادر (كلها من المستودع، ومفيش مصدر بره):
  prices.json        آخر إغلاق لكل سهم + تاريخه + التغيّر
  history.json       إغلاقات يومية طويلة (لحد تاريخه، اللي هو أقدم من prices.json)
  ledger/*.json      قرارات كل جلسة + سعر الجلسة + نتيجة الإشارة. بيغطي الجلسات اللي
                     history.json لسه ماحدّثهاش، فبنكمّل بيه آخر الأيام.
  index_history.json إغلاقات مؤشر EGX30 للمقارنة
  names.json         الاسم العربي والإنجليزي والقطاع والكود الموحد
  signals_public.json كروت الجلسة (فيها الهدف الثاني لما يكون موجود)

الاستخدام:
  python3 build_pages.py --only COMI      # صفحة واحدة
  python3 build_pages.py --all            # كل الأسهم + الفهارس
"""
import json, os, re, sys, html, argparse
from datetime import date, timedelta, datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = "https://manyou408.github.io/portfolio-page/"

SECTOR_SLUG = {
    "بنوك": "banks",
    "أغذية و مشروبات و تبغ": "food",
    "عقارات": "realestate",
    "خدمات مالية غير مصرفية": "financial-services",
    "رعاية صحية و ادوية": "healthcare",
    "موارد أساسية": "basic-resources",
    "سياحة وترفيه": "tourism",
    "مواد البناء": "building-materials",
    "منسوجات و سلع معمرة": "textiles",
    "مقاولات و إنشاءات هندسية": "construction",
    "خدمات و منتجات صناعية وسيارات": "industrial",
    "اتصالات و اعلام و تكنولوجيا المعلومات": "telecom",
    "تجارة و موزعون": "trading",
    "خدمات تعليمية": "education",
    "خدمات النقل والشحن": "transport",
    "ورق ومواد تعبئة و تغليف": "paper",
    "طاقة وخدمات مساندة": "energy",
    "مرافق": "utilities",
    "Process Industries": "process-industries",
    "Distribution Services": "distribution",
    "Producer Manufacturing": "producer-manufacturing",
    "Finance": "finance",
    "Technology Services": "technology",
    "Industrial Services": "industrial-services",
    "Health Technology": "health-tech",
    "Communications": "telecom",
    "Non-Energy Minerals": "minerals",
}

def sector_groups(names):
    """القطاعات مجمّعة بالـslug، مش بالاسم.

    أكتر من اسم قطاع ممكن يشاور على نفس الصفحة: «اتصالات و اعلام و تكنولوجيا
    المعلومات» و«Communications» الاتنين بيتحولوا لـtelecom. قبل كده اللوب كان
    بيكتب صفحة أول اسم ويتخطى التاني، فسبعة أسهم حقيقية (ETEL وEFIH وEGSA
    وFWRY وMPRC وOIH وRACC) مكانش لهم صفحة قطاع خالص. دلوقتي الصفحة الواحدة
    بتجمع أعضاء كل الأسماء اللي بتشاور عليها.
    """
    groups = {}
    for sym, nm in (names or {}).items():
        sec = (nm or {}).get("sector")
        if not sec:
            continue
        groups.setdefault(SECTOR_SLUG.get(sec, "other"), set()).add(sec)
    return {slug: sorted(labels) for slug, labels in groups.items()}


def sector_display(labels):
    """اسم القطاع اللي يظهر للقارئ: العربي لو موجود، وإلا الأول."""
    labels = list(labels or [])
    for lab in labels:
        if any("\u0600" <= ch <= "\u06ff" for ch in lab):
            return lab
    return labels[0] if labels else ""


SECTOR_AR = {
    "Process Industries": "صناعات تحويلية",
    "Distribution Services": "خدمات توزيع",
    "Producer Manufacturing": "تصنيع",
    "Finance": "تمويل",
    "Technology Services": "خدمات تكنولوجيا",
    "Industrial Services": "خدمات صناعية",
    "Health Technology": "تكنولوجيا صحية",
    "Communications": "اتصالات",
    "Non-Energy Minerals": "معادن",
}

AR_MONTH = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
            "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def load(name):
    p = os.path.join(ROOT, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def n2(v):
    """رقم بمنزلتين، بفاصلة آلاف زي باقي الموقع."""
    return f"{v:,.2f}"


def n0(v):
    return f"{v:,.0f}"


def arrow(p):
    return "▲" if p > 0 else ("▼" if p < 0 else "＝")


def pct(v, sign=True):
    if v is None:
        return "—"
    s = f"{abs(v):,.2f}%"
    if not sign:
        return s
    return ("+" if v > 0 else ("-" if v < 0 else "")) + s


def ar_date(iso):
    """2026-12-28 ← 28 ديسمبر 2026"""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(iso or ""))
    if not m:
        return str(iso or "")
    return f"{int(m.group(3))} {AR_MONTH[int(m.group(2)) - 1]} {m.group(1)}"


def display_name(ar, fallback=""):
    """اسم للعرض: من غير الأقواس و«-مصر» الزيادة. الاسم الرسمي بيفضل في الصفحة.
    لو مفيش اسم عربي في الملف، بنستخدم الإنجليزي زي ما هو — مش بنخترع اسم."""
    raw = str(ar or "").strip() or str(fallback or "").strip()
    # القوس اللي جوه اسم الشركة غالبًا هو الاسم اللي الناس بتعرفها بيه: (نايل سات)،
    # (فوديكو)، (سبينالكس). كان بيتشال، فالاسم التجاري ماكانش بيوصل للعنوان خالص.
    # بنسيب القوس، وبنشيل بس اللاحقة الإدارية «- مصر».
    s = re.sub(r"\s*-\s*مصر\s*", " ", raw)
    s = re.sub(r"\s{2,}", " ", s).strip(" -،.")
    return s or raw


CURRENCY = {"FAITA.CA": "USD"}
CURRENCY_WORD = {"EGP": "جنيه", "USD": "دولار"}


def currency_of(sym):
    """عملة السهم. الافتراضي جنيه، والاستثناءات مكتوبة هنا صريحة."""
    return CURRENCY.get(str(sym), "EGP")


def currency_word(sym):
    return CURRENCY_WORD.get(currency_of(sym), "جنيه")


def sector_label(sec):
    """القطاع بالعربي: الأسماء اللي جاية إنجليزي من المصدر بتتترجم للعرض بس."""
    return SECTOR_AR.get(sec, sec)


def plural(n, one, two, few, many):
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return few.format(n=n)
    return many.format(n=n)


class Data:
    def __init__(self):
        self.prices = load("prices.json") or {}
        self.hist = load("history.json") or {}
        self.names = (load("names.json") or {}).get("names", {})
        self.idx = load("index_history.json") or {}
        self.signals_public = load("signals_public.json") or {}
        self.learn = load("learn.json") or {}
        self.track = load("track.json") or {}
        self.ledger_sessions, self.ledger_signals = self._ledgers()
        self.card_targets = {}
        self.card_levels = {}
        for c in (self.signals_public.get("cards") or []):
            if c.get("symbol"):
                if c.get("target2"):
                    self.card_targets[c["symbol"]] = c["target2"]
                self.card_levels[c["symbol"]] = c

    def _ledgers(self):
        """كل جلسة: بنقرا نسخة التصحيح لو موجودة، زي ما صفحة السجل بتعمل."""
        led = os.path.join(ROOT, "ledger")
        if not os.path.isdir(led):
            return {}, []
        best = {}
        for fn in os.listdir(led):
            m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:\.c(\d+))?\.json$", fn)
            if not m:
                continue
            sess, corr = m.group(1), int(m.group(2) or 0)
            if sess not in best or corr > best[sess][0]:
                best[sess] = (corr, fn)
        sessions, allsig = {}, []
        for sess in sorted(best):
            doc = load(os.path.join("ledger", best[sess][1])) or {}
            rows = doc.get("signals") or []
            sessions[sess] = rows
            allsig.extend(rows)
        return sessions, allsig

    # ---------- السلسلة الزمنية ----------
    def long_history(self, sym):
        """إغلاقات السهم من أطول مصدر عندنا: ملف السهم لو نزل، وإلا history.json.
        بيرجع ([(date, close)], source) — والمصدر بيتكتب على الصفحة عشان القارئ يعرف."""
        tick = str((self.names.get(sym) or {}).get("ticker") or sym.replace(".CA", ""))
        for cand in (os.path.join(ROOT, "history", f"{tick}.json"),
                     os.path.join(ROOT, "history", f"{sym}.json")):
            if not os.path.exists(cand):
                continue
            try:
                raw = load(os.path.relpath(cand, ROOT))
            except Exception:
                continue
            dates = raw.get("dates") or raw.get("date") or []
            closes = raw.get("closes") or raw.get("close") or raw.get("prices") or []
            vols = raw.get("volumes") or raw.get("volume") or []
            pairs = []
            if isinstance(dates, list) and isinstance(closes, list):
                for d, c in zip(dates, closes):
                    if isinstance(c, (int, float)) and c > 0:
                        pairs.append((str(d)[:10], float(c)))
            elif isinstance(raw, list):
                for row in raw:
                    if isinstance(row, (list, tuple)) and len(row) >= 2 and isinstance(row[1], (int, float)) and row[1] > 0:
                        pairs.append((str(row[0])[:10], float(row[1])))
            if len(pairs) >= 30:
                vol_map = {}
                if isinstance(vols, list) and len(vols) == len(dates):
                    for d, v in zip(dates, vols):
                        if isinstance(v, (int, float)) and v > 0:
                            vol_map[str(d)[:10]] = float(v)
                self._volumes_cache = getattr(self, "_volumes_cache", {})
                self._volumes_cache[sym] = vol_map
                # الفترات اللي مفيش فيها تداول بتيجي من الملف نفسه (non_trading_spans)
                # بتعريف مكتوب جنبها. مفيش حساب هنا: الملف هو التعريف.
                spans = []
                for s in (raw.get("non_trading_spans") or []):
                    if isinstance(s, dict) and s.get("start") and s.get("end"):
                        spans.append((str(s["start"])[:10], str(s["end"])[:10], int(s.get("sessions") or 0)))
                self._spans_cache = getattr(self, "_spans_cache", {})
                self._spans_cache[sym] = spans
                self._rule_cache = getattr(self, "_rule_cache", {})
                self._rule_cache[sym] = str(raw.get("non_trading_rule") or "")
                return sorted(dict(pairs).items()), os.path.relpath(cand, ROOT)
        dates = self.hist.get("dates") or []
        closes = (self.hist.get("symbols") or {}).get(sym) or []
        pairs = [(str(d)[:10], float(c)) for d, c in zip(dates, closes)
                 if isinstance(c, (int, float)) and c > 0]
        return sorted(dict(pairs).items()), "history.json"

    def series(self, sym):
        """[(date, close)] من history.json + أسعار الجلسات من السجل، مرتبة، بلا تكرار."""
        out = {}
        dates = self.hist.get("dates") or []
        closes = (self.hist.get("symbols") or {}).get(sym) or []
        for d, c in zip(dates, closes):
            if isinstance(c, (int, float)) and c > 0:
                out[str(d)[:10]] = float(c)
        for sess, rows in self.ledger_sessions.items():
            hit = None
            for r in rows:
                if r.get("symbol") != sym:
                    continue
                if str(r.get("session") or "")[:10] == sess[:10]:
                    hit = r          # صف الجلسة دي بالذات
                    break
                hit = hit or r       # احتياطي: آخر صف للسهم في الملف
            if hit:
                p = hit.get("price")
                if isinstance(p, (int, float)) and p > 0:
                    out[str(hit.get("session") or sess)[:10]] = float(p)
        # إغلاق prices.json هو أحدث رقم عندنا دايمًا: ملف بيتكتب مع كل تحديث أسعار.
        # بنضيفه للسلسلة (ونغلبه لو نفس التاريخ) عشان الشارت والتحليل والسعر المعلن
        # ما يختلفوش على نفس الشاشة. لو الملف وقف عن التحديث، السلسلة بتقف عنده،
        # والسعر المعلن بيقف معاها — مفيش رقمين متضادين في أي حالة.
        pr = (self.prices.get("prices") or {}).get(sym) or {}
        pv, pd = pr.get("price"), str(pr.get("date") or self.prices.get("asof") or "")[:10]
        if isinstance(pv, (int, float)) and pv > 0 and pd:
            out[pd] = float(pv)
        return sorted(out.items())

    def index_series(self):
        d = self.idx.get("dates") or []
        c = self.idx.get("closes") or []
        return [(str(a)[:10], float(b)) for a, b in zip(d, c) if b]

    def price_block(self, sym):
        p = (self.prices.get("prices") or {}).get(sym)
        if not p:
            return None
        return p

    def signals_for(self, sym):
        """إشارات السهم مرة واحدة لكل إشارة: كل ملف سجل فيه الأرشيف كله،
        فبناخد نسخة آخر جلسة — هي اللي فيها النتيجة المحدّثة."""
        by_id = {}
        for r in self.ledger_signals:
            if r.get("symbol") != sym:
                continue
            k = r.get("id") or f'{r.get("session")}-{sym}'
            prev = by_id.get(k)
            if prev is None or str(r.get("built_at") or "") >= str(prev.get("built_at") or ""):
                by_id[k] = r
        rows = list(by_id.values())
        rows.sort(key=lambda r: str(r.get("session") or ""))
        return rows


def _gap_days(d1, d2):
    """فرق الأيام بين تاريخين نصّيين YYYY-MM-DD."""
    try:
        import datetime as _dt
        a = _dt.date.fromisoformat(str(d1)[:10]); b = _dt.date.fromisoformat(str(d2)[:10])
        return (b - a).days
    except Exception:
        return 0


def value_at_or_before(series, iso):
    """آخر إغلاق في يوم أو قبل اليوم المطلوب."""
    hit = None
    for d, c in series:
        if d <= iso:
            hit = (d, c)
        else:
            break
    return hit


def window_stats(series, sessions=245):
    if not series:
        return None
    last_d, last_c = series[-1]
    cutoff = (date.fromisoformat(last_d) - timedelta(days=365)).isoformat()
    win = [(d, c) for d, c in series if d >= cutoff]
    if not win:
        win = series[-sessions:]
    hi = max(win, key=lambda x: x[1])
    lo = min(win, key=lambda x: x[1])
    return {"last_date": last_d, "last": last_c, "hi": hi, "lo": lo, "win": win}


def ret_pct(series, days):
    if not series:
        return None
    last_d, last_c = series[-1]
    target = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    base = value_at_or_before(series, target)
    if not base or base[1] <= 0:
        return None
    return (last_c / base[1] - 1) * 100


def index_ret_pct(idx_series, end_iso, days):
    if not idx_series:
        return None
    upto = [(d, c) for d, c in idx_series if d <= end_iso]
    if not upto:
        return None
    last_d, last_c = upto[-1]
    target = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    base = value_at_or_before(upto, target)
    if not base or base[1] <= 0:
        return None
    return (last_c / base[1] - 1) * 100



def _cal_index(D):
    """تقويم الجلسات اللي عندنا: تواريخ إغلاقات المؤشر، مرتبة."""
    dates = [str(d)[:10] for d in ((D.idx or {}).get("dates") or [])]
    return sorted(set(dates))


def split_segments(series, calendar, max_gap_days=7):
    """بيقسّم السلسلة لخطوط متصلة. الخط بيتقطع لو:
       - بين نقطتين جلسة موجودة في تقويمنا والسهم مالوش فيها إغلاق (فجوة حقيقية)، أو
       - الفرق بين تاريخين أكبر من max_gap_days (السلسلة نفسها فيها وقفة).
       القاعدة: خط مستقيم بيعبر شهر ناقص بيقول إن السهم ما اتحركش، وده كذب."""
    if not series:
        return [], 0
    cal = set(calendar or [])
    cal_sorted = sorted(cal)
    pos = {d: i for i, d in enumerate(cal_sorted)}
    segs, cur, missing = [], [series[0]], 0
    for (d0, c0), (d1, c1) in zip(series, series[1:]):
        brk = _gap_days(d0, d1) > max_gap_days
        if not brk and d0 in pos and d1 in pos:
            between = pos[d1] - pos[d0] - 1
            if between > 0:
                brk = True
                missing += between
        if brk:
            segs.append(cur)
            cur = [(d1, c1)]
        else:
            cur.append((d1, c1))
    segs.append(cur)
    return [s for s in segs if s], missing



def cmp_cells(rel):
    """خلايا المقارنة: السهم، المؤشر، والفرق — كل واحد بلونه وإشارته. لو مش ممكن نحسبها، شرطة."""
    if not rel:
        return '<td class="num">—</td><td class="num">—</td><td class="num">—</td>'
    def cell(v):
        cls = "up" if v > 0 else ("down" if v < 0 else "")
        return f'<td class="num {cls}">{arrow(v)} {pct(v)}</td>'
    return cell(rel["stock"]) + cell(rel["index"]) + cell(rel["diff"])


def px(v):
    """سعر بخانتين عشريتين، وثلاث تحت الجنيه — عشان المعادلة المطبوعة تتوصل للنتيجة."""
    if v is None:
        return "—"
    return n2(v) if abs(v) >= 1 else f"{v:.3f}"


def period_window(series, days):
    """نافذة بالتقويم: من الجلسة اللي عند أو قبل (آخر جلسة − days) لآخر جلسة.
    دي النافذة الوحيدة على الصفحة: الجدول والشارت الاتنين بيقروا منها، فالتاريخ
    اللي الجدول بيطبعه هو نفسه اللي الشارت بيبدأ منه."""
    if not series:
        return None
    rows = [(str(d)[:10], c) for d, c in series]
    last_d, last_c = rows[-1]
    try:
        target = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    except ValueError:
        return None
    base = value_at_or_before(rows, target)
    if not base or base[1] <= 0:
        return None
    return {"from": base[0], "to": last_d, "base": base[1], "last": last_c,
            "ret": (last_c / base[1] - 1) * 100}


def period_row(series, index_series, days):
    """صف الجدول: نفس النافذة للسهم والمؤشر، وبيطلع تاريخ البداية مع الأرقام."""
    w = period_window(series, days)
    if not w:
        return None
    iw = period_window(index_series, days)
    if not iw:
        return None
    return {"from": w["from"], "to": w["to"], "stock": w["ret"], "index": iw["ret"],
            "diff": w["ret"] - iw["ret"]}


def moving_average(series, window):
    """متوسط متحرك بسيط: (date, avg) — بيبدأ لما يكتمل عدد الجلسات."""
    out = []
    vals = [c for _, c in series]
    run = 0.0
    for i, (d, c) in enumerate(series):
        run += c
        if i >= window:
            run -= vals[i - window]
        if i >= window - 1:
            out.append((d, run / window))
    return out


def align_pair(series, other):
    """أقرب قيمة لكل تاريخ في السلسلة الأولى من السلسلة التانية (بالجلسات المشتركة)."""
    m = {d: c for d, c in other}
    common = [(d, c, m[d]) for d, c in series if d in m]
    return common


def rel_performance(series, index_series, sessions):
    """أداء السهم مقابل المؤشر على نفس النافذة، ومن نفس الجلسات المشتركة."""
    if len(series) < 2 or not index_series:
        return None
    tail = series[-(sessions + 1):] if sessions else series
    common = align_pair(tail, index_series)
    if len(common) < 2:
        return None
    d0, s0, i0 = common[0]
    d1, s1, i1 = common[-1]
    if not (s0 and i0):
        return None
    stock_ret = (s1 / s0 - 1) * 100
    index_ret = (i1 / i0 - 1) * 100
    return {"from": d0, "to": d1, "sessions": len(common),
            "stock": stock_ret, "index": index_ret, "diff": stock_ret - index_ret}


def svg_chart(series, w=360, h=140, sessions=None, label="", segments=None, overlays=None, volumes=None, nontraded=None, cur="جنيه", no_numbers=False):
    """شارت SVG ثابت: بيتكتب في الـHTML، مش بيترسم بالجافاسكريبت.
    لو المقاطع اتقطعت (فجوة في البيانات) كل مقطع بيتعرض لوحده، فمفيش خط بيعبر شهر ناقص."""
    if segments is None:
        pts = series[-sessions:] if sessions else list(series)
        segments = [pts] if pts else []
    segments = [s for s in segments if s]
    flat = [p for seg in segments for p in seg]
    if len(flat) < 2:
        return ""
    vals = [c for _, c in flat]
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        hi = lo + 1
    pad_l, pad_r, pad_t, pad_b = 6, 6, 10, 20
    iw, ih = w - pad_l - pad_r, h - pad_t - pad_b
    n = len(flat) - 1
    pos = {p: i for i, p in enumerate(flat)}
    x_of = lambda p: pad_l + iw * pos[p] / n
    y_of = lambda c: pad_t + ih * (1 - (c - lo) / (hi - lo))
    up = vals[-1] >= vals[0]
    col = "#0a7d32" if up else "#c0261f"
    polylines = []
    for seg in segments:
        pts_s = " ".join(f"{x_of(p):.1f},{y_of(p[1]):.1f}" for p in seg)
        polylines.append(f'<polyline points="{pts_s}" fill="none" stroke="{col}" stroke-width="2" '
                         f'stroke-linejoin="round" stroke-linecap="round"/>')
    first_d, last_d = flat[0][0], flat[-1][0]
    if no_numbers:
        aria = (f"شارت سعر {label} من {ar_date(first_d)} لـ {ar_date(last_d)} — "
                f"لا يوجد سعر منشور لهذا السهم")
    else:
        aria = f"شارت سعر {label} من {ar_date(first_d)} لـ {ar_date(last_d)}، من {n2(lo)} لـ {n2(hi)} {cur}"
    last_y = y_of(flat[-1][1])
    mid_y = pad_t + ih / 2
    # فترات مفيش فيها تداول: بتيجي من ملف السهم (non_trading_spans) بتعريفها المكتوب جنبها.
    # الخط بيفضل متواصل (الفجوة نفسها هي المعلومة)، والفترة بتتظلل ويتكتب عليها مرة واحدة.
    flat_svg = []
    for _d0, _d1, _ns in (nontraded or []):
        sel = [k for k, (d, _) in enumerate(flat) if _d0 <= d <= _d1]
        if not sel:
            continue
        x0, x1 = x_of(flat[sel[0]]), x_of(flat[sel[-1]])
        if x1 - x0 < 1.5:
            x1 = x0 + 1.5
        flat_svg.append(f'<rect x="{x0:.1f}" y="{pad_t:.1f}" width="{x1-x0:.1f}" height="{ih:.1f}" fill="#e8e0d0" opacity="0.55"/>')
        if x1 - x0 >= 54:
            flat_svg.append(f'<text class="ax" x="{(x0+x1)/2:.1f}" y="{pad_t + 12:.1f}" text-anchor="middle">مفيش تداول</text>')
    volume_svg = ""
    VH, VGAP = 40, 8          # شريط الحجم تحت السعر، مش فوقه
    total_h = h + (VH + VGAP if volumes else 0)
    if volumes:
        # شريط الحجم. لو الجلسات أكتر من اللي يتقري على الشاشة، بنجمع كل مجموعة جلسات
        # في عمود واحد بجمع أحجامها — عمود أرفع من نص بكسل بيبقى نقطة مش معلومة.
        MAXBARS = 160
        buckets = []
        step = max(1, len(flat) // MAXBARS)
        for i in range(0, len(flat), step):
            chunk = flat[i:i + step]
            total = sum(volumes.get(p[0], 0) or 0 for p in chunk)
            if total > 0:
                buckets.append((x_of(chunk[0]), x_of(chunk[-1]), total))
        vmax = max((b[2] for b in buckets), default=0)
        if vmax > 0:
            base = pad_t + ih + VGAP + VH     # قاع شريط الحجم
            bars = [f'<line x1="{pad_l}" y1="{base:.1f}" x2="{pad_l+iw}" y2="{base:.1f}" stroke="#e2dbcd" stroke-width="1"/>']
            for x0, x1, total in buckets:
                bh = max(0.8, (total / vmax) * VH)
                bw = max(1.0, x1 - x0)          # مش w — w دي عرض الشارت نفسه
                bars.append(f'<rect x="{x0:.1f}" y="{base - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{col}" opacity="0.38"/>')
            volume_svg = "".join(bars)
    overlay_svg = []
    pos_all = {d: i for i, (d, _) in enumerate(flat)}
    for o in (overlays or []):
        pts = [(pos_all[d], c) for d, c in o["points"] if d in pos_all]
        if len(pts) < 2:
            continue
        s = " ".join(f"{pad_l + iw * i / n:.1f},{y_of(c):.1f}" for i, c in pts)
        overlay_svg.append(f'<polyline points="{s}" fill="none" stroke="{o["colour"]}" stroke-width="1.5" '
                           f'stroke-linejoin="round" stroke-linecap="round" opacity="0.9"/>')
    return (
        f'<svg class="chart" viewBox="0 0 {w} {total_h}" width="100%" height="{total_h}" role="img" '
        f'aria-label="{esc(aria)}" preserveAspectRatio="none">'
        + "".join(flat_svg) +
        f'<line x1="{pad_l}" y1="{mid_y:.1f}" x2="{pad_l+iw}" y2="{mid_y:.1f}" stroke="#e2dbcd" stroke-width="1"/>'
        + "".join(polylines) +
        f'<line x1="{pad_l}" y1="{last_y:.1f}" x2="{pad_l+iw}" y2="{last_y:.1f}" '
        f'stroke="{col}" stroke-width="1" stroke-dasharray="3 3" opacity="0.7"/>'
        f'<circle cx="{x_of(flat[-1]):.1f}" cy="{last_y:.1f}" r="3.4" fill="{col}"/>'
        + "".join(overlay_svg) + volume_svg +
        f"</svg>"
    )



# ---------- صور المشاركة (Open Graph) ----------
SHARE_W, SHARE_H = 1200, 630
BG = (15, 18, 22)
INK = (232, 237, 243)
MUTED = (147, 161, 177)
GOOD = (62, 207, 142)
BAD = (255, 107, 107)


def _font(size, bold=False):
    from PIL import ImageFont
    name = "IBMPlexSansArabic-Bold.ttf" if bold else "IBMPlexSansArabic-Regular.ttf"
    return ImageFont.truetype(os.path.join(ROOT, "fonts", name), size)


# تاريخ إصدار القالب — بيتزود بالإيد لما الشكل أو القالب يتغيّر، وعمره ما بيتغيّر
# مع بناء بيانات عادي. الـlastmod لكل صفحة = الأحدث من (تاريخ محتواها) و(التاريخ ده)،
# فالريديزاين بيبعت إشارة واحدة لكل الموقع، وبناء البيانات اليومي مابيكدبش على جوجل.
TEMPLATE_DATE = "2026-12-30"


EN_BRAND = "Radar El Borsa"   # الاسم الإنجليزي للبراند. مش "EGX Radar" — ده اسم حد تاني.
TG_URL = "https://t.me/radarelborsa"
TG_HANDLE = "t.me/radarelborsa"


def share_card(path, title, price_txt=None, pct_txt=None, sub=None, series=None,
               foot="رادار البورصة · " + TG_HANDLE):
    """كارت مشاركة ١٢٠٠×٦٣٠: اسم الشركة، الرمز، آخر إغلاق، التغيّر، وشارت صغير. كله من نفس الأرقام."""
    try:
        from PIL import Image, ImageDraw
    except Exception as e:
        print("PIL مش موجود — مفيش صور مشاركة:", e)
        return False
    img = Image.new("RGB", (SHARE_W, SHARE_H), BG)
    d = ImageDraw.Draw(img)
    # إطار خفيف
    d.rounded_rectangle([24, 24, SHARE_W - 24, SHARE_H - 24], radius=28, outline=(36, 44, 54), width=2)
    # شريط علوي
    d.rectangle([24, 24, SHARE_W - 24, 34], fill=(76, 154, 255))
    d.text((SHARE_W - 60, 70), "رادار البورصة", font=_font(34, True), fill=INK, anchor="ra")
    d.text((SHARE_W - 60, 118), "البورصة المصرية بلغة تفهمها", font=_font(24), fill=MUTED, anchor="ra")

    # العنوان (اسم الشركة أو عنوان الصفحة)
    size = 62 if len(title) <= 26 else (52 if len(title) <= 34 else 44)
    d.text((SHARE_W - 60, 200), title, font=_font(size, True), fill=INK, anchor="ra")

    if price_txt:
        d.text((SHARE_W - 60, 320), price_txt, font=_font(76, True), fill=INK, anchor="ra")
    if pct_txt:
        col = GOOD if pct_txt.strip().startswith("+") else (BAD if pct_txt.strip().startswith("-") else MUTED)
        d.text((SHARE_W - 60, 430), pct_txt, font=_font(44), fill=col, anchor="ra")
    if sub:
        d.text((SHARE_W - 60, 505), sub, font=_font(26), fill=MUTED, anchor="ra")

    # شارت صغير على الشمال
    if series:
        pts = series[-120:]
        if len(pts) > 2:
            vals = [c for _, c in pts]
            lo, hi = min(vals), max(vals)
            if hi <= lo:
                hi = lo + 1
            x0, y0, x1, y1 = 60, 300, 470, 470
            xy = []
            n = len(vals) - 1
            for i, v in enumerate(vals):
                xy.append((x0 + (x1 - x0) * i / n, y1 - (y1 - y0) * (v - lo) / (hi - lo)))
            col = GOOD if vals[-1] >= vals[0] else BAD
            d.line(xy, fill=col, width=4, joint="curve")
            d.text((60, 490), f"آخر {len(vals)} جلسة", font=_font(22), fill=MUTED, anchor="la")

    d.text((60, SHARE_H - 70), foot, font=_font(24), fill=MUTED, anchor="la")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)
    return True


def share_card_en(path, title, sub=None, foot=None):
    """نفس قالب كارت المشاركة، بالإنجليزي ومن الشمال، لصفحة السجل الإنجليزية."""
    if foot is None:
        foot = EN_BRAND + " · " + TG_HANDLE
    try:
        from PIL import Image, ImageDraw
    except Exception as e:
        print("PIL مش موجود — مفيش صورة إنجليزية:", e)
        return False
    img = Image.new("RGB", (SHARE_W, SHARE_H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([24, 24, SHARE_W - 24, SHARE_H - 24], radius=28, outline=(36, 44, 54), width=2)
    d.rectangle([24, 24, SHARE_W - 24, 34], fill=(76, 154, 255))
    d.text((60, 70), EN_BRAND, font=_font(34, True), fill=INK, anchor="la")
    d.text((60, 118), "The Egyptian market, in plain words", font=_font(24), fill=MUTED, anchor="la")
    size = 62 if len(title) <= 26 else (52 if len(title) <= 34 else 44)
    d.text((60, 230), title, font=_font(size, True), fill=INK, anchor="la")
    if sub:
        d.text((60, 340), sub, font=_font(28), fill=MUTED, anchor="la")
    d.text((60, SHARE_H - 70), foot, font=_font(24), fill=MUTED, anchor="la")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)
    return True


def make_share_images(D, built):
    """صورة لكل صفحة سهم + واحدة للفهرس + واحدة للسجل + واحدة للرئيسية."""
    out = os.path.join(ROOT, "share")
    os.makedirs(out, exist_ok=True)
    made = 0
    for sym in sorted(D.names):
        tk = str((D.names[sym] or {}).get("ticker") or "")
        if tk not in built:
            continue
        nm = D.names[sym]
        name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tk)
        pb = D.price_block(sym)
        series = D.series(sym)
        cw = currency_word(sym)
        if pb:
            price_txt = n2(pb["price"]) + " " + cw
            pct_txt = pct(pb.get("pct"))
            sub = f"{tk} · إغلاق {ar_date(pb.get('date'))}"
        elif series:
            price_txt = n2(series[-1][1]) + " " + cw
            pct_txt = None
            sub = f"{tk} · آخر إغلاق عندنا {ar_date(series[-1][0])}"
        else:
            price_txt, pct_txt, sub = None, None, tk
        if share_card(os.path.join(out, f"{tk}.png"), name, price_txt, pct_txt, sub, series):
            made += 1
    share_card(os.path.join(out, "home.png"), "رادار البورصة",
               None, None, "أسعار البورصة المصرية وسجل إشارات مفتوح")
    share_card(os.path.join(out, "stocks.png"), "أسهم البورصة المصرية",
               None, None, "الأسعار والتغيّر لكل سهم")
    share_card(os.path.join(out, "record.png"), "السجل المفتوح",
               None, None, "كل إشارة ونتيجتها، مفيش رقم بيتعدل")
    share_card_en(os.path.join(out, "record-en.png"), "The open record",
                  "Every published signal and how it ended. No number is edited.")
    print(f"صور مشاركة: {made} لصفحات الأسهم + ٤ صفحات رئيسية")
    return made


def head(title, desc, canonical, extra_ld="", css="../assets/site.css", depth=1,
         og_title=None, og_desc=None, og_image=None, levels=True):
    og_image = og_image or (SITE + "share/home.png")
    # مفتاح المستوى بيتعرض بس على الصفحات اللي فيها محتوى بيتغيّر بالمستوى.
    # learn.html مافيهاش ولا عنصر متعلّم بمستوى، فزرار مش بيعمل حاجة على
    # الصفحة اللي هو فيها بيبان كأنه بايظ. الإعداد نفسه محفوظ من صفحات الأسهم.
    lvl_ui = ('<span class="lvl" role="group" aria-label="مستوى الشرح"><button type="button" data-set-lvl="beginner">مبتدئ</button><button type="button" data-set-lvl="intermediate">متوسط</button><button type="button" data-set-lvl="expert">خبير</button></span>') if levels else ''
    lvl_js = ('<script>document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest("[data-set-lvl]");if(!b)return;var v=b.getAttribute("data-set-lvl");document.body.setAttribute("data-lvl",v);try{localStorage.setItem("lvl",v)}catch(x){}});</script>') if levels else ''
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(og_title or title)}">
<meta property="og:description" content="{esc(og_desc or desc)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="ar_EG">
<meta property="og:site_name" content="رادار البورصة">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(og_title or title)}">
<meta name="twitter:description" content="{esc(og_desc or desc)}">
<meta name="twitter:image" content="{esc(og_image)}">
{('<link rel="stylesheet" href="' + css + '">') if css else ''}
{extra_ld}
</head>
<body data-lvl="beginner">
<script>try{{var v=localStorage.getItem("lvl");if(v==="intermediate"||v==="expert"||v==="beginner")document.body.setAttribute("data-lvl",v)}}catch(e){{}}</script>
<header class="top">
  <a class="brand" href="{('../' if depth else '')}index.html">رادار البورصة</a>
  <nav>
    <a href="{('../' if depth else '')}stocks.html">الأسهم</a><span class="nsep" aria-hidden="true">·</span>
    <a href="{('../' if depth else '')}record.html">السجل</a><span class="nsep" aria-hidden="true">·</span>
    <a href="{('../' if depth else '')}index.html#learnCard">تعلّم</a>
    {lvl_ui}
  </nav>
</header>
{lvl_js}
<main>
"""


def foot():
    return """</main>
<footer class="foot">
  <p>الأرقام من ملفات الموقع نفسه: إغلاقات الجلسات، وقرارات السجل المختوم، وأسماء الشركات من قائمة البورصة.
  لا يوجد رقم هنا محسوب بالتقدير.</p>
  <p>هذه الصفحة تصف وتسجّل، وليست توصية بشراء أو بيع. والقرار قرارك، والسوق قد ينزل كما قد يطلع.</p>
  <p><a href="../index.html">الرئيسية</a> · <a href="../stocks.html">كل الأسهم</a> · <a href="../record.html">السجل</a> ·
  <a href="{TG_URL}" rel="noopener">القناة على تيليجرام</a></p>
</footer>
<nav class="tabbar" aria-label="تنقل سريع">
  <a href="../stocks.html">الأسهم</a>
  <a href="../record.html">السجل</a>
  <a href="../learn.html">تعلّم</a>
  <span class="tb-lvl" role="group" aria-label="مستوى الشرح"><button type="button" data-set-lvl="beginner">مبتدئ</button><button type="button" data-set-lvl="intermediate">متوسط</button><button type="button" data-set-lvl="expert">خبير</button></span>
</nav>
<script src="../assets/chart.js" defer></script>
</body>
</html>
"""


def breadcrumb_ld(items):
    parts = []
    for i, (name, url) in enumerate(items, 1):
        parts.append(json.dumps({"@type": "ListItem", "position": i, "name": name, "item": url},
                                ensure_ascii=False))
    return ('<script type="application/ld+json">{"@context":"https://schema.org",'
            '"@type":"BreadcrumbList","itemListElement":[' + ",".join(parts) + "]}</script>")


def stock_page(D, sym):
    nm = D.names.get(sym) or {}
    tick = nm.get("ticker") or sym.replace(".CA", "")
    name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tick)
    official = nm.get("ar") or nm.get("en") or name
    sector = nm.get("sector") or ""
    sector_ar = sector_label(sector)
    sector_slug = SECTOR_SLUG.get(sector, "other")
    isin = nm.get("isin") or ""
    series = D.series(sym)
    pb = D.price_block(sym)
    st = window_stats(series)
    url = f"{SITE}stock/{tick}.html"
    # عملة السهم: الرقم والكلمة لازم يتفقوا. FAITA بالدولار واسمه بيقول كده.
    cw = currency_word(sym)

    # ---- الأرقام الأساسية ----
    # السعر المعلن والتغيّر بيتحسبوا من نفس السلسلة اللي الشارت والتحليل بيقروا منها،
    # فمستحيل الصفحة تقول جلسة أحدث من آخر نقطة في شارتها.
    price = st["last"] if st else (pb["price"] if pb else None)
    price_date = st["last_date"] if st else (str(pb.get("date") or "")[:10] if pb else "")
    # التغيّر لازم يكون تغيّر جلسة واحدة: بناخده من ملف الأسعار لما يكون لنفس الجلسة،
    # مش من فرق نقطتين في السلسلة (بينهم ممكن تكون جلسات مش عندنا).
    change = chg_pct = None
    if pb and str(pb.get("date") or "")[:10] == str(price_date)[:10]:
        change, chg_pct = pb.get("change"), pb.get("pct")
    elif len(series) >= 2 and _gap_days(series[-2][0], series[-1][0]) <= 4:
        prev_c = series[-2][1]
        if prev_c:
            change = price - prev_c
            chg_pct = (price / prev_c - 1) * 100

    r1m, r3m, r1y = ret_pct(series, 30), ret_pct(series, 91), ret_pct(series, 365)
    idx_s = D.index_series()
    i1y = index_ret_pct(idx_s, st["last_date"], 365) if st else None
    i3m = index_ret_pct(idx_s, st["last_date"], 91) if st else None

    # ---- حجم التداول: بنكتبه بس لو الملف فيه الرقم. غيابه معناه «السطر مش منطبق»،
    # مش «صفر» — فمفيش شرطة ومفيش صفر.
    vol_rows = ""
    if pb:
        # المتوسط على عدد الجلسات اللي فيها رقم حجم، مش على أيام التقويم — والتسمية بتقول كده.
        # ولو صف السهم نفسه قديم (تاريخه قبل جلسة الملف)، الرقم بيتنسب لجلسة الصف مش للجلسة.
        row_date = str(pb.get("date") or "")[:10]
        sess = str(D.prices.get("asof") or "")[:10]
        stale = bool(row_date and sess and row_date != sess)
        def vol_row(avg, bars, nbars, word):
            if not (isinstance(avg, (int, float)) and avg > 0):
                return ""
            bits = []
            if isinstance(bars, (int, float)) and bars:
                bits.append("محسوب على " + str(int(bars)) + " جلسة فيها حجم")
            if stale:
                bits.append("الرقم من جلسة " + ar_date(row_date))
            tail = (" · " + " · ".join(bits)) if bits else ""
            return (f'<div><dt>متوسط حجم التداول — آخر {nbars} جلسة</dt>'
                    f'<dd><span class="num">{n0(avg)}</span> سهم'
                    + (f'<div class="src">{tail.lstrip(" ·")}</div>' if tail else '')
                    + '</dd></div>')
        vol_rows += vol_row(pb.get("vol_avg_30"), pb.get("vol_bars_30"), "٣٠", "")
        vol_rows += vol_row(pb.get("vol_avg_90"), pb.get("vol_bars_90"), "٩٠", "")

    # ---- الإشارات ----
    sigs = D.signals_for(sym)
    last_sig = sigs[-1] if sigs else None
    closed = [s for s in sigs if (s.get("outcome") or {}).get("state") == "closed"]

    # السهم اللي في unavailable رقمه مش سعر — ده قيمة واقفة من سنة. السبب متسجل في
    # ملف الأسعار وبنستخدمه زي ما هو. القرار هنا بدري عشان كل حاجة تحت (العنوان،
    # الوصف، الشارت، التحليل، حساب التكلفة) تعرف إن مفيش سعر تنشره.
    no_price = sym in (D.prices.get("unavailable") or {})
    no_price_reason = ""
    if no_price:
        no_price_reason = (str(((D.prices.get("unavailable") or {}).get(sym) or {}).get("reason") or "").strip()
                           or "مفيش إغلاق للسهم في ملف الأسعار الأخير")

    # مفيش «اليوم» في العنوان: الرقم آخر إغلاق عندنا، وممكن يكون جلسة قديمة.
    title = (f"سعر سهم {name} ({tick}) | رادار البورصة" if no_price
             else f"سعر سهم {name} ({tick}) — آخر إغلاق وتحليله | رادار البورصة")
    if no_price:
        desc = (f"سعر سهم {name} ({tick}) في البورصة المصرية — لا يوجد سعر منشور لهذا السهم: "
                f"{no_price_reason}. معلومات عن القطاع والتداول، وآخر إشارة منشورة على السهم ونتيجتها.")
    elif price is not None:
        desc = (f"سعر سهم {name} ({tick}) — آخر إغلاق عندنا {n2(price)} {cw}، والتغيّر {pct(chg_pct)} عن آخر إغلاق. "
                f"آخر إشارة منشورة على السهم بتاريخها ونتيجتها، ومعلومات عن القطاع والتداول.")
    else:
        desc = f"سعر سهم {name} ({tick}) في البورصة المصرية، وآخر إشارة منشورة على السهم ونتيجتها."

    # السلسلة الطويلة: ملف السهم لو نزل (خمس سنين)، وإلا history.json.
    long_series, hist_source = D.long_history(sym)
    merged = dict(long_series)
    for d, c in series:                     # السجل والأسعار دول أحدث حاجة عندنا دايمًا
        merged[d] = c
    chart_series = sorted(merged.items())
    calendar = _cal_index(D)
    chart_segments, chart_missing = split_segments(chart_series, calendar)
    chart_sessions = len(chart_series)
    ma50 = moving_average(chart_series, 50)
    ma200 = moving_average(chart_series, 200)
    idx_series = [(str(d)[:10], float(c)) for d, c in zip((D.idx or {}).get("dates") or [],
                                                          (D.idx or {}).get("closes") or [])
                  if isinstance(c, (int, float))]
    _pdata = []
    for _plbl, _pdays in (("شهر", 30), ("٣ شهور", 91), ("سنة", 365)):
        _pr = period_row(chart_series, idx_series, _pdays)
        if _pr:
            _pdata.append((_plbl, _pdays, _pr))
    rel_1y = rel_performance(chart_series, idx_series, 250)
    rel_3m = rel_performance(chart_series, idx_series, 63)
    chart_overlays = [{"points": ma50, "colour": "#8a6d1f"}, {"points": ma200, "colour": "#5b5b8a"}]
    chart_volumes = (getattr(D, "_volumes_cache", {}) or {}).get(sym) or {}
    chart_spans = (getattr(D, "_spans_cache", {}) or {}).get(sym) or []
    flat_note = ""
    if chart_spans:
        _count = ("هذه المنطقة المظللة فترة بلا تداول" if len(chart_spans) == 1 else
                  f"المناطق المظللة ({n0(len(chart_spans))} فترات) فترات بلا تداول")
        _longest = ("" if len(chart_spans) == 1 else "أطولها ")
        _ls = max(chart_spans, key=lambda s: s[2])
        _rule = (getattr(D, "_rule_cache", {}) or {}).get(sym) or ""
        flat_note = (f"{_count} — السعر ثابت عند الإغلاق نفسه والحجم أقل من عُشر المعتاد، "
                     f"فالسعر المتكرر ليس سعرًا جرى التداول عليه. "
                     f"{_longest}من {ar_date(_ls[0])} لـ {ar_date(_ls[1])} ({n0(_ls[2])} جلسة)."
                     + (f'<details class="rulebox"><summary>تعريف الفترة المظللة (من ملف البيانات)</summary>'
                        f'<span class="rule" dir="ltr">{esc(_rule)}</span></details>' if _rule else ""))
    RANGES = [("1m", 30, "شهر"), ("3m", 91, "٣ شهور"), ("1y", 365, "سنة"), ("all", None, "الكل")]
    rng_inputs, rng_labels, rng_bodies = [], [], []
    for _k, _days, _lbl in RANGES:
        if _days:
            _w = period_window(chart_series, _days)
            _start = _w["from"] if _w else chart_series[0][0]
            _pts = [p for p in chart_series if str(p[0])[:10] >= _start] or chart_series[-1:]
        else:
            _pts = chart_series
        _segs = split_segments(_pts, calendar)[0]
        _svg = svg_chart(chart_series, label=name, segments=_segs, cur=cw,
                         overlays=chart_overlays, volumes=chart_volumes, nontraded=chart_spans,
                         no_numbers=no_price)
        # فحص كل شارت على حدة، مش أول واحد بس.
        assert _svg.startswith('<svg class="chart" viewBox="0 0 360 '), f"{sym}/{_k}: عرض الـviewBox غلط"
        assert ('height="188"' if chart_volumes else 'height="140"') in _svg, f"{sym}/{_k}: ارتفاع الشارت مش متوقع"
        assert _svg.count("<polyline") >= 1, f"{sym}/{_k}: الشارت من غير خط"
        if chart_volumes:
            assert _svg.count("<rect") >= 1, f"{sym}/{_k}: فيه أحجام ومفيش أعمدة"
        if chart_spans and _k == "all":
            assert 'fill="#e8e0d0"' in _svg, f"{sym}/{_k}: الملف فيه فترات غير متداولة ومفيش تظليل"
        if no_price:
            _readout = (f"{ar_date(_pts[0][0])} ← {ar_date(_pts[-1][0])} · {n0(len(_pts))} جلسة · "
                        f"لا يوجد سعر منشور لهذا السهم")
        else:
            _readout = (f"{ar_date(_pts[0][0])} ← {ar_date(_pts[-1][0])} · {n0(len(_pts))} جلسة · "
                        f"بين {n2(min(c for _, c in _pts))} و{n2(max(c for _, c in _pts))} {cw} · "
                        f"آخر إغلاق <b>{n2(_pts[-1][1])}</b>")
        rng_inputs.append(f'<input class="rngi" type="radio" name="rng" id="rng-{_k}"'
                          + (' checked' if _k == "1y" else '') + '>')
        rng_labels.append(f'<label for="rng-{_k}">{_lbl}</label>')
        rng_bodies.append(f'<div class="cv cv-{_k}" data-cv="{_k}">{_svg}'
                          f'<div class="readout">{_readout}</div></div>')
    chart_svg = "".join(rng_bodies)
    chart_note = ""
    if chart_missing:
        share = chart_missing / max(1, chart_sessions + chart_missing)
        chart_note = (f"ناقص {n0(chart_missing)} جلسة في الملف، وينقطع الخط عندها بدل أن يمر عليها."
                      if share < 0.05 else
                      f"الملف ناقص فيه {n0(chart_missing)} جلسة من أصل {n0(chart_sessions + chart_missing)} — "
                      f"الخط مقطوع في مواضع كثيرة، فلا تقرأه كسلسلة متصلة.")
    series_json = json.dumps({"dates": [d for d, _ in series], "closes": [c for _, c in series]},
                             ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    ld = breadcrumb_ld([
        ("الرئيسية", SITE),
        (sector_ar or "الأسهم", f"{SITE}sector/{sector_slug}.html"),
        (name, url),
    ])

    if no_price:
        og_title = f"{name} ({tick})"
        og_desc = f"{name} — لا يوجد سعر منشور لهذا السهم. {no_price_reason}."
    elif price is not None:
        og_title = f"{name} ({tick}) — {n2(price)} {cw}"
        og_desc = (f"{name} أغلق عند {n2(price)} {cw} في جلسة {ar_date(price_date)}"
                   + (f"، والتغيّر {pct(chg_pct)} عن الجلسة اللي قبلها" if chg_pct is not None else "")
                   + ". آخر إشارة منشورة على السهم ونتيجتها، ومعلومات التداول.")
    else:
        og_title = f"{name} ({tick})"
        og_desc = desc
    out = [head(title, desc, url, ld, og_title=og_title, og_desc=og_desc,
                og_image=f"{SITE}share/{tick}.png")]
    out.append(f"""<nav class="crumbs" aria-label="مسار الصفحة">
  <a href="../index.html">الرئيسية</a><span class="sep">›</span><a href="../sector/{sector_slug}.html">{esc(sector_ar)}</a><span class="sep">›</span><span>{esc(name)}</span>
</nav>
<h1>سعر سهم {esc(name)} ({esc(tick)}) في البورصة المصرية</h1>
""")

    # 1) السعر
    price_note = f"إغلاق جلسة {ar_date(price_date)}. هذا إغلاق آخر جلسة لدينا، وليس سعرًا لحظيًا."
    if series and price_date and str(series[-1][0])[:10] < str(price_date)[:10]:
        price_note += (f" الشارت والتحليل أسفل آخر جلسة فيهما {ar_date(series[-1][0])}، "
                       f"فلا تقارنهما بالسعر أعلاه.")
    if chart_series and price_date and str(chart_series[-1][0])[:10] > str(price_date)[:10]:
        price_note += (f" الشارت فيه جلسة أحدث: {ar_date(chart_series[-1][0])} بإغلاق "
                       f"{n2(chart_series[-1][1])} {cw} — تلك الجلسة ليست بعد في ملف الأسعار "
                       f"الذي جاء منه الرقم أعلاه، فلا تحسبهما رقمًا واحدًا.")
    if no_price:
        # السبب اتقال في مكان التغيّر، فمفيش سطر تاني يعيد نفس الكلام.
        price_note = ""
    if pb is None and not no_price:
        # السبب الحقيقي بيتكتب زي ما هو متسجل في ملف الأسعار. ممنوع الصفحة تقول
        # «مالوش صف مقبول في تقرير البورصة» — ده اتهام للبورصة بغلط، والغلط عندنا
        # في الفحص. اللي القارئ محتاجه هو سبب الفحص نفسه، مش رأي في التقرير.
        why = (D.prices.get("unavailable") or {}).get(sym) or {}
        stored = str(why.get("reason") or "").strip()
        reason = stored or "مفيش إغلاق للسهم في ملف الأسعار الأخير"
        price_note = (f"آخر إغلاق لدينا للسهم من جلسة {ar_date(price_date)}. {reason}، "
                      f"فالرقم أعلاه أقدم من آخر جلسة لدينا وليس سعرًا لحظيًا. "
                      f"ولا نضع رقمًا غير موجود في الملف.")
    # بنشيل الرقم من الكارت ونسيب السبب مكانه، والشارت بيفضل (السلسلة موجودة).
    # جدول واحد للعائد: نفس النافذة للسهم والمؤشر، وكل صف بيطبع تاريخ البداية
    # اللي اتحسب منه — عشان الرقم يبقى قابل للفحص من غيره.
    _prows = []
    for _lbl, _days, _r in _pdata:
        _prows.append(f'<tr><td class="per"><span class="pl">{_lbl}</span>'
                      f'<span class="pf">من {esc(ar_date(_r["from"]))}</span></td>'
                      f'{cmp_cells(_r)}</tr>')
    cmp_table = "" if (no_price or not _prows) else f"""<table class="t cmp"><caption>السهم مقابل مؤشر EGX30 — نفس النافذة للاتنين، ومن إغلاق آخر جلسة عندنا</caption>
      <thead><tr><th>المدة</th><th>السهم</th><th>EGX30</th><th>الفرق</th></tr></thead>
      <tbody>
        {''.join(_prows)}
      </tbody>
    </table>"""
    # ---- شرح المبتدئين: سبع كتل، كل رقم فيها من قيم الصفحة نفسها ----
    _BEG = {}
    if price is not None and not no_price:
        # سهم سعره أقل من جنيه: خانتان عشريتان بتضيّع الفرق، فالمعادلة المطبوعة
        # ما بتوصلش للنسبة المطبوعة. بنكتب ثلاث خانات تحت الجنيه.
        _px = px
        # سهم عنده سعر ومفيش تغيّر محسوب (شمعة واحدة، أو صف مش معاه إغلاق سابق):
        # كان الكود بيفرمت None وينفجر ويكسر البناء كله. بنكتب شرطة بدل ما نقع.
        _chg_txt0 = (n2(change) if abs(change or 0) >= 0.01
                     else (f"{change:.3f}".rstrip("0").rstrip(".") if change is not None else "—"))
        def _b(*paras):
            return ('<div class="beg">'
                    + ''.join(f'<p>{x}</p>' for x in paras if x) + '</div>')
        # الإغلاق السابق اللي الشرح بيتكلم عليه هو نفسه اللي الصفحة حسبت منه التغيّر:
        # السعر ناقص التغيّر. مش حقل prev في ملف الأسعار — الحقل ده ممكن يكون جلسة
        # أقدم من الجلسة اللي التغيّر محسوب عليها (شفناه بيحصل)، وساعتها المعادلة
        # المطبوعة تطلع نسبة غير النسبة اللي مكتوبة فوق، والقارئ يلاقي الصفحة بتناقض نفسها.
        _pv_c = (price - change) if (change is not None) else None
        if _pv_c is not None and _pv_c <= 0:
            _pv_c = None
        # تاريخ الجلسة السابقة يتقال بس لو آخر نقطتين في السلسلة هما فعلًا الجلستين.
        _pv_d = (series[-2][0]
                 if (len(series) >= 2 and _pv_c is not None
                     and abs(series[-2][1] - _pv_c) <= 0.005) else None)
        _up = (change or 0) > 0
        _chg_abs = _chg_txt0.lstrip("+")
        _BEG["price"] = _b(
            f"الرقم الكبير اللي فوق هو آخر سعر قفل عليه السهم. البورصة بتفتح، والسهم بيتداول ساعات، "
            f"وبعدين الجلسة بتقفل، وآخر سعر اتصرف عليه قبل ما الجلسة تقفل هو «الإغلاق». يعني "
            f"{n2(price)} {cw} دي إغلاق جلسة {ar_date(price_date)}، مش سعر بيتحرك قدامك دلوقتي.",
            "ولو نويت تبيع بعد كده، سعرك هو اللي هتلاقيه على تطبيق وسيطك في اللحظة دي، مش الرقم اللي فوق.")
        if _pv_c and abs(change or 0) < 0.005:
            # جلسة قفلت على نفس سعر اللي قبلها: مفيش فرق يتكتب بإشارة، والكلام بيقول الحقيقة.
            _BEG["change"] = _b(
                f"جلسة {ar_date(_pv_d) if _pv_d else 'اللي قبلها'} قفلت على {_px(_pv_c)} {cw}، "
                f"وجلسة {ar_date(price_date)} قفلت على نفس السعر. يعني مفيش فرق النهاردة: السهم "
                f"اتداول لكن قفل مكانه.",
                "ولو نزل بعد كده، الرقم هيبقى بالسالب، زي -١.٢٪، ومعناها السهم نزل مش طلع. والنزول "
                "ده على الورق، مش خسارة في جيبك إلا يوم ما تبيع بأقل من اللي اشتريت بيه.")
        elif _pv_c:
            _BEG["change"] = _b(
                f"جلسة {ar_date(_pv_d) if _pv_d else 'اللي قبلها'} قفلت على {_px(_pv_c)} {cw}، "
                f"وجلسة {ar_date(price_date)} قفلت على {_px(price)} {cw}. الفرق "
                f"{('+' if _up else '-')}{_chg_abs} {cw}، يعني اللي كان ماسك سهم بقى معاه {_chg_abs} {cw} "
                f"{'زيادة' if _up else 'أقل'} في جلسة واحدة.",
                f'<span class="eq">{_px(price)} ÷ {_px(_pv_c)} − 1 = {pct(chg_pct)}</span>',
                f"والنسبة دي هي نفس الفرق بس بالنسبة، وبتفيدك في حاجة واحدة: المقارنة. سهم بـ١٠ {cw} "
                f"طلع {cw} = ١٠٪، وسهم بـ١٠٠ {cw} طلع {cw} = ١٪. الاتنين زادوا {cw} واحد، بس واحد "
                f"اتحرك عشرة أضعاف التاني.",
                "ولو الرقم بالسالب، زي -١.٢٪، يبقى السهم نزل مش طلع. والنزول ده على الورق، مش خسارة "
                "في جيبك إلا يوم ما تبيع بأقل من اللي اشتريت بيه.")
        if _pdata:
            _rows_txt = "، ".join(
                f"{lbl} من {ar_date(r['from'])} كان {pct(r['stock'])}"
                for lbl, days, r in _pdata)
            _BEG["return"] = _b(
                "العائد معناه: لو واحد اشترى السهم في التاريخ اللي مكتوب جنب المدة، وسابه معاه لحد آخر "
                "جلسة، كان كسب أو خسر كام في المية؟ وده حساب على الورق، مش فلوس في جيبك، وبيبقى فلوس "
                "حقيقية يوم ما تبيع.",
                f"وعشان كده السهم الواحد بيطلع له أكتر من رقم: البداية مختلفة. {_rows_txt}.",
                "والمدة الأطول مش معناها ربح أكبر، معناها البداية أبعد.")
            _mid = _pdata[1] if len(_pdata) > 1 else _pdata[0]
            _BEG["index"] = _b(
                "مؤشر EGX30 رقم بيقيس حركة أكبر ٣٠ شركة في البورصة مع بعض، فبيقولك السوق كله طالع ولا "
                "نازل، مش سهمك لوحده.",
                f"في مدة {_mid[0]}، من {ar_date(_mid[2]['from'])}، السهم عمل {pct(_mid[2]['stock'])} "
                f"والمؤشر عمل {pct(_mid[2]['index'])}، يبقى الفارق {pct(_mid[2]['diff'])}.",
                "الفارق الموجب معناه إن السهم سبق السوق: فلوسك في السهم كانت هتكسب الفرق ده أكتر من "
                "فلوسك في السوق. والسالب معناه إنه اتأخر عن السوق. والاتنين محسوبين من نفس تاريخ "
                "البداية، عشان المقارنة تبقى عدلة.")
        if st:
            _hi_d, _hi_c = st["hi"]
            _lo_d, _lo_c = st["lo"]
            _fh = (price / _hi_c - 1) * 100 if _hi_c else None
            _fl = (price / _lo_c - 1) * 100 if _lo_c else None
            _BEG["hilo"] = _b(
                f"دي أغلى حاجة وأرخص حاجة وصل لها السهم في آخر سنة. أعلى سعر {n2(_hi_c)} {cw} يوم "
                f"{ar_date(_hi_d)}، وأقل سعر {n2(_lo_c)} {cw} يوم {ar_date(_lo_d)}.",
                f"والسهم دلوقتي أقل من أعلى حاجة بـ{pct(_fh, sign=False)}، وأعلى من أقل حاجة "
                f"بـ{pct(_fl, sign=False)}. الرقمين دول بيقولوك السهم واقف فين من مداه: قريب من قمته "
                f"ولا من قاعه.",
                "والقرب من الأعلى مش معناها إنه غالي: ممكن يكون غالي فعلاً، وممكن يكون طلع لأن أرباحه "
                "زادت. الرقم بيقيس المسافة، مش القيمة.")
        # بدايات الشرايط: كل شريط مدى مختلف، والتاريخ اللي بيبدأ منه هو اللي بيفسّر
        # اختلاف الأرقام. بنكتبهم كلهم مرة واحدة بدل «الشريط المختار الآن» — الكلام
        # الثابت على صفحة الشرايط فيها بيتغيّر بيبقى كلام غلط أول ما القارئ يبدّل.
        _starts = []
        for _lbl, _days in (("شهر", 30), ("٣ شهور", 91), ("سنة", 365)):
            _w = period_window(chart_series, _days)
            if _w:
                _starts.append(f"{_lbl} من {ar_date(_w['from'])}")
        if chart_series:
            _starts.append(f"الكل من {ar_date(chart_series[0][0])}")
        _BEG["ranges"] = _b(
            "الشرايط دي بتغيّر مدى الشارت. كل شريط بيوريك نفس السهم من نقطة بداية مختلفة، والعائد "
            "اللي تحت الشارت بيتحسب من البداية دي. والشريط اللي انت مختاره دلوقتي لونه أسود، والسطر "
            "اللي تحت الشارت بيقول من تاريخ كام لتاريخ كام.",
            f"{'، '.join(_starts)}.",
            "فلما تبدّل الشريط وتلاقي الشكل اتغيّر، السبب إن البداية اتغيّرت، مش إن الحساب اتغيّر.")
        # الشارت: الكلام لازم يوصف اللي مرسوم فعلاً. لون الخط بيتغيّر مع اتجاه المدى،
        # وأعمدة الحجم مش موجودة لكل سهم، والتظليل بيبان بس لو الملف فيه فترات بلا تداول.
        _vol_line = (" والأعمدة الفاتحة اللي تحت الخط هي حجم التداول: كمية الأسهم اللي اتداولت في "
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_pages.py — بيبني صفحات الأسهم والقطاعات ثابتة (HTML فيه الأرقام نفسها).

القاعدة اللي الملف ده مبني عليها: الأرقام بتتكتب في الـHTML وقت البناء، مش بتتجاب
بالجافاسكريبت. لو رقم مش موجود في ملف من ملفات المستودع، مش بيتكتب — مفيش تخمين.

المصادر (كلها من المستودع، ومفيش مصدر بره):
  prices.json        آخر إغلاق لكل سهم + تاريخه + التغيّر
  history.json       إغلاقات يومية طويلة (لحد تاريخه، اللي هو أقدم من prices.json)
  ledger/*.json      قرارات كل جلسة + سعر الجلسة + نتيجة الإشارة. بيغطي الجلسات اللي
                     history.json لسه ماحدّثهاش، فبنكمّل بيه آخر الأيام.
  index_history.json إغلاقات مؤشر EGX30 للمقارنة
  names.json         الاسم العربي والإنجليزي والقطاع والكود الموحد
  signals_public.json كروت الجلسة (فيها الهدف الثاني لما يكون موجود)

الاستخدام:
  python3 build_pages.py --only COMI      # صفحة واحدة
  python3 build_pages.py --all            # كل الأسهم + الفهارس
"""
import json, os, re, sys, html, argparse
from datetime import date, timedelta, datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = "https://manyou408.github.io/portfolio-page/"

SECTOR_SLUG = {
    "بنوك": "banks",
    "أغذية و مشروبات و تبغ": "food",
    "عقارات": "realestate",
    "خدمات مالية غير مصرفية": "financial-services",
    "رعاية صحية و ادوية": "healthcare",
    "موارد أساسية": "basic-resources",
    "سياحة وترفيه": "tourism",
    "مواد البناء": "building-materials",
    "منسوجات و سلع معمرة": "textiles",
    "مقاولات و إنشاءات هندسية": "construction",
    "خدمات و منتجات صناعية وسيارات": "industrial",
    "اتصالات و اعلام و تكنولوجيا المعلومات": "telecom",
    "تجارة و موزعون": "trading",
    "خدمات تعليمية": "education",
    "خدمات النقل والشحن": "transport",
    "ورق ومواد تعبئة و تغليف": "paper",
    "طاقة وخدمات مساندة": "energy",
    "مرافق": "utilities",
    "Process Industries": "process-industries",
    "Distribution Services": "distribution",
    "Producer Manufacturing": "producer-manufacturing",
    "Finance": "finance",
    "Technology Services": "technology",
    "Industrial Services": "industrial-services",
    "Health Technology": "health-tech",
    "Communications": "telecom",
    "Non-Energy Minerals": "minerals",
}

def sector_groups(names):
    """القطاعات مجمّعة بالـslug، مش بالاسم.

    أكتر من اسم قطاع ممكن يشاور على نفس الصفحة: «اتصالات و اعلام و تكنولوجيا
    المعلومات» و«Communications» الاتنين بيتحولوا لـtelecom. قبل كده اللوب كان
    بيكتب صفحة أول اسم ويتخطى التاني، فسبعة أسهم حقيقية (ETEL وEFIH وEGSA
    وFWRY وMPRC وOIH وRACC) مكانش لهم صفحة قطاع خالص. دلوقتي الصفحة الواحدة
    بتجمع أعضاء كل الأسماء اللي بتشاور عليها.
    """
    groups = {}
    for sym, nm in (names or {}).items():
        sec = (nm or {}).get("sector")
        if not sec:
            continue
        groups.setdefault(SECTOR_SLUG.get(sec, "other"), set()).add(sec)
    return {slug: sorted(labels) for slug, labels in groups.items()}


def sector_display(labels):
    """اسم القطاع اللي يظهر للقارئ: العربي لو موجود، وإلا الأول."""
    labels = list(labels or [])
    for lab in labels:
        if any("\u0600" <= ch <= "\u06ff" for ch in lab):
            return lab
    return labels[0] if labels else ""


SECTOR_AR = {
    "Process Industries": "صناعات تحويلية",
    "Distribution Services": "خدمات توزيع",
    "Producer Manufacturing": "تصنيع",
    "Finance": "تمويل",
    "Technology Services": "خدمات تكنولوجيا",
    "Industrial Services": "خدمات صناعية",
    "Health Technology": "تكنولوجيا صحية",
    "Communications": "اتصالات",
    "Non-Energy Minerals": "معادن",
}

AR_MONTH = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
            "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def load(name):
    p = os.path.join(ROOT, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def n2(v):
    """رقم بمنزلتين، بفاصلة آلاف زي باقي الموقع."""
    return f"{v:,.2f}"


def n0(v):
    return f"{v:,.0f}"


def arrow(p):
    return "▲" if p > 0 else ("▼" if p < 0 else "＝")


def pct(v, sign=True):
    if v is None:
        return "—"
    s = f"{abs(v):,.2f}%"
    if not sign:
        return s
    return ("+" if v > 0 else ("-" if v < 0 else "")) + s


def ar_date(iso):
    """2026-12-28 ← 28 ديسمبر 2026"""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(iso or ""))
    if not m:
        return str(iso or "")
    return f"{int(m.group(3))} {AR_MONTH[int(m.group(2)) - 1]} {m.group(1)}"


def display_name(ar, fallback=""):
    """اسم للعرض: من غير الأقواس و«-مصر» الزيادة. الاسم الرسمي بيفضل في الصفحة.
    لو مفيش اسم عربي في الملف، بنستخدم الإنجليزي زي ما هو — مش بنخترع اسم."""
    raw = str(ar or "").strip() or str(fallback or "").strip()
    # القوس اللي جوه اسم الشركة غالبًا هو الاسم اللي الناس بتعرفها بيه: (نايل سات)،
    # (فوديكو)، (سبينالكس). كان بيتشال، فالاسم التجاري ماكانش بيوصل للعنوان خالص.
    # بنسيب القوس، وبنشيل بس اللاحقة الإدارية «- مصر».
    s = re.sub(r"\s*-\s*مصر\s*", " ", raw)
    s = re.sub(r"\s{2,}", " ", s).strip(" -،.")
    return s or raw


CURRENCY = {"FAITA.CA": "USD"}
CURRENCY_WORD = {"EGP": "جنيه", "USD": "دولار"}


def currency_of(sym):
    """عملة السهم. الافتراضي جنيه، والاستثناءات مكتوبة هنا صريحة."""
    return CURRENCY.get(str(sym), "EGP")


def currency_word(sym):
    return CURRENCY_WORD.get(currency_of(sym), "جنيه")


def sector_label(sec):
    """القطاع بالعربي: الأسماء اللي جاية إنجليزي من المصدر بتتترجم للعرض بس."""
    return SECTOR_AR.get(sec, sec)


def plural(n, one, two, few, many):
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return few.format(n=n)
    return many.format(n=n)


class Data:
    def __init__(self):
        self.prices = load("prices.json") or {}
        self.hist = load("history.json") or {}
        self.names = (load("names.json") or {}).get("names", {})
        self.idx = load("index_history.json") or {}
        self.signals_public = load("signals_public.json") or {}
        self.learn = load("learn.json") or {}
        self.track = load("track.json") or {}
        self.ledger_sessions, self.ledger_signals = self._ledgers()
        self.card_targets = {}
        self.card_levels = {}
        for c in (self.signals_public.get("cards") or []):
            if c.get("symbol"):
                if c.get("target2"):
                    self.card_targets[c["symbol"]] = c["target2"]
                self.card_levels[c["symbol"]] = c

    def _ledgers(self):
        """كل جلسة: بنقرا نسخة التصحيح لو موجودة، زي ما صفحة السجل بتعمل."""
        led = os.path.join(ROOT, "ledger")
        if not os.path.isdir(led):
            return {}, []
        best = {}
        for fn in os.listdir(led):
            m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:\.c(\d+))?\.json$", fn)
            if not m:
                continue
            sess, corr = m.group(1), int(m.group(2) or 0)
            if sess not in best or corr > best[sess][0]:
                best[sess] = (corr, fn)
        sessions, allsig = {}, []
        for sess in sorted(best):
            doc = load(os.path.join("ledger", best[sess][1])) or {}
            rows = doc.get("signals") or []
            sessions[sess] = rows
            allsig.extend(rows)
        return sessions, allsig

    # ---------- السلسلة الزمنية ----------
    def long_history(self, sym):
        """إغلاقات السهم من أطول مصدر عندنا: ملف السهم لو نزل، وإلا history.json.
        بيرجع ([(date, close)], source) — والمصدر بيتكتب على الصفحة عشان القارئ يعرف."""
        tick = str((self.names.get(sym) or {}).get("ticker") or sym.replace(".CA", ""))
        for cand in (os.path.join(ROOT, "history", f"{tick}.json"),
                     os.path.join(ROOT, "history", f"{sym}.json")):
            if not os.path.exists(cand):
                continue
            try:
                raw = load(os.path.relpath(cand, ROOT))
            except Exception:
                continue
            dates = raw.get("dates") or raw.get("date") or []
            closes = raw.get("closes") or raw.get("close") or raw.get("prices") or []
            vols = raw.get("volumes") or raw.get("volume") or []
            pairs = []
            if isinstance(dates, list) and isinstance(closes, list):
                for d, c in zip(dates, closes):
                    if isinstance(c, (int, float)) and c > 0:
                        pairs.append((str(d)[:10], float(c)))
            elif isinstance(raw, list):
                for row in raw:
                    if isinstance(row, (list, tuple)) and len(row) >= 2 and isinstance(row[1], (int, float)) and row[1] > 0:
                        pairs.append((str(row[0])[:10], float(row[1])))
            if len(pairs) >= 30:
                vol_map = {}
                if isinstance(vols, list) and len(vols) == len(dates):
                    for d, v in zip(dates, vols):
                        if isinstance(v, (int, float)) and v > 0:
                            vol_map[str(d)[:10]] = float(v)
                self._volumes_cache = getattr(self, "_volumes_cache", {})
                self._volumes_cache[sym] = vol_map
                # الفترات اللي مفيش فيها تداول بتيجي من الملف نفسه (non_trading_spans)
                # بتعريف مكتوب جنبها. مفيش حساب هنا: الملف هو التعريف.
                spans = []
                for s in (raw.get("non_trading_spans") or []):
                    if isinstance(s, dict) and s.get("start") and s.get("end"):
                        spans.append((str(s["start"])[:10], str(s["end"])[:10], int(s.get("sessions") or 0)))
                self._spans_cache = getattr(self, "_spans_cache", {})
                self._spans_cache[sym] = spans
                self._rule_cache = getattr(self, "_rule_cache", {})
                self._rule_cache[sym] = str(raw.get("non_trading_rule") or "")
                return sorted(dict(pairs).items()), os.path.relpath(cand, ROOT)
        dates = self.hist.get("dates") or []
        closes = (self.hist.get("symbols") or {}).get(sym) or []
        pairs = [(str(d)[:10], float(c)) for d, c in zip(dates, closes)
                 if isinstance(c, (int, float)) and c > 0]
        return sorted(dict(pairs).items()), "history.json"

    def series(self, sym):
        """[(date, close)] من history.json + أسعار الجلسات من السجل، مرتبة، بلا تكرار."""
        out = {}
        dates = self.hist.get("dates") or []
        closes = (self.hist.get("symbols") or {}).get(sym) or []
        for d, c in zip(dates, closes):
            if isinstance(c, (int, float)) and c > 0:
                out[str(d)[:10]] = float(c)
        for sess, rows in self.ledger_sessions.items():
            hit = None
            for r in rows:
                if r.get("symbol") != sym:
                    continue
                if str(r.get("session") or "")[:10] == sess[:10]:
                    hit = r          # صف الجلسة دي بالذات
                    break
                hit = hit or r       # احتياطي: آخر صف للسهم في الملف
            if hit:
                p = hit.get("price")
                if isinstance(p, (int, float)) and p > 0:
                    out[str(hit.get("session") or sess)[:10]] = float(p)
        # إغلاق prices.json هو أحدث رقم عندنا دايمًا: ملف بيتكتب مع كل تحديث أسعار.
        # بنضيفه للسلسلة (ونغلبه لو نفس التاريخ) عشان الشارت والتحليل والسعر المعلن
        # ما يختلفوش على نفس الشاشة. لو الملف وقف عن التحديث، السلسلة بتقف عنده،
        # والسعر المعلن بيقف معاها — مفيش رقمين متضادين في أي حالة.
        pr = (self.prices.get("prices") or {}).get(sym) or {}
        pv, pd = pr.get("price"), str(pr.get("date") or self.prices.get("asof") or "")[:10]
        if isinstance(pv, (int, float)) and pv > 0 and pd:
            out[pd] = float(pv)
        return sorted(out.items())

    def index_series(self):
        d = self.idx.get("dates") or []
        c = self.idx.get("closes") or []
        return [(str(a)[:10], float(b)) for a, b in zip(d, c) if b]

    def price_block(self, sym):
        p = (self.prices.get("prices") or {}).get(sym)
        if not p:
            return None
        return p

    def signals_for(self, sym):
        """إشارات السهم مرة واحدة لكل إشارة: كل ملف سجل فيه الأرشيف كله،
        فبناخد نسخة آخر جلسة — هي اللي فيها النتيجة المحدّثة."""
        by_id = {}
        for r in self.ledger_signals:
            if r.get("symbol") != sym:
                continue
            k = r.get("id") or f'{r.get("session")}-{sym}'
            prev = by_id.get(k)
            if prev is None or str(r.get("built_at") or "") >= str(prev.get("built_at") or ""):
                by_id[k] = r
        rows = list(by_id.values())
        rows.sort(key=lambda r: str(r.get("session") or ""))
        return rows


def _gap_days(d1, d2):
    """فرق الأيام بين تاريخين نصّيين YYYY-MM-DD."""
    try:
        import datetime as _dt
        a = _dt.date.fromisoformat(str(d1)[:10]); b = _dt.date.fromisoformat(str(d2)[:10])
        return (b - a).days
    except Exception:
        return 0


def value_at_or_before(series, iso):
    """آخر إغلاق في يوم أو قبل اليوم المطلوب."""
    hit = None
    for d, c in series:
        if d <= iso:
            hit = (d, c)
        else:
            break
    return hit


def window_stats(series, sessions=245):
    if not series:
        return None
    last_d, last_c = series[-1]
    cutoff = (date.fromisoformat(last_d) - timedelta(days=365)).isoformat()
    win = [(d, c) for d, c in series if d >= cutoff]
    if not win:
        win = series[-sessions:]
    hi = max(win, key=lambda x: x[1])
    lo = min(win, key=lambda x: x[1])
    return {"last_date": last_d, "last": last_c, "hi": hi, "lo": lo, "win": win}


def ret_pct(series, days):
    if not series:
        return None
    last_d, last_c = series[-1]
    target = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    base = value_at_or_before(series, target)
    if not base or base[1] <= 0:
        return None
    return (last_c / base[1] - 1) * 100


def index_ret_pct(idx_series, end_iso, days):
    if not idx_series:
        return None
    upto = [(d, c) for d, c in idx_series if d <= end_iso]
    if not upto:
        return None
    last_d, last_c = upto[-1]
    target = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    base = value_at_or_before(upto, target)
    if not base or base[1] <= 0:
        return None
    return (last_c / base[1] - 1) * 100



def _cal_index(D):
    """تقويم الجلسات اللي عندنا: تواريخ إغلاقات المؤشر، مرتبة."""
    dates = [str(d)[:10] for d in ((D.idx or {}).get("dates") or [])]
    return sorted(set(dates))


def split_segments(series, calendar, max_gap_days=7):
    """بيقسّم السلسلة لخطوط متصلة. الخط بيتقطع لو:
       - بين نقطتين جلسة موجودة في تقويمنا والسهم مالوش فيها إغلاق (فجوة حقيقية)، أو
       - الفرق بين تاريخين أكبر من max_gap_days (السلسلة نفسها فيها وقفة).
       القاعدة: خط مستقيم بيعبر شهر ناقص بيقول إن السهم ما اتحركش، وده كذب."""
    if not series:
        return [], 0
    cal = set(calendar or [])
    cal_sorted = sorted(cal)
    pos = {d: i for i, d in enumerate(cal_sorted)}
    segs, cur, missing = [], [series[0]], 0
    for (d0, c0), (d1, c1) in zip(series, series[1:]):
        brk = _gap_days(d0, d1) > max_gap_days
        if not brk and d0 in pos and d1 in pos:
            between = pos[d1] - pos[d0] - 1
            if between > 0:
                brk = True
                missing += between
        if brk:
            segs.append(cur)
            cur = [(d1, c1)]
        else:
            cur.append((d1, c1))
    segs.append(cur)
    return [s for s in segs if s], missing



def cmp_cells(rel):
    """خلايا المقارنة: السهم، المؤشر، والفرق — كل واحد بلونه وإشارته. لو مش ممكن نحسبها، شرطة."""
    if not rel:
        return '<td class="num">—</td><td class="num">—</td><td class="num">—</td>'
    def cell(v):
        cls = "up" if v > 0 else ("down" if v < 0 else "")
        return f'<td class="num {cls}">{arrow(v)} {pct(v)}</td>'
    return cell(rel["stock"]) + cell(rel["index"]) + cell(rel["diff"])


def px(v):
    """سعر بخانتين عشريتين، وثلاث تحت الجنيه — عشان المعادلة المطبوعة تتوصل للنتيجة."""
    if v is None:
        return "—"
    return n2(v) if abs(v) >= 1 else f"{v:.3f}"


def period_window(series, days):
    """نافذة بالتقويم: من الجلسة اللي عند أو قبل (آخر جلسة − days) لآخر جلسة.
    دي النافذة الوحيدة على الصفحة: الجدول والشارت الاتنين بيقروا منها، فالتاريخ
    اللي الجدول بيطبعه هو نفسه اللي الشارت بيبدأ منه."""
    if not series:
        return None
    rows = [(str(d)[:10], c) for d, c in series]
    last_d, last_c = rows[-1]
    try:
        target = (date.fromisoformat(last_d) - timedelta(days=days)).isoformat()
    except ValueError:
        return None
    base = value_at_or_before(rows, target)
    if not base or base[1] <= 0:
        return None
    return {"from": base[0], "to": last_d, "base": base[1], "last": last_c,
            "ret": (last_c / base[1] - 1) * 100}


def period_row(series, index_series, days):
    """صف الجدول: نفس النافذة للسهم والمؤشر، وبيطلع تاريخ البداية مع الأرقام."""
    w = period_window(series, days)
    if not w:
        return None
    iw = period_window(index_series, days)
    if not iw:
        return None
    return {"from": w["from"], "to": w["to"], "stock": w["ret"], "index": iw["ret"],
            "diff": w["ret"] - iw["ret"]}


def moving_average(series, window):
    """متوسط متحرك بسيط: (date, avg) — بيبدأ لما يكتمل عدد الجلسات."""
    out = []
    vals = [c for _, c in series]
    run = 0.0
    for i, (d, c) in enumerate(series):
        run += c
        if i >= window:
            run -= vals[i - window]
        if i >= window - 1:
            out.append((d, run / window))
    return out


def align_pair(series, other):
    """أقرب قيمة لكل تاريخ في السلسلة الأولى من السلسلة التانية (بالجلسات المشتركة)."""
    m = {d: c for d, c in other}
    common = [(d, c, m[d]) for d, c in series if d in m]
    return common


def rel_performance(series, index_series, sessions):
    """أداء السهم مقابل المؤشر على نفس النافذة، ومن نفس الجلسات المشتركة."""
    if len(series) < 2 or not index_series:
        return None
    tail = series[-(sessions + 1):] if sessions else series
    common = align_pair(tail, index_series)
    if len(common) < 2:
        return None
    d0, s0, i0 = common[0]
    d1, s1, i1 = common[-1]
    if not (s0 and i0):
        return None
    stock_ret = (s1 / s0 - 1) * 100
    index_ret = (i1 / i0 - 1) * 100
    return {"from": d0, "to": d1, "sessions": len(common),
            "stock": stock_ret, "index": index_ret, "diff": stock_ret - index_ret}


def svg_chart(series, w=360, h=140, sessions=None, label="", segments=None, overlays=None, volumes=None, nontraded=None, cur="جنيه", no_numbers=False):
    """شارت SVG ثابت: بيتكتب في الـHTML، مش بيترسم بالجافاسكريبت.
    لو المقاطع اتقطعت (فجوة في البيانات) كل مقطع بيتعرض لوحده، فمفيش خط بيعبر شهر ناقص."""
    if segments is None:
        pts = series[-sessions:] if sessions else list(series)
        segments = [pts] if pts else []
    segments = [s for s in segments if s]
    flat = [p for seg in segments for p in seg]
    if len(flat) < 2:
        return ""
    vals = [c for _, c in flat]
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        hi = lo + 1
    pad_l, pad_r, pad_t, pad_b = 6, 6, 10, 20
    iw, ih = w - pad_l - pad_r, h - pad_t - pad_b
    n = len(flat) - 1
    pos = {p: i for i, p in enumerate(flat)}
    x_of = lambda p: pad_l + iw * pos[p] / n
    y_of = lambda c: pad_t + ih * (1 - (c - lo) / (hi - lo))
    up = vals[-1] >= vals[0]
    col = "#0a7d32" if up else "#c0261f"
    polylines = []
    for seg in segments:
        pts_s = " ".join(f"{x_of(p):.1f},{y_of(p[1]):.1f}" for p in seg)
        polylines.append(f'<polyline points="{pts_s}" fill="none" stroke="{col}" stroke-width="2" '
                         f'stroke-linejoin="round" stroke-linecap="round"/>')
    first_d, last_d = flat[0][0], flat[-1][0]
    if no_numbers:
        aria = (f"شارت سعر {label} من {ar_date(first_d)} لـ {ar_date(last_d)} — "
                f"لا يوجد سعر منشور لهذا السهم")
    else:
        aria = f"شارت سعر {label} من {ar_date(first_d)} لـ {ar_date(last_d)}، من {n2(lo)} لـ {n2(hi)} {cur}"
    last_y = y_of(flat[-1][1])
    mid_y = pad_t + ih / 2
    # فترات مفيش فيها تداول: بتيجي من ملف السهم (non_trading_spans) بتعريفها المكتوب جنبها.
    # الخط بيفضل متواصل (الفجوة نفسها هي المعلومة)، والفترة بتتظلل ويتكتب عليها مرة واحدة.
    flat_svg = []
    for _d0, _d1, _ns in (nontraded or []):
        sel = [k for k, (d, _) in enumerate(flat) if _d0 <= d <= _d1]
        if not sel:
            continue
        x0, x1 = x_of(flat[sel[0]]), x_of(flat[sel[-1]])
        if x1 - x0 < 1.5:
            x1 = x0 + 1.5
        flat_svg.append(f'<rect x="{x0:.1f}" y="{pad_t:.1f}" width="{x1-x0:.1f}" height="{ih:.1f}" fill="#e8e0d0" opacity="0.55"/>')
        if x1 - x0 >= 54:
            flat_svg.append(f'<text class="ax" x="{(x0+x1)/2:.1f}" y="{pad_t + 12:.1f}" text-anchor="middle">مفيش تداول</text>')
    volume_svg = ""
    VH, VGAP = 40, 8          # شريط الحجم تحت السعر، مش فوقه
    total_h = h + (VH + VGAP if volumes else 0)
    if volumes:
        # شريط الحجم. لو الجلسات أكتر من اللي يتقري على الشاشة، بنجمع كل مجموعة جلسات
        # في عمود واحد بجمع أحجامها — عمود أرفع من نص بكسل بيبقى نقطة مش معلومة.
        MAXBARS = 160
        buckets = []
        step = max(1, len(flat) // MAXBARS)
        for i in range(0, len(flat), step):
            chunk = flat[i:i + step]
            total = sum(volumes.get(p[0], 0) or 0 for p in chunk)
            if total > 0:
                buckets.append((x_of(chunk[0]), x_of(chunk[-1]), total))
        vmax = max((b[2] for b in buckets), default=0)
        if vmax > 0:
            base = pad_t + ih + VGAP + VH     # قاع شريط الحجم
            bars = [f'<line x1="{pad_l}" y1="{base:.1f}" x2="{pad_l+iw}" y2="{base:.1f}" stroke="#e2dbcd" stroke-width="1"/>']
            for x0, x1, total in buckets:
                bh = max(0.8, (total / vmax) * VH)
                bw = max(1.0, x1 - x0)          # مش w — w دي عرض الشارت نفسه
                bars.append(f'<rect x="{x0:.1f}" y="{base - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{col}" opacity="0.38"/>')
            volume_svg = "".join(bars)
    overlay_svg = []
    pos_all = {d: i for i, (d, _) in enumerate(flat)}
    for o in (overlays or []):
        pts = [(pos_all[d], c) for d, c in o["points"] if d in pos_all]
        if len(pts) < 2:
            continue
        s = " ".join(f"{pad_l + iw * i / n:.1f},{y_of(c):.1f}" for i, c in pts)
        overlay_svg.append(f'<polyline points="{s}" fill="none" stroke="{o["colour"]}" stroke-width="1.5" '
                           f'stroke-linejoin="round" stroke-linecap="round" opacity="0.9"/>')
    return (
        f'<svg class="chart" viewBox="0 0 {w} {total_h}" width="100%" height="{total_h}" role="img" '
        f'aria-label="{esc(aria)}" preserveAspectRatio="none">'
        + "".join(flat_svg) +
        f'<line x1="{pad_l}" y1="{mid_y:.1f}" x2="{pad_l+iw}" y2="{mid_y:.1f}" stroke="#e2dbcd" stroke-width="1"/>'
        + "".join(polylines) +
        f'<line x1="{pad_l}" y1="{last_y:.1f}" x2="{pad_l+iw}" y2="{last_y:.1f}" '
        f'stroke="{col}" stroke-width="1" stroke-dasharray="3 3" opacity="0.7"/>'
        f'<circle cx="{x_of(flat[-1]):.1f}" cy="{last_y:.1f}" r="3.4" fill="{col}"/>'
        + "".join(overlay_svg) + volume_svg +
        f"</svg>"
    )



# ---------- صور المشاركة (Open Graph) ----------
SHARE_W, SHARE_H = 1200, 630
BG = (15, 18, 22)
INK = (232, 237, 243)
MUTED = (147, 161, 177)
GOOD = (62, 207, 142)
BAD = (255, 107, 107)


def _font(size, bold=False):
    from PIL import ImageFont
    name = "IBMPlexSansArabic-Bold.ttf" if bold else "IBMPlexSansArabic-Regular.ttf"
    return ImageFont.truetype(os.path.join(ROOT, "fonts", name), size)


# تاريخ إصدار القالب — بيتزود بالإيد لما الشكل أو القالب يتغيّر، وعمره ما بيتغيّر
# مع بناء بيانات عادي. الـlastmod لكل صفحة = الأحدث من (تاريخ محتواها) و(التاريخ ده)،
# فالريديزاين بيبعت إشارة واحدة لكل الموقع، وبناء البيانات اليومي مابيكدبش على جوجل.
TEMPLATE_DATE = "2026-12-30"


EN_BRAND = "Radar El Borsa"   # الاسم الإنجليزي للبراند. مش "EGX Radar" — ده اسم حد تاني.
TG_URL = "https://t.me/radarelborsa"
TG_HANDLE = "t.me/radarelborsa"


def share_card(path, title, price_txt=None, pct_txt=None, sub=None, series=None,
               foot="رادار البورصة · " + TG_HANDLE):
    """كارت مشاركة ١٢٠٠×٦٣٠: اسم الشركة، الرمز، آخر إغلاق، التغيّر، وشارت صغير. كله من نفس الأرقام."""
    try:
        from PIL import Image, ImageDraw
    except Exception as e:
        print("PIL مش موجود — مفيش صور مشاركة:", e)
        return False
    img = Image.new("RGB", (SHARE_W, SHARE_H), BG)
    d = ImageDraw.Draw(img)
    # إطار خفيف
    d.rounded_rectangle([24, 24, SHARE_W - 24, SHARE_H - 24], radius=28, outline=(36, 44, 54), width=2)
    # شريط علوي
    d.rectangle([24, 24, SHARE_W - 24, 34], fill=(76, 154, 255))
    d.text((SHARE_W - 60, 70), "رادار البورصة", font=_font(34, True), fill=INK, anchor="ra")
    d.text((SHARE_W - 60, 118), "البورصة المصرية بلغة تفهمها", font=_font(24), fill=MUTED, anchor="ra")

    # العنوان (اسم الشركة أو عنوان الصفحة)
    size = 62 if len(title) <= 26 else (52 if len(title) <= 34 else 44)
    d.text((SHARE_W - 60, 200), title, font=_font(size, True), fill=INK, anchor="ra")

    if price_txt:
        d.text((SHARE_W - 60, 320), price_txt, font=_font(76, True), fill=INK, anchor="ra")
    if pct_txt:
        col = GOOD if pct_txt.strip().startswith("+") else (BAD if pct_txt.strip().startswith("-") else MUTED)
        d.text((SHARE_W - 60, 430), pct_txt, font=_font(44), fill=col, anchor="ra")
    if sub:
        d.text((SHARE_W - 60, 505), sub, font=_font(26), fill=MUTED, anchor="ra")

    # شارت صغير على الشمال
    if series:
        pts = series[-120:]
        if len(pts) > 2:
            vals = [c for _, c in pts]
            lo, hi = min(vals), max(vals)
            if hi <= lo:
                hi = lo + 1
            x0, y0, x1, y1 = 60, 300, 470, 470
            xy = []
            n = len(vals) - 1
            for i, v in enumerate(vals):
                xy.append((x0 + (x1 - x0) * i / n, y1 - (y1 - y0) * (v - lo) / (hi - lo)))
            col = GOOD if vals[-1] >= vals[0] else BAD
            d.line(xy, fill=col, width=4, joint="curve")
            d.text((60, 490), f"آخر {len(vals)} جلسة", font=_font(22), fill=MUTED, anchor="la")

    d.text((60, SHARE_H - 70), foot, font=_font(24), fill=MUTED, anchor="la")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)
    return True


def share_card_en(path, title, sub=None, foot=None):
    """نفس قالب كارت المشاركة، بالإنجليزي ومن الشمال، لصفحة السجل الإنجليزية."""
    if foot is None:
        foot = EN_BRAND + " · " + TG_HANDLE
    try:
        from PIL import Image, ImageDraw
    except Exception as e:
        print("PIL مش موجود — مفيش صورة إنجليزية:", e)
        return False
    img = Image.new("RGB", (SHARE_W, SHARE_H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([24, 24, SHARE_W - 24, SHARE_H - 24], radius=28, outline=(36, 44, 54), width=2)
    d.rectangle([24, 24, SHARE_W - 24, 34], fill=(76, 154, 255))
    d.text((60, 70), EN_BRAND, font=_font(34, True), fill=INK, anchor="la")
    d.text((60, 118), "The Egyptian market, in plain words", font=_font(24), fill=MUTED, anchor="la")
    size = 62 if len(title) <= 26 else (52 if len(title) <= 34 else 44)
    d.text((60, 230), title, font=_font(size, True), fill=INK, anchor="la")
    if sub:
        d.text((60, 340), sub, font=_font(28), fill=MUTED, anchor="la")
    d.text((60, SHARE_H - 70), foot, font=_font(24), fill=MUTED, anchor="la")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)
    return True


def make_share_images(D, built):
    """صورة لكل صفحة سهم + واحدة للفهرس + واحدة للسجل + واحدة للرئيسية."""
    out = os.path.join(ROOT, "share")
    os.makedirs(out, exist_ok=True)
    made = 0
    for sym in sorted(D.names):
        tk = str((D.names[sym] or {}).get("ticker") or "")
        if tk not in built:
            continue
        nm = D.names[sym]
        name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tk)
        pb = D.price_block(sym)
        series = D.series(sym)
        cw = currency_word(sym)
        if pb:
            price_txt = n2(pb["price"]) + " " + cw
            pct_txt = pct(pb.get("pct"))
            sub = f"{tk} · إغلاق {ar_date(pb.get('date'))}"
        elif series:
            price_txt = n2(series[-1][1]) + " " + cw
            pct_txt = None
            sub = f"{tk} · آخر إغلاق عندنا {ar_date(series[-1][0])}"
        else:
            price_txt, pct_txt, sub = None, None, tk
        if share_card(os.path.join(out, f"{tk}.png"), name, price_txt, pct_txt, sub, series):
            made += 1
    share_card(os.path.join(out, "home.png"), "رادار البورصة",
               None, None, "أسعار البورصة المصرية وسجل إشارات مفتوح")
    share_card(os.path.join(out, "stocks.png"), "أسهم البورصة المصرية",
               None, None, "الأسعار والتغيّر لكل سهم")
    share_card(os.path.join(out, "record.png"), "السجل المفتوح",
               None, None, "كل إشارة ونتيجتها، مفيش رقم بيتعدل")
    share_card_en(os.path.join(out, "record-en.png"), "The open record",
                  "Every published signal and how it ended. No number is edited.")
    print(f"صور مشاركة: {made} لصفحات الأسهم + ٤ صفحات رئيسية")
    return made


def head(title, desc, canonical, extra_ld="", css="../assets/site.css", depth=1,
         og_title=None, og_desc=None, og_image=None, levels=True):
    og_image = og_image or (SITE + "share/home.png")
    # مفتاح المستوى بيتعرض بس على الصفحات اللي فيها محتوى بيتغيّر بالمستوى.
    # learn.html مافيهاش ولا عنصر متعلّم بمستوى، فزرار مش بيعمل حاجة على
    # الصفحة اللي هو فيها بيبان كأنه بايظ. الإعداد نفسه محفوظ من صفحات الأسهم.
    lvl_ui = ('<span class="lvl" role="group" aria-label="مستوى الشرح"><button type="button" data-set-lvl="beginner">مبتدئ</button><button type="button" data-set-lvl="intermediate">متوسط</button><button type="button" data-set-lvl="expert">خبير</button></span>') if levels else ''
    lvl_js = ('<script>document.addEventListener("click",function(e){var b=e.target.closest&&e.target.closest("[data-set-lvl]");if(!b)return;var v=b.getAttribute("data-set-lvl");document.body.setAttribute("data-lvl",v);try{localStorage.setItem("lvl",v)}catch(x){}});</script>') if levels else ''
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(og_title or title)}">
<meta property="og:description" content="{esc(og_desc or desc)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="ar_EG">
<meta property="og:site_name" content="رادار البورصة">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(og_title or title)}">
<meta name="twitter:description" content="{esc(og_desc or desc)}">
<meta name="twitter:image" content="{esc(og_image)}">
{('<link rel="stylesheet" href="' + css + '">') if css else ''}
{extra_ld}
</head>
<body data-lvl="beginner">
<script>try{{var v=localStorage.getItem("lvl");if(v==="intermediate"||v==="expert"||v==="beginner")document.body.setAttribute("data-lvl",v)}}catch(e){{}}</script>
<header class="top">
  <a class="brand" href="{('../' if depth else '')}index.html">رادار البورصة</a>
  <nav>
    <a href="{('../' if depth else '')}stocks.html">الأسهم</a><span class="nsep" aria-hidden="true">·</span>
    <a href="{('../' if depth else '')}record.html">السجل</a><span class="nsep" aria-hidden="true">·</span>
    <a href="{('../' if depth else '')}index.html#learnCard">تعلّم</a>
    {lvl_ui}
  </nav>
</header>
{lvl_js}
<main>
"""


def foot():
    return """</main>
<footer class="foot">
  <p>الأرقام من ملفات الموقع نفسه: إغلاقات الجلسات، وقرارات السجل المختوم، وأسماء الشركات من قائمة البورصة.
  لا يوجد رقم هنا محسوب بالتقدير.</p>
  <p>هذه الصفحة تصف وتسجّل، وليست توصية بشراء أو بيع. والقرار قرارك، والسوق قد ينزل كما قد يطلع.</p>
  <p><a href="../index.html">الرئيسية</a> · <a href="../stocks.html">كل الأسهم</a> · <a href="../record.html">السجل</a> ·
  <a href="{TG_URL}" rel="noopener">القناة على تيليجرام</a></p>
</footer>
<nav class="tabbar" aria-label="تنقل سريع">
  <a href="../stocks.html">الأسهم</a>
  <a href="../record.html">السجل</a>
  <a href="../learn.html">تعلّم</a>
  <span class="tb-lvl" role="group" aria-label="مستوى الشرح"><button type="button" data-set-lvl="beginner">مبتدئ</button><button type="button" data-set-lvl="intermediate">متوسط</button><button type="button" data-set-lvl="expert">خبير</button></span>
</nav>
<script src="../assets/chart.js" defer></script>
</body>
</html>
"""


def breadcrumb_ld(items):
    parts = []
    for i, (name, url) in enumerate(items, 1):
        parts.append(json.dumps({"@type": "ListItem", "position": i, "name": name, "item": url},
                                ensure_ascii=False))
    return ('<script type="application/ld+json">{"@context":"https://schema.org",'
            '"@type":"BreadcrumbList","itemListElement":[' + ",".join(parts) + "]}</script>")


def stock_page(D, sym):
    nm = D.names.get(sym) or {}
    tick = nm.get("ticker") or sym.replace(".CA", "")
    name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tick)
    official = nm.get("ar") or nm.get("en") or name
    sector = nm.get("sector") or ""
    sector_ar = sector_label(sector)
    sector_slug = SECTOR_SLUG.get(sector, "other")
    isin = nm.get("isin") or ""
    series = D.series(sym)
    pb = D.price_block(sym)
    st = window_stats(series)
    url = f"{SITE}stock/{tick}.html"
    # عملة السهم: الرقم والكلمة لازم يتفقوا. FAITA بالدولار واسمه بيقول كده.
    cw = currency_word(sym)

    # ---- الأرقام الأساسية ----
    # السعر المعلن والتغيّر بيتحسبوا من نفس السلسلة اللي الشارت والتحليل بيقروا منها،
    # فمستحيل الصفحة تقول جلسة أحدث من آخر نقطة في شارتها.
    price = st["last"] if st else (pb["price"] if pb else None)
    price_date = st["last_date"] if st else (str(pb.get("date") or "")[:10] if pb else "")
    # التغيّر لازم يكون تغيّر جلسة واحدة: بناخده من ملف الأسعار لما يكون لنفس الجلسة،
    # مش من فرق نقطتين في السلسلة (بينهم ممكن تكون جلسات مش عندنا).
    change = chg_pct = None
    if pb and str(pb.get("date") or "")[:10] == str(price_date)[:10]:
        change, chg_pct = pb.get("change"), pb.get("pct")
    elif len(series) >= 2 and _gap_days(series[-2][0], series[-1][0]) <= 4:
        prev_c = series[-2][1]
        if prev_c:
            change = price - prev_c
            chg_pct = (price / prev_c - 1) * 100

    r1m, r3m, r1y = ret_pct(series, 30), ret_pct(series, 91), ret_pct(series, 365)
    idx_s = D.index_series()
    i1y = index_ret_pct(idx_s, st["last_date"], 365) if st else None
    i3m = index_ret_pct(idx_s, st["last_date"], 91) if st else None

    # ---- حجم التداول: بنكتبه بس لو الملف فيه الرقم. غيابه معناه «السطر مش منطبق»،
    # مش «صفر» — فمفيش شرطة ومفيش صفر.
    vol_rows = ""
    if pb:
        # المتوسط على عدد الجلسات اللي فيها رقم حجم، مش على أيام التقويم — والتسمية بتقول كده.
        # ولو صف السهم نفسه قديم (تاريخه قبل جلسة الملف)، الرقم بيتنسب لجلسة الصف مش للجلسة.
        row_date = str(pb.get("date") or "")[:10]
        sess = str(D.prices.get("asof") or "")[:10]
        stale = bool(row_date and sess and row_date != sess)
        def vol_row(avg, bars, nbars, word):
            if not (isinstance(avg, (int, float)) and avg > 0):
                return ""
            bits = []
            if isinstance(bars, (int, float)) and bars:
                bits.append("محسوب على " + str(int(bars)) + " جلسة فيها حجم")
            if stale:
                bits.append("الرقم من جلسة " + ar_date(row_date))
            tail = (" · " + " · ".join(bits)) if bits else ""
            return (f'<div><dt>متوسط حجم التداول — آخر {nbars} جلسة</dt>'
                    f'<dd><span class="num">{n0(avg)}</span> سهم'
                    + (f'<div class="src">{tail.lstrip(" ·")}</div>' if tail else '')
                    + '</dd></div>')
        vol_rows += vol_row(pb.get("vol_avg_30"), pb.get("vol_bars_30"), "٣٠", "")
        vol_rows += vol_row(pb.get("vol_avg_90"), pb.get("vol_bars_90"), "٩٠", "")

    # ---- الإشارات ----
    sigs = D.signals_for(sym)
    last_sig = sigs[-1] if sigs else None
    closed = [s for s in sigs if (s.get("outcome") or {}).get("state") == "closed"]

    # السهم اللي في unavailable رقمه مش سعر — ده قيمة واقفة من سنة. السبب متسجل في
    # ملف الأسعار وبنستخدمه زي ما هو. القرار هنا بدري عشان كل حاجة تحت (العنوان،
    # الوصف، الشارت، التحليل، حساب التكلفة) تعرف إن مفيش سعر تنشره.
    no_price = sym in (D.prices.get("unavailable") or {})
    no_price_reason = ""
    if no_price:
        no_price_reason = (str(((D.prices.get("unavailable") or {}).get(sym) or {}).get("reason") or "").strip()
                           or "مفيش إغلاق للسهم في ملف الأسعار الأخير")

    # مفيش «اليوم» في العنوان: الرقم آخر إغلاق عندنا، وممكن يكون جلسة قديمة.
    title = (f"سعر سهم {name} ({tick}) | رادار البورصة" if no_price
             else f"سعر سهم {name} ({tick}) — آخر إغلاق وتحليله | رادار البورصة")
    if no_price:
        desc = (f"سعر سهم {name} ({tick}) في البورصة المصرية — لا يوجد سعر منشور لهذا السهم: "
                f"{no_price_reason}. معلومات عن القطاع والتداول، وآخر إشارة منشورة على السهم ونتيجتها.")
    elif price is not None:
        desc = (f"سعر سهم {name} ({tick}) — آخر إغلاق عندنا {n2(price)} {cw}، والتغيّر {pct(chg_pct)} عن آخر إغلاق. "
                f"آخر إشارة منشورة على السهم بتاريخها ونتيجتها، ومعلومات عن القطاع والتداول.")
    else:
        desc = f"سعر سهم {name} ({tick}) في البورصة المصرية، وآخر إشارة منشورة على السهم ونتيجتها."

    # السلسلة الطويلة: ملف السهم لو نزل (خمس سنين)، وإلا history.json.
    long_series, hist_source = D.long_history(sym)
    merged = dict(long_series)
    for d, c in series:                     # السجل والأسعار دول أحدث حاجة عندنا دايمًا
        merged[d] = c
    chart_series = sorted(merged.items())
    calendar = _cal_index(D)
    chart_segments, chart_missing = split_segments(chart_series, calendar)
    chart_sessions = len(chart_series)
    ma50 = moving_average(chart_series, 50)
    ma200 = moving_average(chart_series, 200)
    idx_series = [(str(d)[:10], float(c)) for d, c in zip((D.idx or {}).get("dates") or [],
                                                          (D.idx or {}).get("closes") or [])
                  if isinstance(c, (int, float))]
    _pdata = []
    for _plbl, _pdays in (("شهر", 30), ("٣ شهور", 91), ("سنة", 365)):
        _pr = period_row(chart_series, idx_series, _pdays)
        if _pr:
            _pdata.append((_plbl, _pdays, _pr))
    rel_1y = rel_performance(chart_series, idx_series, 250)
    rel_3m = rel_performance(chart_series, idx_series, 63)
    chart_overlays = [{"points": ma50, "colour": "#8a6d1f"}, {"points": ma200, "colour": "#5b5b8a"}]
    chart_volumes = (getattr(D, "_volumes_cache", {}) or {}).get(sym) or {}
    chart_spans = (getattr(D, "_spans_cache", {}) or {}).get(sym) or []
    flat_note = ""
    if chart_spans:
        _count = ("هذه المنطقة المظللة فترة بلا تداول" if len(chart_spans) == 1 else
                  f"المناطق المظللة ({n0(len(chart_spans))} فترات) فترات بلا تداول")
        _longest = ("" if len(chart_spans) == 1 else "أطولها ")
        _ls = max(chart_spans, key=lambda s: s[2])
        _rule = (getattr(D, "_rule_cache", {}) or {}).get(sym) or ""
        flat_note = (f"{_count} — السعر ثابت عند الإغلاق نفسه والحجم أقل من عُشر المعتاد، "
                     f"فالسعر المتكرر ليس سعرًا جرى التداول عليه. "
                     f"{_longest}من {ar_date(_ls[0])} لـ {ar_date(_ls[1])} ({n0(_ls[2])} جلسة)."
                     + (f'<details class="rulebox"><summary>تعريف الفترة المظللة (من ملف البيانات)</summary>'
                        f'<span class="rule" dir="ltr">{esc(_rule)}</span></details>' if _rule else ""))
    RANGES = [("1m", 30, "شهر"), ("3m", 91, "٣ شهور"), ("1y", 365, "سنة"), ("all", None, "الكل")]
    rng_inputs, rng_labels, rng_bodies = [], [], []
    for _k, _days, _lbl in RANGES:
        if _days:
            _w = period_window(chart_series, _days)
            _start = _w["from"] if _w else chart_series[0][0]
            _pts = [p for p in chart_series if str(p[0])[:10] >= _start] or chart_series[-1:]
        else:
            _pts = chart_series
        _segs = split_segments(_pts, calendar)[0]
        _svg = svg_chart(chart_series, label=name, segments=_segs, cur=cw,
                         overlays=chart_overlays, volumes=chart_volumes, nontraded=chart_spans,
                         no_numbers=no_price)
        # فحص كل شارت على حدة، مش أول واحد بس.
        assert _svg.startswith('<svg class="chart" viewBox="0 0 360 '), f"{sym}/{_k}: عرض الـviewBox غلط"
        assert ('height="188"' if chart_volumes else 'height="140"') in _svg, f"{sym}/{_k}: ارتفاع الشارت مش متوقع"
        assert _svg.count("<polyline") >= 1, f"{sym}/{_k}: الشارت من غير خط"
        if chart_volumes:
            assert _svg.count("<rect") >= 1, f"{sym}/{_k}: فيه أحجام ومفيش أعمدة"
        if chart_spans and _k == "all":
            assert 'fill="#e8e0d0"' in _svg, f"{sym}/{_k}: الملف فيه فترات غير متداولة ومفيش تظليل"
        if no_price:
            _readout = (f"{ar_date(_pts[0][0])} ← {ar_date(_pts[-1][0])} · {n0(len(_pts))} جلسة · "
                        f"لا يوجد سعر منشور لهذا السهم")
        else:
            _readout = (f"{ar_date(_pts[0][0])} ← {ar_date(_pts[-1][0])} · {n0(len(_pts))} جلسة · "
                        f"بين {n2(min(c for _, c in _pts))} و{n2(max(c for _, c in _pts))} {cw} · "
                        f"آخر إغلاق <b>{n2(_pts[-1][1])}</b>")
        rng_inputs.append(f'<input class="rngi" type="radio" name="rng" id="rng-{_k}"'
                          + (' checked' if _k == "1y" else '') + '>')
        rng_labels.append(f'<label for="rng-{_k}">{_lbl}</label>')
        rng_bodies.append(f'<div class="cv cv-{_k}" data-cv="{_k}">{_svg}'
                          f'<div class="readout">{_readout}</div></div>')
    chart_svg = "".join(rng_bodies)
    chart_note = ""
    if chart_missing:
        share = chart_missing / max(1, chart_sessions + chart_missing)
        chart_note = (f"ناقص {n0(chart_missing)} جلسة في الملف، وينقطع الخط عندها بدل أن يمر عليها."
                      if share < 0.05 else
                      f"الملف ناقص فيه {n0(chart_missing)} جلسة من أصل {n0(chart_sessions + chart_missing)} — "
                      f"الخط مقطوع في مواضع كثيرة، فلا تقرأه كسلسلة متصلة.")
    series_json = json.dumps({"dates": [d for d, _ in series], "closes": [c for _, c in series]},
                             ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    ld = breadcrumb_ld([
        ("الرئيسية", SITE),
        (sector_ar or "الأسهم", f"{SITE}sector/{sector_slug}.html"),
        (name, url),
    ])

    if no_price:
        og_title = f"{name} ({tick})"
        og_desc = f"{name} — لا يوجد سعر منشور لهذا السهم. {no_price_reason}."
    elif price is not None:
        og_title = f"{name} ({tick}) — {n2(price)} {cw}"
        og_desc = (f"{name} أغلق عند {n2(price)} {cw} في جلسة {ar_date(price_date)}"
                   + (f"، والتغيّر {pct(chg_pct)} عن الجلسة اللي قبلها" if chg_pct is not None else "")
                   + ". آخر إشارة منشورة على السهم ونتيجتها، ومعلومات التداول.")
    else:
        og_title = f"{name} ({tick})"
        og_desc = desc
    out = [head(title, desc, url, ld, og_title=og_title, og_desc=og_desc,
                og_image=f"{SITE}share/{tick}.png")]
    out.append(f"""<nav class="crumbs" aria-label="مسار الصفحة">
  <a href="../index.html">الرئيسية</a><span class="sep">›</span><a href="../sector/{sector_slug}.html">{esc(sector_ar)}</a><span class="sep">›</span><span>{esc(name)}</span>
</nav>
<h1>سعر سهم {esc(name)} ({esc(tick)}) في البورصة المصرية</h1>
""")

    # 1) السعر
    price_note = f"إغلاق جلسة {ar_date(price_date)}. هذا إغلاق آخر جلسة لدينا، وليس سعرًا لحظيًا."
    if series and price_date and str(series[-1][0])[:10] < str(price_date)[:10]:
        price_note += (f" الشارت والتحليل أسفل آخر جلسة فيهما {ar_date(series[-1][0])}، "
                       f"فلا تقارنهما بالسعر أعلاه.")
    if chart_series and price_date and str(chart_series[-1][0])[:10] > str(price_date)[:10]:
        price_note += (f" الشارت فيه جلسة أحدث: {ar_date(chart_series[-1][0])} بإغلاق "
                       f"{n2(chart_series[-1][1])} {cw} — تلك الجلسة ليست بعد في ملف الأسعار "
                       f"الذي جاء منه الرقم أعلاه، فلا تحسبهما رقمًا واحدًا.")
    if no_price:
        # السبب اتقال في مكان التغيّر، فمفيش سطر تاني يعيد نفس الكلام.
        price_note = ""
    if pb is None and not no_price:
        # السبب الحقيقي بيتكتب زي ما هو متسجل في ملف الأسعار. ممنوع الصفحة تقول
        # «مالوش صف مقبول في تقرير البورصة» — ده اتهام للبورصة بغلط، والغلط عندنا
        # في الفحص. اللي القارئ محتاجه هو سبب الفحص نفسه، مش رأي في التقرير.
        why = (D.prices.get("unavailable") or {}).get(sym) or {}
        stored = str(why.get("reason") or "").strip()
        reason = stored or "مفيش إغلاق للسهم في ملف الأسعار الأخير"
        price_note = (f"آخر إغلاق لدينا للسهم من جلسة {ar_date(price_date)}. {reason}، "
                      f"فالرقم أعلاه أقدم من آخر جلسة لدينا وليس سعرًا لحظيًا. "
                      f"ولا نضع رقمًا غير موجود في الملف.")
    # بنشيل الرقم من الكارت ونسيب السبب مكانه، والشارت بيفضل (السلسلة موجودة).
    # جدول واحد للعائد: نفس النافذة للسهم والمؤشر، وكل صف بيطبع تاريخ البداية
    # اللي اتحسب منه — عشان الرقم يبقى قابل للفحص من غيره.
    _prows = []
    for _lbl, _days, _r in _pdata:
        _prows.append(f'<tr><td class="per"><span class="pl">{_lbl}</span>'
                      f'<span class="pf">من {esc(ar_date(_r["from"]))}</span></td>'
                      f'{cmp_cells(_r)}</tr>')
    cmp_table = "" if (no_price or not _prows) else f"""<table class="t cmp"><caption>السهم مقابل مؤشر EGX30 — نفس النافذة للاتنين، ومن إغلاق آخر جلسة عندنا</caption>
      <thead><tr><th>المدة</th><th>السهم</th><th>EGX30</th><th>الفرق</th></tr></thead>
      <tbody>
        {''.join(_prows)}
      </tbody>
    </table>"""
    # ---- شرح المبتدئين: سبع كتل، كل رقم فيها من قيم الصفحة نفسها ----
    _BEG = {}
    if price is not None and not no_price:
        # سهم سعره أقل من جنيه: خانتان عشريتان بتضيّع الفرق، فالمعادلة المطبوعة
        # ما بتوصلش للنسبة المطبوعة. بنكتب ثلاث خانات تحت الجنيه.
        _px = px
        # سهم عنده سعر ومفيش تغيّر محسوب (شمعة واحدة، أو صف مش معاه إغلاق سابق):
        # كان الكود بيفرمت None وينفجر ويكسر البناء كله. بنكتب شرطة بدل ما نقع.
        _chg_txt0 = (n2(change) if abs(change or 0) >= 0.01
                     else (f"{change:.3f}".rstrip("0").rstrip(".") if change is not None else "—"))
        def _b(*paras):
            return ('<div class="beg">'
                    + ''.join(f'<p>{x}</p>' for x in paras if x) + '</div>')
        # الإغلاق السابق اللي الشرح بيتكلم عليه هو نفسه اللي الصفحة حسبت منه التغيّر:
        # السعر ناقص التغيّر. مش حقل prev في ملف الأسعار — الحقل ده ممكن يكون جلسة
        # أقدم من الجلسة اللي التغيّر محسوب عليها (شفناه بيحصل)، وساعتها المعادلة
        # المطبوعة تطلع نسبة غير النسبة اللي مكتوبة فوق، والقارئ يلاقي الصفحة بتناقض نفسها.
        _pv_c = (price - change) if (change is not None) else None
        if _pv_c is not None and _pv_c <= 0:
            _pv_c = None
        # تاريخ الجلسة السابقة يتقال بس لو آخر نقطتين في السلسلة هما فعلًا الجلستين.
        _pv_d = (series[-2][0]
                 if (len(series) >= 2 and _pv_c is not None
                     and abs(series[-2][1] - _pv_c) <= 0.005) else None)
        _up = (change or 0) > 0
        _chg_abs = _chg_txt0.lstrip("+")
        _BEG["price"] = _b(
            f"الرقم الكبير اللي فوق هو آخر سعر قفل عليه السهم. البورصة بتفتح، والسهم بيتداول ساعات، "
            f"وبعدين الجلسة بتقفل، وآخر سعر اتصرف عليه قبل ما الجلسة تقفل هو «الإغلاق». يعني "
            f"{n2(price)} {cw} دي إغلاق جلسة {ar_date(price_date)}، مش سعر بيتحرك قدامك دلوقتي.",
            "ولو نويت تبيع بعد كده، سعرك هو اللي هتلاقيه على تطبيق وسيطك في اللحظة دي، مش الرقم اللي فوق.")
        if _pv_c and abs(change or 0) < 0.005:
            # جلسة قفلت على نفس سعر اللي قبلها: مفيش فرق يتكتب بإشارة، والكلام بيقول الحقيقة.
            _BEG["change"] = _b(
                f"جلسة {ar_date(_pv_d) if _pv_d else 'اللي قبلها'} قفلت على {_px(_pv_c)} {cw}، "
                f"وجلسة {ar_date(price_date)} قفلت على نفس السعر. يعني مفيش فرق النهاردة: السهم "
                f"اتداول لكن قفل مكانه.",
                "ولو نزل بعد كده، الرقم هيبقى بالسالب، زي -١.٢٪، ومعناها السهم نزل مش طلع. والنزول "
                "ده على الورق، مش خسارة في جيبك إلا يوم ما تبيع بأقل من اللي اشتريت بيه.")
        elif _pv_c:
            _BEG["change"] = _b(
                f"جلسة {ar_date(_pv_d) if _pv_d else 'اللي قبلها'} قفلت على {_px(_pv_c)} {cw}، "
                f"وجلسة {ar_date(price_date)} قفلت على {_px(price)} {cw}. الفرق "
                f"{('+' if _up else '-')}{_chg_abs} {cw}، يعني اللي كان ماسك سهم بقى معاه {_chg_abs} {cw} "
                f"{'زيادة' if _up else 'أقل'} في جلسة واحدة.",
                f'<span class="eq">{_px(price)} ÷ {_px(_pv_c)} − 1 = {pct(chg_pct)}</span>',
                f"والنسبة دي هي نفس الفرق بس بالنسبة، وبتفيدك في حاجة واحدة: المقارنة. سهم بـ١٠ {cw} "
                f"طلع {cw} = ١٠٪، وسهم بـ١٠٠ {cw} طلع {cw} = ١٪. الاتنين زادوا {cw} واحد، بس واحد "
                f"اتحرك عشرة أضعاف التاني.",
                "ولو الرقم بالسالب، زي -١.٢٪، يبقى السهم نزل مش طلع. والنزول ده على الورق، مش خسارة "
                "في جيبك إلا يوم ما تبيع بأقل من اللي اشتريت بيه.")
        if _pdata:
            _rows_txt = "، ".join(
                f"{lbl} من {ar_date(r['from'])} كان {pct(r['stock'])}"
                for lbl, days, r in _pdata)
            _BEG["return"] = _b(
                "العائد معناه: لو واحد اشترى السهم في التاريخ اللي مكتوب جنب المدة، وسابه معاه لحد آخر "
                "جلسة، كان كسب أو خسر كام في المية؟ وده حساب على الورق، مش فلوس في جيبك، وبيبقى فلوس "
                "حقيقية يوم ما تبيع.",
                f"وعشان كده السهم الواحد بيطلع له أكتر من رقم: البداية مختلفة. {_rows_txt}.",
                "والمدة الأطول مش معناها ربح أكبر، معناها البداية أبعد.")
            _mid = _pdata[1] if len(_pdata) > 1 else _pdata[0]
            _BEG["index"] = _b(
                "مؤشر EGX30 رقم بيقيس حركة أكبر ٣٠ شركة في البورصة مع بعض، فبيقولك السوق كله طالع ولا "
                "نازل، مش سهمك لوحده.",
                f"في مدة {_mid[0]}، من {ar_date(_mid[2]['from'])}، السهم عمل {pct(_mid[2]['stock'])} "
                f"والمؤشر عمل {pct(_mid[2]['index'])}، يبقى الفارق {pct(_mid[2]['diff'])}.",
                "الفارق الموجب معناه إن السهم سبق السوق: فلوسك في السهم كانت هتكسب الفرق ده أكتر من "
                "فلوسك في السوق. والسالب معناه إنه اتأخر عن السوق. والاتنين محسوبين من نفس تاريخ "
                "البداية، عشان المقارنة تبقى عدلة.")
        if st:
            _hi_d, _hi_c = st["hi"]
            _lo_d, _lo_c = st["lo"]
            _fh = (price / _hi_c - 1) * 100 if _hi_c else None
            _fl = (price / _lo_c - 1) * 100 if _lo_c else None
            _BEG["hilo"] = _b(
                f"دي أغلى حاجة وأرخص حاجة وصل لها السهم في آخر سنة. أعلى سعر {n2(_hi_c)} {cw} يوم "
                f"{ar_date(_hi_d)}، وأقل سعر {n2(_lo_c)} {cw} يوم {ar_date(_lo_d)}.",
                f"والسهم دلوقتي أقل من أعلى حاجة بـ{pct(_fh, sign=False)}، وأعلى من أقل حاجة "
                f"بـ{pct(_fl, sign=False)}. الرقمين دول بيقولوك السهم واقف فين من مداه: قريب من قمته "
                f"ولا من قاعه.",
                "والقرب من الأعلى مش معناها إنه غالي: ممكن يكون غالي فعلاً، وممكن يكون طلع لأن أرباحه "
                "زادت. الرقم بيقيس المسافة، مش القيمة.")
        # بدايات الشرايط: كل شريط مدى مختلف، والتاريخ اللي بيبدأ منه هو اللي بيفسّر
        # اختلاف الأرقام. بنكتبهم كلهم مرة واحدة بدل «الشريط المختار الآن» — الكلام
        # الثابت على صفحة الشرايط فيها بيتغيّر بيبقى كلام غلط أول ما القارئ يبدّل.
        _starts = []
        for _lbl, _days in (("شهر", 30), ("٣ شهور", 91), ("سنة", 365)):
            _w = period_window(chart_series, _days)
            if _w:
                _starts.append(f"{_lbl} من {ar_date(_w['from'])}")
        if chart_series:
            _starts.append(f"الكل من {ar_date(chart_series[0][0])}")
        _BEG["ranges"] = _b(
            "الشرايط دي بتغيّر مدى الشارت. كل شريط بيوريك نفس السهم من نقطة بداية مختلفة، والعائد "
            "اللي تحت الشارت بيتحسب من البداية دي. والشريط اللي انت مختاره دلوقتي لونه أسود، والسطر "
            "اللي تحت الشارت بيقول من تاريخ كام لتاريخ كام.",
            f"{'، '.join(_starts)}.",
            "فلما تبدّل الشريط وتلاقي الشكل اتغيّر، السبب إن البداية اتغيّرت، مش إن الحساب اتغيّر.")
        # الشارت: الكلام لازم يوصف اللي مرسوم فعلاً. لون الخط بيتغيّر مع اتجاه المدى،
        # وأعمدة الحجم مش موجودة لكل سهم، والتظليل بيبان بس لو الملف فيه فترات بلا تداول.
        _vol_line = (" والأعمدة الفاتحة اللي تحت الخط هي حجم التداول: كمية الأسهم اللي اتداولت في "
                     "الجلسة، عمود لكل جلسة، والعمود الكبير معناه يوم فيه حركة." if chart_volumes else "")
        _gap_line = ("ولو الخط اتقطع، السبب جلسات مش موجودة في ملفنا، وإحنا مش بنوصل بين نقطتين مش "
                     "عارفين اللي بينهم." if chart_missing else "")
        _BEG["chart"] = _b(
            "الخط اللي في النص هو سعر إغلاق السهم في كل جلسة، وكل نقطة فيه جلسة. لونه أخضر لو آخر "
            "جلسة في المدى اللي شايفه أعلى من أول جلسة فيه، وأحمر لو أقل، فاللون بيقولك المدى ده طالع "
            "ولا نازل.",
            "والخطين الرفيعين التانيين متوسطات: متوسط آخر ٥٠ جلسة (الذهبي) ومتوسط آخر ٢٠٠ جلسة "
            "(البنفسجي). المتوسط مش سعر، ده متوسط إغلاقات جلسات كتير، ووظيفته يشيل دوشة الجلسة الواحدة "
            "وتوريك الاتجاه: الخط الأخضر فوق المتوسط معناها إن السهم بيتحرك أعلى من معدله في الفترة دي. "
            "ولو المدى قصير، المتوسط الطويل مبيبانش لأنه محتاج ٢٠٠ جلسة قبله.",
            "والخط المتقطع الأفقي هو آخر إغلاق، عشان تعرف بسرعة السهم فوقه ولا تحته." + _vol_line,
            _gap_line)
    # ---- مستوى خبير: أرقام فقط، لا نصوص. ما يراه القارئ هنا لا يراه في متوسط. ----
    _EXP = {}
    if price is not None and not no_price:
        # ١) متوسطات ٥٠ و٢٠٠ كأرقام، وتواريخها
        if ma50 and ma200:
            _m50d, _m50v = ma50[-1]
            _m200d, _m200v = ma200[-1]
            _EXP["ma"] = (f'<div class="exp"><dl class="facts">'
                          f'<div><dt>متوسط ٥٠ جلسة</dt><dd class="num">{px(_m50v)} {cw}</dd>'
                          f'<span class="when">{ar_date(_m50d)}</span></div>'
                          f'<div><dt>متوسط ٢٠٠ جلسة</dt><dd class="num">{px(_m200v)} {cw}</dd>'
                          f'<span class="when">{ar_date(_m200d)}</span></div>'
                          f'<div><dt>الإغلاق ÷ متوسط ٥٠</dt><dd class="num">'
                          f'{(price / _m50v):.3f}×</dd></div>'
                          f'<div><dt>الإغلاق ÷ متوسط ٢٠٠</dt><dd class="num">'
                          f'{(price / _m200v):.3f}×</dd></div>'
                          f'</dl></div>')
        # ٢) سلسلة الجلسات كاملة كجدول
        # آخر ٢٥٠ جلسة (سنة تداول) — جدول ١٢١٠ صف في <details> على الموبايل مش بيتفتح
        # تاني، والسطور اللي حد عايزها هي الأحدث. العنوان بيقول الباقي كام.
        _tail = chart_series[-250:]
        _srows = []
        for _i, (_d, _c) in enumerate(_tail):
            _pv = _tail[_i - 1][1] if _i else None
            _ch = f"{(_c / _pv - 1) * 100:+.2f}%" if _pv else "—"
            _srows.append(f'<tr><td class="num">{esc(str(_d)[:10])}</td>'
                          f'<td class="num">{px(_c)}</td><td class="num">{_ch}</td></tr>')
        _ssum = (f"آخر {n0(len(_tail))} جلسة من {n0(len(chart_series))}"
                 if len(chart_series) > len(_tail) else f"سلسلة الجلسات كاملة ({n0(len(chart_series))} جلسة)")
        _EXP["series"] = ('<div class="exp"><details><summary>سلسلة الجلسات — '
                          f'{_ssum}</summary>'
                          '<div class="serieswrap"><table class="t"><thead><tr>'
                          '<th>الجلسة</th><th>الإغلاق</th><th>التغيّر</th></tr></thead><tbody>'
                          + "".join(_srows) + '</tbody></table></div></details></div>')
        # ٣) الحجم مع عدد الجلسات وراء كل متوسط
        _vrows = []
        _pbd = pb or {}
        for _lbl, _avg, _n in (("٣٠ جلسة", _pbd.get("vol_avg_30"), _pbd.get("vol_bars_30")),
                               ("٩٠ جلسة", _pbd.get("vol_avg_90"), _pbd.get("vol_bars_90"))):
            _vrows.append(f'<tr><td>{_lbl}</td><td class="num">{n0(_avg) if _avg else "—"}</td>'
                          f'<td class="num">{n0(_n) if _n else "—"}</td></tr>')
        # جدول كله شرطات مش معلومة، هو ضوضاء: مفيش صف حجم واحد عندنا لهذا السهم.
        if _pbd.get("vol_avg_30") or _pbd.get("vol_avg_90"):
            _EXP["vol"] = ('<div class="exp"><table class="t"><caption>متوسط الحجم وعدد الجلسات '
                           'التي حُسب عليها</caption><thead><tr><th>المدة</th><th>متوسط الحجم</th>'
                           '<th>جلسات فيها حجم</th></tr></thead><tbody>'
                           + "".join(_vrows) + '</tbody></table></div>')
        # ٤) سجل الإشارات كامل
        if sigs:
            _grows = []
            for _sg in reversed(sigs):
                _oc = _sg.get("outcome") or {}
                _grows.append(f'<tr><td class="num">{esc(str(_sg.get("session") or _sg.get("date") or "")[:10])}</td>'
                              f'<td>{esc({"BUY": "شراء", "WAIT": "انتظار", "HOLD": "إمساك"}.get(str(_sg.get("action") or ""), "—"))}</td>'
                              f'<td class="num">{n2(_sg.get("price")) if _sg.get("price") else "—"}</td>'
                              f'<td>{esc({"open": "مفتوحة", "closed": "مغلقة"}.get(str(_oc.get("state") or ""), "—"))}' + (f' {pct(_oc.get("return_pct"))}' if _oc.get("return_pct") is not None else '') + '</td></tr>')
            _EXP["sigs"] = ('<div class="exp"><table class="t"><caption>سجل الإشارات كامل '
                            f'({n0(len(sigs))} إشارة)</caption><thead><tr><th>الجلسة</th>'
                            '<th>القرار</th><th>السعر</th><th>النتيجة</th></tr></thead><tbody>'
                            + "".join(_grows) + '</tbody></table></div>')
    for _k in ("ma", "series", "vol", "sigs"):
        _EXP.setdefault(_k, "")

    for _k in ("price", "change", "return", "index", "hilo", "ranges", "chart"):
        _BEG.setdefault(_k, "")

    if price is not None:
        cls = "up" if (chg_pct or 0) > 0 else ("down" if (chg_pct or 0) < 0 else "")
        if no_price:
            _why = (D.prices.get("unavailable") or {}).get(sym) or {}
            _reason = str(_why.get("reason") or "").strip() or "مفيش إغلاق للسهم في ملف الأسعار الأخير"
            chg_html = ('<div class="chg"><span class="small">' + esc(_reason) +
                        ' — ولا نضع رقمًا مكانه، لأن رقمًا ثابتًا تحت تاريخ جلسة يبدو سعرًا وليس سعرًا.</span></div>')
        elif chg_pct is None:
            chg_html = '<div class="chg"><span class="small">التغيّر غير معروف — لا يوجد إغلاق سابق للسهم في ملف الأسعار</span></div>'
        else:
            # سهم سعره أقل من جنيه: تغيّر أقل من قرش بيتقرب لصفر، والصفر جانب نسبة
            # غير صفرية يبان تناقض. فبنكتب ثلاث خانات عشرية بدل خانتين.
            _chg_txt = _chg_txt0
            chg_html = ('<div class="chg ' + cls + '"><span class="num">' + pct(chg_pct) + '</span>'
                        '<span class="small">· <span class="num">' + ('+' if (change or 0) > 0 else '') + _chg_txt + '</span> ' + cw + '</span></div>')
        out.append(f"""<section class="card">
  {('<h2>لا يوجد سعر منشور لهذا السهم</h2>' if no_price else '<h2>آخر إغلاق لدينا — جلسة ' + esc(ar_date(price_date)) + '</h2>')}
  <div class="pricerow">
    <div class="big {cls}"><span class="num">{'—' if no_price else n2(price)}</span> <span class="cur">{'' if no_price else cw}</span></div>
    {chg_html}
  </div>
  <p class="src">{price_note}</p>
  {_BEG["price"]}
  {_BEG["change"]}
  <div class="chartbox">
    {''.join(rng_inputs)}
    <div class="ranges" role="group" aria-label="مدى الشارت">{''.join(rng_labels)}</div>
    {_BEG["ranges"]}
    {chart_svg}
    <div class="malegend"><span class="ma50">متوسط ٥٠ جلسة</span> <span class="ma200">متوسط ٢٠٠ جلسة</span> <span class="maclose">الإغلاق</span>{'<span class="mavol">الحجم</span>' if chart_volumes else ''}</div>
        <div class="hintbar">الشارت من {esc(hist_source)} — كل ما لدينا لهذا السهم، وليس تاريخه كله. {chart_note}</div>
        {f'<p class="src">{flat_note}</p>' if flat_note else ''}
    {cmp_table}
    {_EXP["ma"]}
    {_EXP["vol"]}
    {_BEG["return"]}
    {_BEG["index"]}
    {_BEG["hilo"]}
    {_EXP["sigs"]}
    <p class="hintbar">المتوسطات: متوسط إغلاق آخر ٥٠ وآخر ٢٠٠ جلسة على السلسلة نفسها. والمقارنة: الجلسات المشتركة نفسها بين السهم والمؤشر، لا تاريخان مختلفان.</p>
    {_BEG["chart"]}
  </div>
  <p class="src">الشارت من إغلاقات الجلسات الموجودة في الملفات (آخر جلسة {ar_date(series[-1][0])}). الأخبار والأرقام تتأخر جلسة أو أكثر، وذلك مكتوب في السجل.</p>
  {_EXP["series"]}
  <script type="application/json" id="series-{esc(tick)}">{series_json}</script>
</section>
""")

    # 2) التحليل
    if st:
        hi_d, hi_c = st["hi"]
        lo_d, lo_c = st["lo"]
        from_hi = (st["last"] / hi_c - 1) * 100 if hi_c else None
        from_lo = (st["last"] / lo_c - 1) * 100 if lo_c else None
        sentences = []
        sentences.append(
            f"آخر سعر لدينا {n2(st['last'])} {cw} في جلسة {ar_date(st['last_date'])}. "
            f"أعلى سعر في آخر سنة كان {n2(hi_c)} {cw} ({ar_date(hi_d)})، وأقل سعر كان {n2(lo_c)} {cw} ({ar_date(lo_d)}).")
        if from_hi is not None and from_lo is not None:
            sentences.append(
                f"أي أن السهم الآن نازل عن أعلى سعر بلغه بـ{pct(from_hi, sign=False)}، "
                f"وصاعد عن أقل سعر بلغه بـ{pct(from_lo, sign=False)}.")
        if r1y is not None:
            s = f"ولو كنت شاريًا للسهم من سنة إلى آخر جلسة، لكان {pct(r1y)}."
            if i1y is not None:
                diff = r1y - i1y
                s += (f" والأموال نفسها في مؤشر EGX30 كانت {pct(i1y)}، "
                      f"أي أن السهم {'فرق فوق' if diff > 0 else 'فرق تحت'} المؤشر بـ{pct(abs(diff), sign=False)}.")
            sentences.append(s)

        rows5 = []
        gaps = False
        base_i = len(series) - 5
        for k in range(max(0, base_i), len(series)):
            d, c = series[k]
            prev = series[k - 1][1] if k > 0 else None
            gap = _gap_days(series[k - 1][0], d) if k > 0 else 0
            if k > 0 and gap > 4:
                gaps = True
            ch = ((c / prev - 1) * 100) if (prev and gap <= 4) else None
            rows5.append(f'<tr><td>{esc(ar_date(d))}</td><td class="num">{n2(c)}</td>'
                         f'<td class="num">{pct(ch) if ch is not None else "—"}</td></tr>')
        rows5_html = "".join(rows5)
        if gaps:
            rows5_html += ('<tr><td colspan="3" class="src">الشرطة معناها إن بين الجلستين جلسات '
                           'مش موجودة في ملف الإغلاقات عندنا، فمش بنحسب تغيّر بينهم.</td></tr>')
        _lead = (f"لا يوجد سعر منشور لهذا السهم — {no_price_reason}. فلا تحليل سعري نبنيه على رقم ثابت، "
                 f"ولا عائد نحسبه على إغلاق ليس سعرًا." if no_price else ' '.join(esc(x) for x in sentences))
        _tables = "" if no_price else f"""<table class="t">
    <caption>آخر ٥ جلسات</caption>
    <thead><tr><th>الجلسة</th><th>الإغلاق</th><th>التغيّر</th></tr></thead>
    <tbody>
      {''.join(rows5_html)}
    </tbody>
  </table>"""
        out.append(f"""<section class="card">
  <h2>تحليل سهم {esc(name)}</h2>
  <p>{_lead}</p>
  {_tables}
  <dl class="facts">
    <div><dt>القطاع</dt><dd><a href="../sector/{sector_slug}.html">{esc(sector_ar)}</a></dd></div>
    <div><dt>الرمز</dt><dd class="num">{esc(tick)}</dd></div>
    <div><dt>الكود الموحد (ISIN)</dt><dd class="num">{esc(isin)}</dd></div>
    <div><dt>الاسم الرسمي</dt><dd>{esc(official)}</dd></div>
    {vol_rows}
  </dl>
</section>
""")

    # 3) آخر إشارة
    if last_sig:
        o = last_sig.get("outcome") or {}
        t2 = D.card_targets.get(sym)
        levels = [
            ("منطقة الدخول", f"{n2(last_sig['entry_low'])} – {n2(last_sig['entry_high'])}" if last_sig.get("entry_low") else "—"),
            ("الهدف الأول", n2(last_sig["target1"]) if last_sig.get("target1") else "—"),
        ]
        if t2:
            levels.append(("الهدف الثاني", n2(t2)))
        _card = D.card_levels.get(sym) or {}
        # منطقة الوقف من الكارت نفسه — نفس اللي الصفحة الرئيسية بتعرضه.
        # سطر السجل بيقول مستوى الإبطال الواحد؛ لو مفيش كارت بنرجعله.
        if _card.get("stop_low") is not None and _card.get("stop_high") is not None:
            _stop = f'{n2(_card["stop_low"])} – {n2(_card["stop_high"])}'
        elif last_sig.get("invalidation"):
            _stop = n2(last_sig["invalidation"])
        elif _card.get("stop_high") is not None:
            _stop = n2(_card["stop_high"])
        elif _card.get("stop_low") is not None:
            _stop = n2(_card["stop_low"])
        else:
            _stop = "—"
        levels.append(("الوقف", _stop))

        if o.get("state") == "closed":
            state_txt = (f"اتقفلت في {ar_date(o.get('date'))} على {n2(o.get('price'))} {cw}، "
                         f"والنتيجة {pct(o.get('return_pct'))}"
                         + (f" ({esc(o.get('reason'))})" if o.get("reason") else "") + ".")
        elif o.get("state") == "open":
            state_txt = f"لم تُغلق بعد. آخر متابعة في السجل كانت على إغلاق {ar_date(last_sig.get('session'))}."
        else:
            state_txt = "النتيجة لسه مش واضحة في السجل."

        out.append(f"""<section class="card sig">
  <h2>آخر إشارة على السهم</h2>
  <p class="sighead"><b>إشارة {esc(ar_date(last_sig.get('session')))}</b> — {esc({'BUY':'فرصة شراء','SELL':'فرصة بيع','WAIT':'انتظار','HOLD':'إمساك'}.get(str(last_sig.get('action')).upper(), str(last_sig.get('action'))))}</p>
  <dl class="facts">
    {''.join(f'<div><dt>{esc(k)}</dt><dd class="num">{esc(v)}</dd></div>' for k, v in levels)}
    <div><dt>سعر الجلسة</dt><dd class="num">{n2(last_sig.get('price')) if last_sig.get('price') else '—'}</dd></div>
  </dl>
  <p><b>النتيجة:</b> {state_txt}</p>
  <p class="src">الإشارة من السجل المختوم، بتاريخها كما نزلت. لا تُعدَّل إشارة بعد النشر، والنتيجة تُضاف إليها.</p>
  <p><a href="../record.html">اطّلع على السجل كاملًا، وكيف يُختم</a></p>
</section>
""")
        if len(sigs) > 1:
            rows = []
            for s in reversed(sigs):
                oo = s.get("outcome") or {}
                act = {"BUY": "شراء", "SELL": "بيع", "WAIT": "انتظار", "HOLD": "إمساك"}.get(str(s.get("action")).upper(), s.get("action"))
                if oo.get("state") == "closed":
                    res = f"{pct(oo.get('return_pct'))} · {ar_date(oo.get('date'))}"
                elif oo.get("state") == "open":
                    res = "مفتوحة"
                else:
                    res = "مش واضحة"
                rows.append(f"<tr><td>{esc(ar_date(s.get('session')))}</td><td>{esc(act)}</td>"
                            f"<td class='num'>{n2(s.get('price')) if s.get('price') else '—'}</td>"
                            f"<td>{esc(res)}</td></tr>")
            out.append(f"""<section class="card">
  <h2>كل إشارات السهم في السجل</h2>
  <p>ظهر هذا السهم في السجل {esc(plural(len(sigs), 'مرة واحدة', 'مرتين', '{n} مرات', '{n} مرة'))}،
  منها {len(closed)} أُغلقت و{len(sigs) - len(closed)} لم تُغلق بعد.</p>
  <table class="t">
    <caption>كل سطر بتاريخه ونتيجته</caption>
    <thead><tr><th>الجلسة</th><th>القرار</th><th>السعر</th><th>النتيجة</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</section>
""")
    else:
        out.append("""<section class="card sig">
  <h2>آخر إشارة على السهم</h2>
  <p><b>لا توجد إشارة منشورة لهذا السهم حتى الآن.</b></p>
  <p class="src">هذا لا يعني أن السهم سيئ ولا جيد — بل يعني أن قواعدنا لم تختره في الجلسات الماضية. والسجل يسجّل ما نُشر فقط.</p>
</section>
""")

    # 4) إزاي تشتري
    if price is not None:
        for10 = price * 10
        cost_line = ('لا يوجد سعر منشور لهذا السهم نحسب عليه تكلفة. والسعر الذي تجده على منصة وسيطك '
                     'هو ما تحسب به، والعمولة تختلف من وسيط إلى وسيط.'
                     if no_price else
                     f'سهم واحد بسعر آخر جلسة ({n2(price)} {cw}) دون عمولة. عشرة أسهم = '
                     f'<span class="num">{n2(for10)}</span> {cw} + عمولة الوسيط. '
                     f'والعمولة تختلف من وسيط إلى وسيط، فاسأل وسيطك عنها.')
        out.append(f"""<section class="card">
  <h2>كيف تشتري سهم {esc(name)}</h2>
  <ol class="steps">
    <li><b>حساب عند وسيط مرخّص.</b> أي بنك أو شركة سمسرة مرخّصة من الهيئة العامة للرقابة المالية تفتح لك حساب تداول. وهذا الموقع ليس وسيطًا، ولا تسجيل عليه ولا أموال تُرسل.</li>
    <li><b>الكود الموحد للسهم {esc(isin)}.</b> هذا رقم ثابت يميّز الشركة عند أي وسيط، وهو أدق من الاسم لأن أسماء كثيرة تتشابه.</li>
    <li><b>الرمز على منصة الوسيط {esc(tick)}.</b> تبحث به أو باسم الشركة داخل تطبيق الوسيط لديك.</li>
    <li><b>حساب التكلفة.</b> {cost_line}</li>
  </ol>
  <p class="src">الأسعار إغلاق جلسة، لا سعر تنفيذ. والسعر الذي ستشتري به هو ما تجده على منصة وسيطك وقت الأمر.</p>
</section>
""")

    # روابط
    peers = [s for s in D.names if (D.names[s].get("sector") == sector) and s != sym]
    peers.sort(key=lambda s: display_name(D.names[s].get("ar"), D.names[s].get("en")))
    # أقرب ٥ أسهم في نفس القطاع: خطوة تانية للقارئ، ومسار تاني للزاحف.
    peer_links = []
    for ps in peers[:5]:
        ptick = str((D.names[ps] or {}).get("ticker") or "")
        if re.match(r"^[A-Z0-9]{1,6}$", ptick):
            peer_links.append(f'<a href="../stock/{ptick}.html">{esc(display_name(D.names[ps].get("ar"), D.names[ps].get("en") or ptick))}</a>')
    peers_html = ('<p>أسهم قريبة من نفس القطاع: ' + " · ".join(peer_links) + '</p>') if peer_links else ""
    out.append(f"""<section class="card">
  <h2>أسهم تانية في قطاع {esc(sector_ar)}</h2>
  {peers_html}
  <p><a href="../sector/{sector_slug}.html">كل أسهم قطاع {esc(sector_ar)} بأسعارها</a>
  ({esc(plural(len(peers) + 1, 'سهم واحد', 'سهمين', '{n} أسهم', '{n} سهم'))} في القطاع).</p>
  <p><a href="../stocks.html">كل أسهم البورصة المصرية</a> · <a href="../record.html">السجل المفتوح</a> ·
  <a href="../index.html#learnCard">دروس للمبتدئين</a></p>
</section>
""")

    out.append(foot())
    return "".join(out), tick


FIND_SCRIPT = """<script>
(function () {
  var q = new URLSearchParams(location.search).get("q");
  if (!q) return;
  var t = q.trim().toLowerCase();
  if (!t) return;
  var rows = document.querySelectorAll("table.t tbody tr");
  var shown = 0;
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    var hay = ((r.getAttribute("data-ar") || "") + " " + (r.getAttribute("data-en") || "") + " " + (r.getAttribute("data-tk") || "")).toLowerCase();
    var hit = hay.indexOf(t) >= 0;
    r.hidden = !hit;
    if (hit) shown++;
  }
  var n = document.getElementById("findnote");
  if (n) {
    n.hidden = false;
    n.textContent = shown ? ("نتايج البحث عن " + q + ": " + shown + " سهم. امسح البحث عشان تشوف القايمة كلها.")
                          : ("مفيش سهم بالاسم ده. جرّب الاسم العربي أو الرمز، أو امسح البحث عشان تشوف القايمة كلها.");
  }
  var inp = document.getElementById("q");
  if (inp) inp.value = q;
})();
</script>"""



# ---------- learn.html: التعلّم من الأول ----------
# المحتوى من learn.json نفسه. الأمثلة اللي فيها أرقام محفظة ({qty} و{weight} و{vol} ...)
# مابتتكتبش هنا لأنها أرقام محفظة حد، ومش من حقنا نخترعها: بنسيب الجملة العامة
# وبنقول الأرقام بتتحسب فين. كل رقم بيتطبع هنا موجود في ملفات الموقع.
LEARN_OVERRIDES = {
    ("weight", 1): "قيمتهم، ونسبة كل سهم من إجمالي فلوسك، بتتحسب على الأسهم اللي عندك انت في صفحة محفظتي.",
    ("vol", 1): "الرقم ده لكل سهم في صفحته، وبيتقاس على آخر سنتين من التغيّر اليومي.",
    ("dd", 1): "أقصى تراجع لكل سهم مكتوب في صفحته، محسوب من قمة لأقل نقطة بعدها.",
    ("beta", 1): "بيتا كل سهم مكتوبة في صفحته، وتُقاس على خط سوق متوسط متساوي الأوزان، لا على مؤشر EGX30.",
    ("orders", 1): "أمر محدد بسعر تحدده أنت: لا يُنفَّذ إلا إذا وصل إليه السوق أو تجاوزه.",
}


def bd(v):
    return f"<bdi>{v}</bdi>"


def fix_range_html(txt):
    """نفس قاعدة المدى: (أ و ب) بتطلع مقلوبة في RTL — بنكتبها (من أ لـ ب)."""
    import re as _re
    return _re.sub(r"\((\d[\d.,]*)\s+و\s+(\d[\d.,]*)\)", r"(<bdi>من \1 لـ \2</bdi>)", txt)


LEARN_CSS = """@font-face{font-family:'Noto Naskh Arabic';font-style:normal;font-weight:400;font-display:swap;src:url(fonts/naskh-400.woff2) format('woff2')}
@font-face{font-family:'Noto Naskh Arabic';font-style:normal;font-weight:700;font-display:swap;src:url(fonts/naskh-700.woff2) format('woff2')}
:root{--bg:#faf8f4;--ink:#14110d;--mut:#6f6659;--line:#e2dbcd;--card:#fffdf9}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:'Noto Naskh Arabic',serif;font-size:19px;line-height:1.95}
.wrap{max-width:680px;margin:0 auto;padding:22px 18px 64px}
a{color:inherit}
.crumbs{font-size:14px;color:var(--mut);margin-bottom:18px}
.crumbs a{color:var(--mut)}
h1{font-size:30px;line-height:1.45;margin:6px 0 10px}
h2{font-size:23px;line-height:1.5;margin:0 0 10px}
.lead{font-size:19px;color:var(--ink);margin:0 0 6px}
.mut{color:var(--mut);font-size:15px;margin:0 0 4px}
.k{font-size:12.5px;color:var(--mut);letter-spacing:0;margin:0}
.lesson{margin:0 0 46px}
.lesson p{margin:0 0 12px}
.glossary{margin-top:10px}
.glossary dl{margin:0}
.term{border-top:1px solid var(--line);padding:18px 0}
.term dt{font-weight:700;font-size:20px}
.term dt span{display:block;font-weight:400;font-size:13px;color:var(--mut)}
.term dd{margin:8px 0 0;font-size:17px;color:var(--ink)}
.term dd p{margin:0 0 8px}
.toc{border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:0 0 30px;background:var(--card)}
.toc p{margin:0 0 8px}
.toc ol{margin:0;padding-inline-start:22px;font-size:16px;line-height:2}
.toc a{text-decoration:none;border-bottom:1px solid var(--line)}
.part{margin:44px 0 18px;padding-top:16px;border-top:1px solid var(--line)}
.part h2{margin:0 0 6px}
.key{border-inline-start:3px solid var(--ink);padding:2px 12px;margin:14px 0 10px;font-weight:700;font-size:18px;line-height:1.8}
.callout{border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:12px 0;background:var(--card);font-size:16.5px;line-height:1.85}
.callout b{display:block;margin:0 0 4px;font-size:15px}
.src{font-size:13.5px;color:var(--mut);margin:12px 0 0;line-height:1.8}
.src p{margin:0 0 2px}
.src ul{margin:0;padding-inline-start:18px}
.src li{margin:0 0 3px}
.src a{color:var(--mut);border-bottom:1px solid var(--line)}
.gaps{border-top:1px solid var(--line);margin:26px 0 0;padding-top:16px}
.gaps ul{margin:8px 0 0;padding-inline-start:22px;font-size:16.5px;line-height:1.9}
.links{margin-top:40px;border-top:1px solid var(--line);padding-top:18px}
.links p{margin:0;font-size:17px}
footer{margin-top:44px;border-top:1px solid var(--line);padding-top:18px;font-size:14px;color:var(--mut);line-height:1.9}
"""


def track_html(D):
    """المسار الصفري: من فتح حساب لحد البيع. كل درس section لوحده بـ id ثابت،
    عشان الكارت يقدر يشاور على الدرس بدل ما يحط الشرح بين قوسين."""
    tr = D.track or {}
    lessons = tr.get("lessons") or []
    parts = tr.get("parts") or []
    if not lessons:
        return "", ""
    order = {l.get("id"): i + 1 for i, l in enumerate(lessons)}
    toc_items = "".join(
        f'<li><a href="#track-{esc(l.get("id"))}">{esc(l.get("title"))}</a></li>' for l in lessons)
    toc = ('<div class="toc" id="track">'
           f'<p><b>المسار الصفري</b> · {esc(tr.get("note") or "")}</p>'
           f'<ol>{toc_items}</ol></div>')
    blocks = []
    for part in parts:
        group = [l for l in lessons if l.get("part") == part.get("id")]
        if not group:
            continue
        blocks.append(
            f'<section class="part" id="track-part-{esc(part.get("id"))}">'
            f'<p class="k">{esc(part.get("label"))}</p>'
            f'<h2>{esc(part.get("title"))}</h2>'
            f'<p class="mut">{esc(part.get("lead") or "")}</p></section>')
        for l in group:
            n = order.get(l.get("id"))
            body = "".join(f'<p>{fix_range_html(esc(x))}</p>' for x in (l.get("body") or []))
            key = f'<p class="key">{fix_range_html(esc(l.get("key")))}</p>' if l.get("key") else ""
            co = l.get("callout") or {}
            call = (f'<div class="callout"><b>{esc(co.get("title"))}</b>'
                    f'{fix_range_html(esc(co.get("text")))}</div>') if co else ""
            srcs = "".join(
                f'<li><a href="{esc(x.get("href"))}">{esc(x.get("label"))}</a></li>'
                for x in (l.get("sources") or []))
            src = f'<div class="src"><p>المصادر</p><ul>{srcs}</ul></div>' if srcs else ""
            # الدرس يقدر يشاور على حاجة يجربها بنفسه (زي المحاكاة). الرابط بيانات في
            # track.json مش سطر مزروع في الـHTML، عشان يعيش بعد كل إعادة بناء.
            ct = l.get("cta") or {}
            cta = (f'<p class="cta"><a href="{esc(ct.get("href"))}">{esc(ct.get("label"))}</a></p>'
                   if ct.get("href") and ct.get("label") else "")
            blocks.append(
                f'<section class="lesson" id="track-{esc(l.get("id"))}">'
                f'<p class="k">{esc(part.get("label"))} · الدرس {bd(str(n))} من {bd(str(len(lessons)))}</p>'
                f'<h2>{esc(l.get("title"))}</h2>{body}{key}{call}{cta}{src}</section>')
    gaps = tr.get("gaps") or []
    if gaps:
        items = "".join(f"<li>{esc(g)}</li>" for g in gaps)
        blocks.append(
            '<section class="gaps" id="track-gaps"><h2>إيه اللي مش في المسار</h2>'
            '<p class="mut">اللي مش مكتوب هنا مش موجود، ومكان الفراغ أهم من رقم متألّف.</p>'
            f'<ul>{items}</ul></section>')
    return toc, "".join(blocks)


def learn_page(D):
    """learn.html — شرح المصطلحات والدروس من learn.json، بنفس خط الصفحة الرئيسية."""
    learn = D.learn or {}
    terms = learn.get("terms") or []
    lessons = learn.get("lessons") or []
    sess = ar_date(D.prices.get("asof"))
    ex_sym, ex_price, ex_pct = None, None, None
    for c in (D.signals_public.get("cards") or []):
        sym = c.get("symbol")
        pb = D.price_block(sym) if sym else None
        if pb:
            ex_sym = sym
            ex_price, ex_pct = pb["price"], pb.get("pct")
            break
    ex_tick = (D.names.get(ex_sym) or {}).get("ticker") if ex_sym else None
    ex_name = display_name((D.names.get(ex_sym) or {}).get("ar"), (D.names.get(ex_sym) or {}).get("en")) if ex_sym else ""

    def fill(text, lid, idx):
        if (lid, idx) in LEARN_OVERRIDES:
            return LEARN_OVERRIDES[(lid, idx)]
        out = text.replace("{session}", sess)
        if ex_sym:
            out = out.replace("{name}", ex_name).replace("{price}", n2(ex_price)).replace("{pct}", pct(ex_pct))
        if "{" in out:          # أي رقم محفظة لسه placeholder → مش بنطبع جملة فيها قوس فاضي
            return None
        return out

    track_toc, track_blocks = track_html(D)

    lesson_html = []
    for li, les in enumerate(lessons, 1):
        steps = []
        for si, st in enumerate(les.get("steps") or []):
            filled = fill(st, les.get("id"), si)
            if filled:
                steps.append(f"<p>{fix_range_html(esc(filled))}</p>")
        lesson_html.append(f"""<section class="lesson" id="lesson-{esc(les.get('id'))}">
      <p class="k">الدرس {bd(str(li))} من {bd(str(len(lessons)))}</p>
      <h2>{esc(les.get('title'))}</h2>
      {''.join(steps)}
    </section>""")

    term_html = "".join(
        f"""<div class="term"><dt>{esc(t.get('ar'))}<span>{esc(t.get('en') or '')}</span></dt>
      <dd><p>{fix_range_html(esc(t.get('s1') or ''))}</p>{('<p>' + fix_range_html(esc(t.get('s2'))) + '</p>') if t.get('s2') else ''}</dd></div>"""
        for t in terms)

    title = "تعلم البورصة من البداية — المصطلحات والدروس | رادار البورصة"
    desc = ("شرح بالعربية لكل مصطلح في الموقع: منطقة التجميع، والهدف، والوقف، والتقلّب، وأقصى تراجع، وبيتا، "
            f"وأمر السوق وأمر محدد. بلا نصائح، والأرقام من جلسة {sess}.")
    ld = breadcrumb_ld([("الرئيسية", SITE), ("تعلّم", SITE + "learn.html")])
    example = (f'<p class="mut">الأمثلة الرقمية على سهم {esc(ex_name)} ({esc(ex_tick)}) '
               f'آخر سعر له {bd(n2(ex_price))} جنيه في جلسة {esc(sess)}.</p>') if ex_sym else ""
    return (head(title, desc, SITE + "learn.html", ld, css="", depth=0, levels=False,
                 og_title="تعلم البورصة من البداية — رادار البورصة", og_desc=desc,
                 og_image=SITE + "share/home.png")
            + f"""<style>
{LEARN_CSS}
</style></head><body><div class="wrap">
<nav class="crumbs" aria-label="مسار الصفحة"><a href="index.html">الرئيسية</a> › <span>تعلّم</span></nav>
<h1>تعلم البورصة من البداية</h1>
<p class="lead">لا نصائح هنا. وإن لم تكن قد اشتريت سهمًا في حياتك، فابدأ من المسار الصفري: من فتح حساب عند وسيط إلى البيع.
وبعده دروس الأرقام: كل درس يشرح أمرًا واحدًا، وكل مصطلح في الموقع مشروح في مكانه أيضًا.</p>
{example}
{track_toc}
{track_blocks}
<section class="part" id="track-metrics"><p class="k">بعد المسار</p><h2>دروس الأرقام</h2><p class="mut">دروس في قراءة الجدول والشارت، بعد ما تعرف تشتري وتبيع.</p></section>
{''.join(lesson_html)}
<section class="glossary" id="glossary">
  <h2>المصطلحات</h2>
  <dl>{term_html}</dl>
</section>
<section class="links">
  <h2>بعد ما تقرا</h2>
  <p><a href="stocks.html">قايمة الأسهم</a> · <a href="record.html">السجل المفتوح</a> · <a href="index.html">الصفحة الرئيسية</a></p>
</section>
<footer>
  رادار البورصة مجاني وبلا إعلانات.<br>
  <b>لا توصية بشراء أو بيع، والقرار قرارك.</b><br>
  الأرقام في الأمثلة من ملفات بيانات الموقع نفسها، والصفحة بتتكلم عن <b>جلسة {esc(sess)}</b>.
</footer>
</div></body></html>""")


def hub_page(D, built):
    """stocks.html — كل الأسهم في جدول HTML حقيقي، بأسمائها العربية."""
    rows = []
    order = sorted(D.names.keys(), key=lambda s: display_name(D.names[s].get("ar"), D.names[s].get("en")))
    for sym in order:
        nm = D.names[sym]
        tick = nm.get("ticker") or sym.replace(".CA", "")
        name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tick)
        pb = D.price_block(sym)
        if pb:
            price, chg = n2(pb["price"]), pct(pb.get("pct"))
            cls = "up" if (pb.get("pct") or 0) > 0 else ("down" if (pb.get("pct") or 0) < 0 else "")
            date_s = ar_date(pb["date"])
        else:
            price, chg, cls, date_s = "—", "—", "", "—"
        if tick in built:
            nm_html = f'<a href="stock/{tick}.html">{esc(name)}</a>'
        else:
            nm_html = esc(name)
        rows.append(f"<tr data-ar='{esc(name)}' data-en='{esc(nm.get('en') or '')}' data-tk='{esc(tick)}'><td>{nm_html}</td><td class='num'>{esc(tick)}</td>"
                    f"<td class='num'>{price}</td><td class='num {cls}'>{chg}</td>"
                    f"<td class='small'>{esc(date_s)}</td></tr>")
    # اتساع السوق وأداء القطاعات — من نفس ملف الأسعار اللي الجدول بيقرا منه
    priced = [(s, D.price_block(s)) for s in order]
    priced = [(s, pb) for s, pb in priced if pb]
    up_n = sum(1 for _, pb in priced if (pb.get("pct") or 0) > 0)
    dn_n = sum(1 for _, pb in priced if (pb.get("pct") or 0) < 0)
    flat_n = len(priced) - up_n - dn_n
    breadth = (f'<div class="breadth"><span class="up"><span class="ar">▲</span> {n0(up_n)} طالع</span>'
               f'<span class="down"><span class="ar">▼</span> {n0(dn_n)} نازل</span>'
               f'<span>= {n0(flat_n)} ثابت</span><span>من {n0(len(priced))} سهم عندهم سعر</span></div>')
    sec_rows = []
    for slug, labels in sorted(sector_groups(D.names).items(), key=lambda kv: sector_label(sector_display(kv[1]))):
        members = [pb for s, pb in priced if (D.names[s] or {}).get("sector") in labels]
        if not members:
            continue
        avg = sum((pb.get("pct") or 0) for pb in members) / len(members)
        su = sum(1 for pb in members if (pb.get("pct") or 0) > 0)
        sd = sum(1 for pb in members if (pb.get("pct") or 0) < 0)
        cls = "up" if avg > 0 else ("down" if avg < 0 else "")
        sec_rows.append(f'<tr><td><a href="sector/{slug}.html">{esc(sector_label(sector_display(labels)))}</a></td>'
                        f'<td class="num">{n0(len(members))}</td>'
                        f'<td class="num up">{n0(su)}</td><td class="num down">{n0(sd)}</td>'
                        f'<td class="num {cls}">{arrow(avg)} {pct(avg)}</td></tr>')
    sec_rows.sort(key=lambda r: 0)
    sector_note = ('<p class="src">متوسط القطاع = متوسط تغيّر أعضائه اللي عندهم سعر في نفس الجلسة، '
                   'مش مرجّح بحجم ولا قيمة. السهم اللي مالوش سعر النهاردة مش داخل في المتوسط.</p>')
    sector_table = ('<table class="t"><caption>القطاعات — متوسط حركة أعضائها في نفس الجلسة</caption>'
                    '<thead><tr><th>القطاع</th><th>أسهم</th><th>طالعة</th><th>نازلة</th><th>متوسط الحركة</th></tr></thead>'
                    f'<tbody>{"".join(sec_rows)}</tbody></table>')

    # الرقم لازم يطابق اللي في الجدول: القايمة كلها، والصفحات اللي ليها صفحة سعر.
    total = len(order)
    priced = [s for s in order if D.price_block(s)]
    no_page = [display_name(D.names[s].get("ar"), D.names[s].get("en")) for s in order
               if str((D.names[s] or {}).get("ticker") or "") not in built]
    # العنوان ما بيعدّش وعود: مفيش رقم فيه. الرقم اللي في العنوان لازم يكون صح في كل جلسة،
    # والتفصيل (قد إيه شركة، قد إيه ليهم صفحة، قد إيه عندهم سعر) مكانه جسم الصفحة.
    title = "أسهم البورصة المصرية — الأسعار والتغيّر | رادار البورصة"
    desc = (f"جدول أسهم البورصة المصرية بآخر سعر وتغيّره، بأسمائها العربية، من إغلاق جلسة "
            f"{ar_date(D.prices.get('asof'))}: {total} شركة، {len(built)} منها لها صفحة سعر، "
            f"و{len(priced)} عندهم سعر من الجلسة.")
    ld = breadcrumb_ld([("الرئيسية", SITE), ("كل الأسهم", SITE + "stocks.html")])
    return (head(title, desc, SITE + "stocks.html", ld, css="assets/site.css", depth=0,
                 og_title="أسهم البورصة المصرية — الأسعار والتغيّر", og_desc=desc,
                 og_image=SITE + "share/stocks.png")
            + f"""<nav class="crumbs" aria-label="مسار الصفحة"><a href="index.html">الرئيسية</a> › <span>كل الأسهم</span></nav>
<form class="find" action="stocks.html" method="get" role="search">
  <label for="q">دوّر على سهم بالاسم أو الرمز</label>
  <div class="findrow"><input id="q" name="q" type="search" autocomplete="off" placeholder="مثال: البنك التجاري أو COMI"><button type="submit">دوّر</button></div>
</form>
<p id="findnote" class="lead" hidden></p>
<h1>أسهم البورصة المصرية</h1>
<p class="lead">قايمتنا فيها {esc(str(total))} شركة، {esc(str(len(built)))} منها لها صفحة، و{esc(str(len(priced)))} عندهم سعر من جلسة {esc(ar_date(D.prices.get('asof')))}.
الجدول ده HTML عادي، بيفتح على أي موبايل ضعيف ومن غير جافاسكريبت.</p>
{breadth}
{sector_note}
{sector_table}
<table class="t wide">
  <caption>{esc(plural(total, 'سهم واحد', 'سهمين', '{n} أسهم', '{n} سهم'))} — الاسم، الرمز، آخر سعر، التغيّر. {len(built)} منها لها صفحة سعر، والباقي في الجدول بأرقامه دون صفحة.</caption>
  <thead><tr><th>الشركة</th><th>الرمز</th><th>آخر سعر</th><th>التغيّر</th><th>الجلسة</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>{FIND_SCRIPT}
<h2>الأسهم بالقطاع</h2>
<p class="lead">كل قطاع في البورصة المصرية وصفحته: الأسعار والتغيّر لكل سهم فيه.</p>
<ul class="sectors">
{''.join(f'<li><a href="sector/{slug}.html">{esc(sector_label(sector_display(labels)))}</a> <span class="small">({sum(1 for s2 in D.names if D.names[s2].get("sector") in labels)} سهم)</span></li>' for slug, labels in sorted(sector_groups(D.names).items(), key=lambda kv: sector_label(sector_display(kv[1]))))}
</ul>
"""
            + foot().replace('href="../', 'href="'))


def sector_index(D, members, min_members=3):
    """مؤشر قطاع متساوي الأوزان، بس من الأعضاء اللي سلسلتهم بتوصل لآخر جلسة عندنا.
    السهم اللي تاريخه وقف بدري بيخرج من المؤشر وبيتسمّى على الصفحة، بدل ما يوقّف
    شارت القطاع كله عند آخر تاريخ بتاعه — الشارت اللي بيقف أحد عشر يوم قبل الجلسة
    بيخلي القارئ يقرا آخر نقطة على إنها مستوى القطاع النهاردة.
    بيرجع (series, used, dropped, last_date)."""
    series, dropped = {}, []
    for sym in members:
        s, _ = D.long_history(sym)
        m = dict(s)
        for d, c in D.series(sym):      # السجل والأسعار: أحدث إغلاق عندنا للسهم
            m[d] = c
        if len(m) >= 30:
            series[sym] = m
    if not series:
        return [], 0, [], None
    # آخر جلسة = آخر جلسة في ملف الأسعار، مش أقصى تاريخ بين الأعضاء.
    last_date = str(D.prices.get("asof") or "")[:10] or max(max(v) for v in series.values())
    fresh = {sym: v for sym, v in series.items() if last_date in v}
    dropped = [sym for sym in series if sym not in fresh]
    if len(fresh) < min_members:
        return [], len(fresh), dropped, last_date
    common = set.intersection(*[set(v) for v in fresh.values()])
    dates = sorted(common)
    if len(dates) < 30:
        return [], len(fresh), dropped, last_date
    base = {sym: fresh[sym][dates[0]] for sym in fresh}
    out = []
    for d in dates:
        vals = [fresh[sym][d] / base[sym] * 100 for sym in fresh if base[sym]]
        if vals:
            out.append((d, sum(vals) / len(vals)))
    return out, len(fresh), dropped, last_date


def sector_page(D, sectors, built):
    sectors = [sectors] if isinstance(sectors, str) else list(sectors or [])
    slug = SECTOR_SLUG.get(sectors[0], "other") if sectors else "other"
    members = [s for s in D.names if D.names[s].get("sector") in sectors]
    members.sort(key=lambda s: display_name(D.names[s].get("ar"), D.names[s].get("en")))
    rows = []
    for sym in members:
        nm = D.names[sym]
        tick = nm.get("ticker") or sym.replace(".CA", "")
        name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tick)
        pb = D.price_block(sym)
        price = n2(pb["price"]) if pb else "—"
        chg = pct(pb.get("pct")) if pb else "—"
        cls = "up" if pb and (pb.get("pct") or 0) > 0 else ("down" if pb and (pb.get("pct") or 0) < 0 else "")
        nm_html = f'<a href="../stock/{tick}.html">{esc(name)}</a>' if tick in built else esc(name)
        rows.append(f"<tr><td>{nm_html}</td><td class='num'>{esc(tick)}</td>"
                    f"<td class='num'>{price}</td><td class='num {cls}'>{chg}</td></tr>")
    sector_ar = sector_label(sector_display(sectors))
    # أرقام القطاع نفسه: عدد الأعضاء، متوسط الحركة، أحسن وأوحش سهم، وشارت متساوي الأوزان
    pbs = [(s, D.price_block(s)) for s in members]
    pbs = [(s, pb) for s, pb in pbs if pb]
    up_n = sum(1 for _, pb in pbs if (pb.get("pct") or 0) > 0)
    dn_n = sum(1 for _, pb in pbs if (pb.get("pct") or 0) < 0)
    avg = (sum((pb.get("pct") or 0) for _, pb in pbs) / len(pbs)) if pbs else None
    best = max(pbs, key=lambda x: (x[1].get("pct") or 0), default=None)
    worst = min(pbs, key=lambda x: (x[1].get("pct") or 0), default=None)
    sec_series, sec_used, sec_dropped, sec_last = sector_index(D, members)
    idx_series = [(str(d)[:10], float(c)) for d, c in zip((D.idx or {}).get("dates") or [],
                                                          (D.idx or {}).get("closes") or [])
                  if isinstance(c, (int, float))]
    sec_rel = rel_performance(sec_series, idx_series, 250) if sec_series else None
    cls_avg = "up" if (avg or 0) > 0 else ("down" if (avg or 0) < 0 else "")

    def name_of(sym):
        nm = D.names.get(sym) or {}
        return display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or sym)

    sec_block = f"""<section class="card">
  <h2>القطاع في رقم</h2>
  <div class="pricerow">
    <div class="big {cls_avg}"><span class="num">{pct(avg) if avg is not None else "—"}</span></div>
    <div class="chg"><span class="small">متوسط حركة {n0(len(pbs))} سهم في القطاع، جلسة {ar_date(D.prices.get('asof'))}</span></div>
  </div>
  <p class="src"><span class="up">▲ {n0(up_n)} طالع</span> · <span class="down">▼ {n0(dn_n)} نازل</span>"""
    if best and worst:
        sec_block += (f" · أحسن سهم {esc(name_of(best[0]))} {pct(best[1].get('pct'))}"
                      f" · أوحش سهم {esc(name_of(worst[0]))} {pct(worst[1].get('pct'))}")
    sec_block += "</p>"
    if sec_series:
        segs, miss = split_segments(sec_series, _cal_index(D))
        sec_block += (f'<div class="chartbox">{svg_chart(sec_series, label="قطاع " + sector_ar, segments=segs)}</div>'
                      f'<div class="readout">مؤشر القطاع متساوي الأوزان · {n0(sec_used)} سهم سلسلتهم بتوصل لآخر جلسة عندنا '
                      f'({ar_date(sec_last)}) · {ar_date(sec_series[0][0])} ← {ar_date(sec_series[-1][0])} · '
                      f'{n2(sec_series[-1][1])} نقطة (أول جلسة = ١٠٠)</div>')
        if sec_dropped:
            sec_block += ('<p class="src">بره المؤشر لأن سلسلته وقفت قبل آخر جلسة: '
                          + " · ".join(esc(name_of(s)) for s in sec_dropped[:8])
                          + ("…" if len(sec_dropped) > 8 else "") + '</p>')
        if sec_rel:
            sec_block += (f'<table class="t cmp"><caption>القطاع مقابل EGX30 — سنة</caption>'
                          f'<thead><tr><th>المدة</th><th>القطاع</th><th>EGX30</th><th>الفرق</th></tr></thead>'
                          f'<tbody><tr><td>سنة</td>{cmp_cells(sec_rel)}</tr></tbody></table>')
    else:
        sec_block += (f'<p class="src">مفيش شارت للقطاع: {n0(sec_used)} سهم بس سلسلتهم بتوصل لآخر جلسة عندنا'
                      + (f' ({ar_date(sec_last)})' if sec_last else '')
                      + '، وده مش كفاية لمؤشر يعني حاجة. مش بنرسم خط من جلسات مختلفة لكل سهم.</p>')
    sec_block += "</section>"

    sector_ar = sector_label(sector_display(sectors))
    title = f"أسهم قطاع {sector_ar} في البورصة المصرية — الأسعار والتغيّر | رادار البورصة"
    desc = f"كل أسهم قطاع {sector_ar} في البورصة المصرية بآخر سعر وتغيّره، من إغلاق جلسة {ar_date(D.prices.get('asof'))}."
    ld = breadcrumb_ld([("الرئيسية", SITE), ("كل الأسهم", SITE + "stocks.html"), (sector_ar, f"{SITE}sector/{slug}.html")])
    return (head(title, desc, f"{SITE}sector/{slug}.html", ld,
                 og_title=f"أسهم قطاع {sector_ar} — الأسعار والتغيّر", og_desc=desc,
                 og_image=SITE + "share/stocks.png")
            + f"""<nav class="crumbs" aria-label="مسار الصفحة"><a href="../index.html">الرئيسية</a> › <a href="../stocks.html">كل الأسهم</a> › <span>{esc(sector_ar)}</span></nav>
<h1>أسهم قطاع {esc(sector_ar)}</h1>
<p class="lead">{esc(plural(len(members), 'سهم واحد', 'سهمين', '{n} أسهم', '{n} سهم'))} في القطاع ده،
بآخر سعر وتغيّره من إغلاق جلسة {esc(ar_date(D.prices.get('asof')))}.</p>
{sec_block}
<table class="t">
  <caption>أسهم قطاع {esc(sector_ar)}</caption>
  <thead><tr><th>الشركة</th><th>الرمز</th><th>آخر سعر</th><th>التغيّر</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>
"""
            + foot())


CSS = """/* site.css — ستايل واحد لصفحات الأسهم والقطاعات والهَب.
   نفس اتجاه الصفحة الرئيسية: ورق فاتح، خط عربي واحد محمّل من الموقع، مساحة بدل صناديق،
   ورقم واحد كبير في كل قسم. نفس أسماء الكلاسات القديمة — التغيير في الشكل مش في الصفحة. */
@font-face{font-family:"Noto Naskh Arabic";src:url("../fonts/naskh-400.woff2") format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"Noto Naskh Arabic";src:url("../fonts/naskh-700.woff2") format("woff2");font-weight:700;font-display:swap}
:root{--bg:#faf8f4;--card:transparent;--ink:#14110d;--muted:#6f6659;--line:#e2dbcd;--good:#0a7d32;--bad:#c0261f;--accent:#14110d}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Noto Naskh Arabic",serif;line-height:1.95;font-size:19px}
main{max-width:680px;margin:0 auto;padding:10px 18px 56px}
a{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--line)}
a:hover{border-bottom-color:var(--ink)}
.top{max-width:680px;margin:0 auto;padding:18px 18px 0;display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap}
.brand{font-weight:700;font-size:22px;color:var(--ink)}
.top nav{display:flex;gap:16px;font-size:14px;color:var(--muted)}
.top nav a{color:var(--muted);border:0}
/* فاصل بين روابط الناف: من غير الفاصل التلاتة بيتقروا جملة واحدة على الموبايل. */
nav .nsep{color:var(--muted);opacity:.55}
.cta a{display:inline-block;font-weight:600}
.crumbs{font-size:13px;color:var(--muted);margin:14px 0 4px;border:0}
.crumbs a{color:var(--muted);border:0}
h1{font-size:29px;line-height:1.45;margin:6px 0 10px}
h2{font-size:22px;line-height:1.5;margin:0 0 8px}
.card{background:none;border:0;border-radius:0;padding:0;margin:0 0 44px}
.card+.card{border-top:1px solid var(--line);padding-top:26px}
.lead{color:var(--muted);font-size:15px;margin:0 0 18px}
.pricerow{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin:2px 0 4px}
.big{font-size:48px;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
.cur{font-size:15px;color:var(--muted);font-weight:400}
.chg{font-size:17px;font-weight:700}
.chg .small{font-size:12.5px;font-weight:400;color:var(--muted)}
.up{color:var(--good)} .down{color:var(--bad)}
.num{font-variant-numeric:tabular-nums;direction:ltr;unicode-bidi:isolate}
.src{font-size:12.5px;color:var(--muted);line-height:1.8;margin:8px 0 0}
.chart{display:block;margin:8px 0 2px;background:none;border-radius:0}
.chart .ax{fill:#6f6659;font-size:9px;font-family:inherit;direction:rtl}
.rulebox{margin-top:6px}
.rulebox summary{font-size:11.5px;color:var(--muted);cursor:pointer}
.src .rule{display:block;margin-top:4px;font-size:10.5px;color:var(--muted);opacity:0.85;font-family:ui-monospace,monospace;direction:ltr;text-align:left}
.chartbox{background:none;border:0;border-radius:0;padding:0;margin:12px 0}
.chartbox .chart{background:none;margin:0}
.chartbox svg{touch-action:pan-y;cursor:grab;display:block;width:100%}
.chartbox.live svg{cursor:grab}
.chartbox svg:active{cursor:grabbing}
/* مدى الشارت — أربع أزرار في صف واحد. الراديو نفسه مخفي، واللي بيتشيّك هو اللي بيشغّل الشارت. */
.rngi{position:absolute;opacity:0;width:1px;height:1px;margin:0;pointer-events:none}
.ranges{display:flex;flex-wrap:nowrap;gap:6px;margin:0 0 10px}
.ranges label{flex:1 1 0;min-width:0;text-align:center;border:1px solid var(--line);color:var(--muted);border-radius:3px;padding:7px 2px;font-size:12.5px;line-height:1.25;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;-webkit-tap-highlight-color:transparent;user-select:none}
.chartbox .cv{display:none}
#rng-1m:checked ~ .cv-1m,#rng-3m:checked ~ .cv-3m,#rng-1y:checked ~ .cv-1y,#rng-all:checked ~ .cv-all{display:block}
#rng-1m:checked ~ .ranges label[for="rng-1m"],#rng-3m:checked ~ .ranges label[for="rng-3m"],#rng-1y:checked ~ .ranges label[for="rng-1y"],#rng-all:checked ~ .ranges label[for="rng-all"]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
@media (max-width:340px){.ranges{gap:4px}.ranges label{font-size:11.5px;padding:6px 1px}}
.ranges{display:flex;gap:6px;margin-bottom:8px}
.ranges label{flex:1 1 0;text-align:center;border:1px solid var(--line);color:var(--muted);border-radius:2px;padding:6px 4px;font-size:12.5px;cursor:pointer}
.chartbox .cv{display:none}
#rng-1m:checked ~ .cv-1m,#rng-3m:checked ~ .cv-3m,#rng-1y:checked ~ .cv-1y,#rng-all:checked ~ .cv-all{display:block}
#rng-1m:checked ~ .ranges label[for="rng-1m"],#rng-3m:checked ~ .ranges label[for="rng-3m"],#rng-1y:checked ~ .ranges label[for="rng-1y"],#rng-all:checked ~ .ranges label[for="rng-all"]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.ranges button{flex:1 1 0;background:none;border:1px solid var(--line);color:var(--muted);border-radius:2px;padding:6px 4px;font-size:12.5px;font-family:inherit;cursor:pointer}
.ranges button.on{background:var(--ink);border-color:var(--ink);color:var(--bg)}
/* شرح المبتدئين: يظهر في مستوى «مبتدئ» ويختفي في «متوسط» و«خبير». شرح فقط: لا يغيّر رقمًا ولا ترتيبًا. */
.exp{display:none}
body[data-lvl="expert"] .exp{display:block}
.exp{margin:16px 0 0}
.exp table.t{margin-top:6px}
.exp details summary{font-size:12.5px;color:var(--muted);cursor:pointer;margin:6px 0}
.exp .serieswrap{max-height:320px;overflow:auto;border:1px solid var(--line);border-radius:3px}
.beg{display:none}
body[data-lvl="beginner"] .beg{display:block}
.beg{margin:14px 0 0;padding:0 14px 0 0;border-right:2px solid var(--line);font-size:15px;line-height:1.95}
.beg p{margin:0 0 9px}
.beg p:last-child{margin:0}
.beg b{font-weight:700}
.beg .eq{display:block;direction:ltr;text-align:right;font-variant-numeric:tabular-nums;margin:4px 0 9px;color:var(--ink)}
/* شريط سفلي على الموبايل: أربع وجهات. بيتزح كحت المحتوى بـpadding على body
   عشان ما يغطّيش آخر سطر في جدول. */
.tabbar{display:none}
@media (max-width:720px){
  .tabbar{display:flex;position:fixed;inset-inline:0;bottom:0;z-index:20;background:var(--bg);border-top:1px solid var(--line);padding:6px 8px calc(6px + env(safe-area-inset-bottom));gap:6px;align-items:center;justify-content:space-between}
  .tabbar a{flex:1 1 0;text-align:center;font-size:13px;color:var(--ink);text-decoration:none;padding:6px 2px}
  .tb-lvl{display:inline-flex;gap:2px}
  .tb-lvl button{font:inherit;font-size:11px;background:none;border:1px solid var(--line);color:var(--muted);border-radius:2px;padding:4px 6px}
  body[data-lvl="beginner"] .tb-lvl button[data-set-lvl="beginner"],
  body[data-lvl="intermediate"] .tb-lvl button[data-set-lvl="intermediate"],
  body[data-lvl="expert"] .tb-lvl button[data-set-lvl="expert"]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
  body{padding-bottom:64px}
}
.lvl{display:inline-flex;gap:2px;margin-inline-start:10px;vertical-align:middle}
.lvl button{font:inherit;font-size:11.5px;background:none;border:1px solid var(--line);color:var(--muted);border-radius:2px;padding:2px 6px;cursor:pointer}
body[data-lvl="beginner"] .lvl button[data-set-lvl="beginner"],
body[data-lvl="intermediate"] .lvl button[data-set-lvl="intermediate"],
body[data-lvl="expert"] .lvl button[data-set-lvl="expert"]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.malegend{font-size:12px;color:var(--muted);margin:6px 0 0;display:flex;gap:14px;flex-wrap:wrap}
.malegend span::before{content:"";display:inline-block;width:14px;height:2px;vertical-align:middle;margin-inline-end:6px;background:currentColor}
.malegend .ma50{color:#8a6d1f} .malegend .ma200{color:#5b5b8a} .malegend .maclose{color:var(--ink)}
table.cmp{margin-top:14px}
.readout{font-size:12.5px;color:var(--muted);margin-top:6px;font-variant-numeric:tabular-nums}
.hintbar{font-size:11.5px;color:var(--muted);margin:3px 0 0}
table.t{width:100%;border-collapse:collapse;font-size:15px;margin:12px 0}
table.t caption{caption-side:top;text-align:right;font-size:12.5px;color:var(--muted);padding-bottom:6px}
table.t th{text-align:right;font-weight:400;font-size:12px;color:var(--muted);border-bottom:1px solid var(--line);padding:8px 4px}
table.t td{padding:9px 4px;border-bottom:1px solid var(--line);vertical-align:top}
table.wide td,table.wide th{font-size:14px}
.facts{display:grid;grid-template-columns:auto 1fr;gap:8px 14px;font-size:15px;margin:12px 0 0}
.facts>div{display:contents}
.facts dt{color:var(--muted);font-size:13px;white-space:nowrap}
.facts dd{margin:0}
.sig{border-color:var(--line)}
.sighead{font-size:16px;margin:0 0 8px}
.steps{padding-inline-start:20px;margin:8px 0}
.steps li{margin-bottom:12px}
.sectors{list-style:none;padding:0;margin:8px 0 12px;display:grid;grid-template-columns:1fr 1fr;gap:0 16px;font-size:15px}
.sectors li{background:none;border:0;border-bottom:1px solid var(--line);border-radius:0;padding:9px 0}
.sectors .small{color:var(--muted);font-size:12.5px}
.foot{max-width:680px;margin:0 auto;padding:18px 18px 48px;color:var(--muted);font-size:13px;line-height:1.9;border-top:1px solid var(--line)}
.foot a{color:var(--muted)}
.breadth{display:flex;gap:18px;flex-wrap:wrap;font-size:15px;margin:14px 0 4px}
.breadth .ar{font-size:11px}
.find{margin:18px 0 0}
.find label{display:block;font-size:12.5px;color:var(--muted);margin-bottom:6px}
.findrow{display:flex;gap:8px}
.find input{flex:1;min-width:0;font:inherit;font-size:17px;padding:11px 13px;border:1px solid var(--line);border-radius:2px;background:#fffdf9;color:var(--ink)}
.find button{font:inherit;font-size:15px;padding:0 18px;border:1px solid var(--line);border-radius:2px;background:var(--ink);color:var(--bg);cursor:pointer}
@media (max-width:420px){
  body{font-size:18px}
  h1{font-size:24px}
  h2{font-size:19px}
  .big{font-size:38px}
  table.t td,table.t th{padding:7px 3px;font-size:13.5px}
  .sectors{grid-template-columns:1fr}
}
"""


NEWS_MAX_AGE_DAYS = 3


def news_items(D, limit=3):
    """نفس شرط الصفحة: عنوان له مصدر وتاريخ، مش أقدم من ٣ أيام. الترتيب بالأحدث."""
    raw = load("news.json") or []
    items = []
    for x in raw if isinstance(raw, list) else []:
        if not (x.get("text") and x.get("source_url") and x.get("published_at")):
            continue
        try:
            at = datetime.fromisoformat(str(x["published_at"]).replace("Z", "+00:00"))
        except Exception:
            continue
        items.append((at, x))
    items.sort(key=lambda t: t[0], reverse=True)
    if not items:
        return []
    newest = items[0][0]
    now = datetime.now(newest.tzinfo) if newest.tzinfo else datetime.now()
    if (now - newest).days > NEWS_MAX_AGE_DAYS:
        return []
    return items[:limit]


def front_block(D):
    """عناوين السوق كـHTML ثابت: الزاحف بيقراها، والقارئ على موبايل ضعيف بيشوفها من غير جافاسكريبت."""
    items = news_items(D)
    if not items:
        return ('<div class="src" style="margin-top:6px">مفيش عناوين جديدة النهاردة.</div>')
    out = []
    for at, x in items:
        url = esc(x["source_url"])
        out.append('<div style="margin:10px 0 0">'
                   f'<a href="{url}" target="_blank" rel="noopener" style="color:#4c9aff;font-size:14.5px;line-height:1.85;text-decoration:none">{esc(x["text"])}</a>'
                   f'<div class="hint" style="font-size:12.5px;margin-top:3px">{esc(x.get("source_name") or "")} · {esc(ar_date(at.date().isoformat()))}</div>'
                   '</div>')
    return "".join(out)


HOME_URL = SITE + "index.html"


def og_block(title, desc, image, url):
    return (
        f'<meta property="og:type" content="website">\n'
        f'<meta property="og:site_name" content="رادار البورصة">\n'
        f'<meta property="og:locale" content="ar_EG">\n'
        f'<meta property="og:title" content="{esc(title)}">\n'
        f'<meta property="og:description" content="{esc(desc)}">\n'
        f'<meta property="og:url" content="{esc(url)}">\n'
        f'<meta property="og:image" content="{esc(image)}">\n'
        f'<meta property="og:image:width" content="1200">\n'
        f'<meta property="og:image:height" content="630">\n'
        f'<meta name="twitter:card" content="summary_large_image">\n'
        f'<meta name="twitter:title" content="{esc(title)}">\n'
        f'<meta name="twitter:description" content="{esc(desc)}">\n'
        f'<meta name="twitter:image" content="{esc(image)}">'
    )


def set_inner(html, tag, el_id, inner):
    """يستبدل محتوى عنصر بالكامل مع احترام الوسوم المتداخلة، فالتشغيل المتكرر مايكررش المحتوى."""
    open_pat = re.compile(r'<' + tag + r'\b[^>]*\bid="' + re.escape(el_id) + r'"[^>]*>', re.I)
    m = open_pat.search(html)
    if not m:
        return html
    start = m.end()
    depth = 1
    i = start
    pat = re.compile(r'<(/?)' + tag + r'\b', re.I)
    while True:
        n = pat.search(html, i)
        if not n:
            return html
        depth += -1 if n.group(1) else 1
        i = n.end()
        if depth == 0:
            return html[:start] + inner + html[n.start():]


def front_hero_block(D):
    """أرقام أول شاشة مكتوبة في الـHTML وقت البناء: جملة السوق، العدّادات، والسهم المميز.
    الجافاسكريبت بعد كده بيحدّث نفس العناصر بنفس الملفات، فالزاحف واللي الجافاسكريبت عنده متفقين."""
    prices = (D.prices.get("prices") or {})
    asof = str(D.prices.get("asof") or "")[:10]
    rows = [(sym, v) for sym, v in prices.items() if isinstance(v.get("price"), (int, float))]
    if not rows:
        return None, None, None, None, {}
    up = sum(1 for _, v in rows if (v.get("pct") or 0) > 0)
    dn = sum(1 for _, v in rows if (v.get("pct") or 0) < 0)
    fl = len(rows) - up - dn
    # مستوى المؤشر من ملف المؤشر نفسه
    idx_txt = ""
    try:
        ix = D.index_series()
        if ix:
            lvl = ix[-1][1]
            prev = ix[-2][1] if len(ix) > 1 else None
            chg = ((lvl / prev - 1) * 100) if prev else None
            idx_txt = (f" ومؤشر EGX30 عند {n2(lvl)}" +
                       (f"، {'نازل' if chg < 0 else 'طالع'} {abs(chg):.2f}% عن الجلسة اللي قبلها" if chg is not None else "") + ".")
    except Exception:
        idx_txt = ""
    mood = "نازل" if dn > up else ("طالع" if up > dn else "متعادل")
    sentence = (f"آخر جلسة عندنا {ar_date(asof)}: السوق كان {mood}، "
                f"{up} سهم طلع و{dn} نزل و{fl} ثابت من {len(rows)}.{idx_txt}")

    def cell(v, label, cls=""):
        c = f' class="{cls}"' if cls else ""
        return f'<div class="b"><b{c}>{v}</b><span>{esc(label)}</span></div>'
    breadth = cell(up, "طالع", "pos") + cell(dn, "نازل", "neg") + cell(fl, "ثابت") + cell(len(rows), "سهم في الجلسة")

    # السهم المميز: أول كارت إشارة، وإلا أكبر حركة
    cards = (D.signals_public.get("cards") or [])
    feat = cards[0]["symbol"] if cards and cards[0].get("symbol") else None
    if not feat:
        feat = max(rows, key=lambda t: abs(t[1].get("pct") or 0))[0]
    pb = prices.get(feat) or {}
    fname = display_name((D.names.get(feat) or {}).get("ar"), (D.names.get(feat) or {}).get("en") or feat)
    ftick = str((D.names.get(feat) or {}).get("ticker") or feat.replace(".CA", ""))
    fcls = "pos" if (pb.get("pct") or 0) > 0 else ("neg" if (pb.get("pct") or 0) < 0 else "")
    stats = (f'<div class="st"><b class="ltr">{n2(pb.get("price"))}</b><span>آخر سعر · جنيه</span></div>'
             f'<div class="st"><b class="ltr {fcls}">{pct(pb.get("pct"))}</b><span>التغير ({pct(pb.get("change"), sign=True).replace("%","")})</span></div>')

    # بلوك الإشارة: نفس أرقام الكارت، وروابط حقيقية
    top = ""
    if cards:
        c = cards[0]
        name = display_name(c.get("name_ar") or fname, fname)
        tk = str((D.names.get(c["symbol"]) or {}).get("ticker") or c["symbol"].replace(".CA", ""))
        bits = []
        if c.get("entry_low") and c.get("entry_high"):
            bits.append(f'<div><span>منطقة التجميع</span><b class="ltr">{n2(c["entry_low"])} – {n2(c["entry_high"])}</b></div>')
        if c.get("target1"):
            bits.append(f'<div><span>الهدف الأول</span><b class="ltr">{n2(c["target1"])}</b></div>')
        if c.get("stop_high"):
            bits.append(f'<div><span>الوقف</span><b class="ltr">{n2(c["stop_high"])}</b></div>')
        top = (f'<div style="font-size:16px;font-weight:700;margin:8px 0 2px">{esc(name)} <span class="hint">{esc(tk)}</span></div>'
               f'<div class="sigrow">{"".join(bits)}</div>'
               f'<p style="margin:8px 0 0"><a href="stock/{esc(tk)}.html">صفحة السهم كاملة: الشارت والسجل وكل إشاراته</a></p>')
    extra = {
        "name": esc(fname),
        "meta": esc(f"{ftick} · آخر جلسة {ar_date(asof)}"),
        "tvread": esc(f"الشارت التفاعلي بيشتغل بالجافاسكريبت. الأرقام فوق من ملف الأسعار بتاريخ {ar_date(asof)}."),
    }
    return sentence, breadth, stats, top, extra


def write_front(D):
    """بيكتب بلوك العناوين جوه index.html بين علامتين. باقي الصفحة زي ما هي."""
    path = os.path.join(ROOT, "index.html")
    with open(path, encoding="utf-8") as f:
        html_src = f.read()
    start, end = "<!-- NEWS:START -->", "<!-- NEWS:END -->"
    if start not in html_src or end not in html_src:
        # أول مرة: بنحط العلامات بنفسنا مكان قايمة الأخبار، وبنشيل «hidden» عن الكارت
        # عشان الصفحة تبان من غير جافاسكريبت.
        m = re.search(r'<div id="newsList">\s*</div>', html_src)
        if not m:
            print("مش لاقي مكان قايمة الأخبار في index.html — مفيش تغيير")
            return False
        html_src = html_src[:m.start()] + '<div id="newsList">' + start + end + '</div>' + html_src[m.end():]
        html_src = html_src.replace('<div class="card hidden" id="newsCard">', '<div class="card" id="newsCard">')
    i, j = html_src.index(start) + len(start), html_src.index(end)
    new = html_src[:i] + front_block(D) + html_src[j:]

    # أرقام أول شاشة: جملة السوق والعدّادات والسهم المميز.
    # مقفولة ورا FRONT_HERO لحد ما التصميم الجديد يتوافق عليه — الوركفلو مش بيشغّلها.
    sentence, breadth, stats, top, extra = (front_hero_block(D) if os.environ.get("FRONT_HERO") == "1"
                                            else (None, None, None, None, {}))
    if sentence:
        new = set_inner(new, 'p', 'heroSay', esc(sentence))
        new = set_inner(new, 'div', 'heroBreadth', breadth)
        if stats:
            new = set_inner(new, 'div', 'heroStats', stats)
        if top:
            new = set_inner(new, 'div', 'heroTopBody', top)
        for el_id, key in (("heroName", "name"), ("heroMeta", "meta"), ("heroTVRead", "tvread")):
            if extra.get(key):
                new = set_inner(new, 'div', el_id, extra[key])

    # بلوك المشاركة على الرئيسية: نفس القيم اللي في صفحة السهم، ومفيش جافاسكريبت.
    ostart, oend = "<!-- OG:START -->", "<!-- OG:END -->"
    if ostart in new and oend in new:
        desc = ("أسعار أسهم البورصة المصرية وتغيّرها، وإشارات منشورة قبل الجلسة بسجل مفتوح، "
                "ودروس بالعربي للمبتدئين. من غير تسجيل ومن غير مقابل.")
        blk = og_block("رادار البورصة — أسعار البورصة المصرية وسجل إشارات مفتوح",
                       desc, SITE + "share/home.png", HOME_URL)
        a, b = new.index(ostart) + len(ostart), new.index(oend)
        new = new[:a] + "\n" + blk + "\n" + new[b:]
    if new != html_src:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print("كتبت بلوك العناوين في index.html")
        return True
    print("بلوك العناوين زي ما هو")
    return False



# ---------- تاريخ آخر تغيير حقيقي للصفحة ----------
# lastmod في الـsitemap لازم يقول امتى الصفحة اتغيّرت فعلاً، مش رقم ثابت.
# القاعدة: لو الملف اتغيّر في الشغل الحالي (هيتكومت بعد البناء) → تاريخ النهاردة.
# لو ما اتغيّرش → تاريخ آخر كوميت لمسه. مفيش حالة مخزّنة، والحقيقة من git نفسه.
def _today_cairo():
    from datetime import datetime
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Africa/Cairo")).date().isoformat()
    except Exception:
        from datetime import date
        return date.today().isoformat()


def _git_out(args):
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=60)
    except Exception:
        return None
    return r


def last_change_date(rel):
    """تاريخ آخر تغيير للصفحة كـ YYYY-MM-DD."""
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        return None
    today = _today_cairo()
    r = _git_out(["diff", "--quiet", "HEAD", "--", rel])
    if r is not None and r.returncode == 1:
        return today                      # اتغيّرت في الشغل ده — هتتكومت بتاريخ النهاردة
    r = _git_out(["log", "-1", "--format=%cs", "--", rel])
    if r is not None and r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip().split("\n")[0]
    return today                          # مفيش git (نسخة قديمة) → النهاردة، ومش بنكذب على صفحة اتغيّرت



def write_sitemap(D=None):
    """sitemap.xml — الـlastmod لكل صفحة هو تاريخ آخر تغيير حقيقي ليها، مش رقم ثابت."""
    stock_files = sorted(f for f in os.listdir(os.path.join(ROOT, "stock")) if f.endswith(".html"))
    sector_files = sorted(f for f in os.listdir(os.path.join(ROOT, "sector")) if f.endswith(".html"))
    # صفحات البيانات بتتغير مع الجلسة، فتاريخها هو تاريخ الجلسة اللي بتتكلم عنها.
    # الصفحات اللي نصها ثابت (تعلّم والسجل) تاريخها هو تاريخ آخر تغيير حقيقي في الملف،
    # مش تاريخ البناء — lastmod بيتحرك كل يوم على صفحة ما اتغيرتش بيعلّم جوجل يتجاهله.
    session_date = str((D.prices.get("asof") if D else "") or "")[:10]
    urls = [(SITE, "1.0", "index.html", True),
            (SITE + "stocks.html", "0.9", "stocks.html", True),
            (SITE + "record.html", "0.9", "record.html", False),
            (SITE + "record-en.html", "0.8", "record-en.html", False),
            (SITE + "learn.html", "0.7", "learn.html", False),
            # صفحة المحاكاة صفحة قارئ عامة زي الباقي، مكانها في الخريطة من نفس
            # المكان اللي بيتجمع منه باقي الروابط، مش سطر بيتكتب بإيد.
            (SITE + "sim.html", "0.6", "sim.html", False)]
    urls += [(f"{SITE}stock/{f}", "0.8", f"stock/{f}", True) for f in stock_files]
    urls += [(f"{SITE}sector/{f}", "0.6", f"sector/{f}", True) for f in sector_files]
    seen, out, dates = set(), [], {}
    for u, pr, rel, is_data in urls:
        if u in seen:
            continue
        if not os.path.exists(os.path.join(ROOT, rel)):
            continue
        seen.add(u)
        own = session_date if (is_data and session_date) else last_change_date(rel)
        d = max([x for x in (own, TEMPLATE_DATE) if x] or [""]) or None
        if d:
            dates[rel] = d
        out.append(f"  <url><loc>{u}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") +
                   f"<changefreq>daily</changefreq><priority>{pr}</priority></url>")
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "\n".join(out) + "\n</urlset>\n")
    print(f"كتبت sitemap.xml فيه {len(seen)} رابط · مثال: index.html {dates.get('index.html')} · "
          f"stocks.html {dates.get('stocks.html')} · stock/{stock_files[0] if stock_files else '-'} {dates.get('stock/' + (stock_files[0] if stock_files else ''))}")
    return dates

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--front", action="store_true", help="يبني الصفحة الرئيسية كاملة من المولّد")
    ap.add_argument("--sitemap", action="store_true", help="يكتب sitemap.xml بتواريخ آخر تغيير حقيقية")
    ap.add_argument("--hubs", action="store_true", help="فهارس بس: الأسهم والقطاعات، بالروابط للصفحات الموجودة")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    D = Data()
    os.makedirs(os.path.join(ROOT, "stock"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "sector"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "assets"), exist_ok=True)
    with open(os.path.join(ROOT, "assets", "site.css"), "w", encoding="utf-8") as f:
        f.write(CSS)

    if args.only:
        sym = args.only if args.only.endswith(".CA") else args.only + ".CA"
        if sym not in D.names:
            sys.exit(f"مش عارف السهم {sym}")
        page, tick = stock_page(D, sym)
        with open(os.path.join(ROOT, "stock", f"{tick}.html"), "w", encoding="utf-8") as f:
            f.write(page)
        print(f"كتبت stock/{tick}.html ({len(page):,} حرف)")
        return

    if args.front:
        import front_page
        front_page.build()
        return

    if args.sitemap:
        write_sitemap(D)
        return

    if args.hubs:
        built = {f[:-5] for f in os.listdir(os.path.join(ROOT, "stock")) if f.endswith(".html")}
        groups = sector_groups(D.names)
        for fn in os.listdir(os.path.join(ROOT, "sector")):
            if fn.endswith(".html") and fn[:-5] not in groups:
                os.remove(os.path.join(ROOT, "sector", fn))
        for slug, labels in sorted(groups.items()):
            with open(os.path.join(ROOT, "sector", f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(sector_page(D, labels, built))
        with open(os.path.join(ROOT, "stocks.html"), "w", encoding="utf-8") as f:
            f.write(hub_page(D, built))
        print(f"فهارس: {len(groups)} قطاع وstocks.html، وروابط لـ{len(built)} صفحة سهم موجودة")
        return

    built = set()
    skipped = []
    for sym in sorted(D.names):
        tk = str((D.names[sym] or {}).get("ticker") or "")
        # رمز السهم لازم يكون رمز حقيقي (حروف/أرقام قصيرة). الستة اللي لسه
        # بأرقام ISIN في ملف الأسماء مش بنعملهم صفحات لحد ما الرمز يتحل.
        if not re.match(r"^[A-Z0-9]{1,6}$", tk):
            skipped.append(tk or sym)
            continue
        page, tick = stock_page(D, sym)
        # الفحص على اللي القارئ بيشوفه: أربع أزرار مدى وأربع شارتات في كل صفحة.
        assert page.count('data-cv="') == 4, f"{tick}: عدد الشارتات مش ٤"
        assert page.count('for="rng-') == 4, f"{tick}: عدد أزرار المدى مش ٤"
        assert 'id="rng-1y" checked' in page, f"{tick}: مفيش مدى افتراضي"
        with open(os.path.join(ROOT, "stock", f"{tick}.html"), "w", encoding="utf-8") as f:
            f.write(page)
        built.add(tick)
    sectors = sorted({D.names[s].get("sector") for s in D.names if D.names[s].get("sector")})
    allowed = {SECTOR_SLUG.get(x, "other") for x in sectors}
    for fn in os.listdir(os.path.join(ROOT, "sector")):
        if fn.endswith(".html") and fn[:-5] not in allowed:
            os.remove(os.path.join(ROOT, "sector", fn))
    written = set()
    groups = sector_groups(D.names)
    for slug, labels in sorted(groups.items()):
        with open(os.path.join(ROOT, "sector", f"{slug}.html"), "w", encoding="utf-8") as f:
            f.write(sector_page(D, labels, built))
    with open(os.path.join(ROOT, "stocks.html"), "w", encoding="utf-8") as f:
        f.write(hub_page(D, built))
    with open(os.path.join(ROOT, "learn.html"), "w", encoding="utf-8") as f:
        f.write(learn_page(D))
    make_share_images(D, built)
    print(f"كتبت {len(built)} صفحة سهم، و{len(groups)} قطاع، وstocks.html")
    if skipped:
        print("من غير صفحة (رمز مش محلول): " + ", ".join(skipped))


if __name__ == "__main__":
    main()
