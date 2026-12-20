#!/usr/bin/env python3
"""صورة المشاركة اليومية: كارت الإشارة كصورة جاهزة للفوروارد.

الكلام كله جاي من signal_card.js — نفس البلوك اللي الصفحة والقناة بيستخدموه.
السكربت ده بيرسم بس، ومابيكتبش ولا كلمة من عنده.

    python3 build_card_image.py                       # كارت النهاردة → card_<session>.png
    python3 build_card_image.py --symbol COMI
    python3 build_card_image.py --out card/2026-12-17.png --also-latest
"""
import argparse
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
BG = "#0b0f14"
PANEL = "#121a23"
BORDER = "#22303d"
INK = "#f2f6fa"
SOFT = "#c9d6e2"
MUTED = "#8fa3b8"
ACCENT = "#4c9aff"
GREEN = "#37d07f"
MARGIN = 72

# خط واحد بيغطي العربي واللاتيني والأرقام والعلامات كلها.
HERE = os.path.dirname(os.path.abspath(__file__))
REG = os.path.join(HERE, "fonts", "IBMPlexSansArabic-Regular.ttf")
BOLD = os.path.join(HERE, "fonts", "IBMPlexSansArabic-Bold.ttf")
if not os.path.exists(REG):  # احتياطي لو الخط مش موجود
    REG = "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"
    BOLD = "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"
SITE = "manyou408.github.io/portfolio-page"

# الخط اللي بنستخدمه بيغطي العربي واللاتيني والعلامات، فمفيش أي استبدال.
SUBS = {}


def fit(text):
    for a, b in SUBS.items():
        text = str(text).replace(a, b)
    return text


_cache = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(BOLD if bold else REG, size)
    return _cache[key]


def measure(d, text, f, rtl=True):
    return d.textlength(fit(text), font=f, direction="rtl" if rtl else "ltr", language="ar")


def wrap(d, text, f, maxw, rtl=True):
    words = fit(text).split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if measure(d, trial, f, rtl) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def put(d, text, f, color, y, rtl=True, align="right", maxw=None, lh=None):
    maxw = maxw or (W - 2 * MARGIN)
    lh = lh or int(f.size * 1.5)
    for line in wrap(d, text, f, maxw, rtl):
        w = measure(d, line, f, rtl)
        x = (W - MARGIN - w) if align == "right" else (MARGIN if align == "left" else (W - w) / 2)
        d.text((x, y), line, font=f, fill=color, direction="rtl" if rtl else "ltr", language="ar")
        y += lh
    return y


AR = re.compile(r"[\u0600-\u06FF]")


def put_mixed(d, text, f, color, y, maxw=None, lh=None, align="right"):
    """سطر فيه عربي وأرقام: الكلمة العربية بتترسم RTL، والرقم/اللاتيني LTR،
    والترتيب من اليمين للشمال زي القراءة. من غير ده الرقم بيلخبط جنب العلامات."""
    maxw = maxw or (W - 2 * MARGIN)
    lh = lh or int(f.size * 1.5)
    space = measure(d, " ", f)
    tokens = fit(text).split()
    lines, cur, curw = [], [], 0
    for t in tokens:
        w = measure(d, t, f, bool(AR.search(t)))
        add = w if not cur else w + space
        if cur and curw + add > maxw:
            lines.append(cur)
            cur, curw = [t], w
        else:
            cur.append(t)
            curw += add
    if cur:
        lines.append(cur)
    for line in lines:
        total = sum(measure(d, t, f, bool(AR.search(t))) for t in line) + space * (len(line) - 1)
        if align == "right":
            # من اليمين للشمال: أول كلمة على اليمين، والباقي بيتزحف شمال.
            x = W - MARGIN
            for t in line:
                rtl = bool(AR.search(t))
                w = measure(d, t, f, rtl)
                x -= w
                d.text((x, y), t, font=f, fill=color, direction="rtl" if rtl else "ltr", language="ar")
                x -= space
        else:
            x = MARGIN if align == "left" else (W - total) / 2
            for t in line:
                rtl = bool(AR.search(t))
                w = measure(d, t, f, rtl)
                d.text((x, y), t, font=f, fill=color, direction="rtl" if rtl else "ltr", language="ar")
                x += w + space
        y += lh
    return y


def layout(d, b, session, s):
    """يرسم البلوك بمقياس s ويرجّع آخر y. نفس الدالة بتتقاس بيها الأول قبل الرسم."""
    y = int(56 * s)
    put(d, "رادار البورصة", font(int(38 * s), True), INK, y, lh=int(52 * s))
    put(d, "EGX · " + session, font(int(26 * s)), MUTED, y + int(6 * s), rtl=False, align="left", lh=int(40 * s))
    y += int(78 * s)
    d.line([(MARGIN, y), (W - MARGIN, y)], fill=BORDER, width=2)
    y += int(34 * s)

    if b.get("kind"):
        f_kind = font(int(30 * s), True)
        kw = measure(d, b["kind"], f_kind)
        d.rounded_rectangle((W - MARGIN - kw - int(44 * s), y, W - MARGIN, y + int(62 * s)),
                            radius=int(31 * s), fill="#0f2f22", outline="#1d6b46", width=2)
        d.text((W - MARGIN - kw - int(22 * s), y + int(12 * s)), fit(b["kind"]), font=f_kind, fill=GREEN,
               direction="rtl", language="ar")
        y += int(88 * s)

    y = put(d, b["title"], font(int(54 * s), True), INK, y, lh=int(72 * s))
    y = put_mixed(d, b["priceLine"], font(int(28 * s)), MUTED, y + int(4 * s), lh=int(44 * s))
    y = put_mixed(d, b.get("plain") or "", font(int(33 * s)), SOFT, y + int(10 * s), lh=int(54 * s))

    y += int(22 * s)
    row_h = int(84 * s)
    pad = int(18 * s)
    panel_h = row_h * len(b["levels"]) + pad * 2
    d.rounded_rectangle((MARGIN, y, W - MARGIN, y + panel_h), radius=int(24 * s), fill=PANEL, outline=BORDER, width=2)
    yy = y + pad
    f_lab, f_val = font(int(31 * s)), font(int(44 * s), True)
    for i, lv in enumerate(b["levels"]):
        d.text((W - MARGIN - int(26 * s) - measure(d, lv["label"], f_lab), yy + int(12 * s)), fit(lv["label"]),
               font=f_lab, fill=MUTED, direction="rtl", language="ar")
        d.text((MARGIN + int(26 * s), yy + int(2 * s)), fit(lv["value"]), font=f_val, fill=INK,
               direction="ltr", language="ar")
        yy += row_h
        if i < len(b["levels"]) - 1:
            d.line([(MARGIN + int(20 * s), yy - int(10 * s)), (W - MARGIN - int(20 * s), yy - int(10 * s))],
                   fill=BORDER, width=1)
    y += panel_h + int(22 * s)

    f_dist, f_distv, f_note = font(int(28 * s)), font(int(30 * s), True), font(int(23 * s))
    for dist in b.get("distances", []):
        lh = int(44 * s)
        d.text((W - MARGIN - measure(d, dist["label"] + ":", f_dist), y + int(4 * s)), fit(dist["label"] + ":"),
               font=f_dist, fill=MUTED, direction="rtl", language="ar")
        d.text((MARGIN, y), fit(dist["value"]), font=f_distv, fill=SOFT, direction="ltr", language="ar")
        y += lh
    if b.get("distanceNote"):
        y = put_mixed(d, b["distanceNote"], f_note, MUTED, y + int(2 * s), lh=int(38 * s))

    if b.get("record"):
        y += int(10 * s)
        d.line([(MARGIN, y), (W - MARGIN, y)], fill=BORDER, width=2)
        y += int(18 * s)
        y = put_mixed(d, b["record"]["line"], font(int(27 * s)), SOFT, y, lh=int(42 * s))
        if b["record"].get("note"):
            y = put_mixed(d, b["record"]["note"], f_note, MUTED, y + int(2 * s), lh=int(38 * s))
    return y


def build(b, session, out_path):
    # بنقيس الأول على مسودة، ونصغّر لحد ما الكارت يدخل فوق التذييل.
    probe = ImageDraw.Draw(Image.new("RGB", (W, H), BG))
    s = 1.0
    for _ in range(14):
        if layout(probe, b, session, s) <= H - 190:
            break
        s *= 0.95

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    layout(d, b, session, s)

    fy = H - 148
    d.line([(MARGIN, fy - 26), (W - MARGIN, fy - 26)], fill=BORDER, width=2)
    put(d, SITE, font(32, True), ACCENT, fy, rtl=False, align="center", lh=44)
    put(d, "مفيش وعود ولا نتائج مضمونة · الأرقام من ملف الإشارات المنشور · الصفحة دي مش توصية",
        font(22), MUTED, fy + 48, align="center", lh=36)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    return out_path, s


def block_for(symbol):
    here = os.path.dirname(os.path.abspath(__file__))
    out = subprocess.run(
        ["node", os.path.join(here, "signal_card.js"), os.path.join(here, "signals_public.json"), "--json"],
        capture_output=True, text=True, cwd=here,
    )
    if out.returncode != 0:
        sys.exit("signal_card.js failed: " + out.stderr.strip())
    blocks = json.loads(out.stdout)
    if not blocks:
        sys.exit("مفيش إشارات في الملف.")
    if symbol:
        for blk in blocks:
            if blk["symbol"].upper() == symbol.upper():
                return blk
        sys.exit("مفيش إشارة للرمز " + symbol)
    return blocks[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--session", default=None)
    ap.add_argument("--also-latest", action="store_true")
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    b = block_for(a.symbol)
    session = a.session
    if not session:
        with open(os.path.join(here, "signals_public.json"), encoding="utf-8") as fh:
            session = (json.load(fh).get("asof") or {}).get("session_date") or ""
    out = a.out or os.path.join(here, "card_" + (session or "latest") + ".png")
    path, s = build(b, session, out)
    print(path, "scale=%.2f" % s)
    if a.also_latest:
        latest = os.path.join(here, "card_latest.png")
        os.makedirs(os.path.dirname(latest), exist_ok=True)
        Image.open(path).save(latest, "PNG", optimize=True)
        print(latest)


if __name__ == "__main__":
    main()
