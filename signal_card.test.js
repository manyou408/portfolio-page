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

if (fails) { console.error(fails + " فشل"); process.exit(1); }
console.log("كل الفحوصات نجحت");
