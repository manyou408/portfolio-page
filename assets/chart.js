/* chart.js — الشارت التفاعلي لصفحات الأسهم (بدون أي مكتبة، وبدون أي طلب شبكة).

   البيانات جوه الصفحة نفسها في <script type="application/json"> اتكتبت وقت البناء من
   ملف السهم (history/<TICKER>.json) + أحدث إغلاقات السجل والأسعار. مفيش طلب تاني،
   فالصفحة بتشتغل بعد ما توصل حتى لو النت قطع.

   الرسم على canvas مش SVG: الشارت بيعيد الرسم مع كل حركة إصبع، وcanvas بيعمل ده
   بجزء من تكلفة تعديل polyline فيه ١٢٠٠ نقطة على الموبايل.

   لو الجافاسكريبت ماشتغلش، الـSVG الثابت اللي في الصفحة بيفضل ظاهر زي ما هو،
   وأرقام النافذة الافتراضية مكتوبة في الـHTML — الصفحة بتفضل مقروءة.

   الحركة: سحب بإصبع = تحريك، إصبعين = تكبير/تصغير، عجلة الماوس = تكبير/تصغير،
   دوس على نقطة (أو ضغط مطوّل) = تقاطع بتاريخ وسعر، والأزرار بتوديك لمدى جاهز
   من غير ما تمنعك من السحب الحر. السحب الرأسي بيسيب الصفحة تتسكرول عادي. */
(function () {
  "use strict";

  var AR_MONTH = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
                  "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
  var MIN_SPAN = 8;                 // أقل عدد جلسات في الشاشة
  var VOL_ALPHA = 0.34;

  function arDate(iso) {
    var p = String(iso || "").split("-");
    if (p.length < 3) return String(iso || "");
    return Number(p[2]) + " " + AR_MONTH[Number(p[1]) - 1] + " " + p[0];
  }
  function arShort(iso) {
    var p = String(iso || "").split("-");
    if (p.length < 3) return String(iso || "");
    return Number(p[2]) + " " + AR_MONTH[Number(p[1]) - 1];
  }
  function arMonthYear(iso) {
    var p = String(iso || "").split("-");
    if (p.length < 3) return String(iso || "");
    return AR_MONTH[Number(p[1]) - 1] + " " + p[0];
  }
  function f2(v) {
    return Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function n0(v) { return Number(v).toLocaleString("en-US"); }
  function utc(iso) {
    var p = String(iso || "").split("-");
    return Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
  }

  function init(box) {
    var src = document.getElementById(box.getAttribute("data-stockchart"));
    var canvas = box.querySelector("canvas.cchart");
    var staticBox = box.querySelector(".cv-static");
    var readout = box.querySelector(".readout");
    if (!src || !canvas || !canvas.getContext) return;

    var data;
    try { data = JSON.parse(src.textContent || "{}"); } catch (e) { return; }
    var dates = data.d || [], closes = data.c || [], vols = data.v || [];
    var n = dates.length;
    if (n < MIN_SPAN + 2 || closes.length !== n) return;

    var spans = data.g || [];                     // فترات مفيش فيها تداول (من ملف السهم)
    var ma50 = (data.ma || {})["50"] || [];
    var ma200 = (data.ma || {})["200"] || [];
    var segStarts = [0].concat((data.br || []).filter(function (b) { return b > 0 && b < n; }));

    var ctx = canvas.getContext("2d");
    var cs = getComputedStyle(box);
    function cssv(name, fallback) {
      var v = (cs.getPropertyValue(name) || "").trim();
      return v || fallback;
    }
    var INK = cssv("--ink", "#14110d"), MUTED = cssv("--muted", "#6f6659"),
        LINE = cssv("--line", "#e2dbcd"), GOOD = cssv("--good", "#0a7d32"),
        BAD = cssv("--bad", "#c0261f"), SHADE = "#e8e0d0";

    var st = { a: 0, b: n - 1 };
    var cross = null, pinned = false;
    var W = 320, H = 248, dpr = 1;
    var padL = 10, padR = 48, padT = 10, padB = 18, gap = 8, volH = 40, priceH = 150;

    /* ---------- مقاسات ---------- */
    function measure() {
      var r = canvas.getBoundingClientRect();
      dpr = Math.min(2, window.devicePixelRatio || 1);
      W = Math.max(220, Math.round(r.width || canvas.clientWidth || 320));
      H = Math.max(150, Math.round(r.height || 248));
      var cw = Math.round(W * dpr), ch = Math.round(H * dpr);
      if (canvas.width !== cw || canvas.height !== ch) { canvas.width = cw; canvas.height = ch; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      volH = Math.round(Math.min(46, Math.max(26, H * 0.17)));
      priceH = H - padT - padB - volH - gap;
      if (priceH < 70) { volH = 24; priceH = H - padT - padB - volH - gap; }
    }

    function iw() { return Math.max(1, W - padL - padR); }
    function xOf(i) { var s = st.b - st.a || 1; return padL + iw() * (i - st.a) / s; }
    function iOf(x) { var s = st.b - st.a || 1; return st.a + (x - padL) / iw() * s; }
    function yOf(c, lo, hi) { return padT + priceH * (1 - (c - lo) / (hi - lo || 1)); }
    function closeAt(i) {
      if (i <= 0) return closes[0];
      if (i >= n - 1) return closes[n - 1];
      var k = Math.floor(i), f = i - k;
      return closes[k] + (closes[k + 1] - closes[k]) * f;
    }
    function clampIdx(i) { return Math.max(0, Math.min(n - 1, i)); }

    function clamp() {
      var minSpan = Math.min(n - 1, MIN_SPAN);
      if (!(st.b > st.a)) { st.a = Math.max(0, n - 1 - minSpan); st.b = n - 1; }
      if (st.b - st.a < minSpan) {
        var mid = (st.a + st.b) / 2;
        st.a = mid - minSpan / 2; st.b = mid + minSpan / 2;
      }
      if (st.a < 0) { st.b -= st.a; st.a = 0; }
      if (st.b > n - 1) { st.a -= st.b - (n - 1); st.b = n - 1; }
      if (st.a < 0) st.a = 0;
      if (st.b > n - 1) st.b = n - 1;
    }

    function bounds() {
      var i0 = Math.max(0, Math.ceil(st.a)), i1 = Math.min(n - 1, Math.floor(st.b));
      if (i1 - i0 < 1) { i0 = Math.max(0, Math.min(i0, n - 2)); i1 = Math.min(n - 1, i0 + 1); }
      return [i0, i1];
    }

    function yRange(i0, i1) {
      var lo = Infinity, hi = -Infinity, i, c;
      for (i = i0; i <= i1; i++) { c = closes[i]; if (c < lo) lo = c; if (c > hi) hi = c; }
      if (!isFinite(lo) || !isFinite(hi)) { lo = 0; hi = 1; }
      if (hi <= lo) { var e = hi * 0.01 || 1; lo -= e; hi += e; }
      var pad = (hi - lo) * 0.06;
      var outLo = lo - pad;
      if (lo > 0 && outLo < 0) outLo = 0;      // محور سعر تحت الصفر مش رقم حقيقي
      return [outLo, hi + pad];
    }

    /* ---------- الرسم ---------- */
    var spanIdx = [];
    (function () {
      for (var k = 0; k < spans.length; k++) {
        var s = spans[k][0], e = spans[k][1], i0 = -1, i1 = -1, i;
        for (i = 0; i < n; i++) { if (dates[i] >= s) { i0 = i; break; } }
        for (i = n - 1; i >= 0; i--) { if (dates[i] <= e) { i1 = i; break; } }
        if (i0 >= 0 && i1 >= i0) spanIdx.push([i0, i1]);
      }
    })();

    function drawSpans(lo, hi) {
      if (!spanIdx.length) return;
      var top = padT, bot = H - padB;
      for (var k = 0; k < spanIdx.length; k++) {
        var i0 = spanIdx[k][0], i1 = spanIdx[k][1];
        var x0 = Math.max(padL, xOf(i0)), x1 = Math.min(W - padR, xOf(i1));
        if (x1 - x0 < 0.6) continue;
        ctx.globalAlpha = 0.55;
        ctx.fillStyle = SHADE;
        ctx.fillRect(x0, top, x1 - x0, bot - top);
        ctx.globalAlpha = 1;
        if (x1 - x0 > 62) {
          ctx.fillStyle = MUTED;
          ctx.font = '11px "Noto Naskh Arabic", serif';
          ctx.textAlign = "center";
          ctx.direction = "rtl";
          ctx.fillText("مفيش تداول", (x0 + x1) / 2, top + 13);
        }
      }
    }

    function drawGrid(lo, hi) {
      ctx.strokeStyle = LINE;
      ctx.lineWidth = 1;
      ctx.font = '11px "Noto Naskh Arabic", serif';
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      ctx.direction = "ltr";
      for (var k = 0; k < 3; k++) {
        var y = Math.round(padT + priceH * k / 2) + 0.5;
        var v = hi - (hi - lo) * k / 2;
        ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
        ctx.fillStyle = MUTED;
        ctx.fillText(f2(v), W - padR + 6, y);
      }
      ctx.textBaseline = "alphabetic";
    }

    function drawMA(pts, colour, lo, hi, i0, i1) {
      if (!pts.length) return;
      ctx.save();
      ctx.beginPath(); ctx.rect(padL, padT, iw(), priceH); ctx.clip();
      ctx.strokeStyle = colour; ctx.lineWidth = 1.2; ctx.globalAlpha = 0.9;
      ctx.beginPath();
      var started = false, prev = null;
      for (var k = 0; k < pts.length; k++) {
        var i = pts[k][0];
        if (i < i0 - 1) continue;
        if (i > i1 + 1) break;
        var x = xOf(i), y = yOf(pts[k][1], lo, hi);
        if (!started) { ctx.moveTo(x, y); started = true; }
        else if (prev !== null && i - prev > 1) { ctx.moveTo(x, y); }   // فجوة في المتوسط
        else ctx.lineTo(x, y);
        prev = i;
      }
      ctx.stroke();
      ctx.restore();
      ctx.globalAlpha = 1;
    }

    function drawPrice(col, lo, hi, i0, i1) {
      var a = Math.max(st.a, 0), b = Math.min(st.b, n - 1);
      ctx.save();
      ctx.beginPath(); ctx.rect(padL, padT, iw(), priceH); ctx.clip();
      for (var s = 0; s < segStarts.length; s++) {
        var segS = segStarts[s], segE = (s + 1 < segStarts.length ? segStarts[s + 1] : n) - 1;
        var from = Math.max(segS, a), to = Math.min(segE, b);
        if (to < from) continue;
        var ptsx = [], i;
        for (i = Math.ceil(from); i <= Math.floor(to); i++) ptsx.push([xOf(i), yOf(closes[i], lo, hi)]);
        if (!ptsx.length || ptsx[0][0] > xOf(from) + 0.5) ptsx.unshift([xOf(from), yOf(closeAt(from), lo, hi)]);
        if (ptsx[ptsx.length - 1][0] < xOf(to) - 0.5) ptsx.push([xOf(to), yOf(closeAt(to), lo, hi)]);
        if (ptsx.length < 2) continue;
        // تعبئة خفيفة تحت الخط
        ctx.globalAlpha = 0.05;
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.moveTo(ptsx[0][0], padT + priceH);
        for (i = 0; i < ptsx.length; i++) ctx.lineTo(ptsx[i][0], ptsx[i][1]);
        ctx.lineTo(ptsx[ptsx.length - 1][0], padT + priceH);
        ctx.closePath(); ctx.fill();
        // الخط نفسه
        ctx.globalAlpha = 1;
        ctx.strokeStyle = col; ctx.lineWidth = 2;
        ctx.lineJoin = "round"; ctx.lineCap = "round";
        ctx.beginPath();
        for (i = 0; i < ptsx.length; i++) {
          if (i === 0) ctx.moveTo(ptsx[i][0], ptsx[i][1]); else ctx.lineTo(ptsx[i][0], ptsx[i][1]);
        }
        ctx.stroke();
        // نقطة آخر إغلاق
        var last = ptsx[ptsx.length - 1];
        if (to >= n - 1) {
          ctx.beginPath(); ctx.arc(last[0] - 1, last[1], 3.2, 0, Math.PI * 2);
          ctx.fillStyle = col; ctx.fill();
        }
      }
      ctx.restore();
    }

    function drawLastClose(col, lo, hi) {
      var v = closes[n - 1];
      if (v < lo || v > hi) return;
      var y = Math.round(yOf(v, lo, hi)) + 0.5;
      ctx.save();
      ctx.beginPath(); ctx.rect(padL, padT, iw(), priceH); ctx.clip();
      ctx.strokeStyle = MUTED; ctx.globalAlpha = 0.75; ctx.lineWidth = 1;
      if (ctx.setLineDash) ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
      if (ctx.setLineDash) ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      ctx.restore();
      // التسمية بره منطقة القص: عند المدى «الكل» المستوى ده بيقع فوق حد الشارت،
      // وكانت بتتقص وتطلع «14 / .99».
      var lbl = "آخر إغلاق " + f2(v);
      ctx.font = '11.5px "Noto Naskh Arabic", serif';
      ctx.textAlign = "left"; ctx.direction = "rtl";
      var tw = ctx.measureText(lbl).width;
      var ly = Math.min(padT + priceH - 4, Math.max(padT + 12, y - 5));
      ctx.fillStyle = cssv("--bg", "#faf8f4");
      ctx.fillRect(padL + 1, ly - 12, tw + 8, 14);
      ctx.fillStyle = MUTED;
      ctx.fillText(lbl, padL + 5, ly);
    }

    function drawVolume(col, i0, i1) {
      var base = H - padB, top = base - volH;
      // سقف الشريط = الشريحة ٩٥ من الأحجام الظاهرة، مش أعلى رقم فيهم: يوم واحد بحجم
      // استثنائي كان بيخلي باقي الأعمدة خط مش باين. الرقم نفسه مكتوب في التقاطع.
      var vis = [], i, k;
      for (i = i0; i <= i1; i++) { if (vols[i]) vis.push(vols[i]); }
      vis.sort(function (a, b) { return a - b; });
      var vmax = vis.length ? vis[Math.min(vis.length - 1, Math.floor(vis.length * 0.95))] : 0;
      ctx.strokeStyle = LINE; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(padL, base + 0.5); ctx.lineTo(W - padR, base + 0.5); ctx.stroke();
      if (!vmax) return;
      var count = i1 - i0 + 1;
      var step = Math.max(1, Math.ceil(count / 150));
      ctx.fillStyle = col; ctx.globalAlpha = VOL_ALPHA;
      for (i = i0; i <= i1; i += step) {
        var k2 = Math.min(i1, i + step - 1), sum = 0;
        for (k = i; k <= k2; k++) sum += (vols[k] || 0);
        if (!sum) continue;
        var x0 = xOf(i), x1 = xOf(k2);
        var w = Math.max(1, (x1 - x0) - (step > 1 ? 0 : 0.9));
        var h = Math.max(0.8, (sum / (vmax * step)) * volH);
        ctx.fillRect(x0, base - h, w, h);
      }
      ctx.globalAlpha = 1;
    }

    function drawDates(i0, i1) {
      var days = (utc(dates[i1]) - utc(dates[i0])) / 86400000;
      var mode = days > 1100 ? "y" : (days > 45 ? "my" : "dm");
      ctx.fillStyle = MUTED;
      ctx.font = '11.5px "Noto Naskh Arabic", serif';
      ctx.textBaseline = "alphabetic";
      ctx.direction = "rtl";
      var ticks = 4, seen = {};
      for (var t = 0; t < ticks; t++) {
        var i = Math.round(i0 + (i1 - i0) * t / (ticks - 1));
        var lbl = mode === "y" ? String(dates[i]).slice(0, 4)
                : (mode === "my" ? arMonthYear(dates[i]) : arShort(dates[i]));
        if (seen[lbl]) continue;                 // نفس الشهر مرتين = تسمية واحدة
        seen[lbl] = 1;
        ctx.textAlign = t === 0 ? "left" : (t === ticks - 1 ? "right" : "center");
        var tx = t === 0 ? padL : (t === ticks - 1 ? W - padR : xOf(i));
        ctx.fillText(lbl, tx, H - 4);
      }
    }

    function drawCross(lo, hi) {
      if (cross == null) return;
      var i = clampIdx(Math.round(cross));
      var x = xOf(cross), y = yOf(closes[i], lo, hi);
      ctx.save();
      ctx.beginPath(); ctx.rect(padL, padT, iw(), priceH + gap + volH); ctx.clip();
      ctx.strokeStyle = INK; ctx.globalAlpha = 0.45; ctx.lineWidth = 1;
      if (ctx.setLineDash) ctx.setLineDash([4, 3]);
      ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, H - padB); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(W - padR, y); ctx.stroke();
      if (ctx.setLineDash) ctx.setLineDash([]);
      ctx.globalAlpha = 1;
      ctx.beginPath(); ctx.arc(x, y, 3.4, 0, Math.PI * 2);
      ctx.fillStyle = INK; ctx.fill();
      ctx.restore();
      showTip(i, x, y);
    }

    /* ---------- صندوق القراءة تحت الشارت ---------- */
    function updateReadout(i0, i1) {
      if (!readout) return;
      var lo = Infinity, hi = -Infinity, i;
      for (i = i0; i <= i1; i++) { var c = closes[i]; if (c < lo) lo = c; if (c > hi) hi = c; }
      readout.innerHTML = arDate(dates[i0]) + " ← " + arDate(dates[i1]) + " · " + n0(i1 - i0 + 1) +
        " جلسة · بين " + f2(lo) + " و" + f2(hi) + " جنيه · آخر إغلاق <b>" + f2(closes[i1]) + "</b>";
    }

    /* ---------- التقاطع ---------- */
    var tip = document.createElement("div");
    tip.className = "ctip";
    tip.hidden = true;
    box.appendChild(tip);

    function showTip(i, x, y) {
      var chg = i > 0 ? (closes[i] / closes[i - 1] - 1) * 100 : null;
      var html = "<span>" + arDate(dates[i]) + "</span> · <b dir=\"ltr\">" + f2(closes[i]) + "</b> جنيه";
      if (chg !== null && isFinite(chg)) {
        html += ' <span dir="ltr" style="opacity:.75">(' + (chg > 0 ? "+" : "") + chg.toFixed(2) + "%)</span>";
      }
      if (vols[i]) html += ' · حجم <span dir="ltr">' + n0(vols[i]) + "</span>";
      tip.innerHTML = html;
      var boxRect = box.getBoundingClientRect(), cRect = canvas.getBoundingClientRect();
      var left = x + (cRect.left - boxRect.left);
      var top = y + (cRect.top - boxRect.top) - 8;
      var half = Math.min(110, tip.offsetWidth / 2 || 70);
      left = Math.max(half + 2, Math.min(boxRect.width - half - 2, left));
      if (top < 34) top = y + (cRect.top - boxRect.top) + 28;   // مفيش مساحة فوق: تحت النقطة
      tip.style.left = left + "px";
      tip.style.top = top + "px";
      tip.style.transform = "translate(-50%,-100%)";
      tip.hidden = false;
    }

    function setCross(i) {
      if (i == null) { cross = null; tip.hidden = true; }
      else cross = clampIdx(i);
      draw();
    }

    /* ---------- أزرار المدة ---------- */
    var buttons = Array.prototype.slice.call(box.querySelectorAll(".pr"));
    function defDays() {
      var d = parseInt(box.getAttribute("data-days") || "365", 10);
      return isFinite(d) ? d : 365;
    }
    function startForDays(days) {
      if (!days) return 0;
      var cut = utc(dates[n - 1]) - days * 86400000, i = 0;
      while (i < n && utc(dates[i]) < cut) i++;
      return Math.max(0, Math.min(i, n - 2));
    }
    var periodStart = {};
    function setDays(days) {
      st.a = startForDays(days);
      st.b = n - 1;
      cross = null; pinned = false; tip.hidden = true;
      draw();
    }
    for (var pk = 0; pk < buttons.length; pk++) {
      var _d = parseInt(buttons[pk].getAttribute("data-days") || "0", 10) || 0;
      periodStart[_d] = startForDays(_d);
    }
    function updateButtons() {
      // الزر اللي بيتعلّم هو اللي مداه هو اللي على الشاشة فعلًا. لو السلسلة أقصر من
      // الفترة (سهم ملفه سنتين ومداه «٣ سنين») بيتعلّم الأقرب لطول اللي ظاهر، مش كلهم.
      var atEnd = st.b > n - 1.5;
      var spanDays = (utc(dates[Math.min(n - 1, Math.floor(st.b))]) - utc(dates[Math.max(0, Math.ceil(st.a))])) / 86400000;
      var bestK = -1, bestDiff = Infinity, k, d;
      for (k = 0; k < buttons.length; k++) {
        d = parseInt(buttons[k].getAttribute("data-days") || "0", 10) || 0;
        if (!d) continue;
        var diff = Math.abs(spanDays - d);
        if (diff < bestDiff) { bestDiff = diff; bestK = k; }
      }
      var atAll = atEnd && st.a <= 0.5;
      for (k = 0; k < buttons.length; k++) {
        d = parseInt(buttons[k].getAttribute("data-days") || "0", 10) || 0;
        var on = false;
        if (atEnd) {
          if (!d) on = atAll;
          else if (!atAll && k === bestK) on = bestDiff <= Math.max(8, d * 0.12);
        }
        buttons[k].setAttribute("aria-pressed", on ? "true" : "false");
      }
    }
    for (var bk = 0; bk < buttons.length; bk++) {
      (function (btn) {
        btn.addEventListener("click", function () {
          setDays(parseInt(btn.getAttribute("data-days") || "0", 10) || 0);
        });
      })(buttons[bk]);
    }

    /* ---------- الحركة ---------- */
    var pts = {}, g = null, pinch = null, pressTimer = null;

    function canvasX(e) { return e.clientX - canvas.getBoundingClientRect().left; }
    function xFromClient(cx) { return cx - canvas.getBoundingClientRect().left; }
    function clearPress() { if (pressTimer) { clearTimeout(pressTimer); pressTimer = null; } }

    function zoomBy(factor, ratio) {
      var span = st.b - st.a, minSpan = Math.min(n - 1, MIN_SPAN);
      var ns = Math.max(minSpan, Math.min(n - 1, span * factor));
      var anchor = st.a + span * ratio;
      st.a = anchor - ns * ratio;
      st.b = st.a + ns;
      draw();
    }

    canvas.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
      pts[e.pointerId] = { x: e.clientX, y: e.clientY };
      var ids = Object.keys(pts);
      if (ids.length === 2) {
        clearPress(); g = null;
        var p0 = pts[ids[0]], p1 = pts[ids[1]];
        pinch = {
          d0: Math.max(1, Math.abs(p0.x - p1.x)),
          span: st.b - st.a, a: st.a,
          mid: Math.max(0, Math.min(1, ((p0.x + p1.x) / 2 - canvas.getBoundingClientRect().left - padL) / iw()))
        };
        return;
      }
      if (ids.length === 1) {
        g = { x0: e.clientX, y0: e.clientY, a0: st.a, b0: st.b, moved: false, mode: null };
        if (e.pointerType !== "mouse") {
          clearPress();
          pressTimer = setTimeout(function () {     // ضغط مطوّل: تقاطع بدل تحريك
            if (g && !g.moved) { g.mode = "scrub"; pinned = false; setCross(iOf(xFromClient(g.x0))); }
          }, 300);
        }
      }
    });

    canvas.addEventListener("pointermove", function (e) {
      var p = pts[e.pointerId];
      if (!p) {                                  // ماوس بيعدّي من غير ما يدوس: تقاطع بس
        if (e.pointerType === "mouse") { pinned = false; setCross(iOf(canvasX(e))); }
        return;
      }
      p.x = e.clientX; p.y = e.clientY;
      var ids = Object.keys(pts);
      if (pinch && ids.length >= 2) {
        var p0 = pts[ids[0]], p1 = pts[ids[1]];
        var d = Math.max(1, Math.abs(p0.x - p1.x));
        var span = Math.max(Math.min(n - 1, MIN_SPAN), Math.min(n - 1, pinch.span * (pinch.d0 / d)));
        st.a = pinch.a + pinch.span * pinch.mid - span * pinch.mid;
        st.b = st.a + span;
        draw();
        return;
      }
      if (!g) return;
      var dx = e.clientX - g.x0, dy = e.clientY - g.y0;
      if (!g.moved && (Math.abs(dx) > 5 || Math.abs(dy) > 5)) { g.moved = true; clearPress(); }
      if (g.mode === "scrub") { setCross(iOf(canvasX(e))); return; }
      if (!g.moved) return;
      if (!g.mode) g.mode = Math.abs(dx) >= Math.abs(dy) ? "pan" : "scroll";
      if (g.mode !== "pan") return;              // سحب رأسي: الصفحة هي اللي بتتحرك
      var shift = dx / iw() * (g.b0 - g.a0);
      st.a = g.a0 - shift;
      st.b = g.b0 - shift;
      cross = null; pinned = false; tip.hidden = true;
      draw();
    });

    function release(e) {
      if (pts[e.pointerId]) delete pts[e.pointerId];
      clearPress();
      if (pinch && Object.keys(pts).length < 2) pinch = null;
      if (g && !g.moved && g.mode !== "scrub" && e.type === "pointerup") {
        var i = clampIdx(iOf(canvasX(e)));        // دوسة من غير سحب: تقاطع يفضل ثابت
        if (pinned && Math.abs((cross == null ? -99 : cross) - i) < 1.2) { pinned = false; setCross(null); }
        else { pinned = true; setCross(i); }
      }
      if (!Object.keys(pts).length) g = null;
    }
    canvas.addEventListener("pointerup", release);
    canvas.addEventListener("pointercancel", release);

    canvas.addEventListener("wheel", function (e) {
      if (Math.abs(e.deltaY) < 1) return;
      e.preventDefault();
      var r = canvas.getBoundingClientRect();
      var ratio = Math.max(0, Math.min(1, (e.clientX - r.left - padL) / iw()));
      pinned = false;
      zoomBy(e.deltaY > 0 ? 1.18 : 0.85, ratio);
    }, { passive: false });

    canvas.addEventListener("dblclick", function (e) { e.preventDefault(); setDays(defDays()); });
    canvas.addEventListener("contextmenu", function (e) { e.preventDefault(); });

    canvas.addEventListener("keydown", function (e) {
      var span = st.b - st.a, step = Math.max(1, span * 0.12), handled = true;
      if (e.key === "ArrowRight") { st.a -= step; st.b -= step; }
      else if (e.key === "ArrowLeft") { st.a += step; st.b += step; }
      else if (e.key === "+" || e.key === "=") { zoomBy(0.8, 0.5); }
      else if (e.key === "-" || e.key === "_") { zoomBy(1.25, 0.5); }
      else if (e.key === "Home") { setDays(0); return; }
      else handled = false;
      if (handled) { e.preventDefault(); draw(); }
    });

    /* ---------- التشغيل ---------- */
    function draw() {
      clamp();
      ctx.clearRect(0, 0, W, H);
      var b = bounds(), i0 = b[0], i1 = b[1];
      var yr = yRange(i0, i1), lo = yr[0], hi = yr[1];
      var col = closes[i1] >= closes[i0] ? GOOD : BAD;
      drawSpans(lo, hi);
      drawGrid(lo, hi);
      drawMA(ma200, "#5b5b8a", lo, hi, i0, i1);
      drawMA(ma50, "#8a6d1f", lo, hi, i0, i1);
      drawPrice(col, lo, hi, i0, i1);
      drawLastClose(col, lo, hi);
      drawVolume(col, i0, i1);
      drawDates(i0, i1);
      drawCross(lo, hi);
      updateReadout(i0, i1);
      updateButtons();
    }

    measure();
    if (staticBox) staticBox.hidden = true;
    canvas.hidden = false;
    setDays(defDays());

    var rt = null;
    function onResize() {
      if (rt) clearTimeout(rt);
      rt = setTimeout(function () { measure(); draw(); }, 80);
    }
    if (window.ResizeObserver) { new ResizeObserver(onResize).observe(canvas); }
    else { window.addEventListener("resize", onResize); }
  }

  var all = document.querySelectorAll("[data-stockchart]");
  for (var k = 0; k < all.length; k++) init(all[k]);
})();
