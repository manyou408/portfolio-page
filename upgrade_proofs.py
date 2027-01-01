#!/usr/bin/env python3
"""ترقية إثباتات الوقت على الصفحة: من pending لـ anchored، من غير إيد بشر.

بيشتغل على ledger/<session>.json.ots: ots upgrade، وبعدها ots info.
لو الإثبات بقى فيه BitcoinBlockHeaderAttestation، بيتكتب في
ledger/<session>.proof.json: state=anchored، block_heights، anchored_at
(وقت أقدم بلوك)، وproof_sha256 الجديد للـ.ots.

اللي مايتغيّرش: الإثبات اللي لسه معلّق سايبه زي ما هو، والإثبات اللي بصمته
مش مطابقة للملف بيتخطّى ويتقال — مفيش ختم بيتكتب على ملف مش هو.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEDGER = ROOT / "ledger"
HEIGHT_RE = re.compile(r"BitcoinBlockHeaderAttestation\((\d+)\)")

NOTE_ANCHORED = (
    "الختم ده اتعمل وقت النشر على الصفحة، وبصمته بتطابق بصمة الملف المنشور. "
    "الإثبات اتثبت في بلوك بيتكوين {heights}، وإثبات الوركفلو منفصل وموجود في الريبو."
)
NOTE_ANCHORED_EN = (
    "Stamped on the page; the .ots sits beside this file and is checked against "
    "the file's digest. The attestation is anchored in Bitcoin block {heights}; "
    "the workflow's own proof for the same bytes is separate."
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ots_info(path: Path) -> str:
    done = subprocess.run(["ots", "info", str(path)], capture_output=True, text=True)
    return (done.stdout or "") + (done.stderr or "")


def ots_upgrade(path: Path) -> bool:
    done = subprocess.run(["ots", "upgrade", str(path)], capture_output=True, text=True)
    out = (done.stdout or "") + (done.stderr or "")
    if done.returncode != 0:
        print(f"  upgrade رجع {done.returncode}: {out.strip().splitlines()[-1:] or ''}")
        return False
    return True


def block_time(height: int):
    """وقت تعدين البلوك من blockstream. لو الخدمة مش متاحة، بنرجع None."""
    try:
        with urllib.request.urlopen(
            f"https://blockstream.info/api/block-height/{height}", timeout=25
        ) as resp:
            block_hash = resp.read().decode().strip()
        with urllib.request.urlopen(
            f"https://blockstream.info/api/block/{block_hash}", timeout=25
        ) as resp:
            payload = json.loads(resp.read())
        stamp = datetime.fromtimestamp(int(payload["timestamp"]), timezone.utc)
        return stamp.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    except Exception as exc:  # noqa: BLE001 — الشبكة مش سبب لوقف الترقية
        print(f"  وقت البلوك {height} مش مقروء: {exc}")
        return None


def base_session(name: str) -> str:
    """الجلسة اللي النسخة بتخصها: 2026-12-29.c1 و 2026-12-29.gap → 2026-12-29."""
    return re.sub(r"\.(c\d+|gap|superseded)$", "", name)


def upgrade(session: str) -> str:
    ledger_path = LEDGER / f"{session}.json"
    proof_path = LEDGER / f"{session}.proof.json"
    ots_path = LEDGER / f"{session}.json.ots"
    if not ledger_path.is_file() or not ots_path.is_file():
        return "skip"
    digest = sha256_file(ledger_path)
    info = ots_info(ots_path)
    if digest not in info:
        print(f"  {session}: بصمة الـ.ots مش مطابقة للملف — مش بنلمسها")
        return "mismatch"
    ots_upgrade(ots_path)
    info = ots_info(ots_path)
    heights = sorted({int(h) for h in HEIGHT_RE.findall(info)})
    if not heights:
        return "pending"
    proof_digest = sha256_file(ots_path)
    doc = {}
    if proof_path.is_file():
        try:
            doc = json.loads(proof_path.read_text(encoding="utf-8"))
        except ValueError:
            doc = {}
    if (doc.get("state") == "anchored"
            and doc.get("block_heights") == heights
            and doc.get("proof_sha256") == proof_digest):
        return "unchanged"
    anchored_at = doc.get("anchored_at") or block_time(heights[0])
    text_heights = (
        " و".join(str(h) for h in heights) if len(heights) > 1 else str(heights[0])
    )
    # الدمج مش إعادة كتابة: كل مفتاح موجود في الملف بيفضل زي ما هو، وبنغيّر
    # بس اللي الترقية بتغيّره. session و correction_of و correction_reason
    # و stamper و stamped_at مابنلمسهمش — نسخة التصحيح بتفضل تقول إنها تصحيح
    # وأنها لمين، والإثبات مابيوّرش حقول حد.
    out = dict(doc)
    out.setdefault("session", base_session(session))
    out["state"] = "anchored"
    out["block_heights"] = heights
    out["file_sha256"] = digest
    out["proof_sha256"] = proof_digest
    out["anchored_at"] = anchored_at
    out["note"] = NOTE_ANCHORED.format(heights=text_heights)
    if "note_en" in doc:
        out["note_en"] = NOTE_ANCHORED_EN.format(heights=", ".join(str(h) for h in heights))
    proof_path.write_text(
        json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(f"  {session}: anchored في {heights}")
    return "anchored"


def main() -> int:
    sessions = sorted(
        path.name[: -len(".json.ots")]
        for path in LEDGER.glob("*.json.ots")
        if not path.name.endswith(".bak")
    )
    # ots upgrade بيعمل .bak جنب الملف؛ لو الـ.bak موجود من مرة فاتت
    # الترقية بتفشل ("Could not backup timestamp")، فبنشيله الأول.
    for stale in LEDGER.glob("*.ots.bak"):
        stale.unlink()
        print(f"  شيلت {stale.name}")
    counts = {"anchored": 0, "pending": 0, "unchanged": 0, "skip": 0, "mismatch": 0}
    for session in sessions:
        print(f"{session}:")
        try:
            counts[upgrade(session)] += 1
        except Exception as exc:  # noqa: BLE001 — جلسة واحدة مش توقف الباقي
            print(f"  {session}: خطأ — {exc}")
    print(
        "الخلاصة: "
        + " · ".join(f"{key} {value}" for key, value in counts.items() if value)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
