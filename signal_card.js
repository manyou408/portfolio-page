/* signal_card.js — التعريف الواحد لكارت الإشارة.
   المدخل: كارت من signals_public.json (وكمان السجل والجلسة من نفس الملف).
   المخرج: بلوك نصي جاهز، مفيهوش أي HTML ولا تنسيق.
   الصفحة بتحوّل البلوك ده لـ HTML، وقناة تليجرام بتنشر نفس البلوك كنص.
   لو الاتنين بيقروا من هنا، مفيش داعي يتفقوا بالصدفة.

   الاستخدام:
     const block = SignalCard.block(card, {record: file.record, session: file.asof.session_date});
     SignalCard.text(block)   // النص اللي بيتنشر
     // أو في الصفحة: تبني HTML من block.levels / block.distances / block.analysis / block.record
*/
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.SignalCard = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /* أقل من 20 إشارة مقفولة من نفس النوع: مفيش نسبة، بنقول العدد وبس. */
  const MIN_CLOSED = 20;

  function num(v) { const n = parseFloat(v); return isFinite(n) ? n : null; }
  function f2(v) { return Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function signedPct(v) { const n = num(v); return n === null ? null : (n >= 0 ? "+" : "") + n.toFixed(1) + "%"; }
  function ticker(sym) { return String(sym || "").replace(/\.CA$/, ""); }
  /* عربي سليم للأعداد: 1 إشارة واحدة، 2 إشارتين، 3-10 إشارات، 11+ إشارة. */
  function signals(n) {
    if (n === 1) return "إشارة واحدة";
    if (n === 2) return "إشارتين";
    if (n >= 3 && n <= 10) return n + " إشارات";
    return n + " إشارة";
  }
  function span(lo, hi, single) {
    if (lo !== null && hi !== null) return f2(lo) + " – " + f2(hi);
    if (hi !== null) return f2(hi);
    if (lo !== null) return f2(lo);
    return "—";
  }

  /* الجملة البسيطة: السعر الحالي وعلاقته بمنطقة التجميع. بتتحسب من الكارت نفسه. */
  function plainLine(card, price, zlo, zhi) {
    const name = card.name_ar || card.name_en || ticker(card.symbol);
    if (price === null) return null;
    const at = name + " عند " + f2(price) + " جنيه";
    if (zlo !== null && zhi !== null) {
      if (price >= zlo && price <= zhi) return at + "، وده جوه منطقة التجميع (" + span(zlo, zhi) + ").";
      if (price > zhi) {
        const d = ((price / zhi - 1) * 100).toFixed(1);
        return at + "، وده فوق منطقة التجميع بـ " + d + "% — المنطقة اللي بنستنى عندها هي " + span(zlo, zhi) + ".";
      }
      const d = ((1 - price / zlo) * 100).toFixed(1);
      return at + "، وده تحت منطقة التجميع بـ " + d + "% — المنطقة اللي بنستنى عندها هي " + span(zlo, zhi) + ".";
    }
    return at + ".";
  }

  /* سطر السجل: الأعداد بفترتها، والنسبة بس لو عدّت الحد. */
  function recordBlock(rec) {
    if (!rec) return null;
    const issued = num(rec.issued), hit = num(rec.hit_target), stopped = num(rec.hit_stop), open = num(rec.open);
    const from = rec.from ? String(rec.from).slice(0, 10) : null;
    const to = rec.to ? String(rec.to).slice(0, 10) : null;
    if (!from || !to) {
      return { line: "السجل: الملف مش فيه فترة، فمش بنعرض أعداد من غير فترة.", note: null, rate: null };
    }
    const bits = [];
    if (issued !== null) bits.push(signals(issued));
    if (hit !== null) bits.push(hit + " وصلوا الهدف");
    if (stopped !== null) bits.push(stopped + " وقفوا");
    if (open !== null) bits.push(open + " لسه مفتوحة");
    const period = from === to ? from : "من " + from + " لـ " + to;
    const closed = (hit !== null && stopped !== null) ? hit + stopped : null;
    const head = "السجل" + (rec.kind ? " (" + rec.kind + ")" : "") + " " + period + ": " + bits.join(" · ");
    if (closed !== null && closed >= MIN_CLOSED) {
      const rate = ((hit / closed) * 100).toFixed(0) + "% من " + closed + " إشارة مقفولة";
      return { line: head, rate: rate, note: "نسبة الوصول للهدف: " + rate + "." };
    }
    return {
      line: head,
      rate: null,
      note: "العدد لسه صغير (" + (closed !== null ? closed : "0") + " مقفولة) — مش كفاية نحكم عليه، ومفيش نسبة بنحسبها."
    };
  }

  /* البلوك نفسه: مفيش فيه ولا وسم HTML. */
  function block(card, opts) {
    opts = opts || {};
    const c = card || {};
    const price = num(c.price), entry = num(c.entry_price);
    const zlo = num(c.entry_low), zhi = num(c.entry_high);
    const t1 = num(c.target1), t2 = num(c.target2);
    const slo = num(c.stop_low), shi = num(c.stop_high);
    const session = opts.session ? String(opts.session).slice(0, 10) : null;

    const distances = [];
    const p1 = signedPct(c.return1_pct), p2 = signedPct(c.return2_pct), ps = signedPct(c.loss_pct);
    if (p1 !== null) distances.push({ label: "العائد المحتمل — هدف أول (مسافة)", value: p1 });
    if (p2 !== null) distances.push({ label: "هدف تاني", value: p2 });
    if (ps !== null) distances.push({ label: "الخسارة المحتملة — الوقف (مسافة)", value: ps });

    return {
      symbol: ticker(c.symbol),
      title: opts.name || c.name_ar || c.name_en || ticker(c.symbol),
      priceLine: "السعر " + (price !== null ? f2(price) : "—") + (session ? " · " + session : "")
        + (entry !== null ? " · سعر حساب المستويات " + f2(entry) : ""),
      plain: plainLine(c, price, zlo, zhi),
      levels: [
        { key: "zone", label: "منطقة التجميع", value: span(zlo, zhi) },
        { key: "target1", label: "الهدف الأول", value: t1 !== null ? f2(t1) : "—" },
        { key: "target2", label: "الهدف التاني", value: t2 !== null ? f2(t2) : "—" },
        { key: "stop", label: "منطقة الوقف", value: span(slo, shi) }
      ],
      risk: c.trigger || null,
      distances: distances,
      distanceNote: distances.length ? "النسب دي المسافة بين مستويين على الشارت، مش توقع ولا احتمال." : null,
      analysis: c.analysis || null,
      record: recordBlock(opts.record || null)
    };
  }

  /* النص اللي بيتنشر في القناة: نفس البلوك، من غير أي حاجة زيادة. */
  function text(b) {
    const out = [];
    out.push(b.title + " (" + b.symbol + ")");
    out.push(b.priceLine);
    if (b.plain) { out.push(""); out.push(b.plain); }
    out.push("");
    b.levels.forEach(function (l) { out.push(l.label + ": " + l.value); });
    if (b.risk) { out.push(""); out.push("إدارة المخاطرة: " + b.risk); }
    if (b.distances.length) {
      out.push("");
      out.push(b.distances.map(function (d) { return d.label + ": " + d.value; }).join(" · "));
      if (b.distanceNote) out.push(b.distanceNote);
    }
    if (b.analysis) { out.push(""); out.push(b.analysis); }
    if (b.record) { out.push(""); out.push(b.record.line); if (b.record.note) out.push(b.record.note); }
    return out.join("\n");
  }

  return { block: block, text: text, MIN_CLOSED: MIN_CLOSED };
});

/* CLI: أي لغة تقدر تنادي نفس الدالة.
     node signal_card.js signals_public.json        // نص كل الكروت، مفصولة بسطر فاضي
     node signal_card.js signals_public.json COMI   // كارت واحد بس
   عشان القناة والصفحة ما يبقوش نسختين. */
if (typeof require !== "undefined" && typeof module !== "undefined" && require.main === module) {
  const fs = require("fs");
  const SC = module.exports;
  const file = JSON.parse(fs.readFileSync(process.argv[2] || "signals_public.json", "utf8"));
  const only = process.argv[3] ? String(process.argv[3]).toUpperCase() : null;
  const cards = (file.cards || []).filter(function (c) {
    return !only || String(c.symbol || "").toUpperCase().indexOf(only) === 0;
  });
  process.stdout.write(cards.map(function (c) {
    return SC.text(SC.block(c, { record: file.record, session: (file.asof || {}).session_date }));
  }).join("\n\n") + "\n");
}
