# -*- coding: utf-8 -*-
# (2027-01-02) الملف ده بقى في مسارات publish.yml: أي تعديل فيه بيعيد بناء الصفحات من غير ما نستنى دفعة بيانات.
"""الصفحة الرئيسية بالاتجاه التحريري الهادي.
كل رقم هنا مكتوب في الـHTML وقت التوليد، مفيش أي fetch من المتصفح."""
import json, os, re, html

ROOT = os.path.dirname(os.path.abspath(__file__))
D = lambda f: json.load(open(os.path.join(ROOT, f), encoding="utf-8"))

prices = D("prices.json"); names = D("names.json"); news = D("news.json")
idx = D("index_history.json"); sig = D("signals_public.json")
import subprocess

CAPITAL, RISK_PCT = 10000, 1
from signal_size import size_block


def _cli(*args):
    """نفس دالة الكارت اللي الصفحة وقناة تليجرام بيستخدموها. لو node مش موجود البناء بيفشل."""
    # --site: الصفحة بتطلب كلام الموقع (فصيح). القناة بتنادي نفس الملف من غير العلم ده، فتاخد كلامها زي ما هو.
    cmd = ["node", os.path.join(ROOT, "signal_card.js"), os.path.join(ROOT, "signals_public.json"), "--site", *args]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        raise SystemExit("node مش موجود — البناء وقف ومكتبناش صفحة بدل ما نكتب صفحة قديمة.")
    if out.returncode != 0:
        raise SystemExit("signal_card.js فشل: " + (out.stderr or out.stdout)[-500:])
    return out.stdout


def _card_from_cli(sig):
    raw_cards = sig.get("cards") or []
    if not raw_cards:
        raise SystemExit("signals_public.json مفيهوش كروت")
    blocks = json.loads(_cli("--json"))
    if not blocks:
        raise SystemExit("signal_card.js رجّع صفر بلوكات")
    lead = blocks[0]
    sym = lead["symbol"]
    raw = next((c for c in raw_cards
                if str(c.get("symbol", "")).replace(".CA", "").upper() == str(sym).upper()), raw_cards[0])
    row = (D("prices.json").get("prices") or {}).get(raw.get("symbol")) or {}
    pv = row.get("pct")
    size = size_block(raw, CAPITAL, RISK_PCT)
    if not size.get("ok"):
        raise SystemExit("حساب حجم المركز مش ممكن: " + str(size.get("reason")))
    return {
        "card": {},
        "title": lead["title"],
        "symbol": sym,
        "price": {"price": lead["price"], "pct": 0.0 if pv is None else float(pv)},
        "levels": lead["levels"],
        "distances": lead["distances"],
        "beginner": _cli(sym, "--beginner").split("\n"),
        "expert": _cli(sym, "--expert").split("\n"),
        "analysis": lead.get("analysis") or "",
        "record": lead.get("record") or {"note": ""},
        "size": size,
    }

card = _card_from_cli(sig)

ASOF = str(prices.get("asof") or "")[:10]
PR = {s: v for s, v in (prices.get("prices") or {}).items() if isinstance(v.get("price"), (int, float))}
UP = sum(1 for v in PR.values() if (v.get("pct") or 0) > 0)
DN = sum(1 for v in PR.values() if (v.get("pct") or 0) < 0)
FLAT = len(PR) - UP - DN
N = len(PR)
LVL = idx["closes"][-1]; PREV = idx["closes"][-2]; CHG = (LVL / PREV - 1) * 100
STOCKS = len(D("symbols.json"))
NPAGES = len([f for f in os.listdir(os.path.join(ROOT, "stock")) if f.endswith(".html")]) if os.path.isdir(os.path.join(ROOT, "stock")) else 0
REC = sig["record"]
# الخسارة = اللي اتقفل ناقص اللي قفل فوق سعر الدخول. الاتنين من ملف الإشارات، مفيش رقم مخترع.
LOSSES = max(0, int(REC.get("closed") or 0) - int(REC.get("hits") or 0))
# عدد الدروس من مسار المبتدئ نفسه (track.json) لو موجود، وإلا من learn.json.
# الرقم بيتقري من الملف، مش مكتوب في الكود، عشان مايفضلش ٦ لما المسار يبقى ١٥.
try:
    TRACK = D("track.json")
except Exception:
    TRACK = {}
LESSONS = TRACK.get("lessons") or D("learn.json").get("lessons") or []
AR_MONTH = {1:"يناير",2:"فبراير",3:"مارس",4:"أبريل",5:"مايو",6:"يونيو",7:"يوليو",8:"أغسطس",9:"سبتمبر",10:"أكتوبر",11:"نوفمبر",12:"ديسمبر"}
y, m, d = (int(x) for x in ASOF.split("-"))
SESS = f"{d} {AR_MONTH[m]} {y}"
def ar_date(iso):
    yy, mm, dd = (int(x) for x in str(iso)[:10].split("-"))
    return f"{dd} {AR_MONTH[mm]} {yy}"

def n0(v): return f"{v:,.0f}"
def n2(v): return f"{v:,.2f}"
def bd(v): return f'<bdi>{v}</bdi>'
def arrow(p): return "▲" if p > 0 else ("▼" if p < 0 else "＝")
def pct(p): return f"{'+' if p > 0 else ('-' if p < 0 else '')}{abs(p):.2f}%"

MOOD = "نازل" if DN > UP else ("طالع" if UP > DN else "متعادل")
# الجملة بتاخد اتجاهها من الاتساع نفسه (عدد الطالع والنازل)، وبتقول الرقمين معاها
# عشان محدش يقرا الجملة ويشوف المؤشر شبه ثابت ويفتكرهم متناقضين.
if DN > UP:
    MOOD_CAP = f"السوق كان نازل: {bd(n0(DN))} سهم نزل مقابل {bd(n0(UP))} طلع"
elif UP > DN:
    MOOD_CAP = f"السوق كان طالع: {bd(n0(UP))} سهم طلع مقابل {bd(n0(DN))} نزل"
else:
    MOOD_CAP = f"السوق كان متعادل: {bd(n0(UP))} طلع و{bd(n0(DN))} نزل"
C = card["card"]; SZ = card["size"]; PRICE = card["price"]
LEVELS = card["levels"]; DIST = card["distances"]
BEGIN = [x for x in card["beginner"] if x]
EXPERT = [x for x in card["expert"] if x]
ANALYSIS = [x for x in card["analysis"].split("\n") if x]
RECNOTE = card["record"]["note"] or ""

# أكبر ١٢ حركة في الجلسة: من ملف الأسعار نفسه
def disp_name(sym):
    rec = (names.get("names") or names).get(sym) if isinstance(names, dict) else None
    if isinstance(rec, dict):
        return rec.get("ar") or rec.get("en") or sym.replace(".CA", "")
    return sym.replace(".CA", "")
def ticker(sym): return sym.replace(".CA", "")
# الصفحة لازم توري الاتجاهين: أكبر ١٠ طالعين وأكبر ١٠ نازلين، مش أكبر ٢٠ حركة
# (اللي في يوم زي ٣٠ ديسمبر طلعت كلها طالعة، فالصفحة كلها بقت طالعة).
_ups = sorted([kv for kv in PR.items() if (kv[1].get("pct") or 0) > 0],
              key=lambda kv: -(kv[1].get("pct") or 0))[:10]
_dns = sorted([kv for kv in PR.items() if (kv[1].get("pct") or 0) < 0],
              key=lambda kv: (kv[1].get("pct") or 0))[:10]
movers = _ups + _dns

# خطّان بس، مقتطعين على الحروف اللي الموقع بيستخدمها: ٦٧ كيلوبايت الاتنين.
# مش بنحمّل عائلات تانية؛ اللي مش موجود بيرجع لخط النظام العربي.
FONTFACES = """@font-face{{font-family:'Noto Naskh Arabic';font-style:normal;font-weight:400;font-display:swap;src:url(fonts/naskh-400.woff2) format('woff2')}}
@font-face{{font-family:'Noto Naskh Arabic';font-style:normal;font-weight:700;font-display:swap;src:url(fonts/naskh-700.woff2) format('woff2')}}"""
def fonts_for(fams):
    return FONTFACES


def head_from_index():
    """الـOG والcanonical والوصف بيفضلوا زي ما هما في index.html — مصدر واحد للميتاداتا."""
    path = os.path.join(ROOT, "index.html")
    if not os.path.exists(path):
        return ""
    old = open(path, encoding="utf-8").read()
    m = re.search(r"<!-- OG:START -->.*?<!-- OG:END -->", old, re.S)
    canon = re.search(r'<link rel="canonical"[^>]*>', old)
    desc = re.search(r'<meta name="description"[^>]*>', old)
    return "\n".join(x for x in [(m.group(0) if m else ""), (canon.group(0) if canon else ""), (desc.group(0) if desc else "")] if x)

RANGE = re.compile(r"\((\d[\d.,]*)\s+و\s+(\d[\d.,]*)\)")
# كل مصطلح على الكارت بيشاور على درسه في learn.html بدل ما يتشرح بين قوسين.
# الشرح مكانه الدرس، والكارت بيوصّل له. النص الأصلي جاي من signal_card.js زي ما هو،
# عشان القناة وصورة الكارت ما يتغيروش: التبديل بيحصل وقت كتابة HTML بس.
CARD_GLOSSES = [
    ("(الوقف — آخر حد بنستحمله، لو عداه بنخرج)",
     '، وده <a href="learn.html#track-stop">الوقف</a>'),
    ("(آخر حد بنستحمله)", ""),
    ("(منطقة التجميع — السعر الحلو اللي بنشتري منه)",
     '، يعني <a href="learn.html#track-zone">منطقة التجميع</a>'),
    ("(الهدف — السعر اللي لو وصله بنبيع ونبقى كسبنا)",
     '، وده <a href="learn.html#track-target">الهدف</a>'),
]
CARD_TERMS = [("منطقة التجميع", "track-zone"), ("الهدف", "track-target"), ("الوقف", "track-stop")]


def link_terms(txt):
    for old, new in CARD_GLOSSES:
        txt = txt.replace(old, new)
    for term, anchor in CARD_TERMS:
        if 'learn.html#' + anchor + '"' in txt:
            continue
        i = txt.find(term)
        if i >= 0:
            txt = txt[:i] + '<a href="learn.html#' + anchor + '">' + term + '</a>' + txt[i + len(term):]
    txt = txt.replace(" ،", "،").replace("  ", " ")
    return txt


def fix_range(txt):
    """(139.49 و 147.53) بتطلع مقلوبة في RTL — بنكتبها (من أ لـ ب) جوّه bdi."""
    return RANGE.sub(lambda m: f"(<bdi>من {m.group(1)} لـ {m.group(2)}</bdi>)", txt)

def rows_levels():
    return "".join(
        f'<div class="r"><span>{html.escape(l["label"])}</span><b>{bd(html.escape(l["value"]))}</b></div>'
        for l in LEVELS)

def short_label(label):
    if "هدف أول" in label: return "هدف أول"
    if "هدف تاني" in label: return "هدف تاني"
    if "الوقف" in label: return "الوقف"
    return html.escape(label)
def dist_line():
    return "".join(f'<span class="d">{short_label(x["label"])} {bd(x["value"])}</span>' for x in DIST)

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# اللغة الإنجليزية مش في القايمة: مكانها الفوتر، لأن تبديل اللغة مش قسم من الصفحة.
# واللينك مبيظهرش غير لما en/index.html يبقى موجود فعلاً — مفيش لينكات ميتة.
EN_READY = os.path.exists(os.path.join(BASE, "en", "index.html"))

# ---------- البحث على أول شاشة ----------
# القايمة كلها مكتوبة في الـHTML وقت البناء: مفيش fetch، والاقتراحات من المتصفح نفسه (datalist).
# لو الجافاسكريبت مقفول، الفورم بيروح لصفحة كل الأسهم — مش باب مقفول.
def _datalist_options():
    opts = []
    for sym, nm in sorted(names.get("names", names).items(), key=lambda kv: (kv[1].get("ar") or "")):
        tick = nm.get("ticker") or sym.replace(".CA", "")
        ar = nm.get("ar") or ""
        en = nm.get("en") or ""
        label = (ar + (" · " + en if en else "")).strip(" ·")
        opts.append(f'<option value="{html.escape(tick)}" label="{html.escape(label)}"></option>')
    return "".join(opts)


def _watched_links():
    seen, out = [], []
    for x in (sig.get("signals") or []):
        t = str(x.get("symbol") or "").replace(".CA", "").upper()
        if t and t not in seen:
            seen.append(t)
    for t in seen[:5]:
        nm = names.get("names", names).get(t + ".CA") or names.get("names", names).get(t) or {}
        label = nm.get("ar") or t
        out.append(f'<a href="stock/{html.escape(t)}.html">{html.escape(label)}</a>')
    return " · ".join(out)


# ---------- شارت المؤشر: إغلاقات حقيقية، مش رسم بالجافاسكريبت ----------
def _index_series():
    closes = idx.get("closes") or []
    dates = idx.get("dates") or []
    n = min(len(closes), len(dates))
    return [(str(dates[i])[:10], float(closes[i])) for i in range(n) if closes[i] is not None]


def _svg_index(series, w=360, h=150):
    if len(series) < 2:
        return ""
    vals = [c for _, c in series]
    lo, hi = min(vals), max(vals)
    if hi <= lo:
        hi = lo + 1
    pl, pr, pt, pb = 4, 4, 8, 8
    iw, ih = w - pl - pr, h - pt - pb
    n = len(series) - 1
    xy = [(pl + iw * i / n, pt + ih * (1 - (c - lo) / (hi - lo))) for i, (_, c) in enumerate(series)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    area = f"{pl},{pt+ih} " + line + f" {pl+iw},{pt+ih}"
    up = vals[-1] >= vals[0]
    col = "#0a7d32" if up else "#c0261f"
    last_y = xy[-1][1]
    return (
        f'<div class="idxchart"><svg class="chart" viewBox="0 0 {w} {h}" width="100%" height="{h}" '
        f'role="img" aria-label="شارت مؤشر EGX30 من {series[0][0]} لـ {series[-1][0]}" preserveAspectRatio="none">'
        f'<polygon points="{area}" fill="{col}" opacity="0.12"/>'
        f'<polyline points="{line}" fill="none" stroke="{col}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<line x1="{pl}" y1="{last_y:.1f}" x2="{pl+iw}" y2="{last_y:.1f}" stroke="{col}" stroke-width="1" stroke-dasharray="3 3" opacity="0.7"/>'
        f'<circle cx="{xy[-1][0]:.1f}" cy="{last_y:.1f}" r="3.4" fill="{col}"/>'
        f'</svg></div>')


IDX_SERIES = _index_series()
IDX_CHART = _svg_index(IDX_SERIES)
IDX_FROM = ar_date(IDX_SERIES[0][0]) if IDX_SERIES else ""
IDX_TO = ar_date(IDX_SERIES[-1][0]) if IDX_SERIES else ""
IDX_HI = max(c for _, c in IDX_SERIES) if IDX_SERIES else 0
IDX_LO = min(c for _, c in IDX_SERIES) if IDX_SERIES else 0
IDX_N = len(IDX_SERIES)

NAV = [("index.html","الرئيسية"),("stocks.html","الأسهم"),("record.html","السجل"),("learn.html","تعلّم")]
nav = "".join(f'<a href="{h}"{" class=on" if h=="index.html" else ""}>{t}</a>' for h, t in NAV)

# أخبار: كل خبر بتاريخه. لو الخبر من نفس جلسة الأرقام بنكتب الوقت بس،
# ولو من يوم تاني بنكتب اليوم معاه — عشان مفيش سطر بيوعد بتاريخ مش بتاعه.
def _news_when(iso):
    y, m, d = (int(x) for x in str(iso)[:10].split("-"))
    return f"{d} {AR_MONTH[m]} {y}"


def _news_row(t, header_day):
    when = str(t.get("published_at") or "")
    day = _news_when(when) if when else ""
    clock = when[11:16] if len(when) >= 16 else ""
    # التاريخ بيتكتب على السطر لما يومه يختلف عن اليوم اللي في العنوان.
    # قبل كده كان بيقارن بيوم الجلسة: صح طول ما الأخبار من يوم الجلسة، وملخبط أول ما
    # يجي خبر من يوم تاني (زي يوم البورصة مقفولة) فتبقى سطور من غيره بتشيل وقت بس.
    stamp = (f"{day} · {clock}" if str(when)[:10] != header_day else clock)
    return (f'<li><a href="{html.escape(t["source_url"])}"><div class="h">{html.escape(t["text"])}</div>'
            f'<div class="m">{html.escape(t["source_name"])} · {stamp}</div></a></li>')


news_items = sorted(news if isinstance(news, list) else (news.get("items") or []),
                    key=lambda t: str(t.get("published_at") or ""), reverse=True)[:4]
# اليوم اللي في العنوان هو يوم أحدث خبر؛ سطور نفس اليوم بتشيل الوقت بس، وغيره بيشيل تاريخه.
_NEWS_DAY = str(news_items[0].get("published_at") or "")[:10] if news_items else str(ASOF)
news_rows = "".join(_news_row(t, _NEWS_DAY) for t in news_items)
NEWS_WHEN = _news_when(news_items[0]["published_at"]) if news_items and news_items[0].get("published_at") else SESS
# لو آخر خبر أقدم من جلسة الأرقام، بنقولها في العنوان بدل ما القارئ يفترض إنه خبر الجلسة.
# ولو أحدث منها (خبر نزل في يوم البورصة مقفولة)، مفيش لازمة للسطر: الخبر أحدث من الجلسة مش أقدم،
# وكل سطر خبر بيشيل تاريخه لو مش من يوم الجلسة.
_last_news_day = _NEWS_DAY
NEWS_LAG = (f" · أقدم من جلسة {SESS}" if _last_news_day and _last_news_day < str(ASOF)[:10] else "")

def _mover_row(s, v):
    return (f'<tr><td class="nm">{html.escape(disp_name(s))} <span class="tk">{ticker(s)}</span></td>'
            f'<td class="num">{bd(n2(v["price"]))}</td>'
            f'<td class="num {"up" if (v.get("pct") or 0)>0 else ("dn" if (v.get("pct") or 0)<0 else "")}">'
            f'<span class="ar">{arrow(v.get("pct") or 0)}</span> {bd(pct(v.get("pct") or 0))}</td></tr>')

movers_rows = ((f'<tr class="mdiv"><td colspan="3">▲ أكبر {bd(len(_ups))} طالعين</td></tr>'
                if _ups else '')
               + "".join(_mover_row(s, v) for s, v in _ups)
               + (f'<tr class="mdiv"><td colspan="3">▼ أكبر {bd(len(_dns))} نازلين</td></tr>'
                  if _dns else '')
               + "".join(_mover_row(s, v) for s, v in _dns))

PAGE = f"""<!doctype html>
<html lang="ar" dir="rtl"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="favicon.ico" type="image/x-icon">
<link rel="preload" href="fonts/naskh-400.woff2" as="font" type="font/woff2" crossorigin>
{head_from_index()}
<title>رادار البورصة — البورصة المصرية بلغة تفهمها</title>
<meta name="description" content="مؤشر EGX30 وأسعار أسهم البورصة المصرية، وإشارة واحدة مشروحة على ثلاث مستويات، وأخبار السوق. مجاني ومن غير إعلانات.">
<style>
{fonts_for(None)}
:root{{
  --bg:#faf8f4; --ink:#14110d; --mut:#6f6659; --line:#e2dbcd;
  --up:#0a7d32; --dn:#c0261f; --card:#fffdf9;
}}
*{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:var(--bg);color:var(--ink);
  font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif;
  font-size:16px;line-height:2;font-weight:400;text-rendering:optimizeLegibility}}
bdi{{unicode-bidi:isolate}}
.num,b{{font-variant-numeric:tabular-nums}}
a{{color:inherit}}
.wrap{{max-width:1140px;margin:0 auto;padding:0 22px 64px}}

/* ---------- الهيدر ---------- */
header{{display:flex;align-items:baseline;justify-content:space-between;gap:16px;
  padding:20px 0 16px;border-bottom:1px solid var(--line);margin-bottom:44px;flex-wrap:wrap}}
.brand{{margin:0;font-family:'Noto Naskh Arabic',serif;font-weight:700;font-size:24px;line-height:1.4}}
.brand span{{display:block;font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif;font-weight:400;
  font-size:12.5px;color:var(--mut);line-height:1.7;margin-top:1px}}
nav{{display:flex;gap:18px;font-size:13.5px;flex-wrap:wrap}}
nav a{{text-decoration:none;color:var(--mut);padding-bottom:2px}}
nav a.on{{color:var(--ink);border-bottom:1.5px solid var(--ink)}}
nav a:hover{{color:var(--ink)}}

/* ---------- إيقاع الأقسام ---------- */
section{{margin:0 0 56px}}
section:last-of-type{{margin-bottom:40px}}
.k{{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif;font-size:12.5px;font-weight:600;
  color:var(--mut);margin:0 0 10px;line-height:1.6}}
h2{{font-family:'Noto Naskh Arabic',serif;font-weight:700;font-size:25px;line-height:1.45;
  margin:0 0 14px}}
p{{margin:0 0 14px}}
.lead{{font-size:17.5px;line-height:2.05}}
.mut{{color:var(--mut);font-size:13.5px;line-height:1.9}}

/* الرقم الكبير: الرقم أقوى حاجة في القسم، واللي فوقه صغير */
.hero{{display:flex;align-items:flex-end;gap:18px;flex-wrap:wrap;margin:0 0 6px}}
.bignum{{font-family:'Noto Naskh Arabic',serif;font-weight:700;font-size:56px;line-height:1.05;
  letter-spacing:0;font-variant-numeric:tabular-nums}}
.bigsub{{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif;font-size:14px;color:var(--mut);
  line-height:1.8;padding-bottom:8px}}
.bigsub b{{font-weight:600;color:var(--ink)}}
.up{{color:var(--up)}} .dn{{color:var(--dn)}}
.ar{{font-size:12px}}

/* العدّاد: نص مش كروت */
.breadth{{display:flex;gap:16px;flex-wrap:wrap;margin:18px 0 0;font-size:14.5px;color:var(--mut)}}
.breadth b{{font-weight:600;color:var(--ink);font-variant-numeric:tabular-nums}}

/* ---------- الإشارة ---------- */
.stockhead{{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:18px}}
.stockhead h2{{margin:0;font-size:28px}}
.stockhead .tk{{font-size:13px;color:var(--mut)}}
.px{{font-family:'Noto Naskh Arabic',serif;font-size:26px;font-weight:700;font-variant-numeric:tabular-nums}}
.tbl{{border-top:1px solid var(--line);margin:0 0 18px}}
.r{{display:flex;justify-content:space-between;align-items:baseline;gap:16px;
  padding:9px 0;border-bottom:1px solid var(--line);font-size:15px}}
.r span{{color:var(--mut)}}
.r b{{font-family:'Noto Naskh Arabic',serif;font-size:18px;font-weight:700;font-variant-numeric:tabular-nums}}
.dist{{display:flex;gap:18px;flex-wrap:wrap;font-size:13.5px;color:var(--mut);margin:0 0 22px}}
.tier{{display:none;margin:0 0 20px}}
body[data-lvl="beginner"] .tier.simple{{display:block}}
body[data-lvl="intermediate"] .tier.mid{{display:block}}
body[data-lvl="expert"] .tier.pro{{display:block}}
.lvl{{display:inline-flex;gap:2px;margin-inline-start:10px;vertical-align:middle}}
.tabbar{{display:none}}
@media (max-width:720px){{
  .tabbar{{display:flex;position:fixed;inset-inline:0;bottom:0;z-index:20;background:var(--bg);border-top:1px solid var(--line);padding:6px 8px calc(6px + env(safe-area-inset-bottom));gap:6px;align-items:center;justify-content:space-between}}
  .tabbar a{{flex:1 1 0;text-align:center;font-size:13px;color:var(--ink);text-decoration:none;padding:6px 2px}}
  .tb-lvl{{display:inline-flex;gap:2px}}
  .tb-lvl button{{font:inherit;font-size:11px;background:none;border:1px solid var(--line);color:var(--mut);border-radius:2px;padding:4px 6px}}
  body[data-lvl="beginner"] .tb-lvl button[data-set-lvl="beginner"],
  body[data-lvl="intermediate"] .tb-lvl button[data-set-lvl="intermediate"],
  body[data-lvl="expert"] .tb-lvl button[data-set-lvl="expert"]{{background:var(--ink);border-color:var(--ink);color:var(--bg)}}
  body{{padding-bottom:64px}}
  .lvl{{display:none}}
}}
.lvl button{{font:inherit;font-size:11.5px;background:none;border:1px solid var(--line);color:var(--mut);border-radius:2px;padding:2px 6px;cursor:pointer}}
body[data-lvl="beginner"] .lvl button[data-set-lvl="beginner"],
body[data-lvl="intermediate"] .lvl button[data-set-lvl="intermediate"],
body[data-lvl="expert"] .lvl button[data-set-lvl="expert"]{{background:var(--ink);border-color:var(--ink);color:var(--bg)}}
.tier .t{{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif;font-size:12px;font-weight:600;
  color:var(--mut);margin:0 0 6px}}
.tier p{{margin:0 0 10px;font-size:15.5px;line-height:2}}
.tier.mid p,.tier.pro p{{font-size:14.5px;color:#2b2620}}
.size{{margin:26px 0 0;padding:20px 0 0;border-top:1px solid var(--line)}}
.size .t{{font-family:system-ui,-apple-system,'Segoe UI',Tahoma,Arial,sans-serif;font-size:12.5px;font-weight:600;color:var(--mut);margin:0 0 8px}}
.size .l{{font-size:17px;line-height:2.05}}
.size .l b{{font-weight:600}}
.hint{{font-size:12.5px;color:var(--mut);line-height:1.9;margin:8px 0 0}}

/* ---------- السجل: رقم واحد قوي ---------- */
.recgrid{{display:flex;gap:40px;flex-wrap:wrap;align-items:flex-start}}
.recgrid .bignum{{font-size:48px}}

/* ---------- الجداول: الكثافة هنا بس ---------- */
table{{width:100%;border-collapse:collapse;font-size:14px}}
thead th{{text-align:right;font-weight:600;font-size:12px;color:var(--mut);
  padding:0 0 8px;border-bottom:1px solid var(--line)}}
tbody td{{padding:8px 0;border-bottom:1px solid #efe9dd;white-space:nowrap}}
tbody tr:last-child td{{border-bottom:0}}
td.nm{{white-space:normal}}
td .tk{{color:var(--mut);font-size:12px;font-weight:400;white-space:nowrap;margin-inline-start:6px}}
td.num{{padding-inline-start:16px}}
td.num{{text-align:left;font-variant-numeric:tabular-nums}}

/* ---------- أخبار ---------- */
.news{{list-style:none;margin:0;padding:0}}
.news li{{padding:13px 0;border-bottom:1px solid #efe9dd}}
.news li:last-child{{border-bottom:0}}
.news a{{text-decoration:none}}
.news .h{{font-size:15.5px;line-height:1.9}}
.news .m{{font-size:12px;color:var(--mut);margin-top:2px}}

/* ---------- روابط تحت ---------- */
.links{{display:flex;gap:26px;flex-wrap:wrap;font-size:15px}}
.links a{{text-decoration:none;border-bottom:1px solid var(--line);padding-bottom:2px}}
.links a:hover{{border-color:var(--ink)}}
.idxchart{{margin:18px 0 0}}
.idxchart svg{{display:block;width:100%}}
.chartcap{{font-size:13px;color:var(--mut);margin:8px 0 0;line-height:1.8}}
.find{{margin-top:22px}}
.findrow{{display:flex;gap:8px;align-items:stretch}}
.find input{{flex:1;min-width:0;font:inherit;font-size:17px;padding:12px 14px;border:1px solid var(--line);
  border-radius:2px;background:var(--card);color:var(--ink)}}
.find input:focus{{outline:2px solid var(--up);outline-offset:1px}}
.find button{{font:inherit;font-size:15px;padding:0 18px;border:1px solid var(--line);border-radius:2px;
  background:var(--ink);color:var(--bg);cursor:pointer}}
.findhint{{font-size:14px;margin:10px 0 0;line-height:1.9}}
footer{{margin-top:40px;padding-top:18px;border-top:1px solid var(--line);
  font-size:12.5px;color:var(--mut);line-height:1.9}}

/* ---------- أول شاشة ---------- */
.pitch{{font-size:21px;line-height:1.7;font-weight:700;margin:0 0 8px;letter-spacing:-0.2px}}
.sub{{font-size:14px;line-height:1.9;color:var(--mut);margin:0 0 16px}}
.trust{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:0 0 10px}}
.ts{{border-top:2px solid var(--line);padding-top:8px;text-align:center}}
.ts b{{display:block;font-size:29px;line-height:1.15;font-variant-numeric:tabular-nums}}
.ts span{{display:block;font-size:11.5px;color:var(--mut);margin-top:2px;line-height:1.5}}
.trustnote{{font-size:13px;line-height:1.95;color:var(--mut);margin:0 0 18px}}
.cta{{display:block;background:var(--ink);color:var(--bg);text-align:center;padding:15px 12px;
  border-radius:3px;font-size:16px;font-weight:700;text-decoration:none}}
.ctanote{{font-size:12px;color:var(--mut);text-align:center;margin:8px 0 0}}
.qtop{{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}}
.qchg{{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums}}
.qchg .qnote{{display:block;font-size:11.5px;font-weight:400;color:var(--mut);margin-top:-2px}}
/* سطر فاصل جوه جدول الطالعين/النازلين. كان الستايل مكتوب inline على الخلية،
   وبعد ما اتنقل لـclass محدش كتب القاعدة، فالسطر كان بيفقد تنسيقه. القاعدة هنا. */
.mdiv td{{font-weight:600;padding-top:16px;border-top:1px solid #ddd}}

/* ---------- الديسكتوب ---------- */
@media (min-width:900px){{
  .wrap{{padding:0 40px 80px;max-width:880px}}
  header{{margin-bottom:64px;padding:26px 0 18px}}
  .brand{{font-size:27px}}
  section{{margin-bottom:76px}}
  .bignum{{font-size:76px}}
  h2{{font-size:29px}}
  .lead{{font-size:19px;max-width:60ch}}
  .cols{{display:grid;grid-template-columns:1.55fr 1fr;gap:64px;align-items:start}}
  .grid2{{display:grid;grid-template-columns:1fr 1fr;gap:0 64px}}
  .tier p,.size .l{{max-width:60ch}}
}}
</style></head>
<body data-lvl="beginner"><div class="wrap">
<script>try{{var v=localStorage.getItem("lvl");if(v==="intermediate"||v==="expert"||v==="beginner")document.body.setAttribute("data-lvl",v)}}catch(e){{}}</script>

<header>
  <div class="brand">رادار البورصة<span>البورصة المصرية بلغة تفهمها · مجاني ومن غير إعلانات</span></div>
  <nav>{nav}<span class="lvl" role="group" aria-label="مستوى الشرح"><button type="button" data-set-lvl="beginner">مبتدئ</button><button type="button" data-set-lvl="intermediate">متوسط</button><button type="button" data-set-lvl="expert">خبير</button></span></nav>
</header>

<!-- ٠ · أول شاشة: تلات أسئلة، ومفيش حاجة بتنافسهم -->
<section id="start">
  <h1 class="pitch">قرارات شراء وبيع على البورصة المصرية، مختومة في سجل مينفعش يتعدل.</h1>
  <p class="sub">كل جلسة بننشر قراراتنا، وكل قرار بيتسجل بتاريخه وسعره ونتيجته — الكسب والخسارة الاتنين.</p>
  <div class="trust">
    <div class="ts"><b class="up">{bd(REC['hits'])}</b><span>قرار قفل بمكسب</span></div>
    <div class="ts"><b class="dn">{bd(LOSSES)}</b><span>قرار قفل بخسارة</span></div>
    <div class="ts"><b>{bd(REC['open'])}</b><span>قرار لسه مفتوح</span></div>
  </div>
  <p class="trustnote">من {bd(REC['issued'])} قرار نشرناهم من {ar_date(REC['from'])} لـ {ar_date(REC['to'])}: {bd(REC['closed'])} اتقفلوا — {bd(REC['hits'])} كسبوا و{bd(LOSSES)} خسروا. بنكتب الاتنين في نفس السطر، ومفيش قرار بنشيله بعد ما ينشر. المستقبل مش مضمون.</p>
  <a class="cta" href="learn.html">ابدأ من هنا: إزاي تشتري أول سهم خطوة بخطوة ←</a>
  <p class="ctanote">{f"{bd(len(LESSONS))} درس قصير، بلا حشو، من فتح الحساب إلى البيع." if LESSONS else "دروس قصيرة بلا حشو."}</p>
</section>

<!-- البحث: تحت أول شاشة -->
<section id="find">
  <form class="find" action="stocks.html" method="get" role="search">
    <label class="k" for="q">دوّر على سهم</label>
    <div class="findrow">
      <input id="q" name="q" type="search" autocomplete="off"
             placeholder="اسم الشركة أو الرمز">
      <button type="submit">دوّر</button>
    </div>
  </form>
  <p class="mut findhint">أو ابدأ من الأسماء اللي نشرنا عليها إشارات: {_watched_links()} · <a href="stocks.html">كل الأسهم</a></p>
</section>

<!-- ١ · أول شاشة: السوق بيعمل إيه النهاردة -->
<section id="today">
  <p class="k">مؤشر EGX30 · جلسة {SESS}</p>
  <div class="qtop">
    <div class="bignum {'dn' if CHG<0 else ('up' if CHG>0 else '')}">{bd(n2(LVL))}</div>
    <div class="qchg {'dn' if CHG<0 else ('up' if CHG>0 else '')}"><span class="ar">{arrow(CHG)}</span> {bd(pct(CHG))}<span class="qnote">عن الجلسة اللي قبلها</span></div>
  </div>
  {IDX_CHART}
  <p class="chartcap">مؤشر EGX30 من {IDX_FROM} لـ {IDX_TO} · {bd(str(IDX_N))} جلسة عندنا · أعلى {bd(n2(IDX_HI))} · أدنى {bd(n2(IDX_LO))} · آخر إغلاق <b>{bd(n2(LVL))}</b></p>
  <p class="lead">{MOOD_CAP} في جلسة {SESS}. الأرقام تحت بتقولك مين طلع ومين نزل في {bd(N)} سهم عندنا سعرهم.</p>
  <div class="breadth">
    <span><span class="ar">▲</span> <b>{bd(UP)}</b> طالع</span>
    <span><span class="ar">▼</span> <b>{bd(DN)}</b> نازل</span>
    <span><span class="ar">＝</span> <b>{bd(FLAT)}</b> ثابت</span>
    <span>من <b>{bd(N)}</b> سهم</span>
  </div>
  <p class="mut" style="margin-top:14px">الأرقام من ملف الأسعار بتاريخ {SESS}. آخر جلسة عندنا {SESS}، والبورصة بتفتح من الأحد للخميس.</p>
</section>

<!-- ٢ · إشارة آخر جلسة: رقم واحد قوي، وتحته البيانات -->
<section id="signal">
  <p class="k">إشارة آخر جلسة عندنا · من سجل الإشارات</p>
  <div class="stockhead">
    <h2>{html.escape(card['title'])}</h2>
    <span class="tk">{html.escape(card['symbol'])} · {SESS}</span>
    <span class="px">{bd(n2(PRICE['price']))} <span class="{'dn' if PRICE['pct']<0 else 'up'}"><span class="ar">{arrow(PRICE['pct'])}</span> {bd(pct(PRICE['pct']))}</span></span>
  </div>

  <div class="tbl">{rows_levels()}</div>
  <div class="dist">{dist_line()}</div>

  <div class="tier simple">
    <p class="t">بسيط</p>
    <p>{link_terms(fix_range(html.escape(BEGIN[1])))}</p>
    <p>{link_terms(fix_range(html.escape(BEGIN[3])))}</p>
    <p>{link_terms(fix_range(html.escape(BEGIN[4])))}</p>
  </div>

  <div class="tier mid">
    <p class="t">متوسط</p>
    {''.join(f'<p>{fix_range(html.escape(x))}</p>' for x in ANALYSIS)}
    <p class="hint">{html.escape(card['record']['line'])}</p>
  </div>

  <div class="tier pro">
    <p class="t">خبير</p>
    {''.join(f'<p>{fix_range(html.escape(x))}</p>' for x in EXPERT)}
    <p class="hint">{html.escape(RECNOTE)}</p>
  </div>

  <div class="size">
    <p class="t">لو هتشيل كام من فلوسك؟</p>
    <p class="l">لو معاك {bd(n0(SZ['capital']))} جنيه وعايز تخسر {bd(str(SZ['riskPct'])+'%')} بالكتير: متتحطش في السهم ده أكتر من <b>{bd(n0(SZ['cost']))} جنيه</b> ({bd(SZ['shares'])} أسهم). ولو نزل للوقف تخسر {bd(n0(SZ['loss']))} جنيه.</p>
    <p class="hint">الحساب: ({bd(n0(SZ['capital']))} × {bd(str(SZ['riskPct'])+'%')}) ÷ ({bd(n2(SZ['entry']))} - {bd(n2(SZ['stop']))}) = {bd(round(SZ['riskEgp']/SZ['perShare'],2))} ← {bd(SZ['shares'])} سهم. الدخول بأعلى سعر في منطقة التجميع، والعمولة مش محسوبة. ده حساب مخاطرة مش توصية.</p>
  </div>
</section>

<!-- ٣ · السجل: رقم واحد قوي -->
<section id="record">
  <div class="cols">
    <div>
      <p class="k">السجل · إشارات الشراء المنشورة</p>
      <h2>إيه اللي حصل للإشارات اللي نشرناها</h2>
      <p class="lead">من {ar_date(REC['from'])} لـ {ar_date(REC['to'])} نشرنا {bd(REC['issued'])} إشارة شراء. {bd(REC['closed'])} منهم قفلوا عند آخر أفقهم (٥ جلسات)، و{bd(REC['open'])} لسه مفتوحين.</p>
      <p class="mut">{html.escape(RECNOTE)}</p>
    </div>
    <div class="recgrid">
      <div>
        <p class="k" style="margin-bottom:2px">من {bd(REC['closed'])} إشارة قفلت · قفلوا فوق سعر الدخول</p>
        <div class="bignum up">{bd(REC['hits'])}</div>
        <p class="mut" style="margin:0">ولا واحدة من الـ{bd(REC['closed'])} لمست هدف أو وقف ({bd(REC['hit_target'])} هدف · {bd(REC['hit_stop'])} وقف). الإشارة بتتقفل بسعر السوق لما أفقها يخلص، مش لما توصل هدف: ٥ جلسات في كل اللي اتنشر لحد دلوقتي، و٢٠ جلسة من جلسة يناير.</p>
      </div>
    </div>
  </div>
</section>

<!-- ٤ · السوق كله: الكثافة هنا -->
<section id="all">
  <p class="k">السوق كله · أكبر {bd(len(_ups))} طالعين وأكبر {bd(len(_dns))} نازلين في الجلسة</p>
  <table>
    <thead><tr><th>السهم</th><th style="text-align:left">آخر سعر</th><th style="text-align:left">التغير</th></tr></thead>
    <tbody>{movers_rows}</tbody>
  </table>
  <p style="margin-top:18px"><a href="stocks.html">كل الأسهم ←</a></p>
  <p class="mut">قايمتنا فيها {bd(STOCKS)} شركة، {bd(NPAGES)} منهم ليهم صفحة، و{bd(N)} عندهم سعر من جلسة {SESS}.</p>
</section>

<!-- ٥ · أخبار: كل خبر بتاريخه، ومش بيتكلم عن جلسة الأرقام -->
<section id="news">
  <p class="k">أخبار السوق · آخر خبر {NEWS_WHEN}{NEWS_LAG}</p>
  <ul class="news">
    {news_rows}
  </ul>
  <p class="mut">الأخبار بتوصل بأوقاتها زي ما نزلت. أرقام السوق فوق من جلسة {SESS}، ولو الجلسة الجديدة نزلت هتتحدث لوحدها.</p>
</section>

<!-- ٦ · تعلّم -->
<section id="learn">
  <p class="k">لو دي أول مرة</p>
  <h2>مش لازم تفهم كل حاجة عشان تبدأ</h2>
  <p class="lead">كل مصطلح في الموقع مشروح في مكانه: افتح صفحة أي سهم وهتلاقي جنب كل رقم تفسيره هو معناه إيه. ولو حبيت تشوف إيه اللي حصل للإشارات اللي فاتت، السجل قدامك بالكامل.</p>
  <div class="links">
    <a href="learn.html">تعلّم من الأول ←</a>
    <a href="record.html">السجل كامل ←</a>
    <a href="stocks.html">قائمة الأسهم ←</a>
  </div>
</section>

<footer>
  رادار البورصة مجاني ومن غير إعلانات. مفيش توصية بشراء أو بيع، والقرار قرارك.<br>
  كل رقم في الصفحة دي من ملفات بيانات الموقع نفسها، والصفحة بتتكلم عن <b>جلسة {SESS}</b> — آخر جلسة عندنا. الأرقام مكتوبة جوه الصفحة وقت البناء، مش بتتحمّل بعد كده.
  {('<p class="lang"><a href="en/index.html" hreflang="en" lang="en">English</a></p>') if EN_READY else ''}
  <p class="lang"><a href="https://t.me/radarelborsa">قناة تليجرام — نفس الأرقام والنتايج بتوصل هناك كمان</a></p>
</footer>
</div><script>document.addEventListener("click",function(e){{var b=e.target.closest&&e.target.closest("[data-set-lvl]");if(!b)return;var v=b.getAttribute("data-set-lvl");document.body.setAttribute("data-lvl",v);try{{localStorage.setItem("lvl",v)}}catch(x){{}}}});</script>
<nav class="tabbar" aria-label="تنقل سريع">
  <a href="stocks.html">الأسهم</a>
  <a href="record.html">السجل</a>
  <a href="learn.html">تعلّم</a>
  <span class="tb-lvl" role="group" aria-label="مستوى الشرح"><button type="button" data-set-lvl="beginner">مبتدئ</button><button type="button" data-set-lvl="intermediate">متوسط</button><button type="button" data-set-lvl="expert">خبير</button></span>
</nav>
</body></html>"""


# ---------- الفحص: الصفحة الرئيسية وصفحة السهم لازم يقولوا نفس الأرقام ----------
# لو اختلفوا، البناء بيفشل. السبب: نفس الإشارة بتظهر في مكانين، وأي اختلاف بينهم
# معناه إن حد من الاتنين بيقول رقم غلط، ومش مستنيين حد يلاحظه بعدين.
_LABEL_MAP = {"منطقة التجميع": "منطقة الدخول", "الهدف الأول": "الهدف الأول",
              "الهدف التاني": "الهدف التاني", "منطقة الوقف": "الوقف"}


def _clean(x):
    return re.sub(r"<[^>]+>", "", x).replace("\u200f", "").strip()


def _norm(v):
    return re.sub(r"\s+", " ", v).replace("–", "-").replace("—", "-").strip()


def _nums(v):
    """أرقام الرقم الواحد أو المدى، عشان المقارنة تبقى على القيمة مش على النص."""
    out = []
    for tok in re.findall(r"-?\d+(?:\.\d+)?", str(v).replace(",", "")):
        try:
            out.append(float(tok))
        except ValueError:
            pass
    return out


def check_agrees_with_stock_page():
    page = os.path.join(ROOT, "stock", f"{card['symbol']}.html")
    if not os.path.exists(page):
        print("تحذير: صفحة السهم مش موجودة، الفحص ماتعملش")
        return
    html_src = open(page, encoding="utf-8").read()
    # مستويات كارت السهم
    stock = {}
    for dt, dd in re.findall(r"<dt>([^<]+)</dt><dd class=\"num\">([^<]*)</dd>", html_src):
        stock[dt.strip()] = _norm(_clean(dd))
    front = {_LABEL_MAP.get(l["label"], l["label"]): _norm(_clean(l["value"])) for l in card["levels"]}
    bad, tolerated = [], []
    for flabel, fval in front.items():
        sval = stock.get(flabel)
        if sval is None:
            continue
        if sval == fval:
            continue
        # فرق قرش واحد مسموح ومكتوب في مخرجات البناء، لأنه تقريب مش خلاف:
        # الرقمين بيتقروا من نفس الإشارة بس بيتقرّبوا في مكانين. أي فرق أكبر
        # من قرش بيفضل يوقف البناء زي ما كان.
        fa = _nums(fval)
        sa = _nums(sval)
        if fa and sa and len(fa) == len(sa) and all(abs(x - y) <= 0.011 for x, y in zip(fa, sa)):
            tolerated.append((flabel, fval, sval))
        else:
            bad.append((flabel, fval, sval))
    for l, f, st in tolerated:
        print(f"فرق قرش مسموح — {l}: الرئيسية {f} · صفحة السهم {st}")
    if bad:
        msg = "الصفحة الرئيسية وصفحة السهم بيقولوا أرقام مختلفة لنفس السهم:\n"
        for l, f, st in bad:
            msg += f"  - {l}: الرئيسية {f} · صفحة السهم {st}\n"
        raise SystemExit(msg)
    if tolerated:
        print("فحص الإشارة: الرئيسية وصفحة", card["symbol"], "متطابقين، مع", len(tolerated), "فرق قرش مسموح")
    else:
        print("فحص الإشارة: الرئيسية وصفحة", card["symbol"], "متطابقين")


def build():
    check_agrees_with_stock_page()
    out = os.path.join(ROOT, "index.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(PAGE)
    print("index.html", len(PAGE.encode()), "bytes |", ASOF, SESS, "up/dn/flat", UP, DN, FLAT,
          "of", N, "| idx", LVL, f"{CHG:+.2f}%", "| stocks", STOCKS)


if __name__ == "__main__":
    build()
