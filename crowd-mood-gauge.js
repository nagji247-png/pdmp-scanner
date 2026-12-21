(function () {
  "use strict";

  // Display-only Crowd Mood gauge. It consumes the data.json object already
  // loaded by dashboard-main.js. This file performs no fetch/API/scan.
  window.renderTrinetraCrowdGauge = function (data) {
    var box = document.getElementById("crowd-gauge");
    if (!box || !data || typeof data !== "object") return;

    var indexes = ["NIFTY", "SENSEX", "BANKNIFTY"];
    var instruments = data.instruments || {};
    var retailRecord = data.participant_oi || {};
    var client = retailRecord.participants && retailRecord.participants.CLIENT || {};

    function num(value) {
      if (value === null || value === undefined || value === "" || typeof value === "boolean") return null;
      var n = Number(value);
      return Number.isFinite(n) ? n : null;
    }
    function clamp(value) { return Math.max(-1, Math.min(1, value)); }
    function dateOnly(value) {
      if (!value) return null;
      var s = String(value);
      var m = s.match(/^(\d{4})-(\d{2})-(\d{2})/);
      if (m) return new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
      m = s.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
      if (m) return new Date(Date.UTC(Number(m[3]), Number(m[2]) - 1, Number(m[1])));
      return null;
    }
    function validRetail() {
      if (retailRecord.ok !== true || retailRecord.stale === true ||
          retailRecord.provenance_status !== "sha256_verified") return null;
      var observed = dateOnly(retailRecord.date);
      var updated = dateOnly(data.updated);
      if (!observed || !updated) return null;
      var ageDays = Math.floor((updated.getTime() - observed.getTime()) / 86400000);
      if (ageDays < 0 || ageDays > 4) return null;
      var ceLong = num(client.index_call_long), ceShort = num(client.index_call_short);
      var peLong = num(client.index_put_long), peShort = num(client.index_put_short);
      if ([ceLong, ceShort, peLong, peShort].some(function (v) { return v === null || v < 0; })) return null;
      var ceTotal = ceLong + ceShort, peTotal = peLong + peShort;
      if (ceTotal <= 0 || peTotal <= 0) return null;
      var cePct = ceLong / ceTotal * 100;
      var pePct = peLong / peTotal * 100;
      return { value: clamp((cePct - pePct) / 20), cePct: cePct, pePct: pePct, date: retailRecord.date, ageDays: ageDays };
    }

    function aggregatePrice() {
      var values = indexes.map(function (name) { return num((instruments[name] || {}).change_pct); });
      var dates = indexes.map(function (name) { return String((instruments[name] || {}).price_as_of || ""); });
      if (values.some(function (v) { return v === null; }) || !dates[0] || dates.some(function (d) { return d !== dates[0]; })) return null;
      return { value: clamp((values.reduce(function (a, b) { return a + b; }, 0) / values.length) / 1), averagePct: values.reduce(function (a, b) { return a + b; }, 0) / values.length, date: dates[0] };
    }

    function aggregateNews() {
      var values = indexes.map(function (name) { return num((instruments[name] || {}).experimental_news_score); })
        .filter(function (v) { return v !== null; });
      if (values.length < 2) return null;
      var average = values.reduce(function (a, b) { return a + b; }, 0) / values.length;
      return { value: clamp(average / 5), average: average, coverage: values.length };
    }

    var retail = validRetail();
    var price = aggregatePrice();
    var news = aggregateNews();
    var parts = [retail && retail.value, news && news.value, price && price.value]
      .filter(function (v) { return v !== null && v !== undefined; });
    var score = null, label = "पर्याप्त डेटा नहीं", pos = 0, neg = 0;
    if (parts.length >= 2) {
      var average = parts.reduce(function (a, b) { return a + b; }, 0) / parts.length;
      score = Math.round(average * 50 + 50);
      pos = parts.filter(function (v) { return v > 0.1; }).length;
      neg = parts.filter(function (v) { return v < -0.1; }).length;
      if (pos >= 2 && pos > neg) label = "बुलिश भीड़";
      else if (neg >= 2 && neg > pos) label = "बियरिश भीड़";
      else label = "सोच बँटी हुई";
    }

    var color = label === "बुलिश भीड़" ? "#35d07f" : label === "बियरिश भीड़" ? "#ff5d68" : "#ffbf47";
    var angle = score === null ? 0 : (score - 50) * 1.8;
    var scoreText = score === null ? "--" : String(score);
    var retailText = retail ? "CE " + retail.cePct.toFixed(1) + "% · PE " + retail.pePct.toFixed(1) + "% · " + retail.date : "रात का सत्यापित Retail डेटा उपलब्ध नहीं";
    var priceText = price ? (price.averagePct > 0 ? "+" : "") + price.averagePct.toFixed(2) + "% औसत · " + price.date : "तीनों इंडेक्स की समान तारीख वाली Price उपलब्ध नहीं";
    var newsText = news ? (news.average > 0 ? "+" : "") + news.average.toFixed(2) + " औसत · " + news.coverage + "/3 इंडेक्स" : "कम-से-कम 2 इंडेक्स का News डेटा चाहिए";
    var updatedDate = data.updated ? new Date(data.updated) : null;
    var updatedLabel = "—";
    if (updatedDate && Number.isFinite(updatedDate.getTime())) {
      var timestampParts = new Intl.DateTimeFormat("en-GB", {
        timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric",
        hour: "2-digit", minute: "2-digit", hour12: true
      }).formatToParts(updatedDate);
      var timestampPart = function (type) {
        return (timestampParts.find(function (part) { return part.type === type; }) || {}).value || "";
      };
      updatedLabel = timestampPart("day") + "-" + timestampPart("month") + "-" + timestampPart("year") + "/" +
        timestampPart("hour") + ":" + timestampPart("minute") + " " + timestampPart("dayPeriod").toUpperCase();
    }
    var html = '<section class="trinetra-crowd-gauge" aria-label="संयुक्त Crowd Mood">' +
      '<div class="tcg-head"><span>🔱 संयुक्त Crowd Mood</span><span class="tcg-scope">NIFTY · SENSEX · BANKNIFTY</span></div>' +
      '<div class="tcg-meter"><svg viewBox="0 0 240 150" role="img" aria-label="Crowd Mood score ' + scoreText + ' out of 100">' +
      '<defs><linearGradient id="tcg-gradient" x1="0%" y1="0%" x2="100%" y2="0%"><stop offset="0%" stop-color="#ff5d68"/><stop offset="50%" stop-color="#ffbf47"/><stop offset="100%" stop-color="#35d07f"/></linearGradient></defs>' +
      '<path d="M25 120 A95 95 0 0 1 215 120" fill="none" stroke="rgba(160,180,210,.18)" stroke-width="15" stroke-linecap="round"/>' +
      '<path d="M25 120 A95 95 0 0 1 215 120" fill="none" stroke="url(#tcg-gradient)" stroke-width="10" stroke-linecap="round"/>' +
      '<g transform="rotate(' + angle + ' 120 120)"><path d="M120 120 L120 43" stroke="' + color + '" stroke-width="4" stroke-linecap="round"/><circle cx="120" cy="120" r="7" fill="#f5c542" stroke="#fff1b0" stroke-width="2"/></g>' +
      '<text x="24" y="143" fill="#ff7b83" font-size="10">0</text><text x="120" y="18" fill="#dce8f8" font-size="10" text-anchor="middle">50</text><text x="216" y="143" fill="#55df91" font-size="10" text-anchor="end">100</text></svg>' +
      '<div class="tcg-score" style="color:' + color + '">' + scoreText + '<small>/100</small></div><div class="tcg-label" style="color:' + color + '">' + label + '</div></div>' +
      '<div class="tcg-parts"><div><b>Retail · रात का डेटा</b><span>' + retailText + '</span></div><div><b>Price · तीन इंडेक्स</b><span>' + priceText + '</span></div><div><b>News · तीन इंडेक्स</b><span>' + newsText + '</span></div></div>' +
      '<div class="tcg-foot">' + (score === null ? "कम-से-कम 2 वैध घटक मिलने पर ही स्कोर बनेगा।" : "अंतिम PDMP डेटा: " + updatedLabel + " · मौजूदा स्कैन डेटा") + '</div></section>';

    var style = '<style id="trinetra-crowd-gauge-style">' +
      '.trinetra-crowd-gauge{margin:0 0 14px;padding:12px;border:1px solid rgba(0,168,255,.5);border-radius:14px;background:linear-gradient(180deg,rgba(5,20,43,.92),rgba(2,9,22,.96));box-shadow:inset 0 0 14px rgba(0,168,255,.08)}' +
      '.tcg-head{display:flex;justify-content:space-between;align-items:center;gap:8px;color:#f5c542;font-weight:900;font-size:15px;flex-wrap:wrap}.tcg-scope{font-size:10px;color:#8fcfff;letter-spacing:.4px}' +
      '.tcg-meter{width:100%;max-width:270px;margin:0 auto;position:relative;text-align:center}.tcg-meter svg{display:block;width:100%;height:auto}.tcg-score{margin-top:-34px;font-size:32px;font-weight:900;line-height:1}.tcg-score small{font-size:12px;color:#d6e4f0;margin-left:3px}.tcg-label{font-size:14px;font-weight:900;margin-top:4px}' +
      '.tcg-parts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin-top:12px}.tcg-parts>div{min-width:0;padding:7px;border-radius:9px;background:rgba(10,35,65,.72);border:1px solid rgba(100,160,220,.18)}.tcg-parts b{display:block;color:#e7f2ff;font-size:11px;margin-bottom:4px}.tcg-parts span{display:block;color:#a9c5df;font-size:10px;line-height:1.35;overflow-wrap:anywhere}.tcg-foot{text-align:center;color:#8fa8c4;font-size:10px;margin-top:9px}' +
      '@media(max-width:420px){.tcg-parts{gap:4px}.tcg-parts>div{padding:6px 4px}.tcg-parts b{font-size:10px}.tcg-parts span{font-size:9px}.tcg-head{font-size:13px}}' +
      '</style>';
    if (!document.getElementById("trinetra-crowd-gauge-style")) document.head.insertAdjacentHTML("beforeend", style);
    var old = box.querySelector(".trinetra-crowd-gauge");
    if (old) old.remove();
    box.innerHTML = html;
  };
})();