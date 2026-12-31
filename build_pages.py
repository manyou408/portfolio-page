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
  signals_public.json كروت الجلسة (فيها الهدف التاني لما يكون موجود)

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
    # علامة النسبة بتتقلب في النص العربي لو سبناها خام: "-1.50%" بتتقرا "1.50%-".
    # العزل (LRI/PDI) بيخلي الرقم بعلامته يتقرا من الشمال لليمين زي ما هو.
    if v is None:
        return "—"
    s = f"{abs(v):,.2f}%"
    if not sign:
        return "\u2066" + s + "\u2069"
    return "\u2066" + ("+" if v > 0 else ("-" if v < 0 else "")) + s + "\u2069"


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
    s = re.sub(r"\s*\([^)]*\)\s*", " ", raw)
    s = re.sub(r"\s*-\s*مصر\s*", " ", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" -،.")
    return s or raw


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
        # إشارة أحدث من اللي في السجل المختوم (الـpipeline بينشرها في signals_public.json
        # قبل ما يبني ملف السجل): بنعرضها هي، عشان الصفحة والرئيسية يقولوا نفس الرقم.
        for s in (self.signals_public.get("signals") or []):
            if str(s.get("symbol")) != sym:
                continue
            day = str(s.get("issue_date") or s.get("issued") or s.get("date") or "")[:10]
            if not day:
                continue
            newest = max((str(r.get("session") or "")[:10] for r in rows), default="")
            if day > newest:
                rows.append({
                    "id": f"{day}-{sym}-published", "symbol": sym, "session": day,
                    "action": s.get("action"),
                    "price": s.get("issue_price") or s.get("price"),
                    "issue_price": s.get("issue_price") or s.get("price"),
                    "entry_low": s.get("entry_low"), "entry_high": s.get("entry_high"),
                    "target1": s.get("target1"), "target2": s.get("target2"),
                    "stop_low": s.get("stop_low"), "stop_high": s.get("stop_high"),
                    "score": s.get("score"), "rank": s.get("rank"),
                    "built_at": day, "source": "signals_public",
                })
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
    tail = series[-sessions:] if sessions else series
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


def svg_chart(series, w=360, h=140, sessions=None, label="", segments=None, overlays=None, volumes=None, nontraded=None):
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
    aria = f"شارت سعر {label} من {ar_date(first_d)} لـ {ar_date(last_d)}، من {n2(lo)} لـ {n2(hi)} جنيه"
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
        if pb:
            price_txt = n2(pb["price"]) + " جنيه"
            pct_txt = pct(pb.get("pct"))
            sub = f"{tk} · إغلاق {ar_date(pb.get('date'))}"
        elif series:
            price_txt = n2(series[-1][1]) + " جنيه"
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
         og_title=None, og_desc=None, og_image=None):
    og_image = og_image or (SITE + "share/home.png")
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
<body>
<header class="top">
  <a class="brand" href="{('../' if depth else '')}index.html">رادار البورصة</a>
  <nav>
    <a href="{('../' if depth else '')}stocks.html">الأسهم</a>
    <a href="{('../' if depth else '')}record.html">السجل</a>
    <a href="{('../' if depth else '')}index.html#learnCard">اتعلم</a>
  </nav>
</header>
<main>
"""


def foot():
    return f"""</main>
<footer class="foot">
  <p>الأرقام من ملفات الموقع نفسه: إغلاقات الجلسات، وقرارات السجل المختوم، وأسماء الشركات من قائمة البورصة.
  مفيش رقم هنا متحسوب بالتقدير.</p>
  <p>الصفحة دي بتوصف وبتسجل، ومش توصية بشراء ولا بيع. القرار قرارك، والسوق ممكن ينزل زي ما ممكن يطلع.</p>
  <p><a href="../index.html">الرئيسية</a> · <a href="../stocks.html">كل الأسهم</a> · <a href="../record.html">السجل</a> ·
  <a href="{TG_URL}" rel="noopener">القناة على تيليجرام</a></p>
</footer>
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
    url = f"{SITE}stock/{tick}.html"
    # السلسلة الطويلة: ملف السهم لو نزل (خمس سنين)، وإلا history.json. بنحسبها الأول
    # لأن كل رقم على الصفحة — السعر، التغيّر، أعلى وأقل سنة، العوائد — بيتحسب من نفس
    # السلسلة اللي الشارت بيرسمها. رقمين لنفس الفترة مرفوضين.
    long_series, hist_source = D.long_history(sym)
    _merged = dict(long_series)
    for d, c in series:                     # السجل والأسعار دول أحدث حاجة عندنا دايمًا
        _merged[d] = c
    chart_series = sorted(_merged.items())
    st = window_stats(chart_series)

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

    # مفيش «اليوم» في العنوان: الرقم آخر إغلاق عندنا، وممكن يكون جلسة قديمة.
    title = f"سعر سهم {name} ({tick}) — آخر إغلاق وتحليله | رادار البورصة"
    if price is not None:
        desc = (f"سعر سهم {name} ({tick}) — آخر إغلاق عندنا {n2(price)} جنيه، والتغيّر {pct(chg_pct)} عن آخر إغلاق. "
                f"آخر إشارة منشورة على السهم بتاريخها ونتيجتها، ومعلومات عن القطاع والتداول.")
    else:
        desc = f"سعر سهم {name} ({tick}) في البورصة المصرية، وآخر إشارة منشورة على السهم ونتيجتها."

    calendar = _cal_index(D)
    chart_segments, chart_missing = split_segments(chart_series, calendar)
    chart_sessions = len(chart_series)
    ma50 = moving_average(chart_series, 50)
    ma200 = moving_average(chart_series, 200)
    idx_series = [(str(d)[:10], float(c)) for d, c in zip((D.idx or {}).get("dates") or [],
                                                          (D.idx or {}).get("closes") or [])
                  if isinstance(c, (int, float))]
    chart_overlays = [{"points": ma50, "colour": "#8a6d1f"}, {"points": ma200, "colour": "#5b5b8a"}]
    chart_volumes = (getattr(D, "_volumes_cache", {}) or {}).get(sym) or {}
    chart_spans = (getattr(D, "_spans_cache", {}) or {}).get(sym) or []
    flat_note = ""
    if chart_spans:
        _count = ("المنطقة المظللة دي فترة مفيش فيها تداول" if len(chart_spans) == 1 else
                  f"المناطق المظللة ({n0(len(chart_spans))} فترات) فترات مفيش فيها تداول")
        _longest = ("" if len(chart_spans) == 1 else "أطولها ")
        _ls = max(chart_spans, key=lambda s: s[2])
        _rule = (getattr(D, "_rule_cache", {}) or {}).get(sym) or ""
        flat_note = (f"{_count} — السعر واقف عند نفس الإغلاق والحجم أقل من عُشر المعتاد، "
                     f"فالسعر المتكرر ده مش سعر اتداول. "
                     f"{_longest}من {ar_date(_ls[0])} لـ {ar_date(_ls[1])} ({n0(_ls[2])} جلسة)."
                     + (f'<details class="rulebox"><summary>تعريف الفترة اللي مظللة (من ملف البيانات)</summary>'
                        f'<span class="rule" dir="ltr">{esc(_rule)}</span></details>' if _rule else ""))
    # ---- الشارت التفاعلي ----
    # الشارت اللي بيتسحب بالإصبع. البيانات بتتحفظ في الصفحة نفسها وقت البناء، من ملف السهم
    # (history/<TICKER>.json) + أحدث إغلاقات من السجل والأسعار — نفس السلسلة اللي الشارت
    # الثابت بيرسمها، مش سلسلة تانية. مفيش طلب شبكة زيادة، والصفحة بتشتغل من غير نت بعد ما توصل.
    # الرسم في assets/chart.js على canvas، وهو كود المستودع نفسه: مفيش مكتبة بره ولا ترخيص.
    # الـSVG الثابت اللي تحت بيفضل في الصفحة، وبيظهر لو الجافاسكريبت ماشتغلش.
    PERIODS = [("1m", 30, "شهر"), ("3m", 91, "٣ شهور"), ("6m", 182, "٦ شهور"),
               ("1y", 365, "سنة"), ("3y", 1095, "٣ سنين"), ("all", None, "الكل")]
    DEFAULT_PERIOD, DEFAULT_DAYS = "1y", 365

    def window_points(days):
        """آخر (days) يوم تقويمي من السلسلة، مش عدد جلسات: الشهر يبقى شهر عند القارئ."""
        if not days:
            return chart_series
        cut = (date.fromisoformat(chart_series[-1][0]) - timedelta(days=days)).isoformat()
        pts = [p for p in chart_series if p[0] >= cut]
        return pts if len(pts) >= 2 else chart_series[-2:]

    def window_readout(pts):
        return (f"{ar_date(pts[0][0])} ← {ar_date(pts[-1][0])} · {n0(len(pts))} جلسة · "
                f"بين {n2(min(c for _, c in pts))} و{n2(max(c for _, c in pts))} جنيه · "
                f"آخر إغلاق <b>{n2(pts[-1][1])}</b>")

    _def_pts = window_points(DEFAULT_DAYS)
    chart_fallback = svg_chart(chart_series, label=name, segments=split_segments(_def_pts, calendar)[0],
                               overlays=chart_overlays, volumes=chart_volumes, nontraded=chart_spans)
    assert chart_fallback.startswith('<svg class="chart" viewBox="0 0 360 '), f"{sym}: الشارت الاحتياطي مش SVG"
    assert chart_fallback.count("<polyline") >= 1, f"{sym}: الشارت الاحتياطي من غير خط"
    if chart_volumes:
        assert chart_fallback.count("<rect") >= 1, f"{sym}: فيه أحجام ومفيش أعمدة"
    if chart_spans and any(str(_b) >= _def_pts[0][0] for _a, _b, _n in chart_spans):
        # التظليل بيتفحص بس لو الفترة غير المتداولة واقعة جوه النافذة الافتراضية.
        assert 'fill="#e8e0d0"' in chart_fallback, f"{sym}: الملف فيه فترات غير متداولة ومفيش تظليل"

    _pos = {d: i for i, (d, _) in enumerate(chart_series)}
    # نقاط قطع الخط: بداية كل مقطع بعد الأول. الخط مش بيعبر فجوة، لا في الصفحة ولا في الشارت.
    _breaks = [_pos[seg[0][0]] for seg in chart_segments[1:] if seg and seg[0][0] in _pos]
    _ma = {str(_w): [[_pos[d], round(v, 2)] for d, v in pts if d in _pos]
           for _w, pts in ((50, ma50), (200, ma200))}
    chart_data = {
        "d": [d for d, _ in chart_series],
        "c": [round(c, 2) for _, c in chart_series],
        "v": [int(chart_volumes.get(d) or 0) for d, _ in chart_series],
        "ma": _ma, "br": _breaks, "g": [[a, b] for a, b, _ in chart_spans],
    }
    chart_json = json.dumps(chart_data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    assert len(chart_json) < 120000, f"{sym}: بيانات الشارت كبيرة"
    # ---- تعريف واحد لكل فترة، ومستخدم في كل حاجة على الصفحة ----
    # الفترة = من أول جلسة في آخر (days) يوم تقويمي لحد آخر جلسة عندنا. نفس التعريف
    # في أزرار الشارت، وفي خلايا العائد، وفي جدول العائد، وفي مقارنة المؤشر — فمفيش
    # رقمين لنفس الكلمة، وتاريخ البداية مكتوب جنب كل رقم عشان القارئ يشوف المقاس.
    def first_idx(days):
        if not days:
            return 0
        cut = (date.fromisoformat(chart_series[-1][0]) - timedelta(days=days)).isoformat()
        i = 0
        while i < len(chart_series) and chart_series[i][0] < cut:
            i += 1
        return min(max(i, 0), len(chart_series) - 2)

    def period_return(days):
        base = chart_series[first_idx(days)][1]
        return (chart_series[-1][1] / base - 1) * 100 if base else None

    def index_period_return(days):
        if not idx_s:
            return None
        start_d = chart_series[first_idx(days)][0]
        base = value_at_or_before(idx_s, start_d)
        end = value_at_or_before(idx_s, chart_series[-1][0])
        if not base or not end or not base[1]:
            return None
        return (end[1] / base[1] - 1) * 100

    periods_html = "".join(
        f'<button type="button" class="pr" data-days="{_days or 0}"'
        f' aria-pressed="{"true" if _k == DEFAULT_PERIOD else "false"}">'
        f'<span class="pl">{_lbl}</span>'
        f'<span class="pv {("up" if (period_return(_days) or 0) > 0 else ("down" if (period_return(_days) or 0) < 0 else ""))}">'
        f'{pct(period_return(_days))}</span></button>'
        for _k, _days, _lbl in PERIODS)
    chart_aria = (f"شارت سعر {name} من {ar_date(chart_series[0][0])} لـ {ar_date(chart_series[-1][0])}، "
                  f"من {n2(min(c for _, c in chart_series))} لـ {n2(max(c for _, c in chart_series))} جنيه، "
                  f"{n0(len(chart_series))} جلسة. بيتسحب بالإصبع، وبيتكبّر بإصبعين أو بعجلة الماوس.")
    chart_note = ""
    if chart_missing:
        share = chart_missing / max(1, chart_sessions + chart_missing)
        chart_note = (f"ناقص {n0(chart_missing)} جلسة في الملف، والخط بيتقطع عندها بدل ما يعدي عليها."
                      if share < 0.05 else
                      f"الملف ناقص فيه {n0(chart_missing)} جلسة من أصل {n0(chart_sessions + chart_missing)} — "
                      f"الخط مقطوع في أماكن كتير، فمتقراهوش كسلسلة متصلة.")
    # المصدر لازم يوصف اللي الشارت اترسم منه فعلًا: الملف الطويل + إغلاقات السجل والأسعار،
    # وآخر نقطة هي إغلاق الجلسة المنشور، مش جلسة كاملة من سلسلة البورصة.
    chart_src = (f"الشارت مبني على {esc(hist_source)} — كل اللي عندنا لهذا السهم، مش كل تاريخه — "
                 f"ومضاف عليه إغلاقات الجلسات اللي في السجل وملف الأسعار.")
    if chart_series and price_date and str(chart_series[-1][0])[:10] == str(price_date)[:10]:
        chart_src += (f" آخر نقطة فيه هي إغلاق جلسة {ar_date(price_date)} المنشور "
                      f"({n2(chart_series[-1][1])} جنيه) من ملف الأسعار، مش جلسة كاملة من سلسلة البورصة.")
    chart_src += f" {chart_note}"


    ld = breadcrumb_ld([
        ("الرئيسية", SITE),
        (sector_ar or "الأسهم", f"{SITE}sector/{sector_slug}.html"),
        (name, url),
    ])

    if price is not None:
        og_title = f"{name} ({tick}) — {n2(price)} جنيه"
        og_desc = (f"{name} أغلق عند {n2(price)} جنيه في جلسة {ar_date(price_date)}"
                   + (f"، والتغيّر {pct(chg_pct)} عن الجلسة اللي قبلها" if chg_pct is not None else "")
                   + ". آخر إشارة منشورة على السهم ونتيجتها، ومعلومات التداول.")
    else:
        og_title = f"{name} ({tick})"
        og_desc = desc
    out = [head(title, desc, url, ld, og_title=og_title, og_desc=og_desc,
                og_image=f"{SITE}share/{tick}.png")]
    # العنوان بسطر واحد: أول جزء من الاسم (قبل أول « - »)، والاسم الرسمي كامل
    # بيفضل مكتوب في «الاسم الرسمي» جوه الأرقام، والرمز جنبه بيقطع أي لبس.
    h1_name = name.split(" - ")[0].strip() or name
    out.append(f"""<nav class="crumbs" aria-label="مسار الصفحة">
  <a href="../index.html">الرئيسية</a> › <a href="../sector/{sector_slug}.html">{esc(sector_ar)}</a> › <span>{esc(name)}</span>
</nav>
<h1>سعر سهم {esc(h1_name)} <span class="tk">({esc(tick)})</span></h1>
<p class="sub">في البورصة المصرية · آخر جلسة عندنا {esc(ar_date(price_date))}</p>
""")

    # 1) السعر، وبعده ستة أرقام، وبعدهم الشارت — كله فوق الطية. الكلام بعد الأرقام.
    price_note = f"إغلاق جلسة {ar_date(price_date)} · مش سعر لحظي"
    if series and price_date and str(series[-1][0])[:10] < str(price_date)[:10]:
        price_note += (f" · الشارت والتحليل تحت آخر جلسة فيهم {ar_date(series[-1][0])}، "
                       f"فمتقارنهمش بالسعر اللي فوق.")
    if chart_series and price_date and str(chart_series[-1][0])[:10] > str(price_date)[:10]:
        price_note += (f" · الشارت فيه جلسة أحدث: {ar_date(chart_series[-1][0])} بإغلاق "
                       f"{n2(chart_series[-1][1])} جنيه، لسه مش في ملف الأسعار اللي الرقم اللي فوق جاي منه.")
    if pb is None:
        why = (D.prices.get("unavailable") or {}).get(sym) or {}
        asof = ar_date(D.prices.get("asof"))
        reason = ("السهم مالوش صف مقبول في تقرير جلسة " + asof) if why else ("مفيش إغلاق للسهم في ملف الأسعار الأخير")
        price_note = (f"آخر إغلاق عندنا للسهم من جلسة {ar_date(price_date)} · {reason}، "
                      f"فالرقم فوق أقدم من آخر جلسة عندنا ومش سعر لحظي. مش بنحط رقم مش موجود في الملف.")

    hi_d, hi_c = st["hi"] if st else (None, None)
    lo_d, lo_c = st["lo"] if st else (None, None)

    def scls(v):
        return "up" if (v or 0) > 0 else ("down" if (v or 0) < 0 else "")

    def cell(label, value, sub="", cls=""):
        return (f'<div><dt>{esc(label)}</dt><dd class="num {cls}">{value}</dd>'
                + (f'<span class="when">{esc(sub)}</span>' if sub else "") + "</div>")

    _r30, _r91, _r365 = period_return(30), period_return(91), period_return(365)
    _ix365 = index_period_return(365)
    _vs = (_r365 - _ix365) if (_r365 is not None and _ix365 is not None) else None
    stats6 = "".join([
        cell("العائد — شهر", pct(_r30), "من " + ar_date(chart_series[first_idx(30)][0]), scls(_r30)),
        cell("العائد — ٣ شهور", pct(_r91), "من " + ar_date(chart_series[first_idx(91)][0]), scls(_r91)),
        cell("العائد — سنة", pct(_r365), "من " + ar_date(chart_series[first_idx(365)][0]), scls(_r365)),
        cell("أعلى ٥٢ أسبوع", n2(hi_c) if hi_c else "—", ar_date(hi_d) if hi_d else ""),
        cell("أقل ٥٢ أسبوع", n2(lo_c) if lo_c else "—", ar_date(lo_d) if lo_d else ""),
        cell("الفارق عن EGX30", pct(_vs) if _vs is not None else "—",
             (f"سنة · المؤشر {pct(_ix365)}" if _ix365 is not None else ""), scls(_vs)),
    ])
    _ma50_last = ma50[-1][1] if ma50 else None
    _ma200_last = ma200[-1][1] if ma200 else None
    _from_hi = (st["last"] / hi_c - 1) * 100 if (st and hi_c) else None
    _vol_last = (chart_volumes or {}).get(chart_series[-1][0]) if chart_series else None
    stats_more = "".join([
        cell("متوسط ٥٠ جلسة", n2(_ma50_last) if _ma50_last else "—", "آخر ٥٠ جلسة"),
        cell("متوسط ٢٠٠ جلسة", n2(_ma200_last) if _ma200_last else "—", "آخر ٢٠٠ جلسة"),
        cell("البعد عن أعلى ٥٢ أسبوع", (pct(_from_hi, sign=False) if _from_hi is not None else "—"),
             "أقل من أعلى سعر في السنة", scls(_from_hi)),
        cell("حجم آخر جلسة", n0(_vol_last) if _vol_last else "—", ar_date(chart_series[-1][0])),
    ])

    if price is not None:
        cls = scls(chg_pct)
        if chg_pct is None:
            chg_html = '<div class="chg"><span class="small">التغيّر مش معروف — مفيش إغلاق سابق للسهم في ملف الأسعار</span></div>'
        else:
            chg_html = ('<div class="chg ' + cls + '"><span class="num">' + pct(chg_pct) + '</span> '
                        '<span class="small">· <span dir="ltr">' + ('+' if (change or 0) > 0 else '') + n2(change) + '</span> جنيه</span></div>')
        out.append(f"""<noscript><style>.periods{{display:none}}</style></noscript>
<section class="card quote">
  <div class="pricerow">
    <div class="big {cls}"><span class="num">{n2(price)}</span> <span class="cur">جنيه</span></div>
    {chg_html}
  </div>
  <p class="src">{price_note}</p>
  <dl class="stats">{stats6}</dl>
  <div class="chartbox" data-stockchart="ch-{esc(tick)}" data-days="{DEFAULT_DAYS}">
    <div class="periods" role="group" aria-label="مدى الشارت">{periods_html}</div>
    <div class="cv-static">{chart_fallback}</div>
    <canvas class="cchart" role="img" aria-label="{esc(chart_aria)}" tabindex="0" hidden></canvas>
    <div class="readout">{window_readout(_def_pts)}</div>
    <div class="malegend"><span class="ma50">متوسط ٥٠ جلسة</span><span class="ma200">متوسط ٢٠٠ جلسة</span><span class="maclose">الإغلاق</span>{'<span class="mavol">الحجم</span>' if chart_volumes else ''}</div>
    <p class="hintbar">اسحب الشارت بإصبعك تحرّكه، وقرّب بإصبعين أو بعجلة الماوس. دوس على أي نقطة تشوف تاريخها وسعرها.</p>
    <p class="hintbar">{chart_src}</p>
    {f'<p class="src">{flat_note}</p>' if flat_note else ''}
  </div>
  <dl class="stats stats2">{stats_more}</dl>
  <p class="hintbar">الشارت من إغلاقات الجلسات اللي في الملفات (آخر جلسة {ar_date(series[-1][0])}). الأخبار والأرقام بتتأخر جلسة أو أكتر، وده مكتوب في السجل.</p>
  <script type="application/json" id="ch-{esc(tick)}">{chart_json}</script>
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
            f"آخر سعر عندنا {n2(st['last'])} جنيه في جلسة {ar_date(st['last_date'])}. "
            f"أعلى سعر في آخر سنة كان {n2(hi_c)} جنيه ({ar_date(hi_d)})، وأقل سعر كان {n2(lo_c)} جنيه ({ar_date(lo_d)}).")
        if from_hi is not None and from_lo is not None:
            sentences.append(
                f"يعني السهم دلوقتي نازل عن أعلى حاجة وصلها بـ{pct(from_hi, sign=False)}، "
                f"وطالع عن أقل حاجة وصلها بـ{pct(from_lo, sign=False)}.")
        _ry, _ixy = period_return(365), index_period_return(365)
        if _ry is not None:
            s = (f"لو كنت شاري السهم من {ar_date(chart_series[first_idx(365)][0])} ولحد آخر جلسة، "
                 f"كان {pct(_ry)}.")
            if _ixy is not None:
                diff = _ry - _ixy
                s += (f" ونفس الفلوس في مؤشر EGX30 كانت {pct(_ixy)}، "
                      f"يعني السهم {'فرق فوق' if diff > 0 else 'فرق تحت'} المؤشر بـ{pct(abs(diff), sign=False)}.")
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
        def cmp_row(label, days):
            _r, _ix = period_return(days), index_period_return(days)
            _d = (_r - _ix) if (_r is not None and _ix is not None) else None
            return (f'<tr><td>{label}</td><td class="num">{ar_date(chart_series[first_idx(days)][0])}</td>'
                    f'<td class="num {scls(_r)}">{pct(_r)}</td>'
                    f'<td class="num {scls(_ix)}">{pct(_ix)}</td>'
                    f'<td class="num {scls(_d)}">{pct(_d)}</td></tr>')

        out.append(f"""<section class="card">
  <h2>الأرقام والتحليل — {esc(name)}</h2>
  <table class="t">
    <caption>العائد في الفترات — من إغلاق أول جلسة في الفترة لنفس اليوم، مش تقدير</caption>
    <thead><tr><th>الفترة</th><th>من</th><th>السهم</th><th>EGX30</th><th>الفرق</th></tr></thead>
    <tbody>
      {cmp_row("شهر", 30)}
      {cmp_row("٣ شهور", 91)}
      {cmp_row("٦ شهور", 182)}
      {cmp_row("سنة", 365)}
      {cmp_row("٣ سنين", 1095)}
    </tbody>
  </table>
  <table class="t">
    <caption>آخر ٥ جلسات</caption>
    <thead><tr><th>الجلسة</th><th>الإغلاق</th><th>التغيّر</th></tr></thead>
    <tbody>
      {''.join(rows5_html)}
    </tbody>
  </table>
  <dl class="facts">
    <div><dt>القطاع</dt><dd><a href="../sector/{sector_slug}.html">{esc(sector_ar)}</a></dd></div>
    <div><dt>الرمز</dt><dd class="num">{esc(tick)}</dd></div>
    <div><dt>الكود الموحد (ISIN)</dt><dd class="num">{esc(isin)}</dd></div>
    <div><dt>الاسم الرسمي</dt><dd>{esc(official)}</dd></div>
    {vol_rows}
  </dl>
  <p>{' '.join(esc(x) for x in sentences)}</p>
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
            levels.append(("الهدف التاني", n2(t2)))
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
            state_txt = (f"اتقفلت في {ar_date(o.get('date'))} على {n2(o.get('price'))} جنيه، "
                         f"والنتيجة {pct(o.get('return_pct'))}"
                         + (f" ({esc(o.get('reason'))})" if o.get("reason") else "") + ".")
        elif o.get("state") == "open":
            state_txt = f"لسه مفتوحة. آخر متابعة في السجل كانت على إغلاق {ar_date(last_sig.get('session'))}."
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
  <p class="src">الإشارة من السجل المختوم، بتاريخها زي ما نزلت. مفيش إشارة بتتعدل بعد النشر، والنتيجة بتتضاف عليها.</p>
  <p><a href="../record.html">شوف السجل كامل، وإزاي بيتختم</a></p>
</section>
""")
        if len(sigs) > 1:
            rows = []
            for s in reversed(sigs):
                oo = s.get("outcome") or {}
                act = {"BUY": "شراء", "SELL": "بيع", "WAIT": "انتظار", "HOLD": "إمساك"}.get(str(s.get("action")).upper(), s.get("action"))
                if oo.get("state") == "closed":
                    res = f"اتقفلت · {ar_date(oo.get('date'))} · {pct(oo.get('return_pct'))}"
                elif oo.get("state") == "open":
                    res = "مفتوحة"
                else:
                    res = "مش واضحة"
                rows.append(f"<tr><td>{esc(ar_date(s.get('session')))}</td><td>{esc(act)}</td>"
                            f"<td class='num'>{n2(s.get('price')) if s.get('price') else '—'}</td>"
                            f"<td>{esc(res)}</td></tr>")
            out.append(f"""<section class="card">
  <h2>كل إشارات السهم في السجل</h2>
  <p>السهم ده ظهر في السجل {esc(plural(len(sigs), 'مرة واحدة', 'مرتين', '{n} مرات', '{n} مرة'))}،
  منهم {len(closed)} اتقفلت و{len(sigs) - len(closed)} لسه مفتوحة.</p>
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
  <p><b>مفيش إشارة منشورة على السهم ده لحد دلوقتي.</b></p>
  <p class="src">ده مش معناه إن السهم وحش ولا كويس — معناه إن قواعدنا مااختارتوش في الجلسات اللي فاتت. السجل بيسجل اللي اتنشر بس.</p>
</section>
""")

    # 4) إزاي تشتري
    if price is not None:
        for10 = price * 10
        out.append(f"""<section class="card">
  <h2>إزاي تشتري سهم {esc(name)}</h2>
  <ol class="steps">
    <li><b>حساب عند وسيط مرخّص.</b> أي بنك أو شركة سمسرة مرخّصة من الهيئة العامة للرقابة المالية بتفتحلك حساب تداول. الموقع ده مش وسيط، ومفيش عليه تسجيل ولا فلوس بتتبعت.</li>
    <li><b>الكود الموحد للسهم {esc(isin)}.</b> ده رقم ثابت بيميّز الشركة في أي وسيط، وأدق من الاسم لأن أسماء كتير بتتشابه.</li>
    <li><b>الرمز على منصة الوسيط {esc(tick)}.</b> بتدوّر بيه أو باسم الشركة جوه تطبيق الوسيط بتاعك.</li>
    <li><b>حساب التكلفة.</b> سهم واحد بسعر آخر جلسة ({n2(price)} جنيه) من غير عمولة. عشرة أسهم = <span class="num">{n2(for10)}</span> جنيه + عمولة الوسيط. العمولة بتختلف من وسيط لوسيط، فاسأل وسيطك عليها.</li>
  </ol>
  <p class="src">الأسعار إغلاق جلسة، مش سعر تنفيذ. السعر اللي هتشتري بيه هو اللي هتلاقيه على منصة وسيطك وقت الأمر.</p>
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
    ("beta", 1): "بيتا كل سهم مكتوبة في صفحته، وبتتقاس على خط سوق متوسط متساوي الأوزان، مش على مؤشر EGX30.",
    ("orders", 1): "أمر محدد بسعر تحدده انت: مش بيتنفّذ غير لو السوق وصله أو جاب أحسن منه.",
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
.src{font-size:13.5px;color:var(--mut);margin:10px 0 0;line-height:1.9}
.see{font-size:16px;margin:12px 0 0;line-height:1.9}
.see a{color:inherit;border-bottom:1px solid var(--line);text-decoration:none}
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
            srcs = " · ".join(
                f'<a href="{esc(x.get("href"))}">{esc(x.get("label"))}</a>' for x in (l.get("sources") or []))
            src = f'<p class="src">المصدر: {srcs}</p>' if srcs else ""
            sees = " · ".join(
                f'<a href="#{esc(x.get("to"))}">{esc(x.get("text"))}</a>' for x in (l.get("see") or []))
            see = f'<p class="see">الشرح الكامل في: {sees}</p>' if sees else ""
            blocks.append(
                f'<section class="lesson" id="track-{esc(l.get("id"))}">'
                f'<p class="k">{esc(part.get("label"))} · الدرس {bd(str(n))} من {bd(str(len(lessons)))}</p>'
                f'<h2>{esc(l.get("title"))}</h2>{body}{key}{call}{see}{src}</section>')
    gaps = tr.get("gaps") or []
    if gaps:
        items = "".join(f"<li>{esc(g)}</li>" for g in gaps)
        blocks.append(
            '<section class="gaps" id="track-gaps"><h2>إيه اللي مش في المسار</h2>'
            '<p class="mut">اللي مش مكتوب هنا مش موجود، ومكان الفاضي أهم من رقم متألف.</p>'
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

    title = "تعلّم البورصة من الأول — المصطلحات والدروس | رادار البورصة"
    desc = ("شرح بالعربي لكل مصطلح في الموقع: منطقة التجميع، الهدف، الوقف، التقلّب، أقصى تراجع، بيتا، "
            f"وأمر السوق وأمر محدد. من غير نصايح، والأرقام من جلسة {sess}.")
    ld = breadcrumb_ld([("الرئيسية", SITE), ("تعلّم", SITE + "learn.html")])
    example = (f'<p class="mut">الأمثلة الرقمية على سهم {esc(ex_name)} ({esc(ex_tick)}) '
               f'بآخر سعر {bd(n2(ex_price))} جنيه في جلسة {esc(sess)}.</p>') if ex_sym else ""
    return (head(title, desc, SITE + "learn.html", ld, css="", depth=0,
                 og_title="تعلّم البورصة من الأول — رادار البورصة", og_desc=desc,
                 og_image=SITE + "share/home.png")
            + f"""<style>
{LEARN_CSS}
</style></head><body><div class="wrap">
<nav class="crumbs" aria-label="مسار الصفحة"><a href="index.html">الرئيسية</a> › <span>تعلّم</span></nav>
<h1>تعلّم من الأول، مصطلح ورا مصطلح</h1>
<p class="lead">مفيش نصايح هنا. لو عمرك ماشتريت سهم، ابدأ من المسار الصفري: من فتح حساب عند وسيط لحد البيع.
وبعده دروس الأرقام: كل درس بيشرح حاجة واحدة، وكل مصطلح في الموقع مشروح في مكانه كمان.</p>
{example}
{track_toc}
{track_blocks}
<section class="part" id="track-metrics"><p class="k">بعد المسار</p><h2>دروس الأرقام</h2><p class="mut">دروس في قراية الجدول والشارت، بعد ما تكون عرفت تشتري وتبيع.</p></section>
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
  رادار البورصة مجاني ومن غير إعلانات. مفيش توصية بشراء أو بيع، والقرار قرارك.<br>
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
            price, chg, cls = "—", "—", ""
            _sess = str(D.prices.get("asof") or "")[:10]
            _nis = (D.prices.get("not_in_session") or {}).get(sym)
            _una = (D.prices.get("unavailable") or {}).get(sym) or {}
            if _nis:
                date_s = "ماتداولش · آخر صف " + ar_date(str(_nis)[:10])
            elif sym in (D.prices.get("missing") or []):
                date_s = "مش في تقرير " + ar_date(_sess)
            elif _una.get("reason"):
                date_s = "السعر ثابت · مفيش سلسلة"
            else:
                date_s = "مفيش سعر في الملف"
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
    for sec in sorted({(D.names[s] or {}).get("sector") for s in order if (D.names[s] or {}).get("sector")}):
        members = [pb for s, pb in priced if (D.names[s] or {}).get("sector") == sec]
        if not members:
            continue
        avg = sum((pb.get("pct") or 0) for pb in members) / len(members)
        su = sum(1 for pb in members if (pb.get("pct") or 0) > 0)
        sd = sum(1 for pb in members if (pb.get("pct") or 0) < 0)
        cls = "up" if avg > 0 else ("down" if avg < 0 else "")
        slug = SECTOR_SLUG.get(sec, "other")
        sec_total = sum(1 for s2 in D.names if (D.names[s2] or {}).get("sector") == sec)
        sec_rows.append(f'<tr><td><a href="sector/{slug}.html">{esc(sector_label(sec))}</a></td>'
                        f'<td class="num">{n0(len(members))} من {n0(sec_total)}</td>'
                        f'<td class="num up">{n0(su)}</td><td class="num down">{n0(sd)}</td>'
                        f'<td class="num {cls}">{arrow(avg)} {pct(avg)}</td></tr>')
    sec_rows.sort(key=lambda r: 0)
    sector_note = ('<p class="src">متوسط القطاع = متوسط تغيّر أعضائه اللي عندهم سعر في نفس الجلسة، '
                   'مش مرجّح بحجم ولا قيمة. السهم اللي مالوش سعر النهاردة مش داخل في المتوسط.</p>')
    sector_table = ('<table class="t"><caption>القطاعات — متوسط حركة أعضائها في نفس الجلسة</caption>'
                    '<thead><tr><th>القطاع</th><th>عندهم سعر</th><th>طالعة</th><th>نازلة</th><th>متوسط الحركة</th></tr></thead>'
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
            f"{ar_date(D.prices.get('asof'))}: {total} شركة، {len(built)} منهم ليهم صفحة سعر، "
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
<p class="lead">قايمتنا فيها {esc(str(total))} شركة، {esc(str(len(built)))} منهم ليهم صفحة، و{esc(str(len(priced)))} عندهم سعر من جلسة {esc(ar_date(D.prices.get('asof')))}.
الجدول ده HTML عادي، بيفتح على أي موبايل ضعيف ومن غير جافاسكريبت.</p>
{breadth}
{sector_note}
{sector_table}
<table class="t wide">
  <caption>{esc(plural(total, 'سهم واحد', 'سهمين', '{n} أسهم', '{n} سهم'))} — الاسم، الرمز، آخر سعر، التغيّر. {len(built)} منهم ليهم صفحة سعر، والباقي في الجدول بأرقامه من غير صفحة.</caption>
  <thead><tr><th>الشركة</th><th>الرمز</th><th>آخر سعر</th><th>التغيّر</th><th>الجلسة / السبب</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>{FIND_SCRIPT}
<h2>الأسهم بالقطاع</h2>
<p class="lead">كل قطاع في البورصة المصرية وصفحته: الأسعار والتغيّر لكل سهم فيه.</p>
<ul class="sectors">
{''.join(f'<li><a href="sector/{SECTOR_SLUG.get(sec, "other")}.html">{esc(sector_label(sec))}</a> <span class="small">({sum(1 for s2 in D.names if D.names[s2].get("sector") == sec)} سهم)</span></li>' for sec in sorted({D.names[s].get("sector") for s in D.names if D.names[s].get("sector")}, key=lambda x: sector_label(x)))}
</ul>
"""
            + foot().replace('href="../', 'href="').replace('src="../', 'src="'))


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


def sector_page(D, sector, built):
    slug = SECTOR_SLUG.get(sector, "other")
    members = [s for s in D.names if D.names[s].get("sector") == sector]
    members.sort(key=lambda s: display_name(D.names[s].get("ar"), D.names[s].get("en")))
    rows = []
    for sym in members:
        nm = D.names[sym]
        tick = nm.get("ticker") or sym.replace(".CA", "")
        name = display_name(nm.get("ar"), nm.get("second_name") or nm.get("en") or tick)
        pb = D.price_block(sym)
        if pb:
            price = n2(pb["price"])
        else:
            _nis = (D.prices.get("not_in_session") or {}).get(sym)
            _una = (D.prices.get("unavailable") or {}).get(sym) or {}
            if _nis:
                _why = "ماتداولش · آخر صف " + ar_date(str(_nis)[:10])
            elif sym in (D.prices.get("missing") or []):
                _why = "مش في تقرير " + ar_date(str(D.prices.get("asof") or "")[:10])
            elif _una.get("reason"):
                _why = "السعر ثابت · مفيش سلسلة"
            else:
                _why = "مفيش سعر في الملف"
            price = f"—<div class='small'>{_why}</div>"
        chg = pct(pb.get("pct")) if pb else "—"
        cls = "up" if pb and (pb.get("pct") or 0) > 0 else ("down" if pb and (pb.get("pct") or 0) < 0 else "")
        nm_html = f'<a href="../stock/{tick}.html">{esc(name)}</a>' if tick in built else esc(name)
        rows.append(f"<tr><td>{nm_html}</td><td class='num'>{esc(tick)}</td>"
                    f"<td class='num'>{price}</td><td class='num {cls}'>{chg}</td></tr>")
    sector_ar = sector_label(sector)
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

    sector_ar = sector_label(sector)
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
.crumbs{font-size:13px;color:var(--muted);margin:14px 0 4px;border:0}
.crumbs a{color:var(--muted);border:0}
h1{font-size:25px;line-height:1.4;margin:6px 0 2px}
h1 .tk{color:var(--muted);font-weight:400;font-size:17px;white-space:nowrap}
.sub{font-size:12.5px;color:var(--muted);margin:0 0 14px}
h2{font-size:22px;line-height:1.5;margin:0 0 8px}
.card{background:none;border:0;border-radius:0;padding:0;margin:0 0 44px}
.card+.card{border-top:1px solid var(--line);padding-top:26px}
.lead{color:var(--muted);font-size:15px;margin:0 0 18px}
.pricerow{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin:2px 0 4px}
.big{font-size:44px;font-weight:700;line-height:1.15;font-variant-numeric:tabular-nums}
/* شبكة الأرقام: تسمية ١٢ رمادي فوق، رقم كبير تحتها بأرقام ثابتة العرض، وتاريخ تحت الرقم. */
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--line);border:1px solid var(--line);margin:16px 0 0;padding:0}
.stats>div{background:var(--bg);padding:9px 10px 10px;min-width:0}
.stats dt{font-size:12px;color:var(--muted);margin:0 0 2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stats dd{margin:0;font-size:22px;font-weight:700;line-height:1.3;font-variant-numeric:tabular-nums;
  direction:ltr;text-align:right;unicode-bidi:isolate;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stats dd.up{color:var(--good)} .stats dd.down{color:var(--bad)}
.stats .when{display:block;font-size:11px;color:var(--muted);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.stats2{margin:14px 0 0;grid-template-columns:repeat(4,1fr)}
.stats2 dd{font-size:19px}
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
.chartbox{background:none;border:0;border-radius:0;padding:0;margin:12px 0;position:relative}
.chartbox .chart{background:none;margin:0}
.chartbox svg{display:block;width:100%}
/* الشارت التفاعلي: canvas بعرض الصفحة. touch-action:pan-y معناها إن السحب الرأسي
   بيسكرول الصفحة زي العادي، والسحب الأفقي بس هو اللي بيتحرك بيه الشارت. */
.chartbox canvas.cchart{display:block;width:100%;height:248px;touch-action:pan-y;cursor:crosshair;
  -webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent;outline:none}
.chartbox canvas.cchart[hidden]{display:none}
.chartbox canvas.cchart:focus-visible{outline:1px solid var(--line);outline-offset:3px}
.periods{display:flex;gap:6px;margin:0 0 8px;overflow-x:auto;scrollbar-width:none}
.periods::-webkit-scrollbar{display:none}
.periods button{flex:1 1 0;min-width:0;display:flex;flex-direction:column;align-items:center;
  background:none;border:1px solid var(--line);color:var(--muted);border-radius:2px;
  padding:6px 2px;font:inherit;font-size:12.5px;line-height:1.4;cursor:pointer;white-space:nowrap}
.periods .pl{font-size:12px;line-height:1.5}
.periods .pv{font-size:10px;line-height:1.45;opacity:.85;font-variant-numeric:tabular-nums;direction:ltr}
.periods .pv.up{color:var(--good)} .periods .pv.down{color:var(--bad)}
.periods button[aria-pressed="true"] .pv.up,.periods button[aria-pressed="true"] .pv.down{color:var(--bg);opacity:.95}
.periods button[aria-pressed="true"]{background:var(--ink);border-color:var(--ink);color:var(--bg)}
.chartbox .ctip{position:absolute;z-index:3;pointer-events:none;background:var(--ink);color:var(--bg);
  border-radius:2px;padding:5px 9px;font-size:11.5px;line-height:1.6;font-variant-numeric:tabular-nums;
  white-space:nowrap;box-shadow:0 1px 4px rgba(20,17,13,0.18);transform:translate(-50%,-100%)}
.chartbox .ctip b{font-weight:700}
@media(min-width:720px){.chartbox canvas.cchart{height:300px}}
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
@media (max-width:430px){
  .stats dd{font-size:20px}
  .stats2{grid-template-columns:repeat(2,1fr)}
  .stats2 dd{font-size:18px}
}
@media (max-width:420px){
  body{font-size:18px}
  h1{font-size:22px}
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
        sectors = sorted({D.names[s].get("sector") for s in D.names if D.names[s].get("sector")})
        for fn in os.listdir(os.path.join(ROOT, "sector")):
            if fn.endswith(".html") and fn[:-5] not in {SECTOR_SLUG.get(x, "other") for x in sectors}:
                os.remove(os.path.join(ROOT, "sector", fn))
        written = set()
        for sec in sectors:
            slug = SECTOR_SLUG.get(sec, "other")
            if slug in written:
                continue
            written.add(slug)
            with open(os.path.join(ROOT, "sector", f"{slug}.html"), "w", encoding="utf-8") as f:
                f.write(sector_page(D, sec, built))
        with open(os.path.join(ROOT, "stocks.html"), "w", encoding="utf-8") as f:
            f.write(hub_page(D, built))
        print(f"فهارس: {len(sectors)} قطاع وstocks.html، وروابط لـ{len(built)} صفحة سهم موجودة")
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
        # الفحص على اللي القارئ بيشوفه: شارت تفاعلي واحد، ٦ أزرار مدة، وبياناته جوه الصفحة.
        assert page.count('data-stockchart="') == 1, f"{tick}: مفيش شارت تفاعلي"
        assert page.count('class="pr"') == 6, f"{tick}: أزرار المدة مش ٦"
        assert page.count('class="cchart"') == 1, f"{tick}: مفيش canvas"
        assert f'id="ch-{tick}"' in page, f"{tick}: بيانات الشارت مش في الصفحة"
        assert 'aria-pressed="true"' in page, f"{tick}: مفيش مدة افتراضية"
        assert 'class="cv-static"' in page, f"{tick}: مفيش شارت احتياطي من غير جافاسكريبت"
        with open(os.path.join(ROOT, "stock", f"{tick}.html"), "w", encoding="utf-8") as f:
            f.write(page)
        built.add(tick)
    sectors = sorted({D.names[s].get("sector") for s in D.names if D.names[s].get("sector")})
    allowed = {SECTOR_SLUG.get(x, "other") for x in sectors}
    for fn in os.listdir(os.path.join(ROOT, "sector")):
        if fn.endswith(".html") and fn[:-5] not in allowed:
            os.remove(os.path.join(ROOT, "sector", fn))
    written = set()
    for sec in sectors:
        slug = SECTOR_SLUG.get(sec, "other")
        if slug in written:
            continue
        written.add(slug)
        with open(os.path.join(ROOT, "sector", f"{slug}.html"), "w", encoding="utf-8") as f:
            f.write(sector_page(D, sec, built))
    with open(os.path.join(ROOT, "stocks.html"), "w", encoding="utf-8") as f:
        f.write(hub_page(D, built))
    with open(os.path.join(ROOT, "learn.html"), "w", encoding="utf-8") as f:
        f.write(learn_page(D))
    make_share_images(D, built)
    print(f"كتبت {len(built)} صفحة سهم، و{len(sectors)} قطاع، وstocks.html")
    if skipped:
        print("من غير صفحة (رمز مش محلول): " + ", ".join(skipped))


if __name__ == "__main__":
    main()
