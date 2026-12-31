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
    // Mini dials use every available numeric experimental component score,
    // regardless of eligibility/validation. Missing scores are omitted, never zero-filled.
    // Shared CLIENT metrics remain explicitly identified as market-wide inputs.
    function miniIndexGauge(name) {
      var instrument = instruments[name] || {};
      var breakdown = instrument.component_breakdown || {};
      var experimental = breakdown.experimental_combined_components || {};
      var weights = breakdown.experimental_combined_weights || {};
      var weightedTotal = 0, weightTotal = 0, used = [];
      // Keep all six research components independent. A missing or malformed
      // component is isolated; it must never stop the other components.
      var componentKeys = [
        "eod_option_oi", "atm_ce_pe", "client_ce_pe",
        "client_futures", "index_futures", "stock_basket"
      ];
      componentKeys.forEach(function (key) {
        try {
          var component = experimental[key];
          if (!component || typeof component !== "object") return;
          // EOD Option OI and ATM CE/PE come from the same option-chain archive.
          // Prefer the more granular ATM CE/PE diagnostic when it has a valid
          // numeric score; use EOD Option OI only as a fallback when ATM is absent.
          if (key === "eod_option_oi") {
            var atmComponent = experimental.atm_ce_pe;
            var atmScore = atmComponent && typeof atmComponent === "object"
              ? num(atmComponent.score) : null;
            if (atmScore !== null && atmScore >= -10 && atmScore <= 10) return;
            if (typeof component.withheld_reason === "string" &&
                component.withheld_reason.toLowerCase().indexOf("overlap guard") !== -1) return;
          }
          var componentScore = num(component.score);
          var weight = num(weights[key]);
          if (componentScore === null || weight === null || weight <= 0 ||
              componentScore < -10 || componentScore > 10) return;
          weightedTotal += componentScore * weight;
          weightTotal += weight;
          used.push(key);
        } catch (error) {
          // Isolate this component; continue calculating the remaining five.
        }
      });
      var raw = weightTotal > 0 ? weightedTotal / weightTotal : null;
      var eodFinal = breakdown.provisional_final || {};
      var eodRaw = eodFinal.status === "available" ? num(eodFinal.score) : null;
      var change = num(instrument.change_pct);
      var mapped = raw === null ? 50 : Math.max(0, Math.min(100, (raw + 10) * 5));
      var radians = Math.PI * (1 - mapped / 100);
      var needleX = 50 + 35 * Math.cos(radians);
      var needleY = 44 - 35 * Math.sin(radians);
      var state = raw === null ? "SCORE HOLD" : raw >= 2 ? "BULLISH" : raw <= -2 ? "BEARISH" : "NEUTRAL";
      var tone = raw === null ? "#8fa8c4" : raw >= 2 ? "#35d07f" : raw <= -2 ? "#ff5d68" : "#ffbf47";
      var basis = raw === null ? "RESEARCH ONLY · 6 घटक निगरानी में" : "RESEARCH ONLY · " + used.length + "/6 घटक";
      var hasSharedClient = used.indexOf("client_ce_pe") !== -1 || used.indexOf("client_futures") !== -1;
      var sharedLabel = hasSharedClient ? "CLIENT डेटा साझा बाजार-स्तर का" : "केवल उपलब्ध इंडेक्स डेटा";
      var validationLabel = "VALIDATION PENDING · अभी अप्रमाणित";
      var scoreLabel = raw === null ? "--" : (raw > 0 ? "+" : "") + raw.toFixed(2);
      var priceLabel = change === null ? "Price —" : "Price " + (change > 0 ? "+" : "") + change.toFixed(2) + "%";
      var eodLabel = eodRaw === null ? "EOD OI —" : "EOD OI " + (eodRaw > 0 ? "+" : "") + eodRaw.toFixed(2) + " · provisional";
      return '<div class="tcg-mini" aria-label="' + name + ' ' + scoreLabel + ' ' + state + '">' +
        '<b>' + name + '</b>' +
        '<svg viewBox="0 0 100 54" role="img" aria-label="' + name + ' experimental research signal dial">' +
        '<path d="M15 44 A35 35 0 0 1 85 44" fill="none" stroke="rgba(160,180,210,.22)" stroke-width="7" stroke-linecap="round"/>' +
        (raw === null ? '' : '<path d="M15 44 A35 35 0 0 1 85 44" pathLength="100" fill="none" stroke="' + tone + '" stroke-width="5" stroke-linecap="round" stroke-dasharray="' + mapped + ' 100"/>') +
        (raw === null ? '' : '<path d="M50 44 L' + needleX.toFixed(1) + ' ' + needleY.toFixed(1) + '" stroke="' + tone + '" stroke-width="2.5" stroke-linecap="round"/>') +
        '<circle cx="50" cy="44" r="3" fill="#f5c542"/></svg>' +
        '<strong style="color:' + tone + '">' + scoreLabel + '</strong>' +
        '<span class="tcg-mini-state" style="color:' + tone + '">' + state + '</span>' +
        '<small>' + basis + '</small><small>' + validationLabel + '</small><small>' + sharedLabel + '</small><small>' + eodLabel + '</small><small>' + priceLabel + '</small></div>';
    }
    var miniGaugesHtml = '<div class="tcg-mini-row" aria-label="तीनों इंडेक्स के अलग-अलग स्कोर">' +
      indexes.map(miniIndexGauge).join("") + '</div>';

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
      '<div class="tcg-foot">' + (score === null ? "कम-से-कम 2 वैध घटक मिलने पर ही स्कोर बनेगा।" : "अंतिम PDMP डेटा: " + updatedLabel + " · मौजूदा स्कैन डेटा") + '</div>' + miniGaugesHtml + '</section>';

    var style = '<style id="trinetra-crowd-gauge-style">' +
      '.trinetra-crowd-gauge{margin:0 0 14px;padding:12px;border:1px solid rgba(0,168,255,.5);border-radius:14px;background:linear-gradient(180deg,rgba(5,20,43,.92),rgba(2,9,22,.96));box-shadow:inset 0 0 14px rgba(0,168,255,.08)}' +
      '.tcg-head{display:flex;justify-content:space-between;align-items:center;gap:8px;color:#f5c542;font-weight:900;font-size:15px;flex-wrap:wrap}.tcg-scope{font-size:10px;color:#8fcfff;letter-spacing:.4px}' +
      '.tcg-meter{width:100%;max-width:270px;margin:0 auto;position:relative;text-align:center}.tcg-meter svg{display:block;width:100%;height:auto}.tcg-score{margin-top:-34px;font-size:32px;font-weight:900;line-height:1}.tcg-score small{font-size:12px;color:#d6e4f0;margin-left:3px}.tcg-label{font-size:14px;font-weight:900;margin-top:4px}' +
      '.tcg-parts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin-top:12px}.tcg-parts>div{min-width:0;padding:7px;border-radius:9px;background:rgba(10,35,65,.72);border:1px solid rgba(100,160,220,.18)}.tcg-parts b{display:block;color:#e7f2ff;font-size:11px;margin-bottom:4px}.tcg-parts span{display:block;color:#a9c5df;font-size:10px;line-height:1.35;overflow-wrap:anywhere}.tcg-foot{text-align:center;color:#8fa8c4;font-size:10px;margin-top:9px}' +
      '.tcg-mini-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin-top:9px}.tcg-mini{min-width:0;text-align:center;padding:7px 4px 6px;border-radius:10px;background:rgba(10,35,65,.72);border:1px solid rgba(100,160,220,.2)}.tcg-mini>b{display:block;color:#e7f2ff;font-size:11px;letter-spacing:.3px}.tcg-mini svg{display:block;width:100%;max-width:105px;height:auto;margin:1px auto -2px}.tcg-mini>strong{display:block;font-size:15px;line-height:1.1;font-variant-numeric:tabular-nums}.tcg-mini-state{display:block;font-size:9px;font-weight:900;margin-top:2px}.tcg-mini small{display:block;color:#9fb8d2;font-size:8px;line-height:1.25;margin-top:3px;overflow-wrap:anywhere}' +
      '@media(max-width:420px){.tcg-parts{gap:4px}.tcg-parts>div{padding:6px 4px}.tcg-parts b{font-size:10px}.tcg-parts span{font-size:9px}.tcg-head{font-size:13px}.tcg-mini-row{gap:4px}.tcg-mini{padding:6px 2px}.tcg-mini>b{font-size:10px}.tcg-mini>strong{font-size:13px}.tcg-mini small{font-size:7px}}' +
      '</style>';
    if (!document.getElementById("trinetra-crowd-gauge-style")) document.head.insertAdjacentHTML("beforeend", style);
    var old = box.querySelector(".trinetra-crowd-gauge");
    if (old) old.remove();
    box.innerHTML = html;
  };
})();