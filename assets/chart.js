/* chart.js — شارت بيتسحب بالإصبع وبالماوس، من غير أي مكتبة ومن غير أي سيرفر.
   البيانات جوه الصفحة نفسها (script type="application/json")، فالشارت بيشتغل حتى لو
   النت قطع بعد ما الصفحة وصلت. الأرقام اللي تحت الشارت مكتوبة في الـHTML وقت البناء،
   والشارت ده طبقة زيادة فوقيها: لو الجافاسكريبت ماشتغلش، الـSVG الثابت اللي في الصفحة بيفضل زي ما هو.

   السحب: إصبع واحد أو ماوس. الزوم: إصبعين، أو عجلة الماوس. الأزرار: شهر / ٣ شهور / سنة / الكل. */
(function () {
  "use strict";
  var MIN_POINTS = 8;

  function monthsAr(iso) {
    var M = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"];
    var p = String(iso || "").split("-");
    if (p.length < 3) return String(iso || "");
    return Number(p[2]) + " " + M[Number(p[1]) - 1] + " " + p[0];
  }
  function f2(v) { return Number(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

  document.querySelectorAll("[data-chart]").forEach(function (box) {
    var src = document.getElementById(box.getAttribute("data-chart"));
    if (!src) return;
    var data;
    try { data = JSON.parse(src.textContent); } catch (e) { return; }
    var dates = data.dates || [], closes = data.closes || [];
    if (dates.length < 3 || closes.length !== dates.length) return;

    var svg = box.querySelector("svg");
    var poly = box.querySelector("polyline");
    var area = box.querySelector("polygon");
    var loLabel = box.querySelector(".ax.lo"), hiLabel = box.querySelector(".ax.hi");
    var readout = box.querySelector(".readout");
    var buttons = box.querySelectorAll("[data-range]");
    if (!svg || !poly || !area) return;

    var W = 360, H = 140, padL = 6, padR = 6, padT = 10, padB = 20;
    var iw = W - padL - padR, ih = H - padT - padB;

    var n = dates.length;
    var st = { start: Math.max(0, n - 120), end: n - 1 };

    function idxForDays(days) {
      if (!days) return 0;
      var last = new Date(dates[n - 1] + "T00:00:00Z").getTime();
      var cut = last - days * 86400000;
      for (var i = 0; i < n; i++) {
        if (new Date(dates[i] + "T00:00:00Z").getTime() >= cut) return i;
      }
      return 0;
    }

    function clamp() {
      var span = st.end - st.start;
      if (span < MIN_POINTS - 1) {
        var mid = (st.start + st.end) / 2;
        st.start = Math.round(mid - (MIN_POINTS - 1) / 2);
        st.end = st.start + MIN_POINTS - 1;
      }
      if (st.start < 0) { st.end -= st.start; st.start = 0; }
      if (st.end > n - 1) { st.start -= (st.end - (n - 1)); st.end = n - 1; }
      if (st.start < 0) st.start = 0;
    }

    function draw() {
      clamp();
      var a = st.start, b = st.end;
      var lo = Infinity, hi = -Infinity;
      for (var i = a; i <= b; i++) { var c = closes[i]; if (c < lo) lo = c; if (c > hi) hi = c; }
      if (!isFinite(lo) || !isFinite(hi)) return;
      if (hi <= lo) hi = lo + 1;
      var span = b - a;
      var pts = [], poly2 = [];
      for (var j = 0; j <= span; j++) {
        var x = padL + iw * (span ? j / span : 0);
        var y = padT + ih * (1 - (closes[a + j] - lo) / (hi - lo));
        pts.push(x.toFixed(1) + "," + y.toFixed(1));
      }
      poly2 = pts.join(" ");
      poly.setAttribute("points", poly2);
      area.setAttribute("points", padL + "," + (padT + ih) + " " + poly2 + " " + (padL + iw) + "," + (padT + ih));
      var up = closes[b] >= closes[a];
      var col = up ? "#3ecf8e" : "#ff6b6b";
      poly.setAttribute("stroke", col);
      area.setAttribute("fill", col);
      if (loLabel) loLabel.textContent = "أقل " + f2(lo);
      if (hiLabel) hiLabel.textContent = "أعلى " + f2(hi);
      if (readout) {
        readout.textContent = monthsAr(dates[a]) + " ← " + monthsAr(dates[b]) +
          " · من " + f2(lo) + " لـ " + f2(hi) + " جنيه · " + (b - a + 1) + " جلسة";
      }
      buttons.forEach(function (btn) {
        var r = btn.getAttribute("data-range");
        var on = (r === "1m" && a === idxForDays(30)) || (r === "3m" && a === idxForDays(91)) ||
                 (r === "1y" && a === idxForDays(365)) || (r === "all" && a === 0);
        btn.classList.toggle("on", on);
      });
    }

    /* ---------- السحب والزوم ---------- */
    var pointers = {}, lastX = null, lastDist = null, dragged = false;

    function pxToPoints(dx) {
      var span = st.end - st.start;
      return Math.round(-dx / iw * span);
    }
    function shift(k) {
      st.start += k; st.end += k; draw();
    }
    function zoomAt(factor, atRatio) {
      var span = st.end - st.start;
      var newSpan = Math.max(MIN_POINTS - 1, Math.min(n - 1, Math.round(span * factor)));
      var anchor = st.start + span * (atRatio == null ? 0.5 : atRatio);
      st.start = Math.round(anchor - newSpan * (atRatio == null ? 0.5 : atRatio));
      st.end = st.start + newSpan;
      draw();
    }

    svg.addEventListener("pointerdown", function (e) {
      pointers[e.pointerId] = e;
      try { svg.setPointerCapture(e.pointerId); } catch (err) {}
      lastX = e.clientX; dragged = false;
      if (Object.keys(pointers).length === 2) {
        var p = Object.values(pointers);
        lastDist = Math.abs(p[0].clientX - p[1].clientX);
      }
    });
    svg.addEventListener("pointermove", function (e) {
      if (!pointers[e.pointerId]) return;
      pointers[e.pointerId] = e;
      var keys = Object.keys(pointers);
      if (keys.length === 2) {
        var p = Object.values(pointers);
        var dist = Math.abs(p[0].clientX - p[1].clientX);
        if (lastDist && dist > 0) { zoomAt(lastDist / dist); dragged = true; }
        lastDist = dist;
        return;
      }
      if (lastX == null) return;
      var dx = e.clientX - lastX;
      lastX = e.clientX;
      if (Math.abs(dx) > 0) { dragged = true; shift(pxToPoints(dx)); }
    });
    function release(e) {
      delete pointers[e.pointerId];
      if (Object.keys(pointers).length === 0) { lastX = null; lastDist = null; }
      else if (Object.keys(pointers).length === 1) {
        var k = Object.values(pointers)[0]; lastX = k.clientX; lastDist = null;
      }
    }
    svg.addEventListener("pointerup", release);
    svg.addEventListener("pointercancel", release);
    svg.addEventListener("pointerleave", function (e) { if (!pointers[e.pointerId]) return; });

    svg.addEventListener("wheel", function (e) {
      if (Math.abs(e.deltaY) < 1) return;
      e.preventDefault();
      var r = svg.getBoundingClientRect();
      var ratio = Math.min(1, Math.max(0, (e.clientX - r.left) / (r.width || 1)));
      /* في RTL، يسار الشارت = آخر البيانات */
      zoomAt(e.deltaY > 0 ? 1.15 : 0.87, 1 - ratio);
    }, { passive: false });

    svg.addEventListener("dblclick", function () { st.start = Math.max(0, n - 120); st.end = n - 1; draw(); });

    buttons.forEach(function (btn) {
      btn.addEventListener("click", function () {
        var r = btn.getAttribute("data-range");
        st.start = r === "all" ? 0 : idxForDays({ "1m": 30, "3m": 91, "1y": 365 }[r] || 30);
        st.end = n - 1;
        draw();
      });
    });

    box.classList.add("live");
    draw();
  });
})();
