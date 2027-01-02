#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""guard.py — حارس سلامة الملفات اللي بتوجع لما ترجع لورا.

الفكرة: الدفع (upload) بياخد نسخة قديمة من الملف ويحطّها فوق الأحدث، والنتيجة
إن درس أو تعديل بيختفي في صمت. الحارس ده بيقارن اللي وصل باللي كان على main
قبله، وبيفشل بصوت عالي لو حاجة رجعت لورا.

اللي بيتفحص:
  track.json / learn.json  — بيفتح، عدد الدروس مابينزلش، وكل درس فيه المفاتيح
                              اللي المولّد محتاجها (درس مقطوع = فشل، مش صفحة نصها فاضي).
  build_pages.py           — بيتصرّف (compile) وعدد الدوال مابينزلش.

بيشتغل من غير أي اعتماديات: بايثون القياسي بس.
"""
import json
import subprocess
import sys

# المفاتيح اللي المولّد بيلفّ عليها. درس ناقص مفتاح = صفحة ناقصة، مش درس.
TRACK_LESSON_KEYS = ("id", "key", "part", "title", "body")
LEARN_LESSON_KEYS = ("id", "steps", "terms", "title")
LEARN_TERM_KEYS = ("id", "ar", "en")


def prev_bytes(path):
    """نسخة الملف من الكوميت اللي قبله. مفيش تاريخ = مفيش مقارنة (أول مرة)."""
    try:
        out = subprocess.run(
            ["git", "show", "HEAD^:" + path],
            capture_output=True, check=False, timeout=30,
        )
        if out.returncode != 0:
            return None
        return out.stdout
    except Exception:
        return None


def load(data, name, problems):
    try:
        return json.loads(data.decode("utf-8"))
    except Exception as exc:
        problems.append("%s مش JSON صالح: %s" % (name, exc))
        return None


def check_lessons(name, cur, prev, keys, problems):
    if not isinstance(cur, dict):
        return
    lessons = cur.get("lessons")
    if not isinstance(lessons, list):
        problems.append("%s مفيهوش قايمة lessons" % name)
        return
    n = len(lessons)
    pn = len((prev or {}).get("lessons") or []) if isinstance(prev, dict) else None
    if pn is not None and n < pn:
        problems.append("%s: عدد الدروس نزل من %d لـ %d — درس ضاع." % (name, pn, n))
    for i, lesson in enumerate(lessons):
        if not isinstance(lesson, dict):
            problems.append("%s: الدرس رقم %d مش كائن." % (name, i + 1))
            continue
        missing = [k for k in keys if k not in lesson]
        if missing:
            label = lesson.get("id") or lesson.get("key") or ("#" + str(i + 1))
            problems.append("%s: الدرس %s ناقصه %s." % (name, label, " و".join(missing)))
        elif isinstance(lesson.get("body", lesson.get("steps")), (list, dict)) and not lesson.get("body", lesson.get("steps")):
            problems.append("%s: الدرس %s جسمه فاضي." % (name, lesson.get("id") or i + 1))
    print("  %s: %d درس (كان %s)" % (name, n, "؟" if pn is None else pn))


def check_terms(name, cur, prev, problems):
    if not isinstance(cur, dict):
        return
    terms = cur.get("terms")
    if terms is None:
        return
    if not isinstance(terms, list):
        problems.append("%s: terms مش قايمة" % name)
        return
    n = len(terms)
    pn = len((prev or {}).get("terms") or []) if isinstance(prev, dict) else None
    if pn is not None and n < pn:
        problems.append("%s: عدد المصطلحات نزل من %d لـ %d." % (name, pn, n))
    for i, term in enumerate(terms):
        if not isinstance(term, dict):
            problems.append("%s: المصطلح رقم %d مش كائن." % (name, i + 1))
            continue
        missing = [k for k in LEARN_TERM_KEYS if k not in term]
        if missing:
            problems.append("%s: المصطلح %s ناقصه %s." % (name, term.get("id") or i + 1, " و".join(missing)))
    print("  %s: %d مصطلح (كان %s)" % (name, n, "؟" if pn is None else pn))


def count_defs(src):
    import ast
    tree = ast.parse(src)
    return sum(1 for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)))


def main():
    problems = []
    print("حارس السلامة:")

    for name in ("track.json", "learn.json"):
        try:
            raw = open(name, "rb").read()
        except OSError:
            problems.append("%s مش موجود." % name)
            continue
        cur = load(raw, name, problems)
        pv = prev_bytes(name)
        prev = load(pv, name + " (السابق)", []) if pv else None
        if cur is not None:
            check_lessons(name, cur, prev, TRACK_LESSON_KEYS if name == "track.json" else LEARN_LESSON_KEYS, problems)
            if name == "learn.json":
                check_terms(name, cur, prev, problems)

    try:
        src = open("build_pages.py", encoding="utf-8").read()
    except OSError:
        problems.append("build_pages.py مش موجود.")
        src = None
    if src is not None:
        try:
            n = count_defs(src)
        except SyntaxError as exc:
            problems.append("build_pages.py مش بيتصرّف: %s (سطر %s)" % (exc.msg, exc.lineno))
            n = None
        if n is not None:
            pv = prev_bytes("build_pages.py")
            pn = None
            if pv:
                try:
                    pn = count_defs(pv.decode("utf-8"))
                except SyntaxError:
                    pn = None
            if pn is not None and n < pn:
                problems.append("build_pages.py: عدد الدوال نزل من %d لـ %d." % (pn, n))
            print("  build_pages.py: %d دالة (كان %s)" % (n, "؟" if pn is None else pn))

    if problems:
        for p in problems:
            print("::error::" + p)
        return 1
    print("الحارس سليم: مفيش حاجة رجعت لورا.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
