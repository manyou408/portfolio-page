# -*- coding: utf-8 -*-
"""حساب حجم المركز — نفس حساب signal_card.js بالحرف.
مفيش نسخة تانية للكلام: النصوص بتيجي من signal_card.js نفسه، واللي هنا حساب بس،
وبيتقاس على الـJS في tests_size.py قبل أي استخدام."""


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


def size_block(card, capital=None, risk_pct=None):
    c = card or {}
    cap = _num(capital)
    risk = _num(risk_pct)
    if cap is None or not cap > 0:
        return {"ok": False, "reason": "no_capital"}
    if risk is None or not risk > 0:
        return {"ok": False, "reason": "no_risk"}
    zhi = _num(c.get("entry_high")); ep = _num(c.get("entry_price")); px = _num(c.get("price"))
    shi = _num(c.get("stop_high")); slo = _num(c.get("stop_low"))
    entry = zhi if zhi is not None else (ep if ep is not None else px)
    stop = shi if shi is not None else slo
    if entry is None or stop is None or not entry > 0 or not stop > 0:
        return {"ok": False, "reason": "no_levels"}
    if not entry > stop:
        return {"ok": False, "reason": "stop_not_below_entry"}
    per_share = entry - stop
    risk_egp = cap * risk / 100.0
    by_risk = int(risk_egp // per_share)          # Math.floor
    by_cash = int(cap // entry)
    capped = by_risk > by_cash
    shares = min(by_risk, by_cash)
    base = {"ok": True, "entry": entry, "stop": stop, "perShare": per_share,
            "riskEgp": risk_egp, "riskPct": risk, "capital": cap,
            "cappedByCash": capped, "sharesByRisk": by_risk}
    if shares < 1:
        base.update({"zero": True, "shares": 0, "cost": 0, "loss": 0})
        return base
    cost = shares * entry
    loss = shares * per_share
    base.update({"zero": False, "shares": shares, "cost": cost, "loss": loss,
                 "costPctOfCapital": cost / cap * 100, "lossPctOfCapital": loss / cap * 100})
    return base
