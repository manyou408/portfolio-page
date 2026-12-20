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
  /* تاريخ النهاردة في القاهرة — الأساس اللي بنقارن بيه تاريخ الجلسة قبل ما نكتب أي كلمة زمن. */
  function cairoToday() {
    try {
      return new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    } catch (e) { return new Date().toISOString().slice(0, 10); }
  }
  /* تاريخ الجلسة بالكلام: الخميس ١٧ ديسمبر — من غير فاصلة جوّه التاريخ. */
  function sessionInWords(iso) {
    try {
      const p = String(iso).split("-").map(Number);
      const dt = new Date(Date.UTC(p[0], p[1] - 1, p[2]));
      const parts = new Intl.DateTimeFormat("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).formatToParts(dt);
      const get = function (t) { const x = parts.filter(function (q) { return q.type === t; })[0]; return x ? x.value : ""; };
      const out = [get("weekday"), get("day"), get("month")].filter(Boolean).join(" ");
      return out || String(iso);
    } catch (e) { return String(iso); }
  }
  /* الكلمة الزمنية: النهاردة بس لو الجلسة هي النهاردة فعلاً. غير كده بنسمّي الجلسة بتاريخها. */
  function dayWord(sessionDate, today) {
    if (!sessionDate) return null;
    if (sessionDate === today) return "النهاردة";
    return "في جلسة " + sessionInWords(sessionDate);
  }
  /* عربي سليم للأعداد: 1 إشارة واحدة، 2 إشارتين، 3-10 إشارات، 11+ إشارة. */
  function signals(n) {
    if (n === 1) return "إشارة واحدة";
    if (n === 2) return "إشارتين";
    if (n >= 3 && n <= 10) return n + " إشارات";
    return n + " إشارة";
  }
  /* نوع الإشارة كوصف، مش أمر: BUY تبقى "فرصة شراء". */
  function kindLabel(kind) {
    const k = String(kind || "").toUpperCase();
    if (k === "BUY") return "فرصة شراء";
    if (k === "SELL") return "فرصة بيع";
    return null;
  }
  function span(lo, hi, single) {
    if (lo !== null && hi !== null) return f2(lo) + " – " + f2(hi);
    if (hi !== null) return f2(hi);
    if (lo !== null) return f2(lo);
    return "—";
  }

  /* الاسم: نفس اللي الصفحة بتعرضه — names.json الأول، وبعده الإنجليزي، وبعده الرمز. */
  function labelOf(card, names) {
    const rec = names && names[String(card.symbol || "")];
    if (rec && (rec.ar_verified || rec.verified) && rec.ar) return rec.ar;
    if (rec && rec.en) return rec.en;
    return card.name_ar || card.name_en || ticker(card.symbol);
  }

  /* سطر اليوم: نفس سطر الصفحة بالحرف، من صف market.json. لو مفيش صف، بنرجع لوصف المستوى.
     الكلمة الزمنية بتتحدد من تاريخ الصف نفسه: لو مش تاريخ النهاردة، بنقول اسم الجلسة بتاريخها.
     الكارت عمره ما بيدّعي يوم مش بتاعه. */
  function moveLine(row, sessionDate, today) {
    if (!row) return null;
    const pv = num(row.pct);
    const p = Math.abs(pv === null ? 0 : pv).toFixed(2);
    const dir = pv > 0 ? "طلع" : (pv < 0 ? "نزل" : "قفل زي ما هو");
    const rowDate = row.date ? String(row.date).slice(0, 10) : (sessionDate || null);
    const word = dayWord(rowDate, today || cairoToday());
    return dir + " " + p + "% " + (word ? word + "، " : "") + "من " + f2(num(row.prev) || 0) + " لـ " + f2(num(row.price) || 0) + " جنيه · "
      + Number(row.volume || 0).toLocaleString("en-US") + " سهم اتداولوا.";
  }

  /* الجملة البسيطة لو مفيش صف في market.json. */
  function plainLine(card, price, zlo, zhi, name) {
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

  /* ترتيب الإشارة: من مصفوفة signals في نفس الملف، مربوط بالرمز.
     النتيجة (score) 0-100 وترتيبها في الجلسة (rank)، والاتنين null لما مفيش.
     لو أي واحد null، أو الرمز مش موجود في signals، مفيش سطر ترتيب خالص — ولا رقم مخترع ولا شرطة. */
  function normSym(s) { return String(s || "").toUpperCase().replace(/\.CA$/, ""); }
  function rankLine(card, signals) {
    const c = card || {};
    if (!Array.isArray(signals) || !signals.length) return null;
    const want = normSym(c.symbol);
    const hit = signals.filter(function (x) { return x && normSym(x.symbol) === want; })[0] || null;
    if (!hit) return null;
    const rank = num(hit.rank), score = num(hit.score);
    if (rank === null || score === null) return null;
    /* M = عدد إشارات الجلسة اللي ليها نتيجة، مش عدد الكروت — الكروت أول الترتيب بس. */
    const scored = signals.filter(function (x) { return x && num(x.score) !== null; }).length;
    if (!scored) return null;
    return "ترتيب الإشارة: " + rank + " من " + scored;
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

    const kind = kindLabel(opts.record && opts.record.kind);
    const distances = [];
    const p1 = signedPct(c.return1_pct), p2 = signedPct(c.return2_pct), ps = signedPct(c.loss_pct);
    if (p1 !== null) distances.push({ label: "العائد المحتمل — هدف أول (مسافة)", value: p1 });
    if (p2 !== null) distances.push({ label: "هدف تاني", value: p2 });
    if (ps !== null) distances.push({ label: "الخسارة المحتملة — الوقف (مسافة)", value: ps });

    return {
      symbol: ticker(c.symbol),
      title: opts.name || labelOf(c, opts.names),
      priceLine: "السعر " + (price !== null ? f2(price) : "—") + (session ? " · " + session : "")
        + (entry !== null ? " · سعر حساب المستويات " + f2(entry) : ""),
      kind: kind,
      rank: rankLine(c, opts.signals),
      plain: (function () {
        const line = moveLine(opts.row, session, cairoToday()) || plainLine(c, price, zlo, zhi, opts.name || labelOf(c, opts.names));
        return line ? ((kind ? kind + " — " : "") + line) : null;
      })(),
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
    out.push(b.title + " · " + b.symbol);
    if (b.rank) out.push(b.rank);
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

  /* سطر واحد للإشارات اللي مش الكارت الرئيسي: الاسم، السعر، الهدف الأول، منطقة الوقف. مفيش كلام تاني. */
  function compact(b) {
    const t1 = (b.levels.filter(function (l) { return l.key === "target1"; })[0] || {}).value || "—";
    const stop = (b.levels.filter(function (l) { return l.key === "stop"; })[0] || {}).value || "—";
    const price = String(b.priceLine || "").replace(/^السعر\s*/, "").split(" · ")[0];
    return b.title + " · " + price + " · هدف أول " + t1 + " · وقف " + stop;
  }

  return { block: block, text: text, compact: compact, MIN_CLOSED: MIN_CLOSED, cairoToday: cairoToday, dayWord: dayWord, sessionInWords: sessionInWords };
});

/* CLI: أي لغة تقدر تنادي نفس الدالة.
     node signal_card.js signals_public.json               // نص كل الكروت، مفصولة بسطر فاضي
     node signal_card.js signals_public.json COMI          // كارت واحد بس
     node signal_card.js signals_public.json --compact     // سطر لكل إشارة
     node signal_card.js signals_public.json --compact --skip-lead   // من غير الكارت الرئيسي
     node signal_card.js signals_public.json --json        // نفس البلوك بصيغة JSON (لمولّد الصور)
   عشان القناة والصفحة ما يبقوش نسختين. */
if (typeof require !== "undefined" && typeof module !== "undefined" && require.main === module) {
  const fs = require("fs");
  const SC = module.exports;
  const path = require("path");
  const src = process.argv[2] || "signals_public.json";
  const base = path.dirname(path.resolve(src));
  const file = JSON.parse(fs.readFileSync(src, "utf8"));
  const args = process.argv.slice(3);
  const compactMode = args.indexOf("--compact") >= 0;
  const skipLead = args.indexOf("--skip-lead") >= 0;
  const onlyArg = args.filter(function (a) { return a.indexOf("--") !== 0; })[0] || null;
  const only = onlyArg ? String(onlyArg).toUpperCase() : null;
  /* names.json و market.json جنب ملف الإشارات، أو من الموقع لو مش موجودين.
     لازم الاتنين عشان الاسم وسطر اليوم يبقوا نفس اللي على الصفحة بالحرف. */
  const SITE = "https://manyou408.github.io/portfolio-page/";
  const local = function (f) {
    const p = path.join(base, f);
    return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, "utf8")) : null;
  };
  const remote = function (f) {
    return fetch(SITE + f + "?t=" + Date.now()).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  };
  const cards = (file.cards || []).filter(function (c) {
    return !only || String(c.symbol || "").toUpperCase().indexOf(only) === 0;
  });
  (async function () {
    const namesDoc = local("names.json") || await remote("names.json");
    const market = local("market.json") || await remote("market.json");
    const names = (namesDoc && namesDoc.names) || null;
    const rows = (market && market.rows) || [];
    const blocks = cards.map(function (c) {
      const row = rows.filter(function (r) { return String(r.symbol) === String(c.symbol); })[0] || null;
      return SC.block(c, { record: file.record, session: (file.asof || {}).session_date, names: names, row: row, signals: file.signals || [] });
    });
    if (args.indexOf("--json") >= 0) {
      /* نفس البلوك، بصيغة يقراها أي مولّد صور أو تقرير. */
      process.stdout.write(JSON.stringify(blocks, null, 1) + "\n");
      return;
    }
    if (compactMode) {
      /* سطر لكل إشارة، وتحته عنوان واحد بدل ما نكرر نوع الإشارة على كل سطر.
         --skip-lead بيشيل أول واحدة، لأنها اللي بتتنشر كارت كامل. */
      const lines = (skipLead ? blocks.slice(1) : blocks).map(SC.compact);
      const w = SC.dayWord((file.asof || {}).session_date ? String(file.asof.session_date).slice(0, 10) : null, SC.cairoToday());
      const head = lines.length ? ("باقي الفرص " + (w || "") + ":\n\n") : "";
      process.stdout.write(head + lines.join("\n") + (lines.length ? "\n" : ""));
      return;
    }
    process.stdout.write(blocks.map(SC.text).join("\n\n") + "\n");
  })();
}
