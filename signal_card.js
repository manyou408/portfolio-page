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

  /* سجل الكلام: الموقع بالعربي الفصيح، والقناة بالمصري. الحاجة الواحدة ليها كلمتين،
     مش ترجمة وقت البناء. الافتراضي هو كلام القناة زي ما هو بالحرف. */
  const SITE = (typeof process !== "undefined" && process.argv ? process.argv.indexOf("--site") !== -1 : false);
  const W = SITE
    ? {
      wins: "فوق سعر الدخول",
      rate: "نسبة الإشارات المقفولة اللي قفلت فوق سعر الدخول: ",
      /* القفلات اللي كلها بأفق الجلسات: بنقول اللي حصل بدل ما نعرض صفرين. */
      horizonClause: function (n) { return "كلها قفلت بأفق " + n + " جلسات، ولم يمس أي منها الهدف أو الوقف"; }
    }
    : {
      wins: "في المكسب",
      rate: "نسبة الإشارات المقفولة اللي كسبت: ",
      horizonClause: function (n) { return "كلهم قفلوا بأفق " + n + " جلسات، ولا واحد لمس الهدف ولا الوقف"; }
    };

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
    /* القفلة مش نوعين بس: الإشارة اللي بتعدّي أفقها من غير ما تلمس الهدف أو الوقف بتتقفل
       على إغلاق الجلسة الخامسة. من غير العدّادين دول السطر بيقول "٠ مقفولة" والسجل بيقول ٥. */
    const closedCount = num(rec.closed), hitsCount = num(rec.hits);
    const from = rec.from ? String(rec.from).slice(0, 10) : null;
    const to = rec.to ? String(rec.to).slice(0, 10) : null;
    if (!from || !to) {
      return { line: "السجل: الملف مش فيه فترة، فمش بنعرض أعداد من غير فترة.", note: null, rate: null };
    }
    const bits = [];
    if (issued !== null) bits.push(signals(issued));
    const noneAtLevels = hit === 0 && stopped === 0;
    if (closedCount !== null && closedCount > 0 && noneAtLevels) {
      /* اللي بيقفل من غير هدف ولا وقف لازم السطر نفسه يقول إزاي، مش سطر تحته:
         القارئ مش المفروض يسأل "إزاي ٥ كسبوا من غير هدف؟". */
      const wins = hitsCount === null ? "" : (hitsCount === closedCount
        ? "، وكلها " + W.wins + ""
        : "، منها " + hitsCount + " " + W.wins);
      bits.push(closedCount + " قفلت عند آخر أفقها (٥ جلسات)" + wins + " — ولا واحدة منهم لمست هدف أو وقف");
    } else {
      if (closedCount !== null) bits.push(closedCount + " قفلت" + (hitsCount !== null ? " (" + hitsCount + " " + W.wins + ")" : ""));
      if (hit !== null) bits.push(hit + " وصلوا الهدف");
      if (stopped !== null) bits.push(stopped + " وقفوا");
    }
    if (open !== null) bits.push(open + " لسه مفتوحة");
    const period = from === to ? from : "من " + from + " لـ " + to;
    const closed = closedCount !== null ? closedCount : ((hit !== null && stopped !== null) ? hit + stopped : null);
    const head = "السجل" + (rec.kind ? " (" + rec.kind + ")" : "") + " " + period + ": " + bits.join(" · ");
    if (closed !== null && closed >= MIN_CLOSED) {
      const wins = hitsCount !== null ? hitsCount : hit;
      const pct = ((wins / closed) * 100).toFixed(0) + "%";
      /* الموقع: النسبة والعلامة في عزل LRI/PDI، وإلا العلامة تطلع على الشمال في سطر عربي.
         القناة: من غير العزل، النص زي ما هو بالحرف. */
      const pctOut = SITE ? "\u2066" + pct + "\u2069" : pct;
      const rate = pctOut + " من " + closed + " إشارة مقفولة";
      return {
        line: head, rate: rate,
        note: (hitsCount !== null ? W.rate : "نسبة الوصول للهدف: ") + rate + "."
      };
    }
    return {
      line: head,
      rate: null,
      note: "العدد لسه صغير (" + (closed !== null ? closed : "0") + " مقفولة) — مش كفاية نحكم عليه، ومفيش نسبة بنحسبها."
        + (closedCount !== null ? " الإشارة اللي مابتلمسش الهدف ولا الوقف بتتقفل على إغلاق أفقها (٥ جلسات)." : "")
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
    /* M = عدد إشارات الجلسة نفسها اللي ليها نتيجة، مش كل الإشارات المفتوحة.
       الجلسة بتتاخد من الكارت نفسه، عشان الرقم يبقى عن الجلسة اللي بيتكلم عنها. */
    const day = function (x) { return String((x && (x.issue_date || x.issued || x.date || x.session_date)) || "").slice(0, 10); };
    const cardDay = day(c);
    const scored = signals.filter(function (x) {
      return x && num(x.score) !== null && (!cardDay || day(x) === cardDay);
    }).length;
    if (!scored) return null;
    return "ترتيب الإشارة: " + rank + " من " + scored;
  }

  /* تاريخ الكارت: الكارت هو اللي بيقول جلسته، وبعده تاريخ الإصدار، وبعده جلسة الملف.
     مفيش قراءة من مصفوفة signals لتاريخ أو سعر — دي حقيقة الجلسة كلها، مش حقيقة الكارت. */
  function cardSession(c, opts) {
    const raw = c.session_date || c.date || c.issue_date || c.issued || (opts && opts.session) || null;
    return raw ? String(raw).slice(0, 10) : null;
  }
  /* صف السوق بيتقبل بس لو تاريخه نفس تاريخ الكارت. غير كده بيفضّل بره،
     عشان الكارت مايجيبش جملة من جلسة تانية. */
  function rowForCard(row, session) {
    if (!row) return null;
    const d = row.date ? String(row.date).slice(0, 10) : null;
    if (session && d && d !== session) return null;
    return row;
  }
  /* نسبة المسافة من سعر الكارت نفسه لمستوى معيّن. */
  function pctFrom(price, level) {
    if (price === null || level === null || price <= 0) return null;
    return (level / price - 1) * 100;
  }
  /* جملة الكارت لما مفيش حركة يوم معروفة: بتسمّي الجلسة وسعرها، ومابتخترعش حركة. */
  function cardSessionLine(c, price, session, today) {
    if (price === null) return null;
    const w = session ? dayWord(session, today || cairoToday()) : null;
    return "قفل عند " + f2(price) + " جنيه" + (w ? " " + w : "") + ".";
  }

  /* البلوك نفسه: مفيش فيه ولا وسم HTML. */
  function block(card, opts) {
    opts = opts || {};
    const c = card || {};
    const price = num(c.price), entry = num(c.entry_price);
    const zlo = num(c.entry_low), zhi = num(c.entry_high);
    const t1 = num(c.target1), t2 = num(c.target2);
    const slo = num(c.stop_low), shi = num(c.stop_high);
    const session = cardSession(c, opts);

    const kind = kindLabel(opts.record && opts.record.kind);
    const distances = [];
    /* النسب بتتحسب من سعر الكارت هو، مش من سعر متخزّن لمصفوفة تانية.
       لو الكارت مش فيه المستويات، بنرجع للقيمة المخزّنة زي ما هي. */
    const p1 = signedPct(pctFrom(price, t1) !== null ? pctFrom(price, t1) : c.return1_pct);
    const p2 = signedPct(pctFrom(price, t2) !== null ? pctFrom(price, t2) : c.return2_pct);
    const ps = signedPct(pctFrom(price, shi !== null ? shi : slo) !== null ? pctFrom(price, shi !== null ? shi : slo) : c.loss_pct);
    if (p1 !== null) distances.push({ label: "العائد المحتمل — هدف أول (مسافة)", value: p1 });
    if (p2 !== null) distances.push({ label: "هدف تاني", value: p2 });
    if (ps !== null) distances.push({ label: "الخسارة المحتملة — الوقف (مسافة)", value: ps });

    /* سطر الوصف: من الكارت نفسه. صف السوق بيتقبل بس لو تاريخه نفس جلسة الكارت،
       ولو مفيش، بنقول سعر الكارت وجلسته بدل ما نستلف جملة من يوم تاني. */
    const ownRow = rowForCard(opts.row, session);
    const plainRaw = (ownRow ? moveLine(ownRow, session, cairoToday()) : null)
      || (function () {
        const pv = num(c.pct !== undefined ? c.pct : c.change_pct);
        if (pv === null) return null;
        const word = session ? dayWord(session, cairoToday()) : null;
        const prev = num(c.prev);
        return (pv > 0 ? "طلع" : (pv < 0 ? "نزل" : "قفل زي ما هو")) + " " + Math.abs(pv).toFixed(2) + "% "
          + (word ? word + "، " : "") + (prev !== null ? "من " + f2(prev) + " لـ " : "") + f2(price) + " جنيه.";
      })()
      || cardSessionLine(c, price, session, cairoToday())
      || plainLine(c, price, zlo, zhi, opts.name || labelOf(c, opts.names));

    return {
      symbol: ticker(c.symbol),
      title: opts.name || labelOf(c, opts.names),
      session: session,
      price: price,
      priceLine: "السعر " + (price !== null ? f2(price) : "—") + (session ? " · " + session : "")
        + (entry !== null && entry !== price ? " · سعر حساب المستويات " + f2(entry) : ""),
      kind: kind,
      rank: rankLine(c, opts.signals),
      /* الحقل الوحيد اللي بنضيفه للبلوك: درجة ثقة الموديل، عشان سطر الخبير يقراها.
         سطر record وسطر recordBlock مابنلمسهمش — دول بتوع الـ pipeline. */
      score: num(c.score) !== null ? num(c.score) : (opts.score !== undefined && opts.score !== null ? num(opts.score) : null),
      plain: plainRaw ? ((kind ? kind + " — " : "") + plainRaw) : null,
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


  /* بلوك الخسارة: إشارة قفلت تحت مستوى الإبطال.
     الأرقام كلها من السجل، والسبب ميكانيكي: قفلة تحت المستوى، مش تفسير مكتوب. */
  function lossBlock(sig, opts) {
    opts = opts || {};
    const o = sig.outcome || {};
    const name = opts.name || ticker(sig.symbol);
    const action = kindLabel(sig.action) || String(sig.action || "");
    const exit = num(o.price) !== null ? num(o.price) : num(sig.invalidation);
    const ret = num(o.return_pct);
    const closedOn = String(o.date || "").slice(0, 10);
    const lines = [];
    /* العلامة بتتحط مرة واحدة في أول سطر البوست، مش على كل بلوك. */
    lines.push("خسارة مقفولة · " + name + " (" + ticker(sig.symbol) + ")");
    lines.push("الإشارة: " + action + " · صدرت " + String(sig.session || "").slice(0, 10) +
      " · الدخول " + f2(sig.price) + " · الوقف " + f2(sig.invalidation));
    lines.push("القفلة: " + closedOn + " · " + f2(exit) + (ret === null ? "" : " · " + signedPct(ret)));
    /* السبب ميكانيكي وبيمشي على اللي السجل بيقوله: قفلة تحت الإبطال، أو قفلة على أفق. */
    const inval = num(sig.invalidation);
    const reason = String(o.reason || "").trim();
    /* الاتجاه جزء من الجملة: وقف الشراء تحت الدخول، ووقف البيع فوقه. القفلة
       اللي تعدّي المستوى في اتجاه الصفقة هي الوقف؛ غير كده مفيش وقف اتضرب. */
    const isSell = String(sig.action || "").toUpperCase() === "SELL";
    const stopped = inval !== null && exit !== null && (isSell ? exit > inval : exit < inval);
    if (stopped) {
      lines.push("ليه: قفل " + (isSell ? "فوق" : "تحت") + " مستوى الإبطال " + f2(inval) + " في جلسة " + closedOn + ".");
    } else if (reason) {
      lines.push("ليه: قفل على " + reason + " عند " + f2(exit) + "، والدخول كان " + f2(sig.price) + ".");
    } else {
      lines.push("ليه: قفل في جلسة " + closedOn + " عند " + f2(exit) + "، والدخول كان " + f2(sig.price) + ".");
    }
    if (opts.counts) {
      const c = opts.counts;
      lines.push("السجل من النوع ده: " + c.closed + " قفلت · " + c.won + " كسبت · " + c.lost + " خسرت · " + c.open + " لسه مفتوحة");
      if (c.closed < MIN_CLOSED) {
        lines.push("العدد لسه صغير (" + c.closed + " مقفولة) — مش كفاية نحكم عليه، ومفيش نسبة بنحسبها.");
      }
    }
    return { symbol: sig.symbol, name: name, closedOn: closedOn, lines: lines };
  }

  function lossText(b) { return b.lines.join("\n"); }


  /* ---------- الطبقة الأولى: مبتدئ ----------
     الهدف: يقرر بنفسه. منين يشتري، لفين، وامتى يبطّلها، وأقصى اللي ممكن يخسره بالفلوس.
     التعريفات بالكلام الدارج: منطقة التجميع = اللي بنشتري منها لو السعر نزل عندها،
     والقفلة = سعر آخر الجلسة. ومفيش جملة بتدفعه يدخل. */
  function beginnerLines(b) {
    const lv = function (k) {
      return (b.levels.filter(function (x) { return x.key === k; })[0] || {}).value || "—";
    };
    /* أعلى رقم في منطقة الوقف هو اللي بتتحسب عليه الخسارة، زي ما الكارت بيحسبها. */
    const stopTop = (function () {
      const parts = String(lv("stop")).split(/[–—-]/).map(function (x) {
        return parseFloat(String(x).replace(/[^0-9.]/g, ""));
      }).filter(function (x) { return isFinite(x); });
      return parts.length ? Math.max.apply(null, parts) : null;
    })();
    const money = (b.price !== null && stopTop !== null) ? Math.abs(b.price - stopTop) : null;
    const day = b.session ? sessionInWords(String(b.session).slice(0, 10)) : null;
    const zone = String(lv("zone"));
    const between = zone.indexOf(" – ") >= 0 ? zone.replace(" – ", " و ") : zone;
    const stop = stopTop !== null ? f2(stopTop) : "الرقم اللي تحت";
    /* قاعدة الطبقة دي: كل مصطلح بيتكتب بشرحه الدارج كل مرة بيظهر فيها، مش أول مرة بس —
       أي بوست ممكن يكون أول بوست لقارئ جديد. والشرح يقعد في مكانه الطبيعي في الجملة:
       المصطلح، بعده شرحه، بعده الرقم. مش شرح محشور بين المصطلح ورقمه. */
    const out = [];
    out.push((day ? "آخر يوم السوق فيه كان " + day + ". " : "") + "سهم " + b.title +
      (b.price !== null ? " كان بآخر سعر " + f2(b.price) + " جنيه" : "") + "، وإحنا شايفين فيه فرصة.");
    out.push("");
    const zparts = String(lv("zone")).split(/[–—-]/).map(function (x) {
      return parseFloat(String(x).replace(/[^0-9.]/g, ""));
    }).filter(function (x) { return isFinite(x); });
    const zlo = zparts.length ? Math.min.apply(null, zparts) : null;
    const zhi = zparts.length ? Math.max.apply(null, zparts) : null;
    const known = b.price !== null && zlo !== null && zhi !== null;
    const inZone = known && b.price >= zlo && b.price <= zhi;
    const aboveZone = known && b.price > zhi;
    if (!known) {
      out.push("خطتنا: بنشتري لو نزل بين " + between +
        " (منطقة التجميع — السعر الحلو اللي بنشتري منه).");
    } else if (inZone) {
      out.push("خطتنا: بنشتري من منطقة التجميع (" + between +
        ") — والسعر قفل جوه المنطقة دي" + (day ? " في جلسة " + day : "") +
        "، يعني قفل عند السعر الحلو اللي بنشتري منه. إحنا بنقول اللي حصل في الجلسة دي؛ اللي جاي مش مضمون.");
    } else if (aboveZone) {
      out.push("خطتنا: بنستنى السعر ينزل بين " + between +
        " (منطقة التجميع — السعر الحلو اللي بنشتري منه).");
    } else {
      out.push("خطتنا: السعر قفل تحت منطقة التجميع (" + between +
        ") — يعني السعر الحلو اللي بنشتري منه، وبنشتري لو رجع جوه المنطقة.");
    }
    out.push("مستنيينه يطلع لـ " + lv("target1") +
      " (الهدف — السعر اللي لو وصله بنبيع ونبقى كسبنا).");
    out.push("ولو نزل تحت " + stop +
      " يبقى إحنا غلطنا وبنخرج (الوقف — آخر حد بنستحمله، لو عداه بنخرج).");
    if (money !== null) {
      out.push("ولو خرجنا عند الوقف (آخر حد بنستحمله) — " + stop + " — الخسارة في المثال ده " + f2(money) +
        " جنيه في السهم، محسوبة من سعر القفلة. لو التنفيذ جه عند سعر أسوأ من كده، الخسارة تطلع أكبر.");
      out.push("لو الـ " + f2(money) + " دي وجعاك، متشتريش.");
    }
    out.push("القرار قرارك.");
    return out;
  }
  function beginnerText(b) { return beginnerLines(b).join("\n"); }

  /* اليوم الفاضي: مش اعتذار ومش حشو. أفضل قرار متاح إن مفيش حاجة تتعمل. */
  function emptyDayLines(sessionDate) {
    const day = sessionDate ? sessionInWords(String(sessionDate).slice(0, 10)) : null;
    return [
      (day ? "آخر يوم السوق فيه كان " + day + "، ومفيش حاجة عدّت." : "مفيش حاجة عدّت النهاردة."),
      "مفيش حاجة تتعمل النهاردة — وده أفضل قرار متاح، مش اعتذار."
    ];
  }
  function emptyDayText(sessionDate) { return emptyDayLines(sessionDate).join("\n"); }

  /* ---------- الطبقة الثالثة: خبير ----------
     طريقة الحساب وآخر حاجة في البوست. سطر السجل مش بيتكرر هنا: الكارت فوق شايله. */
  function expertLines(b) {
    const out = [];
    const bits = [];
    if (b.rank) bits.push(String(b.rank).replace("ترتيب الإشارة: ", "الإشارة رقم ") + " في ترتيب الجلسة");
    /* الهدف ونسبة الوقف موجودين في الكارت؛ الخبير بياخد اللي مش موجود. */
    if (b.score !== null && b.score !== undefined) bits.push("ثقة الموديل " + b.score + " من 100 وقت الإصدار");
    if (bits.length) out.push("للمتخصصين: " + bits.join(" · ") + ".");
    out.push("الخسارة محسوبة من سعر الدخول لأعلى رقم في منطقة الوقف، مش من أول المنطقة — ولو فتح تحت الوقف، الخسارة بتزيد.");
    return out;
  }
  function expertText(b) { return expertLines(b).join("\n"); }

  /* ---------- English modes ----------
     Same numbers, same rules, translated rather than rewritten, so the two languages cannot drift.
     Beginner: every term carries its gloss in the same line, every time it appears. */
  function enSession(iso) {
    try {
      const p = String(iso).split("-").map(Number);
      const dt = new Date(Date.UTC(p[0], p[1] - 1, p[2]));
      return new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(dt);
    } catch (e) { return String(iso); }
  }
  function enBeginnerLines(b) {
    const lv = function (k) {
      return (b.levels.filter(function (x) { return x.key === k; })[0] || {}).value || "—";
    };
    const stopTop = (function () {
      const parts = String(lv("stop")).split(/[–—-]/).map(function (x) {
        return parseFloat(String(x).replace(/[^0-9.]/g, ""));
      }).filter(function (x) { return isFinite(x); });
      return parts.length ? Math.max.apply(null, parts) : null;
    })();
    const money = (b.price !== null && stopTop !== null) ? Math.abs(b.price - stopTop) : null;
    const day = b.session ? enSession(String(b.session).slice(0, 10)) : null;
    const zone = String(lv("zone"));
    const between = zone.indexOf(" – ") >= 0 ? zone.replace(" – ", " and ") : zone;
    const stop = stopTop !== null ? f2(stopTop) : "the number below";
    const out = [];
    out.push((day ? "The last trading day was " + day + ". " : "") + "The share " + b.title +
      (b.price !== null ? " was last at " + f2(b.price) + " EGP" : "") + ", and we see an opportunity in it.");
    out.push("");
    out.push("Our plan: we buy if it comes down to between " + between +
      " (the entry zone - the good price we buy from).");
    out.push("We wait for it to rise to " + lv("target1") +
      " (the target - the price where we sell and we have made money).");
    out.push("And if it falls below " + stop +
      " then we were wrong and we get out (the stop - the last level we tolerate; below it we are out).");
    if (money !== null) {
      out.push("If we get out at the stop (the last level we tolerate) - " + stop + " - you lose " + f2(money) + " EGP per share.");
      out.push("If losing " + f2(money) + " EGP hurts, do not buy.");
    }
    out.push("The decision is yours.");
    return out;
  }
  function enEmptyDayLines(sessionDate) {
    const day = sessionDate ? enSession(String(sessionDate).slice(0, 10)) : null;
    return [
      (day ? "The last trading day was " + day + ", and nothing passed." : "Nothing passed today."),
      "There is nothing to do today - and that is the best decision available, not an apology."
    ];
  }
  function enExpertLines(b) {
    const out = [];
    const bits = [];
    if (b.rank) bits.push(String(b.rank).replace("ترتيب الإشارة: ", "signal ") + " in the session ranking");
    const d = b.distances || [];
    const t1 = d.filter(function (x) { return /هدف أول/.test(x.label); })[0];
    if (t1) bits.push("first target " + t1.value + " from the entry price");
    const stopNote = b.risk && /—\s*الوقف\s*(.+)$/.test(b.risk) ? b.risk.replace(/^.*—\s*الوقف\s*/, "").replace(/\.$/, "") : null;
    if (stopNote) bits.push("stop " + stopNote);
    if (b.score !== null && b.score !== undefined) bits.push("model confidence " + b.score + " of 100 at issue");
    if (bits.length) out.push("For the specialist: " + bits.join(" · ") + ".");
    out.push("The loss is measured from the entry price to the top of the stop zone, not the bottom - and if it opens below the stop, the loss is larger.");
    return out;
  }

  /* كارت مختصر للبوست الطويل: المستويات والأرقام والسجل بس.
     اللي اتقال في مقدمة المبتدئ بكلام أبسط مايتكررش هنا، والترتيب بيتقال مرة واحدة فوق. */
  function leanText(b) {
    const out = [];
    out.push(b.title + " · " + b.symbol);
    out.push(b.priceLine);
    out.push("");
    b.levels.forEach(function (l) { out.push(l.label + ": " + l.value); });
    if (b.risk) { out.push(""); out.push("إدارة المخاطرة: " + b.risk); }
    if (b.distances.length) {
      out.push("");
      out.push(b.distances.map(function (d) { return d.label + ": " + d.value; }).join(" · "));
      if (b.distanceNote) out.push(b.distanceNote);
    }
    if (b.analysis) {
      const support = String(b.analysis).split("\n").filter(function (x) { return /^ليه مهم/.test(x.trim()); })[0];
      if (support) { out.push(""); out.push(support.trim()); }
    }
    if (b.record) { out.push(""); out.push(b.record.line); if (b.record.note) out.push(b.record.note); }
    return out.join("\n");
  }


  /* ---------- حجم المركز ----------
     المبتدئ بيفهم «متحطش أكتر من كذا» أسرع من أي نسبة. المدخل: الكارت + فلوس القارئ
     ونسبة المخاطرة اللي قبلها. المخرج أرقام بس، والكلام في الصفحة.
     الحساب: (فلوسك × نسبة المخاطرة) ÷ (سعر الدخول − الوقف) = أقصى عدد أسهم.
     سعر الدخول = أعلى رقم في منطقة التجميع: أسوأ سعر تدخل بيه وإحنا لسه جوه الخطة.
     الوقف = أعلى رقم في منطقة الوقف، نفس الرقم اللي الكارت بيحسب عليه الخسارة. */
  function sizeBlock(card, opts) {
    opts = opts || {};
    const c = card || {};
    const cap = num(opts.capital), riskPct = num(opts.riskPct);
    if (cap === null || !(cap > 0)) return { ok: false, reason: "no_capital" };
    if (riskPct === null || !(riskPct > 0)) return { ok: false, reason: "no_risk" };
    const zhi = num(c.entry_high), ep = num(c.entry_price), px = num(c.price);
    const shi = num(c.stop_high), slo = num(c.stop_low);
    const entry = zhi !== null ? zhi : (ep !== null ? ep : px);
    const stop = shi !== null ? shi : slo;
    if (entry === null || stop === null || !(entry > 0) || !(stop > 0)) return { ok: false, reason: "no_levels" };
    if (!(entry > stop)) return { ok: false, reason: "stop_not_below_entry" };
    const perShare = entry - stop;
    const riskEgp = cap * riskPct / 100;
    const byRisk = Math.floor(riskEgp / perShare);
    const byCash = Math.floor(cap / entry);
    const cappedByCash = byRisk > byCash;
    const shares = Math.min(byRisk, byCash);
    const base = { ok: true, entry: entry, stop: stop, perShare: perShare, riskEgp: riskEgp,
                   riskPct: riskPct, capital: cap, cappedByCash: cappedByCash, sharesByRisk: byRisk };
    if (shares < 1) return Object.assign(base, { zero: true, shares: 0, cost: 0, loss: 0 });
    const cost = shares * entry, loss = shares * perShare;
    return Object.assign(base, { zero: false, shares: shares, cost: cost, loss: loss,
      costPctOfCapital: cost / cap * 100, lossPctOfCapital: loss / cap * 100 });
  }

  return { block: block, text: text, sizeBlock: sizeBlock, compact: compact, leanText: leanText, enBeginnerLines: enBeginnerLines, enEmptyDayLines: enEmptyDayLines, enExpertLines: enExpertLines, enSession: enSession, beginnerLines: beginnerLines, beginnerText: beginnerText, emptyDayLines: emptyDayLines, emptyDayText: emptyDayText, expertLines: expertLines, expertText: expertText, lossBlock: lossBlock, lossText: lossText, wording: W, MIN_CLOSED: MIN_CLOSED, cairoToday: cairoToday, dayWord: dayWord, sessionInWords: sessionInWords };
});

/* CLI: أي لغة تقدر تنادي نفس الدالة.
     node signal_card.js signals_public.json               // نص كل الكروت، مفصولة بسطر فاضي
     node signal_card.js signals_public.json COMI          // كارت واحد بس
     node signal_card.js signals_public.json --compact     // سطر لكل إشارة
     node signal_card.js signals_public.json --compact --skip-lead   // من غير الكارت الرئيسي
     node signal_card.js signals_public.json --json        // نفس البلوك بصيغة JSON (لمولّد الصور)
     node signal_card.js ledger/<session>.json --loss <id>  // بلوك الخسارة، من السجل مش من ملف الإشارات
     node signal_card.js signals_public.json --beginner    // طبقة المبتدئ وحدها (واليوم الفاضي كمان)
     node signal_card.js signals_public.json --expert      // طبقة الخبير وحدها
     node signal_card.js signals_public.json --lean        // كارت مختصر للبوست الطويل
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
    const rowOf = function (sym) {
      return rows.filter(function (r) { return String(r.symbol) === String(sym); })[0] || null;
    };
    const fileSession = (file.asof || {}).session_date || null;
    const blocks = cards.map(function (c) {
      return SC.block(c, { record: file.record, session: fileSession, names: names, row: rowOf(c.symbol), signals: file.signals || [] });
    });
    /* الوضع المختصر بيسرد كل إشارة طلعت من المسح، مش الكروت بس.
       signals[] فيها كل اللي اتصدر، وكل واحد ليه تاريخه وسعره. */
    const issued = (file.signals || []).filter(function (x) {
      return !only || String(x.symbol || "").toUpperCase().indexOf(only) === 0;
    });
    const compactBlocks = issued.length
      ? issued.map(function (x) {
          return SC.block(x, { record: file.record, session: fileSession, names: names, row: rowOf(x.symbol), signals: file.signals || [] });
        })
      : blocks;
    if (args.indexOf("--loss") >= 0) {
      /* وضع الخسارة: المدخل سجل (ledger/<session>.json)، لأن حالة القفلة هناك مش في signals_public.json. */
      const idArg = args[args.indexOf("--loss") + 1] || null;
      const ids = idArg ? String(idArg).split(",").map(function (x) { return x.trim(); }).filter(Boolean) : [];
      const sigs = file.signals || [];
      const picked = ids.map(function (id) { return sigs.filter(function (s) { return String(s.id) === String(id); })[0] || null; });
      const missing = ids.filter(function (id, i) { return !picked[i]; });
      if (missing.length) { process.stderr.write("--loss: مفيش إشارة بالمعرّف ده: " + missing.join(", ") + "\n"); process.exit(2); }
      const notClosed = picked.filter(function (sg) { return String((sg.outcome || {}).state) !== "closed"; });
      if (notClosed.length) { process.stderr.write("--loss: إشارات لسه مفتوحة: " + notClosed.map(function (sg) { return sg.id; }).join(", ") + "\n"); process.exit(3); }
      const sig = picked[0];
      const o = sig.outcome || {};
      /* حارس نفس اليوم: سجل اتبنى قبل جلسة القفلة يعني أرقام قديمة، ومش بننشرها. */
      const built = String(file.generated_at || file.sealed_at || "").slice(0, 10);
      const closedOn = String(o.date || "").slice(0, 10);
      if (built && closedOn && built < closedOn) {
        process.stderr.write("--loss: السجل اتبنى (" + built + ") قبل جلسة القفلة (" + closedOn + ") — مش بننشر أرقام قديمة\n");
        process.exit(4);
      }
      /* العدّادات لكل نوع لما السجل فيه kind؛ غير كده السجل كله، والبلوك بيقول الكلام ده. */
      const num2 = function (v) { const x = parseFloat(v); return isFinite(x) ? x : null; };
      const kind = sig.kind || sig.type || null;
      const pool = kind ? sigs.filter(function (s) { return (s.kind || s.type) === kind; }) : sigs;
      const isClosed = function (s) { return String((s.outcome || {}).state) === "closed"; };
      const closedList = pool.filter(isClosed);
      /* الفوز من حقل السجل نفسه (hit)، مش من إشارة العائد: عائد البيع رقم
         حركة سعر، فسهم طلع في شورت بيطلع موجب وهو خسارة. لو الصف القديم
         مافيهوش hit بنرجع لإشارة العائد. */
      const isWin = function (s) {
        const o = s.outcome || {};
        if (typeof o.hit === "boolean") return o.hit;
        return (num2(o.return_pct) || 0) > 0;
      };
      const counts = {
        closed: closedList.length,
        won: closedList.filter(isWin).length,
        lost: closedList.filter(function (s) { return !isWin(s); }).length,
        open: pool.filter(function (s) { return !isClosed(s); }).length
      };
      const blocks = picked.map(function (sg, i) {
        return SC.lossBlock(sg, {
          name: (names && names[sg.symbol] && names[sg.symbol].ar) || null,
          counts: i === picked.length - 1 ? counts : null
        });
      });
      process.stdout.write(blocks.map(SC.lossText).join("\n\n") + "\n");
      return;
    }
    if (args.indexOf("--lean") >= 0) {
      const normSym = function (x) { return String(x || "").toUpperCase().replace(/\.CA$/, ""); };
      const which = args.filter(function (a) { return a.indexOf("--") !== 0; })[0] || null;
      const list = which
        ? cards.filter(function (c) { return String(c.symbol || "").toUpperCase().indexOf(String(which).toUpperCase()) === 0; })
        : cards.slice(0, 1);
      if (!list.length) { process.stderr.write("--lean: مفيش إشارة مطابقة\n"); process.exit(2); }
      const leanBlocks = list.map(function (c) {
        const rowSig = (file.signals || []).filter(function (x) { return normSym(x.symbol) === normSym(c.symbol); })[0];
        return SC.block(c, {
          record: file.record, session: fileSession, names: names, row: rowOf(c.symbol),
          signals: file.signals || [], score: rowSig && rowSig.score !== undefined ? rowSig.score : null
        });
      });
      process.stdout.write(leanBlocks.map(SC.leanText).join("\n\n") + "\n");
      return;
    }

    if (args.indexOf("--beginner") >= 0 || args.indexOf("--expert") >= 0) {
      /* طبقة واحدة بس: المبتدئ فوق البوست، الخبير تحته. نفس البلوك، نص مختلف. */
      const mode = args.indexOf("--beginner") >= 0 ? "beginner" : "expert";
      const normSym = function (x) { return String(x || "").toUpperCase().replace(/\.CA$/, ""); };
      const which = args.filter(function (a) { return a.indexOf("--") !== 0; })[0] || null;
      const list = which
        ? cards.filter(function (c) { return String(c.symbol || "").toUpperCase().indexOf(String(which).toUpperCase()) === 0; })
        : cards.slice(0, 1);
      if (!list.length) {
        /* مفيش إشارة النهاردة: المبتدئ يقرا إن اليوم فاضي، مش رسالة خطأ. */
        if (mode === "beginner") { process.stdout.write(SC.emptyDayText(fileSession) + "\n"); return; }
        process.stderr.write("--expert: مفيش إشارة مطابقة\n"); process.exit(2);
      }
      const layerBlocks = list.map(function (c) {
        const rowSig = (file.signals || []).filter(function (x) { return normSym(x.symbol) === normSym(c.symbol); })[0];
        return SC.block(c, {
          record: file.record, session: fileSession, names: names, row: rowOf(c.symbol),
          signals: file.signals || [], score: rowSig && rowSig.score !== undefined ? rowSig.score : null
        });
      });
      process.stdout.write(layerBlocks.map(mode === "beginner" ? SC.beginnerText : SC.expertText).join("\n\n") + "\n");
      return;
    }

    /* ---------- حصاد الأسبوع ----------
       المدخل: ملفات السجل بتاعة الأسبوع (ledger/<session>.json) + index_history.json + ملف الإشارات.
       كل رقم من الملفات، ومفيش رقم بيتكتب بالإيد. لو الأسبوع مفيهوش جلسات، مفيش بلوك خالص. */
    const argOf = function (name) {
      const i = args.indexOf(name);
      return i >= 0 ? String(args[i + 1] || "") : null;
    };
    const readLedgers = function () {
      const dir = path.join(base, "ledger");
      if (!fs.existsSync(dir)) return [];
      const files = fs.readdirSync(dir);
      return files
        .filter(function (f) { return /^\d{4}-\d{2}-\d{2}\.json$/.test(f); })
        .sort()
        .map(function (f) {
          /* نسخة التصحيح الأحدث هي اللي بتقرا، زي الصفحة بالظبط: الأصل بيفضل
             منشور ومختوم، لكن الأرقام اللي بتتنشر أرقام التصحيح. من غير ده
             الكارت بيطبع أرقام نسخة اتشالت من الصفحة من ساعات. */
          const session = f.slice(0, -5);
          let pick = f;
          for (const n of [3, 2, 1]) {
            const cand = session + ".c" + n + ".json";
            if (files.indexOf(cand) >= 0) { pick = cand; break; }
          }
          try { return JSON.parse(fs.readFileSync(path.join(dir, pick), "utf8")); } catch (e) { return null; }
        })
        .filter(function (d) { return d && d.session; });
    };
    const dayBack = function (iso, n) {
      const p = String(iso).split("-").map(Number);
      const dt = new Date(Date.UTC(p[0], p[1] - 1, p[2]));
      dt.setUTCDate(dt.getUTCDate() - n);
      return dt.toISOString().slice(0, 10);
    };
    const weekText = function () {
      const num = function (v) { const x = parseFloat(v); return isFinite(x) ? x : null; };
      const f2 = function (v) { return Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
      const ledgers = readLedgers();
      if (!ledgers.length) return { err: "--week: مفيش ملفات سجل جنب الملف ده (ledger/*.json)", code: 3 };
      const sundayOf = function (iso) {
        const p = String(iso).split("-").map(Number);
        const dt = new Date(Date.UTC(p[0], p[1] - 1, p[2]));
        dt.setUTCDate(dt.getUTCDate() - dt.getUTCDay());
        return dt.toISOString().slice(0, 10);
      };
      const to = argOf("--to") || ledgers[ledgers.length - 1].session;
      const from = argOf("--from") || sundayOf(to);
      const inWeek = ledgers.filter(function (d) { return d.session >= from && d.session <= to; });
      if (!inWeek.length) return { err: "--week: مفيش جلسات بين " + from + " و " + to, code: 3 };
      const last = inWeek[inWeek.length - 1];
      const all = last.signals || [];
      const inRange = function (d) { return d && d >= from && d <= to; };
      const buys = all.filter(function (s) { return String(s.action || "").toUpperCase() === "BUY" && inRange(s.session); });
      const closed = all.filter(function (s) {
        const o = s.outcome || {};
        return o.state && o.state !== "open" && inRange(String(o.date || "").slice(0, 10));
      });
      /* القفلة بقت state "closed" ومعاها hit true/false، مش target/stop.
         عشان كده الكسب والخسارة بيتقروا من hit، وإلا الرقم يطلع صفر على طول. */
      const won = closed.filter(function (s) { return (s.outcome || {}).hit === true; }).length;
      const lost = closed.length - won;
      const rec = file.record || {};
      /* حارس: من غير بلوك السجل مفيش أرقام سجل تنشر — بنرفض بدل ما نطبع null. */
      if (!rec.to || num(rec.issued) === null || num(rec.hit_target) === null || num(rec.hit_stop) === null || num(rec.open) === null) {
        return { err: "--week: الملف ده مفيهوش بلوك سجل (record) — حصاد الأسبوع بيقرا السجل المنشور", code: 6 };
      }
      /* حارس: السجل المنشور لازم ينتهي عند نفس آخر جلسة في الأسبوع، وإلا الرقم بيوصف مدى تاني. */
      if (rec.to && String(rec.to).slice(0, 10) !== to) {
        return { err: "--week: السجل المنشور لحد " + String(rec.to).slice(0, 10) + " والأسبوع لحد " + to + " — مش هننشر رقم سجل لمدى مختلف", code: 5 };
      }
      if (num(rec.issued) !== null && buys.length > num(rec.issued)) {
        return { err: "--week: إشارات الأسبوع (" + buys.length + ") أكتر من رقم السجل المنشور (" + num(rec.issued) + ")", code: 4 };
      }
      /* سطر المؤشر جزء من البوست، مش زينة. لو الملف مش جنب الإشارات، البوست
         بيطلع ناقص من غير ما حد ياخد باله — فبنوقف بدل ما ننشر نص أسبوع. */
      const ih = local("index_history.json");
      if (!ih || !ih.dates || !ih.closes) {
        return { err: "--week: مفيش index_history.json جنب ملف الإشارات (" + path.join(base, "index_history.json") + ") — سطر المؤشر جزء من البوست", code: 7 };
      }
      let idxLine = null;
      if (ih && ih.dates && ih.closes) {
        let a = null, b = null;
        for (let i = 0; i < ih.dates.length; i++) {
          const d = String(ih.dates[i]);
          const c = num(ih.closes[i]);
          if (c === null) continue;
          if (d < from) { a = { d: d, c: c }; continue; }
          if (!inRange(d)) continue;
          b = { d: d, c: c };
        }
        if (!(a && b && a.d !== b.d && a.c !== null && b.c !== null)) {
          return { err: "--week: index_history.json مفيهوش إغلاقين بين " + from + " و " + to + " — مفيش سطر مؤشر ننشره", code: 8 };
        }
        if (a && b && a.d !== b.d && a.c !== null && b.c !== null) {
          const ch = b.c - a.c;
          const pct = (ch / a.c) * 100;
          idxLine = "المؤشر: EGX30 من " + f2(a.c) + " لـ " + f2(b.c) + " — " +
            (ch >= 0 ? "+" : "") + f2(ch) + " نقطة (" + (pct >= 0 ? "+" : "") + pct.toFixed(2) + "%) خلال الأسبوع.";
        }
      }
      const n = inWeek.length;
      const sessionsWord = n === 1 ? "جلسة واحدة" : (n === 2 ? "جلستين" : n + " جلسات");
      const lines = [];
      lines.push("📊 حصاد الأسبوع — رادار البورصة");
      lines.push("");
      lines.push("الأسبوع ده فيه " + sessionsWord + "، من " + SC.sessionInWords(from) + " لـ " + SC.sessionInWords(to) + ".");
      if (idxLine) { lines.push(""); lines.push(idxLine); }
      lines.push("");
      lines.push("الفرص الجديدة: " + buys.length + " إشارة شراء · " + closed.length + " قفلت (" + won + " كسبت · " + lost + " خسرت).");
      lines.push("");
      /* نفس شكل سطر السجل اللي الكارت بيطبعه، بما فيه القفلات والمكسب. */
      const recClosed = num(rec.closed), recHits = num(rec.hits);
      /* السجل بيعدّ القفلة كسب لو قفلت فوق سعر الدخول، ومابيعدّهاش ضربة هدف ولا
         وقف. لما كل القفلات بأفق الجلسات، "0 وصلوا الهدف · 0 وقفوا" بتتقري كإن
         حاجة بايظة — فبنقول اللي حصل: أفق كام، ومفيش هدف ولا وقف اتلمس. */
      const closedAll = all.filter(function (s) { const o = s.outcome || {}; return o.state && o.state !== "open"; });
      const horizons = Array.from(new Set(closedAll.map(function (s) { return (s.outcome || {}).horizon; }).filter(Boolean)));
      const allAtHorizon = num(rec.hit_target) === 0 && num(rec.hit_stop) === 0 && horizons.length === 1;
      const horizonN = allAtHorizon ? String(horizons[0]).replace(/[^0-9]/g, "") : null;
      lines.push("السجل (BUY) من " + String(rec.from || "") + " لـ " + String(rec.to || "") + ": " + num(rec.issued) + " إشارة · " +
        (recClosed === null ? "" : recClosed + " قفلت (" + (recHits === null ? 0 : recHits) + " " + SC.wording.wins + ")" +
          (allAtHorizon
            ? " — " + SC.wording.horizonClause(horizonN)
            : " · " + num(rec.hit_target) + " وصلوا الهدف · " + num(rec.hit_stop) + " وقفوا") +
          " · ") +
        num(rec.open) + " لسه مفتوحة");
      const closedForNote = recClosed === null ? num(rec.hit_target) + num(rec.hit_stop) : recClosed;
      if (closedForNote < SC.MIN_CLOSED) {
        lines.push("العدد لسه صغير (" + closedForNote + " مقفولة) — مش كفاية نحكم عليه، ومفيش نسبة بنحسبها.");
      }
      lines.push("");
      lines.push("السجل الكامل مفتوح للمراجعة: " + SITE + "record.html");
      return { text: lines.join("\n") };
    };

    if (args.indexOf("--week") >= 0) {
      const w = weekText();
      if (w.err) { process.stderr.write(w.err + "\n"); process.exit(w.code); }
      process.stdout.write(w.text + "\n");
      return;
    }
    if (args.indexOf("--json") >= 0) {
      /* نفس البلوك، بصيغة يقراها أي مولّد صور أو تقرير. */
      process.stdout.write(JSON.stringify(blocks, null, 1) + "\n");
      return;
    }
    if (compactMode) {
      /* سطر لكل إشارة، وتحته عنوان واحد بدل ما نكرر نوع الإشارة على كل سطر.
         --skip-lead بيشيل أول واحدة، لأنها اللي بتتنشر كارت كامل. */
      const leadSym = cards.length ? String(cards[0].symbol || "") : null;
      const pool = skipLead && leadSym
        ? compactBlocks.filter(function (b) { return String(b.symbol || "") + ".CA" !== leadSym && String(b.symbol || "") !== String(leadSym).replace(/\.CA$/, ""); })
        : compactBlocks;
      /* لو السطر بتاع جلسة غير جلسة الملف (زي إشارة اتصدرت قبل كده)، تاريخها بيتكتب
         جنب السعر — السعر مايتنسبش لجلسة مش بتاعته. */
      const lines = pool.map(function (b) {
        const line = SC.compact(b);
        if (!b.session || !fileSession || b.session === fileSession) return line;
        return line.replace(/^(.*?) · /, "$1 · " + b.session + " · ");
      });
      const w = SC.dayWord((file.asof || {}).session_date ? String(file.asof.session_date).slice(0, 10) : null, SC.cairoToday());
      /* لو في سطر من جلسة غير جلسة الملف، العنوان مايقولش جلسة — السطور نفسها بتقولها. */
      const mixedSessions = pool.some(function (b) { return b.session && fileSession && b.session !== fileSession; });
      /* العنوان بيقول أسهم مش مراكز، وسطر واحد تحته بيفسّر فرق الرقم عن السجل. */
      const recR = file.record || {};
      const n2 = function (v) { const x = Number(v); return isFinite(x) ? x : 0; };
      /* الكارت الكامل فوق بيغطي سهم من القايمة، فعدّ الأسهم لازم يضمه. */
      const nStocks = lines.length + (skipLead && leadSym ? 1 : 0);
      const stocksWord = nStocks + ((nStocks >= 3 && nStocks <= 10) ? " أسهم" : " سهم");
      const fromWords = (function () {
        const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(recR.from || "").slice(0, 10));
        if (!m) return String(recR.from || "");
        const months = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"];
        return String(Number(m[3])) + " " + months[Number(m[2]) - 1];
      })();
      const expl = lines.length
        ? stocksWord + " بس، سطر لكل سهم — والسجل فيه " + n2(recR.open) + " مركز مفتوح من " + n2(recR.issued) + " إشارة شراء من " + fromWords + ". الرقم أكبر لأنه بيعدّ الإشارات مش الأسهم."
        : "";
      const head = lines.length ? ("باقي الأسهم اللي قلنا عليها شراء\n\n" + expl + "\n\n") : "";
      process.stdout.write(head + lines.join("\n") + (lines.length ? "\n" : ""));
      return;
    }
    process.stdout.write(blocks.map(SC.text).join("\n\n") + "\n");
  })();
}
