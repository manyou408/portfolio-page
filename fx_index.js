/* fx_index.js — EGX30 بالجنيه وبالدولار، من ملف السجل المختوم.
   الملف ده بيقرا وبس: مفيش نداء شبكة، ومفيش رقم بيتولّد من غيره.

   العقد اللي بيتقرا (كله جوه ملف السجل، ومفيش حقل مطلوب غير egp):
     led.index = { egp, egp_date, usd?, start? }
       egp        مستوى المؤشر بالإغلاق بالجنيه
       egp_date   تاريخ الجلسة اللي المستوى ده بتاعها (بديله led.session)
       start      اختياري: {date, egp, usd} — نقطة البداية اللي الاتنين بيتقاسوا منها
     led.fx    = { pair:"USD/EGP", rate, as_of, source }   (أو led.index.fx)

   القواعد:
   - مفيش fx، أو الزوج مش USD/EGP، أو السعر قديم على الجلسة بأكتر من ٥ أيام:
     سطر الدولار بيتشال. مش بنمدّد سعر قديم على جلسة تانية.
   - سطر الفرق (جنيه مقابل دولار) بيظهر بس لما نقطة البداية تكون واحدة للاتنين،
     عشان المقارنة تبقى من نفس التاريخ مش من تاريخين.
   - السعر بالدولار بيتحسب هنا: egp / rate، والاتنين بتاريخهم ظاهرين.
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.FxIndex = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MAX_RATE_AGE_DAYS = 5;

  function num(v) { var n = parseFloat(v); return isFinite(n) ? n : null; }
  function day(v) {
    var s = String(v || "").slice(0, 10);
    return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : null;
  }
  function dayGap(a, b) {
    var x = Date.parse(a + "T00:00:00Z"), y = Date.parse(b + "T00:00:00Z");
    if (!isFinite(x) || !isFinite(y)) return null;
    return Math.round(Math.abs(y - x) / 86400000);
  }
  function pct(from, to) {
    if (!from || !to || from <= 0) return null;
    return (to / from - 1) * 100;
  }

  /* سعر الدولار: من led.fx أو led.index.fx، بشرط إنه يخص الجلسة دي فعلاً. */
  function rateOf(led, session) {
    var idx = (led && led.index) || {};
    var fx = (led && led.fx) || idx.fx || null;
    if (!fx) return null;
    var pair = fx.pair ? String(fx.pair).toUpperCase().replace(/\s+/g, "") : null;
    if (pair && pair !== "USD/EGP") return null;
    var rate = num(fx.rate);
    if (rate === null || rate <= 1 || rate > 1000) return null;
    var asOf = day(fx.as_of);
    if (!asOf) return null;                       /* سعر من غير تاريخ = مش بنستخدمه */
    if (session) {
      var gap = dayGap(session, asOf);
      if (gap !== null && gap > MAX_RATE_AGE_DAYS) return null;   /* قديم على الجلسة */
    }
    return { rate: rate, asOf: asOf, source: fx.source ? String(fx.source) : null };
  }

  function card(led) {
    var idx = (led && led.index) || null;
    if (!idx) return null;
    var egp = num(idx.egp);
    if (egp === null || egp <= 0) return null;
    var session = day(idx.egp_date) || day(led.session);
    var rate = rateOf(led, session);
    var usd = rate ? egp / rate.rate : null;

    var start = null;
    var st = idx.start || null;
    if (st) {
      var sd = day(st.date), segp = num(st.egp), susd = num(st.usd);
      /* البداية تتحسب من نفس التاريخ للاتنين، ولو الدولار مش متاح بنشيل الفرق. */
      if (sd && segp !== null && segp > 0) {
        var segpPct = pct(segp, egp);
        var susdPct = (susd !== null && usd !== null) ? pct(susd, usd) : null;
        start = {
          date: sd,
          egp: segp,
          usd: susd,
          egpPct: segpPct,
          usdPct: susdPct,
          gapPct: (segpPct !== null && susdPct !== null) ? (susdPct - segpPct) : null
        };
      }
    }

    return {
      session: session,
      egp: egp,
      usd: usd,
      rate: rate ? rate.rate : null,
      rateDate: rate ? rate.asOf : null,
      source: rate ? rate.source : null,
      start: start
    };
  }

  return { card: card, MAX_RATE_AGE_DAYS: MAX_RATE_AGE_DAYS };
});
