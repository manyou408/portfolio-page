/* اختبار كارت المبتدئ: الحالة اللي السعر فيها قفل جوه منطقة التجميع.
   بيفشل لو الجملة ادّعت إن الفرصة قايمة دلوقتي، أو قالت إن الخسارة مضمونة أو «خسارتك». */
const assert = require("assert");
const SC = require("./signal_card.js");

function block(over) {
  return Object.assign({
    title: "شركة تجربة", symbol: "TEST.CA", price: 146.22,
    priceLine: "السعر 146.22 · 2026-12-22",
    levels: [
      { key: "zone", label: "منطقة التجميع", value: "142.13 – 150.32" },
      { key: "target1", label: "الهدف الأول", value: "163.77" },
      { key: "target2", label: "الهدف التاني", value: "181.32" },
      { key: "stop", label: "منطقة الوقف", value: "131.60 – 134.52" }
    ],
    risk: "الوقف 8% (ATR مش متاح).", distances: [], analysis: "", record: null,
    rank: null, score: null, session: "2026-12-22"
  }, over || {});
}

let fails = 0;
function check(name, fn) {
  try { fn(); console.log("PASS " + name); }
  catch (e) { fails++; console.log("FAIL " + name + " — " + e.message); }
}

const lines = SC.beginnerLines(block());
const entry = lines.filter(function (l) { return /^خطتنا:/.test(l); })[0] || "";
const loss = lines.filter(function (l) { return /الخسارة في المثال|خسارتك/.test(l); })[0] || "";

check("سطر الدخول بيقول القفلة كانت جوه المنطقة، وبيسمّي الجلسة", function () {
  assert.ok(/قفل جوه المنطقة/.test(entry), "لازم يقول إن القفلة كانت جوه المنطقة: " + entry);
  assert.ok(/جلسة/.test(entry), "لازم يسمّي الجلسة: " + entry);
});

check("سطر الدخول مفيش فيه ادّعاء بصيغة الحاضر", function () {
  assert.ok(!/قايمة دلوقتي|الفرصة قايمة|فرصة دلوقتي|دلوقتي/.test(entry), "ادّعاء حاضر: " + entry);
});

check("مفيش سطر بيسمّي المسافة «خسارتك»", function () {
  lines.forEach(function (l) { assert.ok(!/خسارتك/.test(l), "صيغة خسارة مضمونة: " + l); });
});

check("سطر الخسارة مثال عند القفلة، وبيسمح بتنفيذ أسوأ", function () {
  assert.ok(/في المثال ده/.test(loss), "لازم يكون مثال: " + loss);
  assert.ok(/محسوبة من سعر القفلة/.test(loss), "لازم تكون محسوبة من سعر القفلة: " + loss);
  assert.ok(/أسوأ/.test(loss), "لازم يقول إن التنفيذ الأسوأ بيزود الخسارة: " + loss);
});

check("منطقة مش معروفة بترجع للجملة الأصلية من غير ادّعاء موضع", function () {
  const e = (SC.beginnerLines(block({ levels: [{ key: "zone", label: "منطقة التجميع", value: "—" }] }))
    .filter(function (l) { return /^خطتنا:/.test(l); })[0]) || "";
  assert.ok(/بنشتري لو نزل بين/.test(e), "جملة الاحتياط ناقصة: " + e);
  assert.ok(!/قفل جوه|قفل تحت/.test(e), "الاحتياط مينفعش يدّعي موضع: " + e);
});


/* ---- حجم المركز: (فلوسك × نسبة المخاطرة) ÷ (الدخول − الوقف) ---- */
const CARD = { symbol: "TEST.CA", price: 143.51, entry_price: 143.51,
  entry_low: 139.492, entry_high: 147.528, stop_low: 129.16, stop_high: 132.03 };

check("حجم المركز: 1% من 10,000 على وقف 15.5 جنيه = 6 أسهم", function () {
  const s = SC.sizeBlock(CARD, { capital: 10000, riskPct: 1 });
  assert.strictEqual(s.ok, true);
  assert.strictEqual(s.entry, 147.528, "الدخول لازم يكون أعلى رقم في المنطقة");
  assert.strictEqual(s.stop, 132.03, "الوقف لازم يكون أعلى رقم في منطقة الوقف");
  assert.strictEqual(s.shares, 6, "6.45 لازم تنزل لـ 6: " + s.shares);
  assert.ok(s.loss <= s.riskEgp + 1e-9, "الخسارة لازم تفضل جوه المخاطرة");
});

check("حجم المركز: المخاطرة الأكبر بتزود العدد، ونفس الحساب", function () {
  const a = SC.sizeBlock(CARD, { capital: 10000, riskPct: 0.5 });
  const b = SC.sizeBlock(CARD, { capital: 10000, riskPct: 2 });
  assert.ok(b.shares > a.shares, "2% لازم تطلع أسهم أكتر من 0.5%");
  assert.ok(Math.abs(a.loss - a.riskEgp) < a.perShare, "الخسارة قريبة من ميزانية المخاطرة");
});

check("حجم المركز: وقف قريب جداً — الفلوس بتبقى هي الحد، مش المخاطرة", function () {
  /* وقف 1% بس: المخاطرة كانت هتسمح بـ20 سهم، والفلوس مابتسمحش بأكتر من 10. */
  const tight = { symbol: "T.CA", price: 100, entry_price: 100, entry_low: 99, entry_high: 100, stop_low: 99, stop_high: 99 };
  const s = SC.sizeBlock(tight, { capital: 1000, riskPct: 2 });
  assert.strictEqual(s.cappedByCash, true, "لازم يقول إن الفلوس هي الحد");
  assert.strictEqual(s.shares, 10);
  assert.ok(s.cost <= 1000 + 1e-9, "التكلفة مش ممكن تعدي الفلوس");
});

check("حجم المركز: مبلغ صغير جداً = صفر سهم، مش رقم مخترع", function () {
  const s = SC.sizeBlock(CARD, { capital: 100, riskPct: 1 });
  assert.strictEqual(s.zero, true);
  assert.strictEqual(s.shares, 0);
});

check("حجم المركز: كارت من غير وقف مابيدّيش رقم", function () {
  const s = SC.sizeBlock({ price: 10 }, { capital: 10000, riskPct: 1 });
  assert.strictEqual(s.ok, false);
  assert.strictEqual(s.reason, "no_levels");
});

if (fails) { console.error(fails + " فشل"); process.exit(1); }
console.log("كل الفحوصات نجحت");
