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
    if (item.status === "research_only_spot_close" || item.status === "research_only_futures" || item.status === "research_only") {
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
    if (score) score.textContent = "--";
    if (badge) badge.textContent = "PENDING";
    var footer = panel.querySelector("#mmi-footer-text");
    if (footer) {
      footer.textContent = snapshot.status === "raw_inputs_ready"
        ? "कच्चा डेटा उपलब्ध · स्कोर वेटेज और सामान्यीकरण की स्वीकृति लंबित"
        : "बाज़ार का मूड: सभी स्रोतों का एक तारीख पर डेटा लंबित";
    }
    var source = panel.querySelector(".source-value");
    if (source) source.textContent = "NSE / BSE आधिकारिक EOD · " + (snapshot.aligned_session || "तारीख मिलान लंबित");
    var notes = panel.querySelectorAll(".mmi-pending-note");
    if (notes[0]) notes[0].textContent = "● DATA VALIDATION PENDING — समान कारोबारी तारीख के सभी स्रोत मिलने तक स्कोर प्रकाशित नहीं होगा।";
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