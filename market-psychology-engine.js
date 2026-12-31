(function () {
  "use strict";

  // Experimental, display-only psychology signals. Uses the existing PDMP
  // data.json snapshot; it performs no fetch, scan, or production-score writes.
  function number(value) {
    if (value === null || value === undefined || value === "" || typeof value === "boolean") return null;
    var n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  function clamp(value, min, max) { return Math.max(min, Math.min(max, value)); }
  function escapeHtml(value) { return String(value).replace(/[&<>"']/g, function (ch) { if (ch === "&") return "&amp;"; if (ch === "<") return "&lt;"; if (ch === ">") return "&gt;"; if (ch === '"') return "&quot;"; return "&#39;"; }); }
  function pct(value) { return value === null ? "—" : Math.round(value) + "/100"; }
  function signed(value) { return value === null ? "—" : (value > 0 ? "+" : "") + value.toFixed(2); }
  function direction(value, threshold) {
    if (value === null || Math.abs(value) < threshold) return 0;
    return value > 0 ? 1 : -1;
  }
  function labelDirection(value) {
    return value > 0 ? "बुलिश" : value < 0 ? "बेयरिश" : "तटस्थ";
  }

  function calculate(data) {
    var mood = data.crowd_mood || {};
    var trends = data.trends || {};
    var retailRecord = data.participant_oi || {};
    var client = retailRecord.participants && retailRecord.participants.CLIENT || {};
    var newsValues = ["NIFTY", "SENSEX", "BANKNIFTY"]
      .map(function (name) { return number((data.instruments && data.instruments[name] || {}).experimental_news_score); })
      .filter(function (value) { return value !== null; });

    // Retail is accepted only from the verified official participant snapshot.
    var retail = null;
    if (retailRecord.ok === true && retailRecord.stale !== true &&
        retailRecord.provenance_status === "sha256_verified") {
      var ceLong = number(client.index_call_long), ceShort = number(client.index_call_short);
      var peLong = number(client.index_put_long), peShort = number(client.index_put_short);
      if ([ceLong, ceShort, peLong, peShort].every(function (v) { return v !== null && v >= 0; }) &&
          ceLong + ceShort > 0 && peLong + peShort > 0) {
        var cePct = ceLong / (ceLong + ceShort) * 100;
        var pePct = peLong / (peLong + peShort) * 100;
        retail = clamp((cePct - pePct) / 20, -1, 1);
      }
    }

    // Trends supplies crowd belief; it is not treated as actual positioning.
    var belief = null;
    if (mood.ok === true && mood.stale !== true &&
        Number.isFinite(number(mood.combined_directional_bullish_pct)) &&
        Number.isFinite(number(mood.combined_directional_bearish_pct))) {
      belief = clamp((number(mood.combined_directional_bullish_pct) -
        number(mood.combined_directional_bearish_pct)) / 100, -1, 1);
    } else if (mood.ok === true && mood.stale !== true &&
        number(mood.bullish_pct) !== null && number(mood.bearish_pct) !== null) {
      belief = clamp((number(mood.bullish_pct) - number(mood.bearish_pct)) / 100, -1, 1);
    }

    var news = newsValues.length >= 2
      ? clamp((newsValues.reduce(function (a, b) { return a + b; }, 0) / newsValues.length) / 5, -1, 1)
      : null;

    // FOMO: a rising bullish-search share, not simply a bullish market.
    var slots = trends.daily_slots && trends.daily_slots.slots || {};
    var slotRows = Object.keys(slots).map(function (key) {
      var row = slots[key];
      return row && row.status === "success" && number(row.crowd_pct) !== null
        ? { key: key, time: row.time || key, value: number(row.crowd_pct), stamp: Date.parse(row.source_data_time || "") }
        : null;
    }).filter(Boolean).sort(function (a, b) {
      if (Number.isFinite(a.stamp) && Number.isFinite(b.stamp)) return a.stamp - b.stamp;
      return a.key.localeCompare(b.key);
    });
    var fomo = null, fomoCoverage = slotRows.length;
    if (slotRows.length >= 3) {
      var rise = slotRows[slotRows.length - 1].value - slotRows[0].value;
      var latestBullShare = number(mood.bullish_pct);
      if (latestBullShare === null) latestBullShare = slotRows[slotRows.length - 1].value;
      fomo = Math.round(clamp((Math.max(0, rise) / 25) * 0.6 +
        (clamp(latestBullShare, 0, 100) / 100) * 0.4, 0, 1) * 100);
    }

    // Herd: agreement among three independent lenses (belief, retail, news).
    var lenses = [belief, retail, news].map(function (value) {
      return direction(value, 0.10);
    }).filter(function (value) { return value !== 0; });
    var herd = null, herdDirection = 0;
    if (lenses.length === 3) {
      var bull = lenses.filter(function (v) { return v > 0; }).length;
      var bear = lenses.filter(function (v) { return v < 0; }).length;
      herd = Math.round(Math.max(bull, bear) / 3 * 100);
      herdDirection = bull > bear ? 1 : bear > bull ? -1 : 0;
    }

    // Belief-position gap: disagreement between search sentiment and CLIENT
    // option positioning. A gap is a conflict signal, not a trade direction.
    var beliefPositionGap = belief !== null && retail !== null
      ? Math.round(clamp(Math.abs(belief - retail) / 2, 0, 1) * 100)
      : null;

    // Capitulation watch: one-session CLIENT option-net shift scaled against
    // prior-day option OI. It is explicitly provisional, never "confirmed".
    var changes = retailRecord.changes && retailRecord.changes.by_group &&
      retailRecord.changes.by_group.CLIENT || {};
    var previousClient = data.participant_oi_previous_day &&
      data.participant_oi_previous_day.participants &&
      data.participant_oi_previous_day.participants.CLIENT || {};
    var deltaCallLong = number(changes.index_call_long);
    var deltaCallShort = number(changes.index_call_short);
    var deltaPutLong = number(changes.index_put_long);
    var deltaPutShort = number(changes.index_put_short);
    var previousTotal = [
      previousClient.index_call_long, previousClient.index_call_short,
      previousClient.index_put_long, previousClient.index_put_short
    ].map(number);
    var capitulation = null, capitulationDirection = 0;
    if (retailRecord.changes && retailRecord.changes.ok === true &&
        data.participant_oi_previous_day && data.participant_oi_previous_day.ok === true &&
        data.participant_oi_previous_day.provenance_status === "sha256_verified" &&
        [deltaCallLong, deltaCallShort, deltaPutLong, deltaPutShort].every(function (v) { return v !== null; }) &&
        previousTotal.every(function (v) { return v !== null && v >= 0; })) {
      var previousOi = previousTotal.reduce(function (a, b) { return a + b; }, 0);
      var bearishShift = -(deltaCallLong - deltaCallShort) + (deltaPutLong - deltaPutShort);
      if (previousOi > 0) {
        capitulation = Math.round(clamp(Math.abs(bearishShift) / previousOi / 0.05, 0, 1) * 100);
        capitulationDirection = bearishShift > 0 ? -1 : bearishShift < 0 ? 1 : 0;
      }
    }

    return {
      fomo: fomo, fomoCoverage: fomoCoverage,
      herd: herd, herdDirection: herdDirection,
      gap: beliefPositionGap, belief: belief, retail: retail,
      capitulation: capitulation, capitulationDirection: capitulationDirection,
      news: news, trendTime: mood.source_data_time || trends.source_data_time || null,
      retailDate: retailRecord.date || null,
      slotCount: slotRows.length
    };
  }

  window.renderTrinetraMarketPsychology = function (data) {
    var host = document.getElementById("crowd-content");
    if (!host || !data || typeof data !== "object") return;
    var result = calculate(data);
    var existing = document.getElementById("trinetra-psychology");
    if (existing) existing.remove();

    function metric(title, score, detail, tone) {
      var shown = pct(score);
      return '<div class="tmp-metric"><b>' + title + '</b><strong class="' + tone + '">' +
        shown + '</strong><span>' + detail + '</span></div>';
    }
    var fomoDetail = result.fomo === null
      ? "कम-से-कम 3 सफल Trends स्लॉट चाहिए"
      : result.fomoCoverage + " सफल स्लॉट · बुलिश खोज की बढ़त";
    var herdDetail = result.herd === null
      ? "Retail, News और Search के तीनों संकेत चाहिए"
      : "तीन में से " + Math.round(result.herd / 100 * 3) + " संकेत " + labelDirection(result.herdDirection) + " दिशा में";
    var gapDetail = result.gap === null
      ? "Search belief और Retail positioning दोनों चाहिए"
      : "Search " + labelDirection(result.belief) + " · Retail " + labelDirection(result.retail);
    var capDetail = result.capitulation === null
      ? "दो सत्यापित सत्रों का OI बदलाव उपलब्ध नहीं"
      : "एक-सत्र OI बदलाव · " + labelDirection(result.capitulationDirection) + " दबाव · provisional";
    var html = '<section id="trinetra-psychology" class="tmp-panel" aria-label="Experimental market psychology">' +
      '<div class="tmp-title">🧠 Market Psychology · Experimental</div>' +
      '<div class="tmp-grid">' +
      metric("FOMO दबाव", result.fomo, fomoDetail, "tmp-warm") +
      metric("Herd Mentality", result.herd, herdDetail, "tmp-blue") +
      metric("Belief vs Position", result.gap, gapDetail, "tmp-purple") +
      metric("Capitulation Watch", result.capitulation, capDetail, "tmp-red") +
      '</div><div class="tmp-note">Price मुख्य मनोविज्ञान स्कोर में शामिल नहीं। ये शोध संकेत हैं, प्रमाणित ट्रेड-सिग्नल नहीं। ' +
      'Search समय: ' + escapeHtml(result.trendTime || "—") + ' · Retail तारीख: ' + escapeHtml(result.retailDate || "—") +
      '</div></section>';
    var style = document.getElementById("trinetra-psychology-style");
    if (!style) {
      style = document.createElement("style");
      style.id = "trinetra-psychology-style";
      style.textContent = '.tmp-panel{margin-top:10px;padding:10px;border:1px solid rgba(160,180,210,.22);border-radius:11px;background:rgba(5,18,38,.72)}' +
        '.tmp-title{font-size:12px;font-weight:900;color:#f5c542;margin-bottom:8px}.tmp-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}' +
        '.tmp-metric{min-width:0;padding:8px;border-radius:8px;background:rgba(10,35,65,.7);border:1px solid rgba(100,160,220,.16)}' +
        '.tmp-metric b{display:block;color:#dce8f8;font-size:10px}.tmp-metric strong{display:block;font-size:19px;line-height:1.3;font-variant-numeric:tabular-nums}.tmp-metric span{display:block;color:#9fb8d2;font-size:9px;line-height:1.35;overflow-wrap:anywhere}' +
        '.tmp-warm{color:#ffbf47}.tmp-blue{color:#65c9ff}.tmp-purple{color:#c4a4ff}.tmp-red{color:#ff7b83}.tmp-note{margin-top:8px;color:#8fa8c4;font-size:9px;line-height:1.4}' +
        '@media(max-width:420px){.tmp-metric{padding:6px}.tmp-metric strong{font-size:17px}.tmp-metric b{font-size:9px}.tmp-metric span{font-size:8px}}';
      document.head.appendChild(style);
    }
    host.insertAdjacentHTML("beforeend", html);
  };

  // Expose the pure calculator for deterministic browser-side diagnostics.
  window.trinetraMarketPsychologyCalculate = calculate;
})();