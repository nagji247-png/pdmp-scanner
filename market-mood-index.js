(function () {
  "use strict";
  var panel = document.getElementById("market-mood-index-panel");
  if (!panel) return;

  function fmt(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return "--";
    return Math.round(n).toLocaleString("en-IN");
  }
  function signed(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return "--";
    return (n > 0 ? "+" : "") + fmt(n);
  }
  function componentText(key, item) {
    if (!item) return "डेटा उपलब्ध नहीं";
    if (item.status === "date_mismatch") {
      return "तारीख mismatch · Spot " + (item.spot_date || "--") +
        " / Futures " + (item.futures_date || "--");
    }
    if (item.status === "missing_futures_oi") return "Futures OI उपलब्ध नहीं";
    if (item.status === "research_only_spot_close" || item.status === "research_only_spot" || item.status === "research_only_spot_and_futures" || item.status === "research_only_futures" || item.status === "research_only") {
      return "RESEARCH ONLY · Price " +
        (Number.isFinite(Number(item.spot_change_pct)) ? (Number(item.spot_change_pct) > 0 ? "+" : "") + Number(item.spot_change_pct).toFixed(2) + "%" : "--") +
        " · OI Δ " + (Number.isFinite(Number(item.change_in_oi_pct)) ? (Number(item.change_in_oi_pct) > 0 ? "+" : "") + Number(item.change_in_oi_pct).toFixed(2) + "%" : "--") +
        " · " + (item.date || "--");
    }
    if (item.status !== "raw_ready") return "डेटा सत्यापन लंबित";
    if (key === "participant_futures") {
      var p = item.participants || {};
      return "Net " + signed(item.combined_net) +
        " · FII " + signed(p.FII) + " · DII " + signed(p.DII) +
        " · PRO " + signed(p.PRO) + " (" + (item.date || "--") + ")";
    }
    return "Price " + (Number.isFinite(Number(item.spot_change_pct)) ? (Number(item.spot_change_pct) > 0 ? "+" : "") + Number(item.spot_change_pct).toFixed(2) + "%" : "--") +
      " · OI Δ " + (Number.isFinite(Number(item.change_in_oi_pct)) ? (Number(item.change_in_oi_pct) > 0 ? "+" : "") + Number(item.change_in_oi_pct).toFixed(2) + "%" : "--") +
      " · " + (item.oi_quadrant_label || "Quadrant उपलब्ध नहीं") +
      " · Spot " + fmt(item.spot_close) + " · Front OI " + fmt(item.open_interest) +
      " (" + (item.date || "--") + ")";
  }
  function render(snapshot) {
    var keys = ["participant_futures", "nifty_price_oi", "banknifty_price_oi", "sensex_price_oi"];
    var values = panel.querySelectorAll(".contrib-val");
    keys.forEach(function (key, index) {
      if (values[index]) values[index].textContent = componentText(key, snapshot.components && snapshot.components[key]);
    });
    var score = panel.querySelector("#mmi-score");
    var badge = panel.querySelector("#mmi-badge");
    if (score) score.textContent = (snapshot.score !== null && snapshot.score !== undefined && Number.isFinite(Number(snapshot.score))) ? String(Math.round(Number(snapshot.score))) : "--";
    var components = snapshot.components || {};
    var allComponentsVerified = keys.every(function (key) {
      return components[key] && components[key].status === "raw_ready";
    });
    var researchOnly = snapshot.research_only_inputs === true ||
      (snapshot.calculation && snapshot.calculation.research_only_inputs === true) ||
      snapshot.score_eligible === false ||
      (snapshot.calculation && snapshot.calculation.score_eligible === false) ||
      !allComponentsVerified;
    var hasScore = snapshot.score !== null && snapshot.score !== undefined &&
      Number.isFinite(Number(snapshot.score));
    var verifiedActive = hasScore && snapshot.score_status === "verified" &&
      snapshot.score_eligible === true &&
      !(snapshot.calculation && snapshot.calculation.research_only_inputs === true) &&
      allComponentsVerified;
    if (badge) badge.textContent = verifiedActive ? "ACTIVE" : (hasScore && researchOnly ? "RESEARCH ONLY" : "PENDING");
    var footer = panel.querySelector("#mmi-footer-text");
    if (footer) {
      footer.textContent = hasScore && researchOnly
        ? "अनुसंधान गणना · डेटा अभी पूर्णतः सत्यापित नहीं; इसे सत्यापित ट्रेडिंग संकेत न मानें"
        : (verifiedActive
          ? "22 साझा ट्रेडिंग सत्रों के सत्यापित डेटा पर आधारित"
          : "बाज़ार का मूड: 22 साझा सत्रों का सत्यापित डेटा लंबित");
    }
    var source = panel.querySelector(".source-value");
    if (source) source.textContent = "NSE / BSE आधिकारिक EOD · " + (snapshot.aligned_session || "तारीख मिलान लंबित");
    var notes = panel.querySelectorAll(".mmi-pending-note");
    if (notes[0]) notes[0].textContent = hasScore && researchOnly
      ? "● RESEARCH ONLY — उपलब्ध ऐतिहासिक डेटा से गणना; पूर्ण provenance सत्यापन बाकी है।"
      : (verifiedActive
        ? "● 22 साझा सत्रों के सत्यापित NSE / BSE डेटा से गणना"
        : "● 22 साझा सत्रों का सत्यापित डेटा उपलब्ध होने पर स्कोर दिखेगा।");
  }

  fetch("market_mood_index.json?v=" + Date.now(), { cache: "no-store" })
    .then(function (response) {
      if (!response.ok) throw new Error("MMI data HTTP " + response.status);
      return response.json();
    })
    .then(render)
    .catch(function () {
      var footer = panel.querySelector("#mmi-footer-text");
      if (footer) footer.textContent = "बाज़ार का मूड: MMI डेटा फीड अभी उपलब्ध नहीं";
    });
})();