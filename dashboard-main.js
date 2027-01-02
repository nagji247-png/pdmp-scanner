const REFRESH_MS = 5 * 60 * 1000;

let scoreHistory = {};
let lastRenderedDashboardData = null;
let loading = false;

// HTML में डाले जाने वाले टेक्स्ट को सुरक्षित करता है
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}


function updateTradeGuard(data) {
  const box = document.getElementById("trade-guard");
  if (!box) return;

  const updated = data && data.updated ? new Date(data.updated) : null;
  const validTime = updated && Number.isFinite(updated.getTime());
  const ageMin = validTime ? (Date.now() - updated.getTime()) / 60000 : Infinity;
  const reasons = [];

  // 45-minute snapshot freshness is an intraday rule: NSE regular session, IST.
  // Outside the session, the last completed scan is not expected to refresh every 45 minutes.
  const istParts = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Kolkata", weekday: "short", hour: "2-digit",
    minute: "2-digit", hourCycle: "h23"
  }).formatToParts(new Date(Date.now()));
  const istPart = type => istParts.find(part => part.type === type)?.value;
  const minuteOfDay = Number(istPart("hour")) * 60 + Number(istPart("minute"));
  const isWeekday = !["Sat", "Sun"].includes(istPart("weekday"));
  const inRegularSession = isWeekday && minuteOfDay >= (9 * 60 + 15) && minuteOfDay <= (15 * 60 + 30);

  if (!validTime) reasons.push("डेटा अपडेट का सही टाइमस्टैम्प नहीं मिला");
  else if (ageMin < -5) reasons.push("डेटा अपडेट का टाइमस्टैम्प भविष्य में है");
  else if (inRegularSession && ageMin > 45) reasons.push("डेटा " + Math.round(ageMin) + " मिनट पुराना है (सीमा 45 मिनट)");

  // This guard is intentionally limited to the published dashboard snapshot age.
  // Individual daily/EOD components may carry stale flags without activating this 45-minute guard.

  if (reasons.length) {
    box.className = "block";
    box.setAttribute("aria-label", "NO TRADE — डेटा भरोसेमंद नहीं");
    box.innerHTML = '<div class="guard-title">⛔ NO TRADE — डेटा भरोसेमंद नहीं</div>' +
      reasons.map(esc).join(" • ") +
      '<div class="guard-meta">पुराने या अमान्य डेटा पर ट्रेड न करें। नया स्कैन आने और सभी स्रोतों की पुष्टि होने तक प्रतीक्षा करें।</div>';
    return;
  }

  // सामान्य स्थिति में मौजूदा TRINETRA लोगो और डिज़ाइन जस का तस रखें।
  box.className = "brand-logo-only";
  box.setAttribute("aria-label", "TRINETRA");
  box.innerHTML = '<div class="mini-brand-mark" aria-hidden="true"><svg viewBox="0 0 100 100"><defs><linearGradient id="ng4" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#9b4dff"/><stop offset=".52" stop-color="#20d9ff"/><stop offset="1" stop-color="#75fff0"/></linearGradient></defs><path d="M7 50 Q50 3 93 50 Q50 97 7 50Z" fill="none" stroke="url(#ng4)" stroke-width="5"/><circle cx="48" cy="50" r="15" fill="none" stroke="url(#ng4)" stroke-width="5"/><circle cx="48" cy="50" r="6" fill="#dffcff"/><path d="M23 75 L43 57 L54 66 L84 25 M68 27 L84 25 L82 42" fill="none" stroke="url(#ng4)" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg></div><div class="brand-title"><span>TRINETRA</span> <i>— The Market Seer</i><div class="brand-hi">त्रिनेत्र</div></div>';
}

function classify(score) {
  if (score >= 2) return ["bull", "BULLISH"];
  if (score <= -2) return ["bear", "BEARISH"];
  return ["neu", "NEUTRAL"];
}

function scoreClass(s) {
  return s > 0 ? "pos" : s < 0 ? "neg" : "zero";
}

function indicatorSignalStyle(label) {
  const value = String(label || "");
  if (/bullish divergence/i.test(value)) return "color:#2ecc71;font-weight:800";
  if (/bearish divergence/i.test(value)) return "color:#e74c3c;font-weight:800";
  return "";
}

function ageText(h) {
  if (h == null) return "";
  if (h < 1) return "अभी";
  if (h < 24) return Math.round(h) + " घंटे पहले";
  return Math.round(h / 24) + " दिन पहले";
}

function fmtCr(n) {
  const sign = n > 0 ? "+" : n < 0 ? "−" : "";
  return sign + "₹" + Math.abs(n).toLocaleString("en-IN", { maximumFractionDigits: 2 }) + " Cr";
}

function istTime(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}

function heldText(m) {
  if (m == null) return "—";
  if (m < 60) return m + " मिनट";
  return Math.floor(m / 60) + " घंटे " + (m % 60) + " मिनट";
}

// history.csv से हर इंस्ट्रूमेंट के पिछले स्कोर निकालता है
async function loadHistory() {
  try {
    const res = await fetch("history.csv?t=" + Date.now(), { cache: "no-store" });
    if (!res.ok) return {};
    const text = await res.text();
    const map = {};
    for (const line of text.split("\n").slice(1)) {
      const p = line.trim().split(",");
      if (p.length < 4) continue;
      const score = parseFloat(p[3]);
      if (isNaN(score)) continue;
      (map[p[1]] = map[p[1]] || []).push(score);
    }
    for (const k in map) map[k] = map[k].slice(-24);
    return map;
  } catch (e) {
    return {};
  }
}

function spark(values, color) {
  if (!values || values.length < 2) return '<div class="more">ग्राफ़ के लिए डेटा जमा हो रहा है</div>';
  const w = 120, h = 28;
  const min = Math.min(...values), max = Math.max(...values);
  const range = (max - min) || 1;
  const n = values.length;
  const pts = values.map((y, i) =>
    `${((i / (n - 1)) * w).toFixed(1)},${(h - ((y - min) / range) * h).toFixed(1)}`
  ).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" width="100%" height="28" preserveAspectRatio="none">
    <polyline fill="none" stroke="${color}" stroke-width="2" points="${pts}"/></svg>`;
}

function divergence(score, change, isIndianIndex, headlineHtml, participantOIHtml, extraDetailsHtml = "") {
  const hasSentiment = score != null && String(score).trim() !== "" && Number.isFinite(Number(score));
  const hasPriceChange = change != null && String(change).trim() !== "" && Number.isFinite(Number(change));
  const s = hasSentiment ? Number(score) : NaN;
  const c = hasPriceChange ? Number(change) : NaN;
  const strongEnough = hasSentiment && hasPriceChange && Math.abs(s) >= 1 && Math.abs(c) >= 0.2;
  const isOpposite = strongEnough && Math.sign(s) !== Math.sign(c);
  // Keep the divergence disclosure out of the card unless both signals are strong and opposite.
  if (!isOpposite) return "";
  const sentiment = hasSentiment
    ? (s > 0 ? "BULLISH (खबरों का रुख सकारात्मक)" : s < 0 ? "BEARISH (खबरों का रुख नकारात्मक)" : "NEUTRAL")
    : "डेटा उपलब्ध नहीं";
  const priceDirection = hasPriceChange
    ? (c > 0 ? "कीमत बढ़ी है" : c < 0 ? "कीमत गिरी है" : "कीमत में बदलाव नहीं")
    : "डेटा उपलब्ध नहीं";
  const reason = isOpposite
    ? (s > 0 && c < 0
      ? "खबरों का रुख तेजी वाला है, लेकिन कीमत नीचे गई। इसलिए दोनों दिशाएँ अलग हैं।"
      : "खबरों का रुख मंदी वाला है, लेकिन कीमत ऊपर गई। इसलिए दोनों दिशाएँ अलग हैं।")
    : !hasSentiment || !hasPriceChange
      ? "तुलना के लिए sentiment score और price change दोनों उपलब्ध होना ज़रूरी है।"
      : Math.abs(s) < 1 || Math.abs(c) < 0.2
        ? "अभी कम-से-कम एक संकेत तय सीमा तक मजबूत नहीं है; इसलिए विपरीत दिशा की पुष्टि नहीं हुई।"
        : "अभी sentiment और price एक ही दिशा में हैं।";
  const status = isOpposite
    ? "⚠️ दोनों संकेत विपरीत दिशा में हैं"
    : !hasSentiment || !hasPriceChange
      ? "ℹ️ जाँच के लिए पर्याप्त डेटा उपलब्ध नहीं"
      : Math.abs(s) < 1 || Math.abs(c) < 0.2
        ? "ℹ️ अभी स्पष्ट अंतर नहीं मिला"
        : "✓ अभी दोनों संकेत एक ही दिशा में हैं";
  const divergenceLabel = "Sentiment और price में अंतर";
  return `<details class="divergence-compact">
    <summary><span class="divergence-title"><span class="divergence-title-first">⚡ Sentiment और price</span><span class="divergence-title-second">में अंतर <span class="divergence-action"><span class="details-toggle-label"><span style="font-size:14px;vertical-align:middle;line-height:1">👁️🖕</span> विवरण खोलें</span></span></span></summary>
    <div class="divergence-full">
      <div class="hl-meta"><b>स्थिति:</b> ${status}</div>
      <div class="hl-meta"><b>सेंटिमेंट क्या है?</b> उपलब्ध समाचारों की हेडलाइन से बना स्कोर; यह वास्तविक निवेशकों की पोज़िशन या CE/PE डेटा नहीं है।</div>
      <div class="hl-meta"><b>सेंटिमेंट:</b> ${sentiment}${hasSentiment ? " (स्कोर " + (s > 0 ? "+" : "") + s + ")" : ""}</div>
      <div class="hl-meta"><b>कीमत:</b> ${hasPriceChange ? (c > 0 ? "+" : "") + c + "%" : "डेटा उपलब्ध नहीं"} — ${priceDirection}</div>
      <div class="hl-meta"><b>विश्लेषण:</b> ${reason}</div>
      <div class="hl-meta">यह केवल खबरों और कीमत की विपरीत दिशा बताता है; अपने-आप में खरीद/बिक्री का सिग्नल नहीं है।</div>
      <details><summary>📰 हेडलाइन देखें (${headlineHtml.count})</summary>${headlineHtml.html || '<div class="hl-meta">अभी हेडलाइन उपलब्ध नहीं है।</div>'}</details>
      <details><summary>👥 NSE का वास्तविक F&O पोज़िशन डेटा देखें — DII / PRO / CLIENT / FII</summary>${participantOIHtml}</details>
      ${extraDetailsHtml}
    </div>
  </details>`;
}

function oiNum(v) { return v == null || !Number.isFinite(Number(v)) ? "—" : Number(v).toLocaleString("en-IN"); }

function renderParticipantOI(oi) {
  if (!oi || !oi.ok || !oi.participants) {
    return '<div class="hl-meta">NSE का वास्तविक participant-wise OI अभी उपलब्ध नहीं है। कोई अनुमानित आँकड़ा नहीं दिखाया गया।</div>';
  }
  const p = oi.participants;
  const rows = [
    ["DII", "घरेलू संस्थान", p.DII],
    ["PRO", "प्रोप्राइटरी ट्रेडर", p.PRO],
    ["CLIENT", "Retail + HNI/अन्य क्लाइंट", p.CLIENT],
    ["FII", "विदेशी संस्थान", p.FII]
  ].map(([key, label, x]) => {
    if (!x) return "";
    return '<div class="hl" style="margin-top:8px"><b>' + label + ' (' + key + ')</b>' +
      '<div class="hl-meta">Index Futures Long/Short: ' + oiNum(x.future_index_long) + ' / ' + oiNum(x.future_index_short) +
      ' · Net: ' + oiNum(x.future_index_net) + '</div>' +
      '<div class="hl-meta">Index CE Long/Short: ' + oiNum(x.index_call_long) + ' / ' + oiNum(x.index_call_short) +
      ' · Net: ' + oiNum(x.index_call_net) + '</div>' +
      '<div class="hl-meta">Index PE Long/Short: ' + oiNum(x.index_put_long) + ' / ' + oiNum(x.index_put_short) +
      ' · Net: ' + oiNum(x.index_put_net) + '</div>' +
      '<div class="hl-meta">Stock Futures Long/Short: ' + oiNum(x.future_stock_long) + ' / ' + oiNum(x.future_stock_short) +
      ' · Net: ' + oiNum(x.future_stock_net) + '</div></div>';
  }).join("");
  return '<div class="hl-meta">स्रोत: NSE Participant-wise Open Interest · तारीख: ' + esc(oi.date || "—") +
    ' · EOD डेटा (लाइव नहीं)</div><div class="hl-meta"><b>ध्यान दें:</b> यह पूरे F&O बाज़ार का aggregate है, RELIANCE जैसे किसी एक स्टॉक की अलग पोज़िशन नहीं। CLIENT में retail के साथ HNI/अन्य क्लाइंट भी हो सकते हैं। Net = Long − Short; CE/PE का net अकेले bullish/bearish का पक्का संकेत नहीं।</div>' +
    (rows || '<div class="hl-meta">NSE participant rows नहीं मिले।</div>');
}

function renderStockBasketAdvanced(c, observedAt, assetName) {
  if (!c || typeof c !== "object") return "";
  const finite = value => value != null && Number.isFinite(Number(value));
  const signed = value => {
    if (!finite(value)) return "—";
    const n = Number(value);
    return (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n).toFixed(2);
  };
  const dateLabel = value => {
    const match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    return match ? match[3] + "/" + match[2] + "/" + match[1] : (String(value || "—"));
  };
  let observedLabel = "—";
  if (observedAt) {
    const date = new Date(observedAt);
    if (Number.isFinite(date.getTime())) observedLabel = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric",
      hour: "2-digit", minute: "2-digit", hour12: true
    }).format(date) + " IST";
  }
  const members = Array.isArray(c.constituents) ? c.constituents : [];
  const matched = Number(c.matched), expected = Number(c.expected);
  const complete = Number.isFinite(matched) && Number.isFinite(expected) && matched === expected
    && members.length === matched && members.every(row => row && String(row.symbol || "").trim()
      && String(row.isin || "").trim() && finite(row.close) && Number(row.close) > 0
      && finite(row.previous_close) && Number(row.previous_close) > 0
      && finite(row.change_pct) && finite(row.volume) && Number(row.volume) >= 0);
  const scoreValid = finite(c.score) && Number(c.score) >= -10 && Number(c.score) <= 10;
  const scoreText = scoreValid ? signed(c.score) + "/10" : "डेटा उपलब्ध नहीं";
  const scoreClass = scoreValid ? (Number(c.score) > 0 ? "pos" : Number(c.score) < 0 ? "neg" : "zero") : "zero";
  const tableRows = complete ? members.map(row => {
    const change = Number(row.change_pct), changeClass = change > 0 ? "pos" : change < 0 ? "neg" : "zero";
    return '<tr><td>' + esc(row.symbol) + '</td><td>' + Number(row.close).toLocaleString("en-IN", {maximumFractionDigits: 2}) +
      '</td><td>' + Number(row.previous_close).toLocaleString("en-IN", {maximumFractionDigits: 2}) +
      '</td><td class="' + changeClass + '">' + (change > 0 ? "+" : change < 0 ? "−" : "") + Math.abs(change).toFixed(2) +
      '%</td><td>' + Number(row.volume).toLocaleString("en-IN") + '</td></tr>';
  }).join("") : "";
  const calculated = finite(c.advances) && finite(c.declines) && expected > 0
    ? signed(10 * (Number(c.advances) - Number(c.declines)) / expected) + "/10" : "गणना उपलब्ध नहीं";
  const eligibility = c.score_eligible === true && c.research_only !== true
    ? "सत्यापित component" : "RESEARCH DIAGNOSTIC · PDMP Final Score से बाहर";
  return '<div class="hl" style="margin-top:9px">' +
    '<div class="hl-title"><b>STOCK BASKET · ' + esc(assetName || "Index") + '</b> · <b class="' + scoreClass + '">' + esc(scoreText) + '</b></div>' +
    '<div class="hl-meta">स्थिति: ' + eligibility + ' · EOD डेटा, live नहीं</div>' +
    '<div class="hl-meta">स्रोत: ' + esc(c.source || "Official NSE/BSE CM UDiFF cash Bhavcopy") +
      ' + official dated index constituent roster · डेटा तारीख़: ' + esc(dateLabel(c.source_date)) + '</div>' +
    '<div class="hl-meta">Dashboard snapshot observation: ' + esc(observedLabel) +
      ' · Roster as of: ' + esc(dateLabel(c.roster_as_of || c.source_date)) + '</div>' +
    '<div class="hl-meta">कुल आधिकारिक स्टॉक: ' + (finite(c.expected) ? esc(c.expected) : "—") +
      ' · वैध मिले: ' + (finite(c.matched) ? esc(c.matched) : "—") +
      ' · Data coverage: ' + (finite(c.coverage_pct) ? Number(c.coverage_pct).toFixed(1) + "%" : "—") + '</div>' +
    '<div class="hl-meta">गणना के इनपुट: बढ़े ' + (finite(c.advances) ? esc(c.advances) : "—") +
      ' · गिरे ' + (finite(c.declines) ? esc(c.declines) : "—") +
      ' · स्थिर ' + (finite(c.unchanged) ? esc(c.unchanged) : "—") + '</div>' +
    '<div class="hl-meta"><b>Formula:</b> 10 × (बढ़े हुए स्टॉक − गिरे हुए स्टॉक) ÷ आधिकारिक कुल स्टॉक। ' +
      'इस snapshot में गणना = ' + esc(calculated) + ' · Equal-weight breadth; हर स्टॉक की गिनती समान है, market-cap weight नहीं।</div>' +
    (complete
      ? '<div class="hl-meta" style="margin-top:7px"><b>Basket में शामिल स्टॉक्स (' + members.length + '):</b> ' +
        esc(members.map(row => row.symbol).join(", ")) + '</div>' +
        '<div style="overflow-x:auto;margin-top:7px"><table style="width:100%;min-width:520px;border-collapse:collapse;font-size:11px">' +
        '<thead><tr><th style="text-align:left;padding:5px;border-bottom:1px solid #345">स्टॉक</th>' +
        '<th style="text-align:right;padding:5px;border-bottom:1px solid #345">बंद भाव</th>' +
        '<th style="text-align:right;padding:5px;border-bottom:1px solid #345">पिछला बंद</th>' +
        '<th style="text-align:right;padding:5px;border-bottom:1px solid #345">बदलाव</th>' +
        '<th style="text-align:right;padding:5px;border-bottom:1px solid #345">वॉल्यूम</th></tr></thead><tbody>' + tableRows + '</tbody></table></div>'
      : '<div class="hl-meta warn">शेयर-वाइज डेटा अधूरा है; किसी स्टॉक का नाम/भाव अनुमान से नहीं दिखाया गया।</div>') +
    '<div class="hl-meta" style="margin-top:7px">यह equal-weight breadth diagnostic है। पूरी सूची का डेटा मौजूद होने पर भी 60-session directional holdout validation पास होने तक इसे प्रकाशित PDMP Final Score में शामिल नहीं किया जाएगा।</div>' +
    '</div>';
}

function renderCrudeOilHistoricalCase() {
  const buy = 42;
  const sell = 83;
  const returnPct = ((sell - buy) / buy) * 100;
  return '<div class="hl" style="margin-top:10px">' +
    '<div class="hl-title"><b>ऐतिहासिक Crowd Trap केस · 10/11/2026</b></div>' +
    '<div class="hl-meta">Crowd Signal: <b class="neg">−9.4 · EXTREMELY BEARISH</b> · समय: 6:46 PM IST</div>' +
    '<div class="hl-meta">Trinetra का contrarian नजरिया: संभावित BULLISH REVERSAL</div>' +
    '<div class="hl-meta">CRUDEOIL 7950 CE · उसी दिन का बताया गया ट्रेड</div>' +
    '<div class="hl-meta">खरीद: ₹' + buy.toFixed(2) + ' · बिक्री: ₹' + sell.toFixed(2) +
      ' · प्रति यूनिट लाभ: ₹' + (sell - buy).toFixed(2) + '</div>' +
    '<div class="hl-title"><b class="pos">Option Premium Return: +' + returnPct.toFixed(2) + '%</b></div>' +
    '<div class="hl-meta">स्रोत/स्थिति: उपयोगकर्ता द्वारा बताए गए खरीद-बिक्री भाव; ब्रोकरेज/एक्सचेंज रिकॉर्ड से स्वतंत्र पुष्टि बाकी। शुल्क और टैक्स शामिल नहीं।</div>' +
    '<div class="hl" style="margin-top:8px">' +
    '<div class="hl-title"><b>उसी दिन के बाद के CRUDEOIL स्कैन-स्नैपशॉट</b></div>' +
    '<div class="hl-meta">समय (IST) · पिछले बंद भाव से दैनिक बदलाव</div>' +
    '<div class="hl-meta">7:12 PM: <b class="neg">−4.19%</b> · 8:04 PM: <b class="neg">−3.58%</b> · 8:13 PM: <b class="neg">−3.65%</b></div>' +
    '<div class="hl-meta">9:13 PM: <b class="neg">−2.59%</b> · 9:52 PM: <b class="neg">−1.82%</b> · 10:18 PM: <b class="neg">−1.23%</b></div>' +
    '<div class="hl-meta">7:12 PM के −4.19% से 10:18 PM के −1.23% तक दैनिक बदलाव में +2.96 प्रतिशत-अंक का सुधार दर्ज हुआ; फिर भी अंतिम स्नैपशॉट पिछले बंद से नीचे था।</div>' +
    '<div class="hl-meta">स्रोत: repository history.csv के दिनांकित CRUDEOIL scan snapshots। ये 30m candles या लगातार traded-price ticks नहीं हैं; हर पंक्ति का contract-expiry भी अलग से प्रमाणित नहीं है। 6:46 PM का ठीक उसी समय का underlying भाव उपलब्ध नहीं।</div>' +
    '<div class="hl-meta">महत्वपूर्ण अंतर: −9.4 स्कोर आपके साझा किए गए बाहरी PDMP स्क्रीन का है। इस repository के history.csv में 7:12 PM IST पर अपना स्कोर −3.9 दर्ज है; दोनों रिकॉर्ड एक ही स्कोर-स्रोत नहीं हैं।</div>' +
    '</div>' +
    '<div class="hl-meta">30m, 60m और अगले सत्र के सटीक underlying परिणाम: PENDING VERIFICATION। इन दैनिक बदलावों को reversal accuracy में अभी नहीं गिना गया है; option premium return भी अलग रखा गया है।</div>' +
    '</div>';
}

function filterOptionBuildupRows(prefix) {
  const panel = document.querySelector(".option-buildup-panel");
  if (!panel) return;
  const filters = panel.querySelector(".option-buildup-filters");
  if (!filters) return;
  const search = (filters.querySelector('input[type="search"]')?.value || "").replace(/,/g, "").trim().toLowerCase();
  const side = filters.querySelectorAll("select")[0]?.value || "";
  const expiry = filters.querySelectorAll("select")[1]?.value || "";
  panel.querySelectorAll('tr[data-option-row="' + prefix + '"]').forEach(row => {
    const strike = String(row.dataset.strike || "").replace(/,/g, "").toLowerCase();
    const visible = (!search || strike.includes(search)) &&
      (!side || row.dataset.side === side) && (!expiry || row.dataset.expiry === expiry);
    row.hidden = !visible;
  });
}

function renderComponentBreakdown(b, observedAt, assetName) {
  if (!b || typeof b !== "object") return "";
  const isCrudeOil = assetName === "CRUDEOIL";
  const final = isCrudeOil ? (b.final || {}) : (b.provisional_final || {});
  const components = isCrudeOil ? (b.components || {}) : (b.provisional_components || {});
  const excluded = b.excluded_components || {};
  const expectedWeights = isCrudeOil
    ? { news: 40, search: 40 }
    : {
        news: 15, stock_basket: 20, eod_oi: 15,
        client_ce_pe: 15, client_futures: 15, search: 20
      };
  const weights = isCrudeOil ? (b.component_weights || expectedWeights) : (b.provisional_weights || expectedWeights);
  const weightsMatch = Object.keys(expectedWeights).every(key =>
    Number(weights[key]) === expectedWeights[key]
  );
  const labels = isCrudeOil
    ? { news: "NEWS SCORE", search: "GOOGLE TRENDS SEARCH SCORE" }
    : {
        news: "News",
        stock_basket: "Stock Basket",
        eod_oi: "EOD OI",
        client_ce_pe: "CLIENT CE/PE",
        client_futures: "CLIENT Futures",
        search: "Google Trends"
      };
  const scoreText = value => {
    if (value == null || !Number.isFinite(Number(value))) return "—/10";
    const n = Number(value);
    return (n > 0 ? "+" : "") + n.toFixed(2) + "/10";
  };
  const dateText = value => {
    const raw = String(value || "").trim();
    const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    return m ? m[3] + "/" + m[2] + "/" + m[1] : (raw || "तारीख़ उपलब्ध नहीं");
  };
  const updateText = value => {
    const stamp = value ? new Date(value) : null;
    if (!stamp || !Number.isFinite(stamp.getTime())) return "";
    return stamp.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit",
      year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false
    }) + " IST";
  };
  const rowHtml = Object.entries(labels).map(([key, label]) => {
    const item = components[key];
    const reasonKey = key;
    const reason = excluded[reasonKey] && excluded[reasonKey].reason
      ? excluded[reasonKey].reason : "";
    const hasScore = item && item.score != null && Number.isFinite(Number(item.score));
    const score = hasScore ? Number(item.score) : null;
    const cls = score == null ? "zero" : score > 0 ? "pos" : score < 0 ? "neg" : "zero";
    const weight = Number(weights[key] || (item && item.weight) || 0);
    const normalized = weightsMatch && final.normalized_weights_pct && final.normalized_weights_pct[key];
    const directional = key === "search" && b.search_diagnostic
      ? (b.search_diagnostic.directional_query_diagnostic || {}) : {};
    const directionalAvailable = directional.available === true;
    const clientContextAvailable = key.startsWith("client_") &&
      b.client_market_context && b.client_market_context.available === true;
    const source = item && item.source ? item.source
      : (directionalAvailable && directional.source ? directional.source
      : (key.startsWith("client_") && b.client_market_context ? b.client_market_context.source
      : (excluded[reasonKey] && excluded[reasonKey].source) || ""));
    const sourceDate = item && item.source_date ? item.source_date
      : (directionalAvailable && directional.source_data_time ? directional.source_data_time
      : (key.startsWith("client_") && b.client_market_context ? b.client_market_context.source_date
      : (excluded[reasonKey] && excluded[reasonKey].source_date) || ""));
    const detail = item
      ? [item.method, item.validation_status, item.scope].filter(Boolean).join(" · ")
      : (clientContextAvailable
        ? (key === "client_ce_pe"
          ? "NSE CLIENT के CALL/PUT Long और Short बदलाव उपलब्ध हैं; ये पूरे Index F&O बाजार का aggregate हैं, किसी एक index के नहीं। इसलिए डेटा diagnostic में दिखेगा, asset Final Score में नहीं।"
          : "NSE CLIENT Index Futures को CE/PE से अलग Futures component के रूप में दिखाया जाता है। Futures Net = Long बदलाव − Short बदलाव; दोनों बदलाव उपलब्ध होने पर NET BUY/NET SELL निकलेगा। ध्यान दें: NSE रिपोर्ट पूरे Index Futures बाजार का aggregate है, NIFTY/SENSEX/BANKNIFTY की अलग-अलग CLIENT positions नहीं। इसलिए यह अभी diagnostic-only है, asset Final Score में शामिल नहीं।")
        : (directionalAvailable
          ? "चयनित asset-specific खोज-शब्दों का Google Trends डेटा मिला; अभी Final Score में शामिल नहीं"
          : reason));
    const mix = directional.query_interest_mix_pct || {};
    const terms = directional.query_terms || {};
    const directionalDetail = directionalAvailable
      ? '<div class="hl-meta">Google Trends Search Interest Mix (चयनित शब्द): तेजी ' +
        Number(mix.bull || 0).toFixed(1) + '% · मंदी ' +
        Number(mix.bear || 0).toFixed(1) + '% · स्थिर ' +
        Number(mix.neutral || 0).toFixed(1) + '%</div>' +
        '<div class="hl-meta">शब्द: ' + esc([terms.bull, terms.bear, terms.neutral].filter(Boolean).join(" · ")) + '</div>' +
        '<div class="hl-meta">यह चयनित phrase-set का relative search-interest mix है, पूरे बाजार की crowd percentage नहीं।</div>'
      : "";
    const searchDiagnostic = key === "search" && b.search_diagnostic
      ? b.search_diagnostic : null;
    const searchEvidenceDetail = searchDiagnostic
      ? '<div class="hl-meta">खोज जाँच: कुल ' + Number(searchDiagnostic.raw_queries || 0) +
        ' · Asset से संबंधित ' + Number(searchDiagnostic.in_scope_queries || 0) +
        ' · वर्गीकृत ' + Number(searchDiagnostic.classified_queries || 0) +
        ' · जानकारी वाली ' + Number(searchDiagnostic.informational_queries || 0) +
        ' · वर्गीकरण कवरेज ' + Number(searchDiagnostic.classification_coverage_pct || 0).toFixed(1) + '%</div>' +
        '<div class="hl-meta">Google Trends स्रोत समय: ' +
        (searchDiagnostic.source_data_time ? esc(istTime(searchDiagnostic.source_data_time)) + ' IST' : 'उपलब्ध नहीं') +
        ' · rising queries: ' + Number(searchDiagnostic.rising_queries || 0) + '</div>'
      : "";
    const valueText = hasScore ? scoreText(score)
      : (clientContextAvailable
        ? "डेटा मौजूद · Diagnostic"
        : (directionalAvailable ? "डेटा मिला · Score सत्यापन बाकी" : "डेटा उपलब्ध नहीं"));
    const statusText = item ? "गणना में शामिल"
      : (clientContextAvailable
        ? "डेटा उपलब्ध · Market-wide aggregate · Final से बाहर"
        : (directionalAvailable ? "दिशात्मक डेटा मिला · Final Score में अभी शामिल नहीं" : "अभी शामिल नहीं"));
    return '<div class="hl" style="margin-top:6px">' +
      '<div class="hl-title"><b>' + esc(label) + '</b> · <b class="' + cls + '">' +
      valueText + '</b></div>' +
      '<div class="hl-meta">निर्धारित वजन: ' + weight.toFixed(0) + '%' +
      (normalized != null ? ' · उपलब्ध डेटा के बाद लागू वजन: ' + Number(normalized).toFixed(2) + '%' : '') +
      ' · स्थिति: ' + (weightsMatch ? statusText : "नई Weightage की गणना लंबित") + '</div>' +
      (source ? '<div class="hl-meta">स्रोत: ' + esc(source) + '</div>' : '') +
      (sourceDate ? '<div class="hl-meta">डेटा तारीख़: ' + esc(dateText(sourceDate)) + '</div>' : '') +
      (detail ? '<div class="hl-meta">' + esc(detail) + '</div>' : '') +
      directionalDetail +
      searchEvidenceDetail +
      '</div>';
  }).join("");
  const optionBuildup = b.option_buildup_diagnostic || {};
  const optionBuildupDisplay = optionBuildup.available === true
    ? optionBuildup
    : (optionBuildup.display_snapshot || optionBuildup);
  const hasStaleOptionBuildup = optionBuildup.available !== true &&
    optionBuildupDisplay.available === true;
  const optionBuildupLabels = {
    long_build_up: "LONG BUILD-UP",
    short_build_up: "SHORT BUILD-UP",
    short_covering: "SHORT COVERING",
    long_unwinding: "LONG UNWINDING"
  };
  const optionBuildupHindi = {
    long_build_up: "तेजी की नई बाजी — भाव बढ़ा और OI भी बढ़ा।",
    short_build_up: "गिरावट की नई बाजी — भाव गिरा और OI बढ़ा।",
    short_covering: "मंदी वालों का पीछे हटना — भाव बढ़ा और OI घटा।",
    long_unwinding: "तेजी वालों का पीछे हटना — भाव गिरा और OI घटा।"
  };
  const optionBuildupDetail = (assetName === "NIFTY" || assetName === "BANKNIFTY")
    ? (() => {
        const prefix = assetName.toLowerCase() + "-option-buildup";
        const categories = optionBuildupDisplay.categories || {};
        const categoryEntries = Object.entries(optionBuildupLabels).map(([key, label]) => {
          const item = categories[key] || {};
          return {key, label, item, quantity: Number(item.oi_quantity || 0), contracts: Number(item.contracts || 0)};
        });
        const dominant = categoryEntries.reduce((best, item) =>
          item.quantity > (best ? best.quantity : -1) ? item : best, null);
        const formatPremium = value => Number.isFinite(Number(value))
          ? Number(value).toLocaleString("en-IN", {minimumFractionDigits: 2, maximumFractionDigits: 2}) : "—";
        const formatSigned = value => Number.isFinite(Number(value))
          ? (Number(value) > 0 ? "+" : "") + Number(value).toLocaleString("en-IN") : "—";
        const formatCrore = value => (Number(value) / 10000000).toFixed(2) + " करोड़";
        const expiries = [...new Set(categoryEntries.flatMap(entry =>
          (entry.item.contract_details || []).map(row => String(row.expiry || ""))
        ).filter(Boolean))].sort();
        const filters = '<div class="option-buildup-filters">' +
          '<input type="search" placeholder="Strike खोजें…" aria-label="Strike खोजें" oninput="filterOptionBuildupRows(\'' + prefix + '\')">' +
          '<select aria-label="CE या PE चुनें" onchange="filterOptionBuildupRows(\'' + prefix + '\')"><option value="">CE + PE</option><option value="CE">केवल CE</option><option value="PE">केवल PE</option></select>' +
          '<select aria-label="Expiry चुनें" onchange="filterOptionBuildupRows(\'' + prefix + '\')"><option value="">सभी Expiry</option>' +
          expiries.map(expiry => '<option value="' + esc(expiry) + '">' + esc(dateText(expiry)) + '</option>').join("") +
          '</select></div>';
        const categoryHtml = categoryEntries.map((entry, index) => {
          const rows = Array.isArray(entry.item.contract_details) ? entry.item.contract_details : [];
          const tone = entry.key === "long_build_up" || entry.key === "short_covering" ? "bull" : "bear";
          const meaning = {
            long_build_up: "भाव ऊपर गया और OI भी बढ़ा। यानी तेजी की तरफ नए सौदे जुड़े।",
            short_build_up: "भाव नीचे गया और OI बढ़ा। यानी गिरावट की तरफ नए सौदे जुड़े।",
            short_covering: "भाव ऊपर गया और OI घटा। यानी पुराने मंदी वाले सौदे बंद हुए।",
            long_unwinding: "भाव नीचे गया और OI घटा। यानी पुराने तेजी वाले सौदे बंद हुए।"
          }[entry.key];
          const rowHtml = rows.map(row =>
            '<tr data-option-row="' + prefix + '" data-side="' + esc(row.side) + '" data-expiry="' + esc(row.expiry) + '" data-strike="' + esc(row.strike) + '">' +
            '<td>' + esc(dateText(row.expiry)) + '</td><td><details class="option-strike-detail"><summary>' + Number(row.strike).toLocaleString("en-IN") + ' <span>👁 विवरण</span></summary>' +
            '<div class="option-strike-expanded"><div><small>पिछला OI</small><b>' + formatSigned(row.previous_oi) + '</b></div>' +
            '<div><small>आज का OI</small><b>' + formatSigned(row.current_oi) + '</b></div>' +
            '<div><small>OI में बदलाव</small><b class="' + (Number(row.oi_change) > 0 ? "pos" : "neg") + '">' + formatSigned(row.oi_change) + '</b></div>' +
            '<div><small>बदलाव वाले कॉन्ट्रैक्ट</small><b>' + Number(row.oi_quantity || 0).toLocaleString("en-IN") + '</b></div>' +
            '<div><small>पिछला प्रीमियम</small><b>' + formatPremium(row.previous_close) + '</b></div>' +
            '<div><small>आज का प्रीमियम</small><b>' + formatPremium(row.current_close) + '</b></div></div></details></td>' +
            '<td><b class="' + (row.side === "CE" ? "pos" : "neg") + '">' + esc(row.side) + '</b></td>' +
            '<td>' + formatPremium(row.previous_close) + ' → ' + formatPremium(row.current_close) + '</td>' +
            '<td class="' + (Number(row.oi_change) > 0 ? "pos" : "neg") + '">' + formatSigned(row.oi_change) + '</td></tr>'
          ).join("");
          return '<details class="option-buildup-card ' + tone + '">' +
            '<summary><div class="option-buildup-card-copy"><b>' + (index + 1) + '. ' + entry.label + '</b>' +
            '<span>' + meaning + '</span><strong>' + formatCrore(entry.quantity) + '</strong>' +
            '<b class="option-buildup-contracts">' + entry.contracts.toLocaleString("en-IN") + ' कॉन्ट्रैक्ट</b>' +
            '<small>CE: ' + Number(entry.item.ce_oi_quantity || 0).toLocaleString("en-IN") +
            ' · PE: ' + Number(entry.item.pe_oi_quantity || 0).toLocaleString("en-IN") + '</small></div>' +
            '<span class="option-buildup-eye" aria-label="Strike खोलें">👁️</span></summary>' +
            '<div class="option-buildup-card-content">' +
            '<div class="hl-meta">' + rows.length.toLocaleString("en-IN") + ' वर्गीकृत कॉन्ट्रैक्ट · Strike पर टैप करके पूरा विवरण देखें</div>' +
            '<div class="option-buildup-table-wrap"><table class="option-buildup-table"><thead><tr><th>Expiry</th><th>Strike</th><th>CE/PE</th><th>प्रीमियम: पिछला → आज</th><th>बदलाव OI</th></tr></thead><tbody>' +
            (rowHtml || '<tr><td colspan="5">इस श्रेणी में कोई वर्गीकृत कॉन्ट्रैक्ट नहीं।</td></tr>') +
            '</tbody></table></div></div></details>';
        }).join("");
        return '<div class="hl option-buildup-panel" style="margin-top:8px">' +
          '<div class="hl-title"><b>BUILD-UP / UNWINDING · NSE EOD</b> · <b class="' +
          (optionBuildupDisplay.available === true ? "pos" : "zero") + '">' +
          (optionBuildupDisplay.available === true
            ? (hasStaleOptionBuildup ? "पिछला डेटा उपलब्ध · नया EOD प्रतीक्षित" : "डेटा उपलब्ध") +
              (updateText(optionBuildupDisplay.fetched_at) ? " " + esc(updateText(optionBuildupDisplay.fetched_at)) : "")
            : "UNAVAILABLE / डेटा प्रतीक्षित") + '</b></div>' +
          (hasStaleOptionBuildup
            ? '<div class="hl-meta">यह पिछला सत्यापित EOD डेटा है · केवल जानकारी के लिए · नया EOD आने पर अपने-आप बदलेगा · Final Score में शामिल नहीं।</div>'
            : '') +
          (optionBuildupDisplay.available === true
            ? '<div class="option-buildup-dominant"><b>बाजार में किसकी बाजी भारी?</b><div class="option-buildup-dominant-name">' +
              (dominant ? ({long_build_up: "तेजी का दबाव", short_build_up: "मंदी का दबाव", short_covering: "मंदी वाले पीछे हटे", long_unwinding: "तेजी वाले पीछे हटे"}[dominant.key] + '<br>' + dominant.label) : "—") + '</div><div class="option-buildup-dominant-value">' +
              (dominant ? formatCrore(dominant.quantity) : "—") + '</div><div class="hl-meta">सबसे अधिक कुल OI बदलाव की मात्रा · ' +
              (dominant ? dominant.contracts.toLocaleString("en-IN") : "0") + ' कॉन्ट्रैक्ट। यह तुलना की सबसे बड़ी श्रेणी है, भविष्य की दिशा की पक्की भविष्यवाणी नहीं।</div>' +
              categoryEntries.map(entry => '<div class="hl-meta"><b>' + entry.label + '</b>: ' +
                formatCrore(entry.quantity) + ' · ' + entry.contracts.toLocaleString("en-IN") +
                ' कॉन्ट्रैक्ट (CE ' + Number(entry.item.ce_oi_quantity || 0).toLocaleString("en-IN") +
                ' · PE ' + Number(entry.item.pe_oi_quantity || 0).toLocaleString("en-IN") + ')</div>').join("") +
              filters + categoryHtml
            : '<div class="hl-meta">' + esc(optionBuildup.reason || "दो तुलनीय NSE EOD सत्रों का डेटा उपलब्ध नहीं") + '</div>') +
          (optionBuildupDisplay.source_date || optionBuildupDisplay.fetched_at
            ? '<div class="hl-meta">डेटा तारीख़: ' + esc(optionBuildupDisplay.source_date ? dateText(optionBuildupDisplay.source_date) : "—") +
              (optionBuildupDisplay.previous_source_date ? ' · पिछला सत्र: ' + esc(dateText(optionBuildupDisplay.previous_source_date)) : '') + '</div>'
            : '') +
          '<div class="hl-meta">स्रोत: NSE F&O UDiFF Common Bhavcopy Final · उसी Expiry, Strike और CE/PE का पिछला व आज का Closing Premium तथा OI मिलान। यह EOD diagnostic है, LIVE नहीं और Final Score में शामिल नहीं।</div>' +
          '<div class="hl-meta">मिलान किए गए कॉन्ट्रैक्ट: ' +
          Number(optionBuildupDisplay.matched_contracts || 0).toLocaleString("en-IN") +
          ' · वर्गीकृत: ' + Number(optionBuildupDisplay.classified_contracts || 0).toLocaleString("en-IN") +
          ' · बिना वर्गीकरण वाले कॉन्ट्रैक्ट अलग हैं। ऐतिहासिक accuracy validation बाकी।</div></div>';
      })()
    : "";
  const total = weightsMatch ? final.score : null;
  const totalNumber = total == null || !Number.isFinite(Number(total)) ? null : Number(total);
  const totalClass = totalNumber == null ? "zero" : totalNumber > 0 ? "pos" : totalNumber < 0 ? "neg" : "zero";
  const included = weightsMatch && Array.isArray(final.included_components) ? final.included_components : [];
  const normalized = weightsMatch ? (final.normalized_weights_pct || {}) : {};
  const normalizedText = Object.entries(normalized).map(([key, value]) =>
    (labels[key] || key) + " " + Number(value).toFixed(2) + "%"
  ).join(" · ");
  const client = b.client_market_context || {};
  const evidence = client.evidence_components || {};
  const clientRows = [
    ["CE Long", "ce_long"], ["CE Short", "ce_short"],
    ["PE Long", "pe_long"], ["PE Short", "pe_short"],
    ["Futures Long", "futures_long"], ["Futures Short", "futures_short"]
  ].map(([label, key]) => {
    const item = evidence[key] || {};
    const change = item.change;
    const pct = item.change_pct_prior_gross;
    const numericChange = change == null ? null : Number(change);
    const numericPct = pct == null ? null : Number(pct);
    const changeText = numericChange == null || !Number.isFinite(numericChange) ? "डेटा नहीं" :
      ((numericChange > 0 ? "+" : "") + numericChange.toLocaleString("en-IN"));
    const pctText = numericPct == null || !Number.isFinite(numericPct) ? "—" :
      ((numericPct > 0 ? "+" : "") + numericPct.toFixed(2) + "%");
    // Positive change is bullish for CE Long / PE Short and bearish for CE Short / PE Long.
    // Futures Long/Short follow their own positioning direction. Tiny moves are neutral.
    const bullishOnIncrease = key === "ce_long" || key === "pe_short";
    const futuresLong = key === "futures_long";
    const futuresShort = key === "futures_short";
    let direction = null;
    if (numericChange != null && Number.isFinite(numericChange)) {
      if (Math.abs(numericPct == null ? 0 : numericPct) < 0.10) direction = "zero";
      else {
        const increaseIsBullish = bullishOnIncrease || futuresLong;
        const increaseIsBearish = key === "ce_short" || key === "pe_long" || futuresShort;
        if (numericChange > 0) direction = increaseIsBullish ? "pos" : increaseIsBearish ? "neg" : "zero";
        else if (numericChange < 0) direction = increaseIsBullish ? "neg" : increaseIsBearish ? "pos" : "zero";
        else direction = "zero";
      }
    }
    const meaning = direction === "pos" ? "Bullish" :
      direction === "neg" ? "Bearish" :
      direction === "zero" ? "Neutral / मामूली बदलाव" : "दिशा उपलब्ध नहीं";
    return '<div class="hl-meta">' + label + ': <b class="' + (direction || "zero") + '">' +
      changeText + ' (' + pctText + ')</b> · ' + meaning + '</div>';
  }).join("");
  // Directional CLIENT CE/PE net: CE Long - CE Short + PE Short - PE Long.
  // Require all four legs; never present a partial total as a complete net.
  const cePeKeys = ["ce_long", "ce_short", "pe_long", "pe_short"];
  const cePeValues = cePeKeys.map(key => {
    const value = evidence[key] && evidence[key].change;
    return value == null || !Number.isFinite(Number(value)) ? null : Number(value);
  });
  const cePeNetAvailable = cePeValues.every(value => value != null);
  const cePeNet = cePeNetAvailable
    ? cePeValues[0] - cePeValues[1] + cePeValues[3] - cePeValues[2]
    : null;
  const cePeNetClass = cePeNet == null || cePeNet === 0 ? "zero" : cePeNet > 0 ? "pos" : "neg";
  const cePeNetMeaning = cePeNet == null ? "गणना उपलब्ध नहीं" :
    cePeNet > 0 ? "NET BUY · BULLISH" :
    cePeNet < 0 ? "NET SELL · BEARISH" : "NET NEUTRAL";
  const cePeNetRow = '<div class="hl-meta" style="margin-top:5px;padding-top:6px;border-top:1px solid #183252"><b>Total CE/PE Net: <span class="' +
    cePeNetClass + '">' + (cePeNet == null ? "डेटा अधूरा" :
      ((cePeNet > 0 ? "+" : "") + cePeNet.toLocaleString("en-IN"))) +
    '</span> · <span class="' + cePeNetClass + '">' + cePeNetMeaning + '</span></b></div>';
  // CLIENT Futures net change: increase in Long positioning minus increase in Short positioning.
  // This is a diagnostic net CHANGE, not an absolute open-interest position; require both legs.
  const futuresLongChange = evidence.futures_long && evidence.futures_long.change;
  const futuresShortChange = evidence.futures_short && evidence.futures_short.change;
  const futuresNetAvailable = futuresLongChange != null && futuresShortChange != null &&
    Number.isFinite(Number(futuresLongChange)) && Number.isFinite(Number(futuresShortChange));
  const futuresNet = futuresNetAvailable
    ? Number(futuresLongChange) - Number(futuresShortChange)
    : null;
  const futuresNetClass = futuresNet == null || futuresNet === 0 ? "zero" : futuresNet > 0 ? "pos" : "neg";
  const futuresNetMeaning = futuresNet == null ? "गणना उपलब्ध नहीं" :
    futuresNet > 0 ? "NET BUY · BULLISH" :
    futuresNet < 0 ? "NET SELL · BEARISH" : "NET NEUTRAL";
  const futuresNetRow = '<div class="hl-meta" style="margin-top:5px;padding-top:6px;border-top:1px solid #183252"><b>CLIENT Futures Net (Long − Short बदलाव): <span class="' +
    futuresNetClass + '">' + (futuresNet == null ? "डेटा अधूरा" :
      ((futuresNet > 0 ? "+" : "") + futuresNet.toLocaleString("en-IN"))) +
    '</span> · <span class="' + futuresNetClass + '">' + futuresNetMeaning + '</span></b></div>';
  const clientDetail = client.available
    ? '<div class="hl" style="margin-top:8px"><div class="hl-title"><b>CLIENT CE/PE और Futures · मूल बदलाव</b></div>' +
      clientRows + cePeNetRow + futuresNetRow +
      '<div class="hl-meta">स्रोत: ' + esc(client.source || "NSE participant report") +
      ' · तारीख़: ' + esc(dateText(client.source_date)) +
      ' · दायरा: ' + esc(client.scope || "Market-wide aggregate") + '</div>' +
      '<div class="hl-meta">CLIENT CE/PE का quantity-based provisional score तीनों Index Final में एक ही market-wide input के रूप में शामिल है; यह किसी एक Index की अलग पोज़िशन नहीं है। CLIENT Futures अभी diagnostic-only है।</div></div>'
    : "";
  const searchReason = b.search_diagnostic && b.search_diagnostic.reason
    ? '<div class="hl-meta">Google Trends जाँच: ' + esc(b.search_diagnostic.reason) + '</div>' : "";
  return '<div class="hl" style="margin-top:8px">' +
    '<div class="hl-title"><b>संयुक्त Final Component Score</b> · <b class="' + totalClass + '">' +
    scoreText(totalNumber) + '</b></div>' +
    '<div class="hl-meta">स्थिति: ' + esc(weightsMatch ? (final.status || "डेटा उपलब्ध नहीं") : "नई Weightage की गणना लंबित") +
    ' · शामिल Components: ' + (weightsMatch ? included.length : "अगले Auto Run पर") + (isCrudeOil ? '/2</div>' : '/6</div>') +
    '<div class="hl-meta">कुल उपलब्ध वजन: ' + (weightsMatch && final.weight_total != null ? Number(final.weight_total).toFixed(2) : "अगली गणना पर") +
    (weightsMatch ? '% · लागू normalized वजन: ' + (normalizedText || "अभी कोई component शामिल नहीं") : ' · मौजूदा snapshot पुरानी weightage पर है; नया स्कोर अगली Auto Run पर बनेगा') + '</div>' +
    rowHtml + optionBuildupDetail + clientDetail + searchReason + (isCrudeOil ? renderCrudeOilHistoricalCase() : "") +
    (isCrudeOil
      ? '<div class="hl-meta" style="margin-top:8px">गणना: NEWS और Google Trends Search Score का weighted average; अनुपलब्ध घटक का वजन हटाकर उपलब्ध घटक का वजन normalize किया जाता है। यह केवल CRUDEOIL कार्ड का नया Final Score है।</div>'
      : '<div class="hl-meta" style="margin-top:8px">गणना: उपलब्ध Components के Score × निर्धारित Weightage का weighted average; अनुपलब्ध Components का वजन हटाकर शेष वजन normalize किया जाता है। यह नया provisional score है; पुराना PDMP Main Score इससे अलग और अपरिवर्तित है।</div>') +
    '</div>';
}

const stockBasketDetailStore = Object.create(null);
function openAssetExpandedDetails(key) {
  const details = document.getElementById("asset-detail-" + String(key || "").replace(/[^A-Za-z0-9_-]/g, "_"));
  if (!details) return;
  details.open = true;
  details.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
function openAssetDetailModal(key) {
  const safeKey = String(key || "").replace(/[^A-Za-z0-9_-]/g, "_");
  const details = document.getElementById("asset-detail-" + safeKey);
  const modal = document.getElementById("assetDetailModal");
  const content = document.getElementById("assetDetailModalContent");
  const title = document.getElementById("assetDetailModalTitle");
  if (!details || !modal || !content || !title) return;
  const source = details.querySelector(".asset-detail-content");
  if (!source) return;
  title.textContent = safeKey.replace(/_/g, " ") + " · पूरा विवरण";
  content.innerHTML = source.innerHTML;
  modal.hidden = false;
  document.body.classList.add("asset-detail-modal-open");
  const close = modal.querySelector(".asset-detail-modal-close");
  if (close) close.focus();
}
function closeAssetDetailModal() {
  const modal = document.getElementById("assetDetailModal");
  if (modal) modal.hidden = true;
  document.body.classList.remove("asset-detail-modal-open");
}

function openStockBasketDetails(key) {
  const item = stockBasketDetailStore[key];
  const modal = document.getElementById("stockBasketModal");
  const content = document.getElementById("stockBasketModalContent");
  if (!modal || !content || !item) return;
  const c = item.component || {};
  const e = item.excluded || {};
  const val = (v, suffix="") => v == null || v === "" ? "डेटा नहीं" : esc(String(v) + suffix);
  const hasCashBasket = Number(c.matched) > 0 && Array.isArray(c.constituents);
  const categories = hasCashBasket ? [
    ["up", "बढ़े हुए शेयर", c.advances],
    ["down", "गिरे हुए शेयर", c.declines],
    ["flat", "स्थिर शेयर", c.unchanged],
    ["all", "मिले हुए शेयर", c.matched]
  ] : [];
  const combined = item.combined || {};
  const weightValidation = item.weightValidation || {};
  const validationComponents = weightValidation.components || {};
  const normalizedWeights = combined.normalized_weights_pct || {};
  const combinedRows = Object.entries(item.combinedComponents || {}).map(([key, value]) => {
    const test = validationComponents[key] || {};
    const hasScore = value && value.score != null && Number.isFinite(Number(value.score));
    const score = hasScore ? Number(value.score) : null;
    const tone = !hasScore ? "score-blocked" : score > 0 ? "score-positive" : score < 0 ? "score-negative" : "score-zero";
    const scoreLabel = hasScore ? ((score > 0 ? "+" : "") + score.toFixed(2) + "/10") :
      (value && value.diagnostic_available ? "डेटा उपलब्ध · स्कोर pending" : "स्कोर रोका गया");
    const weightPct = normalizedWeights[key] != null && Number.isFinite(Number(normalizedWeights[key]))
      ? Number(normalizedWeights[key]) : 0;
    const included = Array.isArray(combined.included_components) && combined.included_components.includes(key);
    const contribution = hasScore && included && weightPct > 0 ? score * weightPct / 100 : null;
    const contributionTone = contribution == null ? "score-blocked"
      : contribution > 0 ? "score-positive" : contribution < 0 ? "score-negative" : "score-zero";
    const contributionLabel = contribution == null ? "योगदान नहीं" :
      ((contribution > 0 ? "+" : "") + contribution.toFixed(3) + " अंक");
    const weightLabel = included && weightPct > 0 ? weightPct.toFixed(1) + "%" : "शामिल नहीं";
    const performance = test.sample_sessions != null
      ? (" · " + test.sample_sessions + " सत्र · hit " + (test.hit_rate_pct == null ? "—" : Number(test.hit_rate_pct).toFixed(1) + "%") +
         " · Wilson " + (test.wilson_95_lower_pct == null ? "—" : Number(test.wilson_95_lower_pct).toFixed(1) + "%") +
         " · Research weight ×" + Number(test.research_weight_multiplier == null ? 1 : test.research_weight_multiplier).toFixed(2))
      : "";
    const diagnosticMeta = value && value.display_only
      ? (included
        ? " · RAW DIAGNOSTIC · Exploratory Research Score में शामिल; validation pending"
        : " · RAW DIAGNOSTIC ONLY · संयुक्त Research Score में शामिल नहीं")
      : (value && value.diagnostic_available
        ? " · " + Number(value.matched_contracts || 0) + " matched · " +
          Number(value.classified_contracts || 0) + " classified contracts · diagnostic only"
        : "");
    return { key: key.toUpperCase(), scoreLabel, tone, contributionLabel, contributionTone, weightLabel,
      meta: (value && value.source_date ? value.source_date : "तारीख़ नहीं") +
        " · " + (value && value.source ? value.source : "स्रोत नहीं"),
      status: (test.status || (value && value.validation_status) || "validation बाकी") + performance + diagnosticMeta };
  });
  const categoryHtml = categories.map(([id, label, count]) =>
    '<div class="stock-basket-category"><span class="stock-basket-category-label">' + label + '</span>' +
    '<div class="stock-basket-category-actions"><b>' + val(count) + '</b>' +
    '<button type="button" class="stock-basket-list-eye" data-stock-basket-key="' + key + '" data-stock-basket-category="' + id + '" onclick="showStockBasketConstituentList(this.dataset.stockBasketKey,this.dataset.stockBasketCategory)">👁️ सूची</button></div></div>'
  ).join("");
  const rows = [
    ["TRINETRA संयुक्त TEST Score", combined.status === "available" && Number.isFinite(Number(combined.score)) ? ((Number(combined.score) > 0 ? "+" : "") + Number(combined.score).toFixed(2) + "/10" + (combined.partial ? " · PARTIAL" : "")) : "अभी सत्यापित घटक स्कोर उपलब्ध नहीं"],
    ["स्थिति", combined.status === "available" ? (combined.partial ? "PARTIAL COMPONENT-VALIDATED TEST SCORE · prospective backtest जारी · MAIN स्कोर से अलग" : "VALIDATED MARKET-DATA TEST ONLY · MAIN स्कोर से अलग") : (combined.status === "not_yet_eligible" ? "डेटा/सत्यापन जमा हो रहा है · अभी कोई component score योग्य नहीं" : "डेटा जाँच जारी · MAIN स्कोर से अलग")],
    ["स्रोत", c.source || "डेटा नहीं"],
    ["डेटा तारीख़", c.source_date || "डेटा नहीं"],
    ["आधिकारिक कुल शेयर", val(c.expected)],
    ["मिले हुए शेयर", val(c.matched)],
    ["कवरेज", val(c.coverage_pct, "%")],
    ["छूटे हुए शेयर", Array.isArray(c.missing_symbols) ? c.missing_symbols.join(", ") || "कोई नहीं" : "डेटा नहीं"],
    ["गणना", c.combined_formula || c.formula || "10 × (बढ़े − गिरे) ÷ आधिकारिक constituent संख्या; सीमा −10 से +10"],
    ["शामिल हिस्से", Array.isArray(combined.included_components) && combined.included_components.length ? combined.included_components.join(", ") : "कोई eligible component नहीं"],
    ["Normalized Weightage", combined.normalized_weights_pct ? Object.entries(combined.normalized_weights_pct).map(([k,v]) => k.toUpperCase() + " " + Number(v).toFixed(1) + "%").join(" · ") : "डेटा नहीं"],
    ["Weight Formula", weightValidation.status === "adaptive_weights_ready" ? "60-session validation पास · validated adaptive weights · " + (weightValidation.as_of_date || "तारीख़ नहीं") : (weightValidation.status === "progressive_research_weights" ? "हर नए EOD परिणाम पर Research weights स्वतः अपडेट · 10+ samples और हर दिशा में 3+ संकेत · 60-session gate जारी" : "अभी पर्याप्त forward samples नहीं · समान Research base weights")],
    ["Adaptive Multipliers", Object.entries(item.adaptiveWeights || {}).map(([k,v]) => k.toUpperCase() + " ×" + Number(v).toFixed(2)).join(" · ") || "समान ×1.00"],
    ["Backtest Gate", "60+ EOD सत्र · हर दिशा में 15+ संकेत · accuracy ≥55% · Wilson lower >50%"],
    ["चेतावनी", combined.research_only ? "EXPLORATORY · UNVALIDATED · केवल उपलब्ध NSE market-data snapshots; prospective next-session validation जारी।" : (combined.status === "not_yet_eligible" ? "छह market-data घटकों में कोई भी validation + approved weight gate पास नहीं करता; News/Google Trends/Search शामिल नहीं हैं।" : (c.combined_validation || "Cash Basket diagnostic"))],
    ["Validation", c.validation && c.validation.passed === true ? "पास" : "अभी पूर्ण सत्यापन नहीं"]
  ];
  content.innerHTML = '<div class="stock-basket-modal-head"><div><div class="stock-basket-eyebrow">TRINETRA · INDEX BREADTH</div><h2>' + esc(item.name) + ' — TRINETRA 🔱</h2></div><button class="stock-basket-close" type="button" aria-label="बंद करें" onclick="closeStockBasketDetails()">✕</button></div>' +
    '<div class="stock-basket-modal-score ' + (Number(c.score) > 0 ? "pos" : Number(c.score) < 0 ? "neg" : "zero") + '">' + (c.score == null ? "—" : ((Number(c.score) > 0 ? "+" : "") + Number(c.score).toFixed(2) + "/10")) + '</div>' +
    (categoryHtml ? '<div class="stock-basket-category-grid">' + categoryHtml + '</div>' : '') +
    '<div id="stockBasketConstituentList" aria-live="polite"></div>' +
    '<div class="stock-basket-detail-grid">' + rows.map(([k,v]) => '<div class="stock-basket-detail-cell"><span>' + esc(k) + '</span><b>' + esc(String(v)) + '</b></div>').join("") +
      combinedRows.map(row => '<div class="stock-basket-detail-cell component-score-cell ' + row.tone + '"><span>' + esc(row.key) + '</span><strong class="component-score-pill ' + row.tone + '">' + esc(row.scoreLabel) + '</strong><small class="component-score-meta">Research Weight: ' + esc(row.weightLabel) + '</small><strong class="component-score-pill ' + row.contributionTone + '">कुल में योगदान: ' + esc(row.contributionLabel) + '</strong><small class="component-score-meta">' + esc(row.meta) + '</small><small class="component-score-status">' + esc(row.status) + '</small></div>').join("") + '</div>' +
    '<div class="stock-basket-modal-note">यह TRINETRA का experimental संयुक्त Research Score है। सभी उपलब्ध छह market-data Components के स्कोर, normalized Research Weight और कुल Research Score में weighted contribution दिखते हैं; योगदान = Component Score × Weight ÷ 100। जो component शामिल नहीं है उसका योगदान नहीं दिखाया जाएगा; डेटा न होने पर कोई अंक नहीं गढ़ा जाएगा। 10+ forward samples और हर दिशा में 3+ संकेत के बाद Research weights प्रत्येक नए EOD परिणाम पर सीमित दायरे में स्वतः बदलते हैं। 60-session, दोनों दिशाओं में 15+ संकेत, accuracy ≥55% और Wilson lower >50% पास होने पर ही validated adaptive weight लागू होगा। CLIENT CE/PE और CLIENT Futures market-wide aggregates हैं; ये index-specific नहीं हैं। News, Google Trends और Search शामिल नहीं हैं। पुराने PDMP Main Score और Production Final Score इससे नहीं बदलते। यह trade signal नहीं है।</div>' +
    (e.reason ? '<div class="stock-basket-modal-note">अलग रखने का कारण: ' + esc(e.reason) + '</div>' : '');
  modal.hidden = false;
  document.body.classList.add("stock-basket-modal-open");
  const close = modal.querySelector(".stock-basket-close");
  if (close) close.focus();
}
function showStockBasketConstituentList(key, category) {
  const item = stockBasketDetailStore[key];
  const target = document.getElementById("stockBasketConstituentList");
  if (!item || !target) return;
  const c = item.component || {};
  const labels = {
    up: "बढ़े हुए शेयर", down: "गिरे हुए शेयर",
    flat: "स्थिर शेयर", all: "मिले हुए शेयर"
  };
  const rows = Array.isArray(c.constituents) ? c.constituents : null;
  if (!rows) {
    target.innerHTML = '<div class="stock-basket-constituent-list"><div class="warn">इस पुराने snapshot में शेयर-वाइज नाम/भाव सेव नहीं हैं।</div><div class="sub">कुल संख्या उपलब्ध है, लेकिन किसी शेयर को बढ़ा/गिरा हुआ बताने के लिए अनुमान नहीं लगाया जाएगा। अगली सफल EOD cash-basket update में पूरी सूची सेव होगी।</div></div>';
    return;
  }
  const valid = rows.length === Number(c.matched) && rows.every(row =>
    row && (String(row.symbol || "").trim() || String(row.instrument_id || "").trim())
    && String(row.isin || "").trim()
    && Number.isFinite(Number(row.close)) && Number(row.close) > 0
    && Number.isFinite(Number(row.previous_close)) && Number(row.previous_close) > 0
    && Number.isFinite(Number(row.change_pct))
  );
  if (!valid) {
    target.innerHTML = '<div class="stock-basket-constituent-list"><div class="warn">शेयर-वाइज डेटा अधूरा है — सूची रोकी गई है।</div><div class="sub">सभी matched शेयरों का सत्यापित विवरण मिलने पर ही लिस्ट दिखाई जाएगी।</div></div>';
    return;
  }
  const filtered = rows.filter(row => {
    const change = Number(row.change_pct);
    return category === "up" ? change > 0
      : category === "down" ? change < 0
      : category === "flat" ? change === 0
      : true;
  }).sort((a, b) => {
    if (category === "up") return Number(b.change_pct) - Number(a.change_pct);
    if (category === "down") return Number(a.change_pct) - Number(b.change_pct);
    return String(a.symbol || a.instrument_id).localeCompare(String(b.symbol || b.instrument_id));
  });
  const expectedCount = category === "up" ? Number(c.advances)
    : category === "down" ? Number(c.declines)
    : category === "flat" ? Number(c.unchanged) : Number(c.matched);
  if (filtered.length !== expectedCount) {
    target.innerHTML = '<div class="stock-basket-constituent-list"><div class="warn">गिनती और शेयर-वाइज डेटा मेल नहीं खाते — सूची रोकी गई है।</div></div>';
    return;
  }
  if (!filtered.length) {
    target.innerHTML = '<div class="stock-basket-constituent-list"><h3>' + labels[category] + ' (0)</h3><div class="sub">इस तारीख़ पर इस श्रेणी में कोई शेयर नहीं है।</div></div>';
    return;
  }
  const fmt = value => Number(value).toLocaleString("en-IN", {maximumFractionDigits: 2});
  const signed = value => (Number(value) > 0 ? "+" : "") + Number(value).toFixed(2) + "%";
  const tableRows = filtered.map(row => {
    const symbol = String(row.symbol || "").trim().toUpperCase();
    const instrumentId = String(row.instrument_id || "").trim();
    const displayName = symbol || ("BSE " + instrumentId);
    const ticker = symbol ? "NSE:" + symbol : "BSE:" + instrumentId;
    const chartUrl = "https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(ticker);
    const change = Number(row.change_pct);
    const cls = change > 0 ? "pos" : change < 0 ? "neg" : "zero";
    const volume = row.volume == null ? "—" : fmt(row.volume);
    return '<tr><td><a class="stock-basket-symbol-link" href="' + chartUrl + '" target="_blank" rel="noopener noreferrer">' + esc(displayName) + ' ↗</a></td>' +
      '<td>₹' + fmt(row.close) + '</td><td>₹' + fmt(row.previous_close) + '</td>' +
      '<td class="' + cls + '">' + signed(change) + '</td><td>' + volume + '</td></tr>';
  }).join("");
  target.innerHTML = '<div class="stock-basket-constituent-list"><h3>' + labels[category] + ' (' + filtered.length + ') · ' + esc(c.source_date || "तारीख़ नहीं") + '</h3>' +
    '<div class="sub" style="margin-bottom:8px">शेयर के नाम पर क्लिक करें — उसका TradingView चार्ट खुलेगा। भाव EOD डेटा है, live quote नहीं।</div>' +
    '<div style="overflow-x:auto"><table class="stock-basket-constituent-table"><thead><tr><th>शेयर / चार्ट</th><th>बंद भाव</th><th>पिछला बंद</th><th>बदलाव</th><th>वॉल्यूम</th></tr></thead><tbody>' + tableRows + '</tbody></table></div></div>';
}
document.addEventListener("keydown", event => {
  if (event.key === "Escape") closeAssetDetailModal();
});
function closeStockBasketDetails() {
  const modal = document.getElementById("stockBasketModal");
  if (modal) modal.hidden = true;
  document.body.classList.remove("stock-basket-modal-open");
}
document.addEventListener("keydown", event => {
  if (event.key === "Escape") closeStockBasketDetails();
});
// Stock Basket refreshes from the latest available dated official EOD diagnostic after archive recovery.
// Keep this panel research-only and score-ineligible.
function renderStandaloneStockBasket(b, assetName) {
  const rawComponent = b && b.stock_basket_diagnostic;
  const strictCombined = b && b.experimental_combined_final;
  const partialCombined = strictCombined && strictCombined.component_validated_partial;
  const partialAvailable = partialCombined && partialCombined.status === "available"
    && Number.isFinite(Number(partialCombined.score))
    && Number(partialCombined.score) >= -10 && Number(partialCombined.score) <= 10;
  const strictAvailable = strictCombined && strictCombined.status === "available"
    && Number.isFinite(Number(strictCombined.score))
    && Number(strictCombined.score) >= -10 && Number(strictCombined.score) <= 10;
  const exploratory = strictCombined && strictCombined.exploratory_score;
  const exploratoryAvailable = exploratory && exploratory.status === "exploratory"
    && Number.isFinite(Number(exploratory.score))
    && Number(exploratory.score) >= -10 && Number(exploratory.score) <= 10;
  const combined = partialAvailable && !strictAvailable
    ? {...strictCombined, ...partialCombined, status: "available",
       partial: true, strict_status: strictCombined.status,
       weight_validation: strictCombined.weight_validation}
    : strictAvailable ? strictCombined
    : exploratoryAvailable ? {...strictCombined, ...exploratory, status: "exploratory", research_only: true}
    : strictCombined;
  const combinedAvailable = strictAvailable || partialAvailable || exploratoryAvailable;
  const component = rawComponent
    ? {...rawComponent, score: combinedAvailable ? Number(combined.score) : null}
    : (combinedAvailable ? {
        status: "combined_test_only",
        score: Number(combined.score),
        source: "TRINETRA · छह market-data घटकों का Research TEST score",
        source_date: null,
        matched: null, expected: null, coverage_pct: null,
        combined_included_components: combined.included_components || [],
        combined_normalized_weights_pct: combined.normalized_weights_pct || {},
        combined_formula: "10+ prospective samples और हर दिशा में 3+ संकेत के बाद Research multipliers स्वतः बदलते हैं; 60+ सत्र, दोनों दिशाओं में 15+ संकेत, accuracy और Wilson gate पास होने पर validated adaptive weights लागू होते हैं।",
        combined_validation: "TEST ONLY · NEWS, Google Trends, Search और sentiment शामिल नहीं हैं। यह trade signal नहीं है।"
      } : null);
  const excluded = b && b.excluded_components && b.excluded_components.stock_basket;
  const key = String(assetName || "INDEX").replace(/[^A-Za-z0-9_-]/g, "_");
  stockBasketDetailStore[key] = { component: component || null, excluded: excluded || null, combined: combined || null, combinedComponents: (b && b.experimental_combined_components) || {}, weightValidation: (combined && combined.weight_validation) || (b && b.data_only_weight_validation) || {}, adaptiveWeights: (b && b.experimental_combined_weights) || {}, name: assetName || "INDEX" };
  // Only the six-category data-only TEST score may populate this card.
  // Legacy provisional scores can contain News/Search and are deliberately excluded.
  const score = combinedAvailable ? Number(combined.score) : null;
  const cls = score > 0 ? "pos" : score < 0 ? "neg" : "zero";
  const label = combinedAvailable
    ? ((score > 0 ? "+" : score < 0 ? "−" : "") + Math.abs(score).toFixed(2) + "/10")
    : "डेटा जमा / जाँच जारी";
  const eodRaw = component && component.source_date ? String(component.source_date) : "";
  const eodMatch = eodRaw.match(/^(\d{4})-(\d{2})-(\d{2})/);
  const eodDate = eodMatch ? eodMatch[3] + "/" + eodMatch[2] + "/" + eodMatch[1] : eodRaw;

  return '<div class="stock-basket-compact">' +
    '<div class="stock-basket-compact-main">' +
      '<span class="stock-basket-compact-title">TRINETRA 🔱</span>' +
      '<div class="stock-basket-compact-score-row"><b class="' + cls + '">' + label + '</b>' +
      '<button type="button" class="stock-basket-eye" aria-label="' + esc(assetName || "Index") + ' विस्तृत Component विवरण देखें" onclick="openStockBasketDetails(&quot;' + key + '&quot;)">👁️ <span>विवरण</span></button></div>' +
      (combinedAvailable ? '<small>' + (combined.research_only ? 'EXPLORATORY · UNVALIDATED · EDUCATIONAL ONLY' : combined.partial ? 'PARTIAL · COMPONENT DATA VALIDATED · BACKTEST PENDING' : 'VALIDATED DATA') + ' · ' + (combined.included_components || []).length + '/6 घटक</small>' : '') +
      (eodDate ? '<small>EOD डेटा: ' + esc(eodDate) + '</small>' : '') +
    '</div>' +
    '</div>';
}

function card(name, d, participantOI, observedAt, indexScoreMethod = null) {
  const crudeFinal = name === "CRUDEOIL" && d.component_breakdown
    ? d.component_breakdown.final : null;
  const crudeFinalScore = crudeFinal && crudeFinal.status === "available"
    && Number.isFinite(Number(crudeFinal.score)) ? Number(crudeFinal.score) : null;
  const shownScore = crudeFinalScore != null ? crudeFinalScore : Number(d.score);
  const mainIndexScore = ["NIFTY", "SENSEX", "BANKNIFTY"].includes(name);
  let displayScore15 = mainIndexScore && Number.isFinite(shownScore) ? shownScore * 1.5 : null;
  if (mainIndexScore && indexScoreMethod && indexScoreMethod.mode === "news_trends_70_30"
    && indexScoreMethod.crowd_source_valid === true && indexScoreMethod.crowd_included === true
    && d.headline_score != null && indexScoreMethod.crowd_net_score != null
    && Number.isFinite(Number(d.headline_score)) && Number.isFinite(Number(indexScoreMethod.crowd_net_score))) {
    const weights = indexScoreMethod.normalized_weights_pct || indexScoreMethod.weights || {};
    const newsWeight = Number(weights.news);
    const trendsWeight = Number(weights.crowd);
    if (Number.isFinite(newsWeight) && Number.isFinite(trendsWeight) && newsWeight + trendsWeight > 0) {
      const combinedScore = (Number(d.headline_score) * newsWeight
        + Number(indexScoreMethod.crowd_net_score) * trendsWeight) / (newsWeight + trendsWeight);
      displayScore15 = combinedScore * 1.5;
    }
  }
  const divergenceScore = crudeFinalScore != null
    ? crudeFinalScore : (d.headline_score != null ? d.headline_score : d.score);
  let [cls, label] = classify(shownScore);
  if (mainIndexScore && displayScore15 != null && displayScore15 >= 7) {
    cls = "bull";
    label = "EXTREMELY BULLISH";
  } else if (mainIndexScore && displayScore15 != null && displayScore15 <= -7) {
    cls = "bear";
    label = "EXTREMELY BEARISH";
  }
  const color = cls === "bull" ? "#2ecc71" : cls === "bear" ? "#e74c3c" : "#f1c40f";
  const hasChange = d.change_pct != null && Number.isFinite(Number(d.change_pct));
  // When USDINR falls back to a dated Frankfurter reference, show its own
  // day-over-day reference move in the compact card without changing live/score data.
  const hasReferenceChange = name === "USDINR" && !hasChange
    && (d.price == null || !Number.isFinite(Number(d.price)))
    && d.reference_change_pct != null && Number.isFinite(Number(d.reference_change_pct));
  const compactChangeValue = hasReferenceChange ? Number(d.reference_change_pct) : Number(d.change_pct);
  const hasCompactChange = hasChange || hasReferenceChange;
  const sign = hasChange && Number(d.change_pct) > 0 ? "+" : "";
  const sScore = mainIndexScore && displayScore15 != null
    ? (displayScore15 > 0 ? "+" : "") + displayScore15.toFixed(2)
    : (shownScore > 0 ? "+" : "") + shownScore;

  const allHeads = (d.headlines || []).slice().sort((a, b) => {
    const aTime = Date.parse(a && a.published_at || "");
    const bTime = Date.parse(b && b.published_at || "");
    const aValid = Number.isFinite(aTime), bValid = Number.isFinite(bTime);
    if (aValid && bValid) return bTime - aTime;
    if (aValid) return -1;
    if (bValid) return 1;
    return 0;
  }).slice(0, 8);
  const heads = allHeads.map(h => `
    <div class="hl">
      <div class="hl-title"><span class="hl-score ${scoreClass(h.score)}">${h.score > 0 ? "+" : ""}${h.score}</span>${h.link ? `<a href="${esc(h.link)}" target="_blank" rel="noopener noreferrer">${esc(h.title)}</a>` : esc(h.title)}</div>
      <div class="hl-meta">${esc(h.source) || "स्रोत अज्ञात"}${h.age_h != null ? " · " + ageText(h.age_h) : ""}</div>
    </div>`).join("");
  const positiveHeads = allHeads.filter(h => Number(h.score) > 0);
  const negativeHeads = allHeads.filter(h => Number(h.score) < 0);
  const listHeads = list => list.map(h => `
    <div class="hl">
      <div class="hl-title"><span class="hl-score ${scoreClass(h.score)}">${h.score > 0 ? "+" : ""}${h.score}</span>${h.link ? `<a href="${esc(h.link)}" target="_blank" rel="noopener noreferrer">${esc(h.title)}</a>` : esc(h.title)}</div>
      <div class="hl-meta">${esc(h.source) || "स्रोत अज्ञात"}${h.age_h != null ? " · " + ageText(h.age_h) : ""}</div>
    </div>`).join("");

  const isIndianIndex = INDIAN_INDEXES.includes(name);
  const experimentalScoreLine = isIndianIndex && Number.isFinite(Number(d.experimental_score))
    ? '<div style="margin-top:5px;font-size:11px;color:#9fb4cf">परीक्षण स्कोर (24h खबरें): <b>' +
      (Number(d.experimental_score) > 0 ? "+" : "") + Number(d.experimental_score).toFixed(1) +
      '</b> · खबरें ' + Number(d.experimental_headline_count || 0) +
      ' · हटाई गई पुरानी/अज्ञात ' + Number(d.experimental_excluded_old_or_unknown || 0) +
      ' · साझा ' + Number(d.experimental_excluded_cross_index_duplicates || 0) + '</div>' : "";
  const componentBreakdown = ["NIFTY", "SENSEX", "BANKNIFTY", "GOLD", "SILVER", "CRUDEOIL"].includes(name)
    ? renderComponentBreakdown(d.component_breakdown, observedAt, name) : "";
  const posN = Number(d.pos_n || 0);
  const negN = Number(d.neg_n || 0);
  const hTotal = positiveHeads.length + negativeHeads.length;
  const goldPrice = d.price != null && Number.isFinite(Number(d.price))
    ? "₹" + Number(d.price).toLocaleString("en-IN", {maximumFractionDigits: 2, minimumFractionDigits: 2}) : "—";
  const goldChange = d.change_pct != null && Number.isFinite(Number(d.change_pct))
    ? (Number(d.change_pct) > 0 ? "+" : "") + Number(d.change_pct).toFixed(2) + "%" : "बदलाव डेटा नहीं";
  const goldChangeColor = d.change_pct != null && Number.isFinite(Number(d.change_pct))
    ? (Number(d.change_pct) > 0 ? "#2ecc71" : Number(d.change_pct) < 0 ? "#e74c3c" : "#aab2c5") : "#aab2c5";
  const priceTime = (() => {
    const raw = String(d.price_time || "").trim();
    const m = raw.match(/^(\d{1,2})[:.](\d{2})\s*(AM|PM)\s*IST$/i);
    return m ? Number(m[1]) + ":" + m[2] + " " + m[3].toUpperCase() + " IST" : raw.replace(/\b(AM|PM)\b/i, x => x.toUpperCase());
  })();
  const priceDate = (() => {
    const raw = String(d.price_as_of || "").trim();
    let m = raw.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (m) return m[1] + "/" + m[2] + "/" + m[3];
    m = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (m) return m[3] + "/" + m[2] + "/" + m[1];
    m = raw.match(/^(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})/);
    if (m) {
      const months = {Jan:"01",Feb:"02",Mar:"03",Apr:"04",May:"05",Jun:"06",Jul:"07",Aug:"08",Sep:"09",Oct:"10",Nov:"11",Dec:"12"};
      return String(m[1]).padStart(2,"0") + "/" + (months[m[2]] || "??") + "/" + m[3];
    }
    return raw;
  })();
  const referenceMeta = name === "USDINR" && d.reference_price != null
    ? '<br><span style="color:#aab2c5">दैनिक संदर्भ दर: ₹' + Number(d.reference_price).toFixed(4) +
      ' · ' + esc(d.reference_date || "") + ' · ' + esc(d.reference_source || "दैनिक संदर्भ दर") + '</span>'
    : "";
  const priceMeta = (d.price_source ? esc(d.price_source) : "") +
    (priceDate ? (d.price_source ? "<br>" : "") + esc(priceDate) : "") +
    (priceTime ? "<br>" + esc(priceTime) : "") + referenceMeta;
  const priceStamp = [priceDate, priceTime].filter(Boolean).join(" · ");
  const hasPrice = d.price != null && Number.isFinite(Number(d.price));
  const priceHtml = name === "BITCOIN"
    ? (hasPrice ? "$" + Number(d.price).toLocaleString("en-IN", {maximumFractionDigits: 2, minimumFractionDigits: 2}) + ((priceDate || priceTime) ? '<small style="display:block;line-height:1.35">' + [priceDate, priceTime].filter(Boolean).map(esc).join("<br>") + '</small>' : "") : "")
    : (hasPrice ? (name === "NASDAQ" || name === "DJI" ? "$" : "₹") + Number(d.price).toLocaleString("en-IN", {maximumFractionDigits: 2, minimumFractionDigits: 2}) + (name === "SILVER" ? " /kg" : name === "CRUDEOIL" ? " /BBL" : "") : (name === "USDINR" && d.reference_price != null ? "₹" + Number(d.reference_price).toFixed(4) : "—"))
      + ' <span style="font-weight:900;color:' + (d.change_pct != null && Number.isFinite(Number(d.change_pct)) ? (Number(d.change_pct) > 0 ? "#2ecc71" : Number(d.change_pct) < 0 ? "#e74c3c" : "#aab2c5") : "#aab2c5") + '">' + (d.change_pct != null && Number.isFinite(Number(d.change_pct)) ? (Number(d.change_pct) > 0 ? "+" : "") + Number(d.change_pct).toFixed(2) + "%" : (name === "USDINR" && d.reference_price != null ? "दैनिक संदर्भ · लाइव नहीं" : "बदलाव डेटा नहीं")) + '</span><small style="display:block;line-height:1.35">' + priceMeta + '</small>';
  const el = document.createElement("div");
  el.className = "card " + cls;
  el.dataset.assetName = name;
  const compactSource = String(d.price_source || "").trim()
    .replace(/National Stock Exchange of India|NSE India/gi, "NSE")
    .replace(/Multi Commodity Exchange|MCX live quote[^,]*/gi, "MCX")
    .replace(/NSE India[^,]*/gi, "NSE")
    .replace(/Google Finance direct[^,]*/gi, "Google Finance")
    .replace(/Yahoo Finance/gi, "Yahoo");
  const compactChange = hasCompactChange
    ? (compactChangeValue > 0 ? "+" : compactChangeValue < 0 ? "−" : "") + Math.abs(compactChangeValue).toFixed(2) + "%"
    : name === "USDINR" ? "—" : "बदलाव डेटा नहीं";
  const compactPrice = name === "GOLD"
    ? (hasPrice ? goldPrice + " /10g" : "—")
    : name === "BITCOIN" || name === "NASDAQ" || name === "DJI"
      ? (hasPrice ? "$" + Number(d.price).toLocaleString("en-IN", {maximumFractionDigits: 2, minimumFractionDigits: 2}) : "—")
      : name === "USDINR" && !hasPrice && d.reference_price != null && Number.isFinite(Number(d.reference_price)) && Number(d.reference_price) > 0
        ? "₹" + Number(d.reference_price).toFixed(4)
        : (hasPrice ? "₹" + Number(d.price).toLocaleString("en-IN", {maximumFractionDigits: 2, minimumFractionDigits: 2}) +
          (name === "SILVER" ? " /kg" : name === "CRUDEOIL" ? " /BBL" : "") : "—");
  const compactDateTime = [priceDate, priceTime].filter(Boolean);
  const gstNote = name === "GOLD"
    ? '<div style="margin-top:4px;font-size:10px;line-height:1.35;color:#d8c28b">MCX भाव + 3% GST Estimate</div>'
    : name === "SILVER"
      ? '<div style="margin-top:4px;font-size:10px;line-height:1.35;color:#b8d8ef">MCX भाव + 3% GST Estimate</div>'
      : "";
  const indicatorSignals = Array.isArray(d.indicator_signals) ? d.indicator_signals : [];
  const detailSignals = indicatorSignals.map(signal =>
    '<div class="div" style="' + indicatorSignalStyle(signal.label) + '">' + esc(signal.label) + '</div>' +
    (signal.reason ? '<div class="more">' + esc(signal.reason) + '</div>' : '')
  ).join("");
  const technicalDivergenceSignals = indicatorSignals.filter(signal =>
    /divergence|higher high|lower high|RSI/i.test(String(signal.label || "") + " " + String(signal.reason || ""))
  );
  const compactTechnicalDivergence = technicalDivergenceSignals.map(signal =>
    '<details class="divergence-compact"><summary>' +
    '<span style="' + indicatorSignalStyle(signal.label) + '">' + esc(signal.label || "⚡ Divergence") + '</span> <span>👁️ विवरण</span></summary>' +
    '<div class="divergence-full">' + esc(signal.reason || "विस्तृत RSI / candle विवरण उपलब्ध नहीं") + '</div></details>'
  ).join("");
  const detailIndicator = d.indicator_label
    ? '<div class="div">' + esc(d.indicator_label) + '</div>' +
      (d.indicator_reason ? '<div class="more">' + esc(d.indicator_reason) + '</div>' : '') : "";
  const detailPrice = '<div class="hl-meta"><b>कीमत में बदलाव:</b> ' +
    (hasChange ? (Number(d.change_pct) > 0 ? "+" : "") + Number(d.change_pct).toFixed(2) + "%" : "डेटा उपलब्ध नहीं") +
    ' · स्रोत: ' + esc(d.price_source || "स्रोत उपलब्ध नहीं") +
    ' · तारीख़: ' + esc(priceDate || "—") + ' · समय: ' + esc(priceTime || "—") + '</div>';
  el.innerHTML = `
    <div class="name">${esc(name)}</div>
    <div class="score-price-row compact-score-price">
      <div class="big" style="color:${color}">${sScore}</div>
      <div class="last-price compact-last-price">${compactPrice}</div>
    </div>
    <div class="compact-sentiment-row">
      <div class="lbl" style="color:${color}">${label}</div>
      <div class="compact-change ${!hasCompactChange || compactChangeValue === 0 ? "zero" : compactChangeValue > 0 ? "pos" : "neg"}">${compactChange}</div>
    </div>
    ${compactSource ? '<div class="compact-source">' + esc(compactSource) + '</div>' : ''}
    <div class="compact-timestamp">${compactDateTime.map(esc).join(" · ")}</div>
    ${gstNote}
    ${isIndianIndex ? renderStandaloneStockBasket(d.component_breakdown, name) : ""}
    ${compactTechnicalDivergence}
    ${divergence(divergenceScore, d.change_pct, isIndianIndex, {count: allHeads.length, html: heads}, renderParticipantOI(participantOI))}
    ${(name === "NIFTY" || name === "BANKNIFTY") ? `
          <button type="button" class="asset-detail-open" data-asset-detail-key="${String(name).replace(/[^A-Za-z0-9_-]/g, "_")}" onclick="openAssetDetailModal(this.dataset.assetDetailKey)">👁️ विस्तृत जानकारी खोलें</button>
          <div id="asset-detail-${String(name).replace(/[^A-Za-z0-9_-]/g, "_")}" hidden aria-hidden="true" class="asset-detail-source">
            <div class="asset-detail-content">
              ${componentBreakdown}

              ${experimentalScoreLine}
              ${detailSignals}
              ${detailIndicator}
              ${detailPrice}
            </div>
          </div>
    ` : ""}
    ${(name === "NIFTY" || name === "BANKNIFTY") ? `
      ${isIndianIndex ? '<div class="asset-score-history">' + spark(scoreHistory[name], color) + '</div>' : spark(scoreHistory[name], color)}
      ${isIndianIndex ? `
        <details>
            <summary>Click for details</summary>
            <div class="hl">
              <div class="hl-title">समाचार भावना</div>
              <div class="hl-meta">कुल वर्गीकृत: ${hTotal}</div>
              <details>
                  <summary>🟢 सकारात्मक हेडलाइन देखें (${positiveHeads.length})</summary>
                  ${listHeads(positiveHeads) || '<div class="hl-meta">कोई सकारात्मक हेडलाइन नहीं मिली।</div>'}
              </details>
              <details>
                  <summary>🔴 नकारात्मक हेडलाइन देखें (${negativeHeads.length})</summary>
                  ${listHeads(negativeHeads) || '<div class="hl-meta">कोई नकारात्मक हेडलाइन नहीं मिली।</div>'}
              </details>
              <div class="hl-meta">शीर्षक पर टैप करके मूल खबर खोलें।</div>
            </div>
            <div class="hl">
              <div class="hl-title">स्कोर का मतलब</div>
              <div class="hl-meta">यह स्कोर उपलब्ध समाचारों की भावना का संकेत है; यह वास्तविक CE/PE खरीद, सभी रिटेल ट्रेडरों की पोज़िशन या पक्का ट्रेड सिग्नल नहीं है।</div>
            </div>
            <div class="hl">
              <div class="hl-title">कीमत का बदलाव</div>
              <div class="hl-meta">${hasChange ? sign + Number(d.change_pct).toFixed(2) + "%" : "बदलाव डेटा उपलब्ध नहीं"} · स्रोत का समय डैशबोर्ड के अपडेट समय में देखें।</div>
            </div>
        </details>` : ""}
      <details>
        <summary>Click for details · खबरें (${(d.headlines || []).length})</summary>
        ${heads || '<div class="hl-meta">कोई हेडलाइन नहीं मिली</div>'}
      </details>
    ` : ""}
    ${(name !== "NIFTY" && name !== "BANKNIFTY") ? `
          <button type="button" class="asset-detail-open" data-asset-detail-key="${String(name).replace(/[^A-Za-z0-9_-]/g, "_")}" onclick="openAssetDetailModal(this.dataset.assetDetailKey)">👁️ विस्तृत जानकारी खोलें</button>
          <div id="asset-detail-${String(name).replace(/[^A-Za-z0-9_-]/g, "_")}" hidden aria-hidden="true" class="asset-detail-source">
            <div class="asset-detail-content">
              ${componentBreakdown}

              ${experimentalScoreLine}
              ${detailSignals}
              ${detailIndicator}
              ${detailPrice}
            </div>
          </div>
    ` : ""}

    ${(name !== "NIFTY" && name !== "BANKNIFTY") ? `
      ${isIndianIndex ? '<div class="asset-score-history">' + spark(scoreHistory[name], color) + '</div>' : spark(scoreHistory[name], color)}
      ${isIndianIndex ? `
        <details>
            <summary>Click for details</summary>
            <div class="hl">
              <div class="hl-title">समाचार भावना</div>
              <div class="hl-meta">कुल वर्गीकृत: ${hTotal}</div>
              <details>
                  <summary>🟢 सकारात्मक हेडलाइन देखें (${positiveHeads.length})</summary>
                  ${listHeads(positiveHeads) || '<div class="hl-meta">कोई सकारात्मक हेडलाइन नहीं मिली।</div>'}
              </details>
              <details>
                  <summary>🔴 नकारात्मक हेडलाइन देखें (${negativeHeads.length})</summary>
                  ${listHeads(negativeHeads) || '<div class="hl-meta">कोई नकारात्मक हेडलाइन नहीं मिली।</div>'}
              </details>
              <div class="hl-meta">शीर्षक पर टैप करके मूल खबर खोलें।</div>
            </div>
            <div class="hl">
              <div class="hl-title">स्कोर का मतलब</div>
              <div class="hl-meta">यह स्कोर उपलब्ध समाचारों की भावना का संकेत है; यह वास्तविक CE/PE खरीद, सभी रिटेल ट्रेडरों की पोज़िशन या पक्का ट्रेड सिग्नल नहीं है।</div>
            </div>
            <div class="hl">
              <div class="hl-title">कीमत का बदलाव</div>
              <div class="hl-meta">${hasChange ? sign + Number(d.change_pct).toFixed(2) + "%" : "बदलाव डेटा उपलब्ध नहीं"} · स्रोत का समय डैशबोर्ड के अपडेट समय में देखें।</div>
            </div>
        </details>` : ""}
      <details>
        <summary>Click for details · खबरें (${(d.headlines || []).length})</summary>
        ${heads || '<div class="hl-meta">कोई हेडलाइन नहीं मिली</div>'}
      </details>
    ` : ""}
`;
  // The component-detail HTML can contain nested legacy markup. In mobile
  // browsers that may cause the chart and its two disclosure sections to be
  // parsed inside the hidden detail source. Move only these presentation
  // sections back to the card root; leave the detail modal content untouched.
  if (name === "NIFTY" || name === "BANKNIFTY") {
    const detailSource = el.querySelector(".asset-detail-source");
    if (detailSource) {
      const chartSection = detailSource.querySelector(".asset-score-history");
      const disclosureSections = Array.from(detailSource.querySelectorAll("details")).filter(section => {
        const summary = section.querySelector(":scope > summary");
        return summary && /^Click for details/.test(summary.textContent.trim());
      });
      let anchor = detailSource;
      for (const section of [chartSection, ...disclosureSections].filter(Boolean)) {
        anchor.insertAdjacentElement("afterend", section);
        anchor = section;
      }
    }
  }
  // Keep the lower sections on NIFTY/BANKNIFTY visible even if mobile CSS/grid
  // sizing behaves differently in the embedded browser.
  if (name === "NIFTY" || name === "BANKNIFTY") {
    el.style.setProperty("height", "auto", "important");
    el.style.setProperty("min-height", "max-content", "important");
    el.style.setProperty("max-height", "none", "important");
    el.style.setProperty("overflow", "visible", "important");
    el.style.setProperty("align-self", "start", "important");
    el.querySelectorAll(".asset-score-history, details").forEach(section => {
      section.style.setProperty("display", "block", "important");
      section.style.setProperty("visibility", "visible", "important");
      section.style.setProperty("max-height", "none", "important");
      section.style.setProperty("overflow", "visible", "important");
    });
  }
  el.style.cursor = "pointer";
  el.addEventListener("click", (ev) => {
    const inner = ev.target.closest && ev.target.closest("details, a, button");
    if (inner && el.contains(inner)) return;
    openChart(name);
  });
  return el;
}

function renderNiftyPremiumRadar(data) {
  const box = document.getElementById("nifty-premium-radar-content");
  if (!box) return;
  // Keep the TradingView embed outside this dynamically refreshed content node.
  // Its original HTML script must remain in place so the browser executes it only once.
  const tvSectionHtml = "";
  const initializeNsePremiumCharts = () => {
    const section = document.getElementById("trinetra-tv-section-slot");
    if (!section) return;
    if (section.dataset.nseInitialized === "1") return;
    section.dataset.nseInitialized = "1";
    const niftyHost = section.querySelector("#trinetra-nifty-chart");
    const niftyStatus = section.querySelector("#trinetra-nifty-chart-status");
    let niftyArchive = null;
    let niftyChart = null;
    let niftyCandleSeries = null;
    let niftyEma20Series = null;
    let niftyEma50Series = null;
    const setNiftyStatus = (p) => {
      const sourceCount = Array.isArray(p.candles) ? p.candles.length : 0;
      const chartBars = toChartCandles(p);
      const last = chartBars.length ? chartBars[chartBars.length-1] : null;
      const fetched = p.fetched_at ? new Date(p.fetched_at) : null;
      const lastAt = last ? new Date(last.time*1000) : null;
      const stamp = d => d&&Number.isFinite(d.getTime()) ? d.toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"2-digit",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit",hour12:true})+" IST" : "समय उपलब्ध नहीं";
      if(niftyStatus) niftyStatus.textContent = last
        ? "स्रोत: Yahoo Finance · सत्यापित 5-मिनट OHLC से बने 15-मिनट candles · "+sourceCount+" मूल 5-मिनट candles · "+chartBars.length+" पूर्ण 15-मिनट bars · अंतिम 15-मिनट candle: "+stamp(lastAt)+" · archive refresh: "+stamp(fetched)+" · ऐतिहासिक/विलंबित डेटा; live feed का दावा नहीं।"
        : "NIFTY के सत्यापित candles उपलब्ध नहीं। कोई अनुमानित candle नहीं दिखाई जाएगी।";
    };
    const toChartCandles = p => {
      const source=(Array.isArray(p.candles)?p.candles:[])
        .filter(x=>x&&Number.isFinite(Date.parse(x.time))&&["open","high","low","close"].every(k=>Number.isFinite(Number(x[k]))&&Number(x[k])>0))
        .map(x=>({time:Math.floor(Date.parse(x.time)/1000),open:Number(x.open),high:Number(x.high),low:Number(x.low),close:Number(x.close)}))
        .sort((x,y)=>x.time-y.time)
        .filter((x,i,a)=>i===0||x.time>a[i-1].time);
      const groups=new Map();
      source.forEach(bar=>{
        const d=new Date(bar.time*1000);
        const ist=new Date(d.getTime()+330*60000);
        const mins=ist.getUTCHours()*60+ist.getUTCMinutes();
        if(mins<555||mins>=930)return;
        const session=ist.toISOString().slice(0,10);
        const slot=Math.floor((mins-555)/15);
        const key=session+"_"+slot;
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(bar);
      });
      const result=[];
      groups.forEach(group=>{
        group.sort((a,b)=>a.time-b.time);
        if(group.length!==3)return; // अधूरा 15-मिनट bar कभी नहीं दिखाएँ
        const first=group[0],last=group[2];
        result.push({time:first.time,open:first.open,high:Math.max(...group.map(x=>x.high)),low:Math.min(...group.map(x=>x.low)),close:last.close});
      });
      return result.sort((a,b)=>a.time-b.time);
    };
    const emaPoints=(bars,period)=>{
      if(!bars.length)return [];
      const k=2/(period+1);let value=bars[0].close;
      return bars.map((bar,i)=>{value=i===0?bar.close:bar.close*k+value*(1-k);return {time:bar.time,value:Number(value.toFixed(2))};});
    };
    const initNiftyInteractiveChart = () => {
      if(!niftyHost || niftyChart || !window.LightweightCharts) return;
      niftyChart = LightweightCharts.createChart(niftyHost,{
        width:Math.max(280,niftyHost.clientWidth),height:Math.max(260,niftyHost.clientHeight),
        layout:{background:{type:"solid",color:"#0b1730"},textColor:"#b9cbe0",fontFamily:"Arial",fontSize:12},
        grid:{vertLines:{color:"rgba(139,169,201,.12)"},horzLines:{color:"rgba(139,169,201,.18)"}},
        crosshair:{mode:LightweightCharts.CrosshairMode.Magnet,vertLine:{color:"#55e6ff",labelBackgroundColor:"#176b87"},horzLine:{color:"#55e6ff",labelBackgroundColor:"#176b87"}},
        rightPriceScale:{borderColor:"rgba(139,169,201,.35)",scaleMargins:{top:.08,bottom:.12}},
        timeScale:{borderColor:"rgba(139,169,201,.35)",timeVisible:true,secondsVisible:false,rightOffset:5,barSpacing:8},
        handleScroll:{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:false},
        handleScale:{mouseWheel:true,pinch:true,axisPressedMouseMove:true},
        localization:{locale:"en-IN",priceFormatter:v=>Number(v).toLocaleString("en-IN",{maximumFractionDigits:2})}
      });
      niftyCandleSeries=niftyChart.addCandlestickSeries({
        upColor:"#71e0b5",downColor:"#ff8b9b",borderUpColor:"#71e0b5",borderDownColor:"#ff8b9b",
        wickUpColor:"#71e0b5",wickDownColor:"#ff8b9b",priceLineVisible:true,lastValueVisible:true
      });
      niftyEma20Series=niftyChart.addLineSeries({color:"#f5c451",lineWidth:2,title:"EMA 20",lastValueVisible:true,priceLineVisible:false});
      niftyEma50Series=niftyChart.addLineSeries({color:"#6bbcff",lineWidth:2,title:"EMA 50",lastValueVisible:true,priceLineVisible:false});
      niftyChart.subscribeCrosshairMove(param=>{
        if(!niftyStatus||!param||!param.time||!param.seriesData) return;
        const bar=param.seriesData.get(niftyCandleSeries);
        if(!bar) return;
        const time=typeof param.time==="number"?new Date(param.time*1000):null;
        const stamp=time?time.toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",hour12:false})+" IST":"";
        niftyStatus.textContent="NIFTY 50 · "+stamp+" · O "+bar.open.toFixed(2)+" · H "+bar.high.toFixed(2)+" · L "+bar.low.toFixed(2)+" · C "+bar.close.toFixed(2)+" · वास्तविक 15-मिनट OHLC";
      });
      if(typeof ResizeObserver==="function"){
        new ResizeObserver(()=>{if(niftyChart&&niftyHost)niftyChart.applyOptions({width:Math.max(280,niftyHost.clientWidth),height:Math.max(260,niftyHost.clientHeight)});}).observe(niftyHost);
      }
    };
    const refreshNiftyChartData = () => fetch("nifty_chart_data.json?ts="+Date.now(),{cache:"no-store"})
      .then(r=>{if(!r.ok)throw new Error("HTTP "+r.status);return r.json();})
      .then(p=>{
        niftyArchive=p;
        const bars=toChartCandles(p);
        if(window.LightweightCharts){
          initNiftyInteractiveChart();
          if(niftyCandleSeries&&bars.length){
            niftyCandleSeries.setData(bars);
            niftyEma20Series.setData(emaPoints(bars,20));
            niftyEma50Series.setData(emaPoints(bars,50));
            niftyChart.timeScale().fitContent();
          } else if(niftyStatus) niftyStatus.textContent="NIFTY के पूर्ण 15-मिनट candles उपलब्ध नहीं। कोई अनुमानित candle नहीं दिखाई जाएगी।";
        } else if(niftyStatus) niftyStatus.textContent="इंटरैक्टिव चार्ट लाइब्रेरी लोड नहीं हुई। इंटरनेट कनेक्शन जाँचें; डेटा स्रोत उपलब्ध है।";
        setNiftyStatus(p);
      })
      .catch(()=>{if(niftyStatus)niftyStatus.textContent="NIFTY chart data अभी उपलब्ध नहीं। कोई नकली डेटा नहीं दिखाया गया।";});
    if(window.LightweightCharts) refreshNiftyChartData();
    else {
      const lib=document.createElement("script");
      lib.src="https://unpkg.com/lightweight-charts@4.2.2/dist/lightweight-charts.standalone.production.js";
      lib.onload=refreshNiftyChartData;
      lib.onerror=()=>{if(niftyStatus)niftyStatus.textContent="इंटरैक्टिव चार्ट लाइब्रेरी लोड नहीं हुई। इंटरनेट/CDN उपलब्ध होने पर पुनः प्रयास करें।";};
      document.head.appendChild(lib);
    }
    const fitButton=document.getElementById("trinetra-nifty-fit");
    if(fitButton) fitButton.addEventListener("click",()=>{if(niftyChart)niftyChart.timeScale().fitContent();});
    const refreshButton=document.getElementById("trinetra-nifty-refresh");
    if(refreshButton) refreshButton.addEventListener("click",refreshNiftyChartData);
    const strikeInput = section.querySelector("#trinetra-premium-strike");
    const expiryLabel = section.querySelector("#trinetra-premium-expiry");
    const statusLabel = section.querySelector("#trinetra-premium-source-status");
    let archive = null;
    const draw = (id, points, color, emptyText) => {
      const canvas = section.querySelector("#" + id);
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect(), w = Math.max(260, rect.width || 600), h = Math.max(180, rect.height || 300);
      const dpr = Math.max(1, window.devicePixelRatio || 1);
      canvas.width = Math.round(w*dpr); canvas.height = Math.round(h*dpr);
      const ctx = canvas.getContext("2d"); if (!ctx) return;
      ctx.setTransform(dpr,0,0,dpr,0,0); ctx.fillStyle="#0b1730"; ctx.fillRect(0,0,w,h);
      const L=62,R=14,T=16,B=34,pw=w-L-R,ph=h-T-B;
      const valid=(Array.isArray(points)?points:[]).filter(p=>Number.isFinite(Number(p.value))&&Number.isFinite(Date.parse(p.time)));
      ctx.font="11px Arial"; ctx.fillStyle="#9db3cc"; ctx.strokeStyle="rgba(139,169,201,.18)";
      if(valid.length===0){
        // Keep a visible chart frame when no verified NSE point is available.
        for(let i=0;i<=4;i++){
          const y=T+ph*i/4;ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(w-R,y);ctx.stroke();
          ctx.textAlign="right";ctx.fillText("--",L-7,y+4);
        }
        for(let i=0;i<=2;i++){
          const x=L+pw*i/2;ctx.beginPath();ctx.moveTo(x,T);ctx.lineTo(x,T+ph);ctx.stroke();
        }
        ctx.textAlign="center";ctx.fillText("पिछला डेटा",L,h-10);ctx.fillText("नया डेटा",w-R,h-10);
        ctx.textAlign="left";ctx.fillStyle="#d7e7f8";ctx.fillText(emptyText,14,Math.round(h/2));
        return;
      }
      const vals=valid.map(p=>Number(p.value)); let min=Math.min(...vals),max=Math.max(...vals);
      if(max===min){const pad=Math.max(1,Math.abs(max)*.01);min-=pad;max+=pad;}else{const pad=(max-min)*.12;min-=pad;max+=pad;}
      for(let i=0;i<=4;i++){const y=T+ph*i/4;ctx.beginPath();ctx.moveTo(L,y);ctx.lineTo(w-R,y);ctx.stroke();ctx.textAlign="right";ctx.fillText((max-(max-min)*i/4).toLocaleString("en-IN",{maximumFractionDigits:2}),L-7,y+4);}
      const t0=Date.parse(valid[0].time),t1=Date.parse(valid[valid.length-1].time),span=Math.max(1,t1-t0);
      const pointX=p=>valid.length===1?L+pw/2:L+(Date.parse(p.time)-t0)/span*pw;
      ctx.strokeStyle=color;ctx.lineWidth=2;ctx.beginPath();
      valid.forEach((p,i)=>{const x=pointX(p),y=T+(max-Number(p.value))/(max-min)*ph;if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();
      ctx.fillStyle=color;valid.forEach(p=>{const x=pointX(p),y=T+(max-Number(p.value))/(max-min)*ph;ctx.beginPath();ctx.arc(x,y,valid.length===1?5:2.8,0,Math.PI*2);ctx.fill();});
      ctx.fillStyle="#9db3cc";ctx.textAlign="center";[0,.5,1].forEach(f=>ctx.fillText(new Date(t0+span*f).toLocaleTimeString("en-IN",{timeZone:"Asia/Kolkata",hour:"2-digit",minute:"2-digit",hour12:false}),L+pw*f,h-10));
    };
    const render = () => {
      if (!archive || !Array.isArray(archive.snapshots)) return;
      const snaps=archive.snapshots.filter(s=>s&&Number.isFinite(Number(s.underlying))&&s.source_timestamp);
      const latest=snaps[snaps.length-1];
      if(!latest){
        statusLabel.textContent="NIFTY TradingView चार्ट स्वतंत्र रूप से खुला है। CE/PE के लिए NSE option snapshot की प्रतीक्षा है।";
        const peCard=section.querySelector("#trinetra-pe-card"),ceCard=section.querySelector("#trinetra-ce-card");
        if(peCard)peCard.style.display="none";if(ceCard)ceCard.style.display="none";
        return;
      }
      const expiry=latest.expiry;if(expiryLabel)expiryLabel.textContent="Expiry: "+expiry;
      const strike=Number(strikeInput&&strikeInput.value);
      const option=side=>snaps.filter(s=>s.expiry===expiry).map(s=>{const p=(s.points||[]).find(x=>x.side===side&&Number(x.strike)===strike);return p?{time:s.source_timestamp,value:Number(p.ltp)}:null;}).filter(Boolean);
      const hasStrike=Number.isFinite(strike)&&strike>0;
      const peCard=section.querySelector("#trinetra-pe-card"),ceCard=section.querySelector("#trinetra-ce-card");
      if(peCard)peCard.style.display=hasStrike?"block":"none";
      if(ceCard)ceCard.style.display=hasStrike?"block":"none";
      if(hasStrike){
        draw("trinetra-pe-canvas",option("PE"),"#ff8b9b","इस Strike का PE डेटा अभी नहीं");
        draw("trinetra-ce-canvas",option("CE"),"#71e0b5","इस Strike का CE डेटा अभी नहीं");
      }
      const stamp=new Date(latest.source_timestamp),age=(Date.now()-stamp.getTime())/60000;
      statusLabel.textContent="स्रोत: NSE India option-chain-v3 · "+stamp.toLocaleString("en-IN",{timeZone:"Asia/Kolkata",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",hour12:true})+" IST · "+(Number.isFinite(age)?Math.max(0,Math.round(age))+" मिनट पुराना":"समय जाँच नहीं हुआ")+" · लगभग 10 मिनट के LTP snapshots; OHLC candles नहीं।";
    };
    if(strikeInput&&strikeInput.dataset.bound!=="1"){strikeInput.dataset.bound="1";strikeInput.addEventListener("input",render);strikeInput.addEventListener("change",render);}
    fetch("nse_option_premium_snapshots.json?ts="+Date.now(),{cache:"no-store"}).then(r=>{if(!r.ok)throw new Error("HTTP "+r.status);return r.json();}).then(p=>{archive=p;render();}).catch(()=>{statusLabel.textContent="NIFTY TradingView चार्ट खुला है। NSE option snapshot उपलब्ध नहीं; CE/PE फिलहाल बंद हैं।";const peCard=section.querySelector("#trinetra-pe-card"),ceCard=section.querySelector("#trinetra-ce-card");if(peCard)peCard.style.display="none";if(ceCard)ceCard.style.display="none";});
    if(typeof ResizeObserver==="function"&&!section.dataset.resizeBound){section.dataset.resizeBound="1";const observer=new ResizeObserver(()=>render());section.querySelectorAll("canvas").forEach(c=>observer.observe(c));}
  };
  const r = data && data.range;
  const n = data && data.instruments && data.instruments.NIFTY;
  const updated = data && data.updated ? new Date(data.updated) : null;
  const validUpdated = updated && Number.isFinite(updated.getTime());
  const ageMin = validUpdated ? (Date.now() - updated.getTime()) / 60000 : Infinity;
  const tradeGuardBlocked = document.getElementById("trade-guard")?.classList.contains("block");
  const fresh = validUpdated && ageMin >= -5 && ageMin <= 45 && !tradeGuardBlocked && !(n && n.stale);
  if (!fresh || !r || !r.ok || !Number.isFinite(Number(r.last_close))) {
    box.innerHTML = '<div class="warn">⛔ NO TRADE — NIFTY का सत्यापित ताज़ा डेटा उपलब्ध नहीं।</div><div class="sub">प्रीमियम या एंट्री लेवल अनुमान से नहीं दिखाए जाएंगे।</div>';
    initializeNsePremiumCharts();
    return;
  }
  const previous = r.previous_session || {};
  const spot = Number(r.last_close);
  const fmt = value => Number(value).toLocaleString("en-IN", {maximumFractionDigits: 2});
  const stamp = updated.toLocaleString("en-IN", {timeZone:"Asia/Kolkata",day:"2-digit",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit",hour12:true});
  const levels = Array.isArray(data.levels) ? data.levels.slice(0, 7) : [];
  const levelHtml = levels.length
    ? levels.map(x => '<span style="display:inline-block;margin:3px 5px 3px 0;padding:5px 8px;border:1px solid #285078;border-radius:7px;color:#cde7ff">'+(x.label ? esc(x.label)+' · ' : '')+fmt(x.level)+'</span>').join("")
    : '<span class="sub">अलग वॉच-लेवल उपलब्ध नहीं</span>';

  // Only a timestamped NSE/validated live quote from today's open session may drive a spot trigger.
  const quoteDate = String(n && n.price_as_of || "").trim();
  const quoteTime = String(n && n.price_time || "").trim();
  const dateMatch = quoteDate.match(/^(?:(\d{2})\/(\d{2})\/(\d{4})|(\d{4})-(\d{2})-(\d{2})|(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4}))/);
  const timeMatch = quoteTime.match(/^(\d{1,2})[:.](\d{2})\s*(AM|PM)\s*IST$/i);
  let quoteAgeMin = Infinity;
  if (dateMatch && timeMatch) {
    const months = {Jan:1,Feb:2,Mar:3,Apr:4,May:5,Jun:6,Jul:7,Aug:8,Sep:9,Oct:10,Nov:11,Dec:12};
    const day = Number(dateMatch[1] || dateMatch[6] || dateMatch[7]);
    const month = Number(dateMatch[2] || dateMatch[5] || months[dateMatch[8]]);
    const year = Number(dateMatch[3] || dateMatch[4] || dateMatch[9]);
    let hh = Number(timeMatch[1]) % 12;
    const mm = Number(timeMatch[2]);
    if (timeMatch[3].toUpperCase() === "PM") hh += 12;
    const validDate = month >= 1 && month <= 12 && day >= 1 && day <= 31;
    const validTime = hh >= 0 && hh <= 23 && mm >= 0 && mm <= 59;
    if (validDate && validTime) {
      // Convert the published IST clock to UTC explicitly; do not depend on device timezone.
      const qDate = Date.UTC(year, month - 1, day, hh, mm) - 330 * 60000;
      const check = new Date(Date.UTC(year, month - 1, day));
      if (check.getUTCFullYear() === year && check.getUTCMonth() === month - 1 && check.getUTCDate() === day) {
        quoteAgeMin = (Date.now() - qDate) / 60000;
      }
    }
  }
  const liveSpot = Number(n && n.price);
  const liveQuoteFresh = data.market_closed !== true && Number.isFinite(liveSpot) && liveSpot > 0
    && quoteAgeMin >= -2 && quoteAgeMin <= 15;
  // Use today's verified quote for ATM only while fresh; otherwise retain the previous-close reference.
  const atmReferenceSpot = liveQuoteFresh ? liveSpot : spot;
  const atm = Math.round(atmReferenceSpot / 50) * 50;
  const atmLabel = liveQuoteFresh ? "ताज़ा Spot आधारित ATM" : "पिछले बंद पर ATM संदर्भ";
  let triggerTitle = "ताज़ा live Spot Quote उपलब्ध नहीं";
  let triggerDetail = "अंतिम बंद और पिछले सत्र के स्तर केवल संदर्भ हैं। आज का Spot Quote मिलने तक कोई CE/PE दिशा नहीं।";
  let triggerSide = "NO TRADE";
  if (liveQuoteFresh && Number.isFinite(Number(previous.high)) && Number.isFinite(Number(previous.low))) {
    if (liveSpot > Number(previous.high)) {
      triggerTitle = "पिछले High के ऊपर — CE निगरानी";
      triggerDetail = "Spot पिछले सत्र के High से ऊपर है। इसे breakout entry न मानें; 5m/15m candle close और retest/reclaim की पुष्टि बाकी है।";
      triggerSide = "CE WATCH · CONFIRMATION PENDING";
    } else if (liveSpot < Number(previous.low)) {
      triggerTitle = "पिछले Low के नीचे — PE निगरानी";
      triggerDetail = "Spot पिछले सत्र के Low से नीचे है। इसे breakdown entry न मानें; 5m/15m candle close और retest/rejection की पुष्टि बाकी है।";
      triggerSide = "PE WATCH · CONFIRMATION PENDING";
    } else {
      triggerTitle = "पिछले High–Low के बीच — Range";
      triggerDetail = "Spot पिछले सत्र की range में है। स्पष्ट breakout/breakdown और retest मिलने तक CE/PE में जल्दबाज़ी नहीं।";
      triggerSide = "WAIT · RANGE";
    }
  }
  box.innerHTML = `
    <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between">
      <strong style="color:#55e6ff;font-size:16px">PRE-MARKET REFERENCE</strong>
      <span style="font-size:11px;color:#aab4c4">Dashboard snapshot · ${esc(stamp)} IST</span>
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:9px;margin-top:12px">
      <div class="card"><div class="lbl">पिछले पूरे सत्र का बंद</div><div class="big">${fmt(spot)}</div></div>
      <div class="card"><div class="lbl">${atmLabel}</div><div class="big">${fmt(atm)}</div><div class="sub">${liveQuoteFresh ? 'Live Spot '+fmt(liveSpot)+' · '+esc(quoteTime) : 'पिछले बंद '+fmt(spot)+' के आधार पर · 50-पॉइंट अंतर'}</div></div>
      <div class="card"><div class="lbl">VIX आधारित संभावित रेंज</div><div class="big" style="font-size:19px">${fmt(r.low)} – ${fmt(r.high)}</div><div class="sub">68% सांख्यिकीय अनुमान, गारंटी नहीं</div></div>
    </div>
    <div style="margin-top:12px"><b>CE निगरानी:</b> ${fmt(atm)} CE · <b>PE निगरानी:</b> ${fmt(atm)} PE</div>
    <div style="margin-top:8px"><b>महत्वपूर्ण स्पॉट वॉच-लेवल:</b><div style="margin-top:5px">${levelHtml}</div></div><div class="sub" style="margin-top:4px">स्रोत: Yahoo Finance दैनिक OHLC · ये संदर्भ स्तर हैं, लाइव स्पॉट या Option Premium नहीं।</div>
    <div style="margin-top:12px;padding:10px;border:1px solid #285078;border-radius:9px">
      <b style="color:#8edbff">SPOT TRIGGER · ${esc(triggerSide)}</b>
      <div style="font-weight:800;margin-top:5px">${esc(triggerTitle)}</div>
      <div class="sub" style="margin-top:5px">${esc(triggerDetail)}</div>
      <div class="sub" style="margin-top:5px">${liveQuoteFresh ? 'Live Spot: '+fmt(liveSpot)+' · '+esc(quoteTime) : 'Live Spot quote timestamp/freshness verified नहीं'}</div>
    </div>
    <div style="margin-top:12px;padding:10px;border:1px solid #a56b32;border-radius:9px;background:rgba(95,55,16,.16)">
      <b style="color:#ffd28a">⏳ OPTION PREMIUM FEED CONNECTED नहीं</b>
      <div class="sub" style="margin-top:5px">CE/PE का वास्तविक या प्रमाणित DELAYED LTP, प्रीमियम-वैल्यू ज़ोन, एंट्री, SL और Target अभी उपलब्ध नहीं। इसलिए ATM स्ट्राइक केवल निगरानी संदर्भ है—BUY CALL नहीं।</div>
      <div style="margin-top:6px;font-weight:800;color:#ff9c9c">अभी: NO TRADE · 5m/15m candle और premium पुष्टि बाकी</div>
    </div>
    <div class="sub" style="margin-top:9px">एक live quote breakout/breakdown की पुष्टि नहीं है। 5m/15m candle close + retest और प्रमाणित option premium के बिना Entry/SL/Target जारी नहीं होगा।</div>
    `;
  // The static TradingView embed is never replaced during dashboard refreshes.
  initializeNsePremiumCharts();
}

function renderRange(r) {
  const box = document.getElementById("range");
  if (!r || !r.ok) {
    box.innerHTML = `<div class="warn">रेंज इस बार नहीं निकली।</div>
      <div class="sub">${esc((r && r.error) || "")}</div>`;
    return;
  }
  box.innerHTML = `
    <div class="sub">India VIX ${r.vix} से · 68% संभावना</div>
    <div class="range-val" style="margin-top:4px">± ${r.move_pts} अंक <span style="font-size:13px;color:#aab">(±${r.move_pct}%)</span></div>
    <div class="range-bar"><div class="range-mark"></div></div>
    <div class="range-nums">
      <span>${r.low.toLocaleString("en-IN")}</span>
      <span>अंतिम बंद: <b style="color:#e6e9f2">${r.last_close.toLocaleString("en-IN")}</b></span>
      <span>${r.high.toLocaleString("en-IN")}</span>
    </div>
    <div class="sub" style="margin-top:10px">यह संभावना है, गारंटी नहीं।</div>`;
}

function classifyThreeWayCrowdMood(t) {
  if (!t || t.bull_score_pct == null || t.bear_score_pct == null || t.neutral_score_pct == null) return null;
  const bull = Number(t.bull_score_pct);
  const bear = Number(t.bear_score_pct);
  const neutral = Number(t.neutral_score_pct);
  const values = [bull, bear, neutral];
  if (!values.every(value => Number.isFinite(value) && value >= 0 && value <= 100)
      || Math.abs(bull + bear + neutral - 100) > 2) return null;
  const directionalTotal = bull + bear;
  if (directionalTotal < 1.0) {
    return { state: "NEUTRAL", direction: "NEUTRAL", color: "#aab4c4", extreme: false, bull, bear, neutral, directionalBullPct: null };
  }
  const directionalBullPct = bull / directionalTotal * 100;
  if (directionalBullPct >= 70) {
    return { state: "EXTREMELY BULLISH", direction: "BULLISH", color: "#35d07f", extreme: true, bull, bear, neutral, directionalBullPct };
  }
  if (directionalBullPct <= 30) {
    return { state: "EXTREMELY BEARISH", direction: "BEARISH", color: "#ff5d68", extreme: true, bull, bear, neutral, directionalBullPct };
  }
  if (directionalBullPct > 50) {
    return { state: "BULLISH", direction: "BULLISH", color: "#35d07f", extreme: false, bull, bear, neutral, directionalBullPct };
  }
  if (directionalBullPct < 50) {
    return { state: "BEARISH", direction: "BEARISH", color: "#ff5d68", extreme: false, bull, bear, neutral, directionalBullPct };
  }
  return { state: "NEUTRAL", direction: "NEUTRAL", color: "#aab4c4", extreme: false, bull, bear, neutral, directionalBullPct };
}

function isSharedTrendsReadingVisible(trends, mood, now = new Date()) {
  if (!trends || !mood || trends.ok !== true || mood.ok !== true
      || trends.stale || mood.stale
      || trends.scan_status !== "success" || mood.scan_status !== "success"
      || !trends.scan_id || trends.scan_id !== mood.scan_id
      || !trends.scan_started_at || trends.scan_started_at !== mood.scan_started_at
      || !trends.scan_completed_at || trends.scan_completed_at !== mood.scan_completed_at
      || trends.scheduled_slot_id !== mood.scheduled_slot_id
      || trends.scan_trigger !== mood.scan_trigger) {
    return false;
  }
  const stamp = Date.parse(trends.scan_started_at);
  const completed = Date.parse(trends.scan_completed_at);
  if (!Number.isFinite(stamp) || !Number.isFinite(completed)
      || stamp > now.getTime() + 5 * 60 * 1000
      || completed > now.getTime() + 5 * 60 * 1000
      || completed < stamp) return false;

  // A validated reading remains visible until another scheduled scan actually
  // publishes its result. Clock boundaries alone do not expire readings:
  // a successful next scan replaces it; a failed next scan publishes failure
  // and hides it. Manual scans follow the same rule, before or after a slot.
  return true;
}

function isRecoveredManualReadingVisible(reading, now = new Date()) {
  if (!reading || reading.available !== true || reading.scan_status !== "success") return false;
  const stamp = Date.parse(reading.source_data_time || "");
  if (!Number.isFinite(stamp) || stamp > now.getTime() + 5 * 60 * 1000) return false;
  // Keep the recovered successful reading visible until a later scheduled/manual
  // scan publishes a replacement. A failed scan replaces crowd_mood and removes
  // this recovery payload, so clock boundaries alone must not hide it.
  return true;
}

function renderCrowd(data) {
  const box = document.getElementById("crowd-content");
  const t = data.crowd_mood || {};
  const hs = data.headline_split || { pos: 0, neg: 0 };
  const cs = data.crowd_stats || { tracked: 0, trap: 0, followed: 0 };
  const sharedTrendsVisible = isSharedTrendsReadingVisible(data.trends, t);
  const recovered = !sharedTrendsVisible && t.recovered_reading
    && t.recovered_reading.run_id === 49687666425
    && isRecoveredManualReadingVisible(t.recovered_reading) ? t.recovered_reading : null;

  let moodHtml;
  const hasFreshOneDayMood = sharedTrendsVisible && t.ok === true && !t.stale
    && t.source_timeframe === "now 1-d"
    && t.today_basis === "now_1d_35_phrase_scan"
    && Number.isFinite(Date.parse(t.source_data_time || ""));
  if (recovered) {
    moodHtml = `<div class="sub">सफल Manual Google Trends scan · स्रोत समय: ${esc(istTime(recovered.source_data_time))} IST</div>
      <div class="mood-bar"><div class="mood-bull" style="width:${recovered.bullish_pct}%"></div><div class="mood-bear" style="width:${recovered.bearish_pct}%"></div></div>
      <div class="mood-split" style="flex-wrap:wrap;gap:6px"><span class="pos">बुलिश ${Number(recovered.bullish_pct).toFixed(1)}%</span><span class="neg">बियरिश ${Number(recovered.bearish_pct).toFixed(1)}%</span><span class="sub">न्यूट्रल ${Number(recovered.neutral_pct).toFixed(1)}%</span></div>
      <div class="sub" style="margin-top:6px">35 keywords · 10 groups · ऐतिहासिक रूप से सुरक्षित कुल परिणाम; individual keyword और सवालों के indices उपलब्ध नहीं हैं।</div>`;
  } else if (hasFreshOneDayMood) {
    // These two zero-weight questions are intentionally never displayed,
    // including in previously published snapshots.
    const qItems = [];
    const qBear = qItems.find(item => item.term === "kya share market girega" && item.direction === "bearish");
    const qBull = qItems.find(item => item.term === "kya share market upar jayega" && item.direction === "bullish");
    const qBearValue = Number(qBear && qBear.interest);
    const qBullValue = Number(qBull && qBull.interest);
    const qMax = Math.max(qBearValue, qBullValue);
    const qBearWidth = qMax > 0 ? qBearValue / qMax * 100 : 0;
    const qBullWidth = qMax > 0 ? qBullValue / qMax * 100 : 0;
    const questionHtml = qBear && qBull && [qBearValue, qBullValue].every(value => Number.isFinite(value) && value >= 0)
      ? `<div style="margin-top:12px" class="sub">🔎 भीड़ के सवाल · Google Trends रुचि सूचकांक</div>
        <div class="sub" style="margin-top:3px">दोनों सवाल इसी 35-keyword स्कैन से · अलग API Request नहीं</div>
        <div style="margin-top:9px">
          <div style="margin-bottom:3px;font-weight:800" class="neg">🔴 बाजार गिरने का डर</div>
          <div class="mood-split" style="justify-content:space-between;gap:6px;align-items:center">
            <div style="min-width:0"><div class="neg" style="font-size:12px">Bearish सवाल</div><div style="font-size:12px">“kya share market girega”</div></div>
            <div style="text-align:right"><div class="neg" style="font-size:21px;font-weight:900;font-variant-numeric:tabular-nums">${Number.isInteger(qBearValue) ? String(qBearValue) : qBearValue.toFixed(1)}</div><div class="sub" style="font-size:10px">Google Trends रुचि · Relative Index</div></div>
          </div>
          <div style="height:6px;border-radius:99px;background:var(--line);overflow:hidden;margin:5px 0 12px"><div style="height:100%;width:${qBearWidth}%;background:#ff5d68;border-radius:99px"></div></div>
          <div style="margin-bottom:3px;font-weight:800" class="pos">🟢 बाजार ऊपर जाने की उम्मीद</div>
          <div class="mood-split" style="justify-content:space-between;gap:6px;align-items:center">
            <div style="min-width:0"><div class="pos" style="font-size:12px">Bullish सवाल</div><div style="font-size:12px">“kya share market upar jayega”</div></div>
            <div style="text-align:right"><div class="pos" style="font-size:21px;font-weight:900;font-variant-numeric:tabular-nums">${Number.isInteger(qBullValue) ? String(qBullValue) : qBullValue.toFixed(1)}</div><div class="sub" style="font-size:10px">Google Trends रुचि · Relative Index</div></div>
          </div>
          <div style="height:6px;border-radius:99px;background:var(--line);overflow:hidden;margin:5px 0 0"><div style="height:100%;width:${qBullWidth}%;background:#35d07f;border-radius:99px"></div></div>
        </div>`
      : "";
    const bull = Number(t.bullish_pct);
    const bear = Number(t.bearish_pct);
    const values = [bull, bear];
    const valid = values.every(value => Number.isFinite(value) && value >= 0 && value <= 100)
      && Math.abs(bull + bear - 100) <= 0.2;
    if (valid) {
      const state = String(t.state || "NEUTRAL");
      const color = state.includes("BULLISH") ? "#35d07f" :
        state.includes("BEARISH") ? "#ff5d68" : "#aab4c4";
      moodHtml = `
        ${t.source_data_time ? `<div class="sub">स्रोत: Google Trends · समय: ${esc(istTime(t.source_data_time))}</div>` : ""}
        <div style="margin:12px 0 8px;font-size:25px;font-weight:900;letter-spacing:.2px;color:${color}">${esc(state)}</div>
        <div class="mood-bar"><div class="mood-bull" style="width:${bull}%"></div><div class="mood-bear" style="width:${bear}%"></div></div>
        <div class="mood-split" style="flex-wrap:wrap;gap:6px"><span class="pos">बुलिश ${bull.toFixed(1)}%</span><span class="neg">बियरिश ${bear.toFixed(1)}%</span></div>
        ${questionHtml}
      `;
    } else {
      moodHtml = '<div class="sub" style="font-weight:900">भीड़ का मूड अभी उपलब्ध नहीं है।</div><div class="sub">Google Trends की नई रीडिंग सत्यापन में सफल नहीं हुई।</div>';
    }
  } else {
    const why = "नई 35-keyword Google Trends रीडिंग सत्यापन में सफल नहीं हुई; अगले तय स्कैन तक मूड छिपा रहेगा।";
    moodHtml = `<div class="sub" style="font-weight:900">भीड़ का मूड अभी उपलब्ध नहीं है।</div><div class="sub">${esc(why)}</div>`;
  }

  const hTotal = hs.pos + hs.neg;
  const hBull = hTotal ? Math.round((hs.pos / hTotal) * 100) : null;
  const headHtml = hTotal ? `
    <div style="margin-top:14px" class="sub">Nifty/Sensex समाचार: सकारात्मक ${hs.pos} · नकारात्मक ${hs.neg}</div>
    <div class="mood-bar"><div class="mood-bull" style="width:${hBull}%"></div><div class="mood-bear" style="width:${100-hBull}%"></div></div>` :
    `<div class="sub" style="margin-top:14px">समाचार भावना: डेटा उपलब्ध नहीं</div>`;

  const trapLine = `<div class="sub" style="margin-top:12px">भीड़ एकतरफ़ा दिन: उलटी गई ${cs.trap} · सही निकली ${cs.followed} · कुल ${cs.tracked}</div>`;
  box.innerHTML = `${moodHtml}${headHtml}${trapLine}`;
}

function renderTrapDetector(data) {
  const box = document.getElementById("trap-detector");
  const t = data.crowd_mood || {};
  const legacy = data.trends || {};
  const qh = t.question_highlights || {};
  const sharedTrendsVisible = isSharedTrendsReadingVisible(legacy, t);
  const legacyZeroQuestions = t.combined_basis === "single_35_phrase_scan_including_market_questions"
    && qh.ok === true && qh.source_timeframe === "now 1-d"
    && qh.source_data_time === t.source_data_time && qh.anchor === "nifty"
    && Array.isArray(qh.items) && qh.items.length === 2
    && qh.items.every(item => ["kya share market girega", "kya share market upar jayega"].includes(item.term) && Number(item.interest) === 0);
  const questionsExcluded = sharedTrendsVisible && t.ok === true && !t.stale
    && Number.isFinite(Date.parse(t.source_data_time || ""))
    && ((t.combined_basis === "single_35_phrase_scan_excluding_two_zero_weight_market_questions"
      && qh.ok === false && Array.isArray(qh.items) && qh.items.length === 0) || legacyZeroQuestions);
  const mainValues = [legacy.bull_score_pct, legacy.bear_score_pct, legacy.neutral_score_pct].map(Number);
  const mainFresh = legacy.ok === true && !legacy.stale && legacy.today_bull_pct != null
    && legacy.today_basis !== "related_queries_7d"
    && (legacy.source_data_time || legacy.as_of) === t.source_data_time
    && mainValues.every(value => Number.isFinite(value) && value >= 0 && value <= 100)
    && Math.abs(mainValues.reduce((sum, value) => sum + value, 0) - 100) <= 0.2;
  const bull = Number(t.trap_combined_bullish_pct);
  const bear = Number(t.trap_combined_bearish_pct);
  const valid = t.ok === true && !t.stale && questionsExcluded && mainFresh
    && t.combined_ok === true
    && t.trap_basis === "single_35_phrase_directional_scan"
    && [bull, bear].every(value => Number.isFinite(value) && value >= 0 && value <= 100)
    && Math.abs(bull + bear - 100) <= 0.2;
  if (!valid) {
    box.innerHTML = '<div class="warn">एक ही 35-keyword स्कैन का सत्यापित डेटा उपलब्ध नहीं है।</div>';
    return;
  }
  const direction = bull > bear ? "BULLISH" : bear > bull ? "BEARISH" : "NEUTRAL";
  const extreme = bull >= 70 || bear >= 70;
  const n = (((data.signals || {}).state || {}).NIFTY) || {};
  const dir = Number(n.price_dir);
  const has30m = dir === 1 || dir === -1 || dir === 0;
  const opposite = has30m && direction !== "NEUTRAL" && (direction === "BULLISH") !== (dir === 1);
  let title;
  if (!extreme) {
    title = direction === "BEARISH" ? "बियरिश झुकाव है, लेकिन अभी बेहद एकतरफ़ा नहीं" :
      direction === "BULLISH" ? "बुलिश झुकाव है, लेकिन अभी बेहद एकतरफ़ा नहीं" :
      "बुलिश और बियरिश खोजें बराबर हैं";
  } else {
    title = !has30m ? "30-मिनट OHLC डेटा स्रोत से अभी नहीं आया" :
      opposite ? (direction === "BULLISH" ? "BULL TRAP RISK — भीड़ तेजी में, 30-मिनट कीमत नीचे" :
        "BEAR TRAP RISK — भीड़ मंदी में, 30-मिनट कीमत ऊपर") :
        "30-मिनट चाल में भीड़ के विरुद्ध पुष्टि नहीं";
  }
  box.innerHTML = '<div style="font-size:19px;font-weight:900;color:' +
    (direction === "BULLISH" ? "#00C78A" : direction === "BEARISH" ? "#FF525F" : "#FFB000") +
    '">' + title + '</div>' +
    '<div class="mood-split" style="flex-wrap:wrap;gap:6px;margin-top:7px">' +
    '<span class="pos">दिशात्मक BULLISH ' + bull.toFixed(1) + '%</span>' +
    '<span class="neg">दिशात्मक BEARISH ' + bear.toFixed(1) + '%</span>' +
    '</div><div class="sub">स्रोत समय: ' + esc(istTime(t.source_data_time)) + ' IST · वही सफल Google Trends स्कैन जो बाकी दोनों सेक्शन में है।</div>' +
    '<div class="sub">गणना: सभी 35 phrases एक ही स्कैन में गिने जाते हैं। Neutral केवल Neutral प्रतिशत में; दिशात्मक अनुपात में Neutral शामिल नहीं। सवाल अलग से दोबारा नहीं जोड़े जाते। 70% सीमा दिशात्मक अनुपात पर लागू है।</div>';
}

function renderFlow(f) {
  const box = document.getElementById("flow");
  if (!f) { box.innerHTML = '<div class="sub">अभी कोई FII/DII डेटा नहीं</div>'; return; }

  const stale = f.stale
    ? `<div class="warn">यह पुराना डेटा है (आख़िरी सफल रन)। NSE ने इस बार डेटा नहीं दिया।</div>`
    : "";

  if (!f.ok && !f.fii && !f.dii) {
    box.innerHTML = `<div class="warn">FII/DII डेटा इस बार नहीं मिला।</div>
      <div class="sub">${esc(f.error || "")}</div>`;
    return;
  }

  const fiiCls = f.fii < 0 ? "neg" : "pos";
  const diiCls = f.dii < 0 ? "neg" : "pos";
  const opposite = (f.fii < 0) !== (f.dii < 0);
  const note = opposite
    ? "FII और DII अलग दिशा में हैं, इसे ध्यान से देखें।"
    : "FII और DII एक ही दिशा में हैं।";

  box.innerHTML = `
    ${stale}
    <div class="flow">
      <div class="flow-card fii">
        <div class="flow-lbl">FII नेट फ़्लो</div>
        <div class="flow-val ${fiiCls}">${fmtCr(f.fii)}</div>
      </div>
      <div class="flow-card dii">
        <div class="flow-lbl">DII नेट फ़्लो</div>
        <div class="flow-val ${diiCls}">${fmtCr(f.dii)}</div>
      </div>
    </div>
    <div class="flow-foot">
      तारीख: ${esc(f.as_of) || "—"} · ${note}
    </div>`;
}

const INDIAN_INDEXES = ["NIFTY", "SENSEX", "BANKNIFTY", "USDINR"];

function createSilverProjectionCard() {
  const el = document.createElement("div");
  el.className = "card silver-projection-card";
  el.style.cssText = "box-sizing:border-box;width:100%;min-width:0;grid-column:1/-1;align-self:stretch;background:#030d1d!important;color:#fff!important;border:1px solid #1c4b82;border-radius:12px;padding:0;overflow:hidden;box-shadow:0 0 15px rgba(0,0,0,.65)";
  const years = [
    {year:"2025", growth:"शुरुआती कीमत", price:"₹75,000", width:0, cls:"", color:"#a0aab5"},
    {year:"2026", growth:"+100%", price:"₹1,50,000", width:100, cls:"fill-100", color:"#39ff14"},
    {year:"2027", growth:"+75%", price:"₹2,62,500", width:75, cls:"fill-75", color:"#00d0ff"},
    {year:"2028", growth:"+50%", price:"₹3,93,750", width:50, cls:"fill-50", color:"#ffb300"},
    {year:"2029", growth:"+25%", price:"₹4,92,187.50", width:25, cls:"fill-25", color:"#ffcc00"}
  ];
  const rows = years.map(item => `
    <div style="display:grid;grid-template-columns:52px minmax(0,1fr) minmax(94px,auto);align-items:center;gap:7px;padding:6px 0;border-bottom:1px solid #1a3a60;color:#fff">
      <div style="font-size:13px;font-weight:700;color:${item.year==="2029"?"#fff":"#d0d0d0"}">${item.year}</div>
      <div style="min-width:0;display:flex;align-items:center;gap:7px">
        ${item.width ? `<div style="height:16px;flex:1;min-width:35px;background:#1a2737;border-radius:20px;overflow:hidden;box-shadow:inset 0 2px 5px rgba(0,0,0,.5)"><div style="height:100%;width:${item.width}%;border-radius:20px;background:${item.width===100?"linear-gradient(90deg,#1fdf2d,#42ff14)":item.width===75?"linear-gradient(90deg,#0099cc,#00d0ff)":item.width===50?"linear-gradient(90deg,#cc8800,#ffb300)":"linear-gradient(90deg,#8800cc,#b700ff)"};box-shadow:0 0 9px ${item.color}"></div></div>` : `<span style="font-size:11px;color:#a0aab5;white-space:nowrap">शुरुआती कीमत</span>`}
        <b style="font-size:12px;color:${item.year==="2029"?"#ffcc00":"#fff"};width:48px;text-align:right;flex:0 0 48px">${item.width?item.growth:""}</b>
      </div>
      <div style="text-align:right;white-space:nowrap;font-size:12px;font-weight:800;color:${item.year==="2029"?"#ffcc00":"#fff"}">${item.price}</div>
    </div>`).join("");
  el.innerHTML = `
    <div style="background:linear-gradient(90deg,#010813,#0a1835,#010813);display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 10px;border-bottom:2px solid #1c4b82">
      <div style="display:flex;align-items:center;gap:10px;min-width:0">
        <div aria-label="चमकती चाँदी की बटिया" role="img" style="width:64px;height:48px;flex:0 0 64px;position:relative;overflow:hidden;background:radial-gradient(ellipse at 48% 8%,rgba(255,255,255,.95) 0%,rgba(255,255,255,.25) 28%,transparent 58%),linear-gradient(145deg,#f8fbff 0%,#cbd3dc 18%,#7f8b99 42%,#eef3f8 57%,#8995a2 78%,#f9fcff 100%);border:1px solid #fff;border-radius:7px;clip-path:polygon(15% 24%,31% 3%,100% 3%,84% 100%,0 100%);box-shadow:inset 0 2px 5px rgba(255,255,255,.95),inset 0 -5px 9px rgba(25,35,48,.55),0 0 15px rgba(225,239,255,.65)">
          <div style="position:absolute;left:8%;top:17%;width:86%;height:2px;background:rgba(255,255,255,.95);transform:rotate(-8deg);box-shadow:0 0 7px 2px rgba(255,255,255,.8)"></div>
          <div style="position:absolute;left:14%;top:36%;width:72%;height:1px;background:rgba(255,255,255,.72);transform:rotate(-8deg)"></div>
          <div style="position:absolute;right:9%;top:8%;width:12px;height:38px;background:linear-gradient(90deg,transparent,rgba(255,255,255,.72),transparent);transform:rotate(18deg);filter:blur(1px)"></div>
          <div style="position:absolute;inset:0;background:linear-gradient(115deg,transparent 25%,rgba(255,255,255,.32) 43%,transparent 58%);mix-blend-mode:screen"></div>
        </div>
        <div style="min-width:0">
          <div style="font-family:Georgia,serif;font-size:clamp(17px,3vw,25px);font-weight:900;line-height:1.1;color:#fff">Silver Price <span style="color:#00d0ff;text-shadow:0 0 5px rgba(0,208,255,.6)">अनुमान</span></div>
          <div style="display:flex;flex-wrap:wrap;gap:4px 7px;margin-top:5px;font-size:clamp(9px,1.8vw,12px);font-weight:800">
            <span style="color:#fff">2025 - 2029</span><span style="color:#ffcc00;font-style:italic">— चाँदी सा चमकता भविष्य —</span>
          </div>
        </div>
      </div>
      <div style="flex:0 0 auto;background:#000;border:2px solid #ffcc00;border-radius:10px;padding:6px 8px;text-align:center;box-shadow:0 0 12px rgba(255,204,0,.2)">
        <div style="font-size:9px;color:#fff;font-weight:800">2029 अनुमान</div>
        <div style="font-size:clamp(12px,2.4vw,20px);color:#ffcc00;font-weight:900;white-space:nowrap">₹4,92,187.50 <span style="color:#39ff14">⬆</span></div>
        <div style="font-size:9px;color:#ccc">प्रति किलो</div>
      </div>
    </div>
    <div style="padding:7px 9px;background:linear-gradient(180deg,#051021,#02070f)">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:7px">
        <div style="font-size:12px;font-weight:800;color:#fff">📈 Commodity Trend (₹ per Kg)</div>
        <div style="background:#ffcc00;color:#000;font-size:10px;font-weight:900;padding:3px 8px;border-radius:12px">₹4,92,187.50</div>
      </div>
      <svg viewBox="0 0 500 220" style="width:100%;height:auto;max-height:165px;display:block" role="img" aria-label="2025 से 2029 तक चाँदी के अनुमानित मूल्य का ग्राफ">
        <defs><linearGradient id="silverAreaGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#00d0ff" stop-opacity=".5"/><stop offset="100%" stop-color="#00d0ff" stop-opacity="0"/></linearGradient></defs>
        <g stroke="#14355c" stroke-width="1">
          <path d="M30 20H480 M30 60H480 M30 100H480 M30 140H480 M30 180H480"/>
          <path d="M60 20V185 M160 20V185 M260 20V185 M360 20V185 M460 20V185"/>
        </g>
        <g fill="#8bb4e7" font-size="12" font-weight="bold"><text x="5" y="24">5.0L</text><text x="5" y="64">4.0L</text><text x="5" y="104">3.0L</text><text x="5" y="144">2.0L</text><text x="5" y="184">1.0L</text>
          <text x="60" y="205" text-anchor="middle">2025</text><text x="160" y="205" text-anchor="middle">2026</text><text x="260" y="205" text-anchor="middle">2027</text><text x="360" y="205" text-anchor="middle">2028</text><text x="460" y="205" text-anchor="middle">2029</text></g>
        <polygon points="60,190 160,160 260,115 360,62.5 460,27.8 460,180 60,180" fill="url(#silverAreaGrad)"/>
        <polyline points="60,190 160,160 260,115 360,62.5 460,27.8" fill="none" stroke="#00d0ff" stroke-width="2.5" style="filter:drop-shadow(0 0 3px #00d0ff)"/>
        <g fill="#fff" stroke="#00d0ff" stroke-width="2"><circle cx="60" cy="190" r="3.5"/><circle cx="160" cy="160" r="3.5"/><circle cx="260" cy="115" r="3.5"/><circle cx="360" cy="62.5" r="3.5"/></g>
        <g fill="#fff" font-size="13" font-weight="bold" text-anchor="middle"><text x="65" y="179" text-anchor="start">₹75,000</text><text x="160" y="149">₹1,50,000</text><text x="260" y="104">₹2,62,500</text><text x="360" y="51">₹3,93,750</text></g>
        <circle cx="460" cy="27.8" r="6" fill="#ffcc00" style="filter:drop-shadow(0 0 8px #ffcc00)"/><circle cx="460" cy="27.8" r="3" fill="#fff"/>
        <text x="450" y="17" text-anchor="end" fill="#ffcc00" font-size="12" font-weight="bold">₹4,92,187.50</text>
      </svg>
    </div>
    <div style="padding:8px 10px;background:#0b1625;border-top:1px solid #1c4b82">
      <div style="font-size:18px;font-weight:900;color:#f0f0f0;margin-bottom:6px">सालाना अनुमान</div>
      <div style="display:grid;grid-template-columns:52px minmax(0,1fr) minmax(94px,auto);gap:7px;padding:5px 0;border-bottom:1px solid #1a3a60;color:#8bb4e7;font-size:12px;font-weight:900">
        <div>साल</div><div>बढ़ोतरी</div><div style="text-align:right">चांदी की कीमत</div>
      </div>
      ${rows}
      <div style="margin-top:8px;font-size:10px;color:#8899aa;line-height:1.5">नोट: यह मौजूदा कार्ड में दिए गए शुरुआती मूल्य और प्रतिशतों पर आधारित नमूना प्रोजेक्शन है; वास्तविक बाजार भाव या गारंटीड भविष्यवाणी नहीं।</div>
    </div>`;
  return el;
}
function createTradingViewSnapshotCard(title, snapshotUrl, accent, drawingUrl = snapshotUrl, subtitle = "", callToAction = "") {
  const el = document.createElement("details");
  el.open = true;
  el.className = "tv-snapshot-card";
  el.style.cssText = "grid-column:1/-1;overflow:hidden;border:1px solid "+accent+";border-radius:14px;background:linear-gradient(145deg,#081426,#101c31);box-shadow:0 6px 18px #0007;color:#fff;margin-top:10px";
  const summary = document.createElement("summary");
  summary.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:10px;padding:13px 14px;cursor:pointer;list-style:none;font-weight:900;color:#fff";
  const label = document.createElement("span");
  label.style.cssText = "display:flex;flex-direction:column;gap:5px;min-width:0";
  const heading = document.createElement("span");
  heading.style.cssText = "font-size:clamp(14px,4.5vw,18px);line-height:1.35;font-weight:950;white-space:nowrap;color:"+(title.startsWith("👁️ ") ? "#35e6a0" : "#fff");
  if (title.startsWith("👁️ ")) {
    const eye = document.createElement("span");
    eye.textContent = "👁️";
    eye.style.cssText = "display:inline-block;font-size:1.4em;line-height:1;vertical-align:-2px;margin-right:3px";
    const words = document.createElement("span");
    words.textContent = title.slice(3);
    heading.append(eye,words);
  } else {
    heading.textContent = title;
  }
  label.appendChild(heading);
  if (subtitle) {
    const detail = document.createElement("span");
    detail.textContent = subtitle;
    detail.style.cssText = "font-size:13px;line-height:1.4;font-weight:800;color:#f5d77a";
    label.appendChild(detail);
  }
  if (callToAction) {
    const action = document.createElement("span");
    action.textContent = callToAction;
    action.style.cssText = "font-size:12px;line-height:1.4;font-weight:900;color:#ffffff";
    label.appendChild(action);
  }
  const toggle = document.createElement("b");
  toggle.className = "tv-toggle";
  toggle.textContent = "＋";
  toggle.style.cssText = "flex:0 0 auto;color:"+accent+";font-size:22px";
  summary.append(label,toggle);
  const body = document.createElement("div");
  body.style.cssText = "padding:0 8px 12px";
  const imageLink = document.createElement("a");
  imageLink.href = drawingUrl;
  imageLink.target = "_blank";
  imageLink.rel = "noopener noreferrer";
  imageLink.style.cssText = "display:block;width:100%;text-decoration:none";
  const image = document.createElement("img");
  image.src = snapshotUrl;
  image.alt = title+" TradingView chart with saved drawings";
  image.loading = "lazy";
  image.decoding = "async";
  image.style.cssText = "display:block;width:100%;height:auto;max-height:560px;object-fit:contain;object-position:center;background:#080d17;border-radius:9px";
  imageLink.appendChild(image);
  const note = document.createElement("div");
  note.textContent = "आपकी सेव की हुई Drawing सहित चार्ट · तस्वीर पर टैप करके बड़ा देखें";
  note.style.cssText = "margin:8px 2px 0;color:#9db4d0;font-size:11px;line-height:1.5";
  body.append(imageLink,note);
  el.append(summary,body);
  el.addEventListener("toggle",()=> {
    const icon=el.querySelector(".tv-toggle");
    if(icon) icon.textContent=el.open?"−":"＋";
  });
  return el;
}
function createGoldForecastCard() {
  const el = document.createElement("details");
  el.className = "gold-forecast-card";
  const base = 138485;
  const scenarios = [
    {key:"bear",title:"मंदी",color:"#ff9aa5",rates:[-8,2,-10,4],logic:["डॉलर मजबूत और अमेरिकी ब्याज दरें ऊँची रहें","सोने की मांग और केंद्रीय बैंक खरीद कमजोर पड़े","वैश्विक तनाव घटे और निवेशक जोखिम वाले एसेट चुनें"],result:"सोने की कीमत पर दबाव और गिरावट संभव।"},
    {key:"normal",title:"सामान्य",color:"#ffe39a",rates:[3,7,-3,8],logic:["डॉलर और ब्याज दरों में सीमित बदलाव रहे","सोने की मांग और सप्लाई संतुलित रहें","केंद्रीय बैंकों की खरीद सामान्य रहे"],result:"उतार-चढ़ाव के साथ धीरे-धीरे बढ़त संभव।"},
    {key:"bull",title:"तेजी",color:"#9bffc0",rates:[15,20,25,null],logic:["डॉलर कमजोर हो और अमेरिकी ब्याज दरें घटें","केंद्रीय बैंक और निवेशक खरीद बढ़ाएँ","युद्ध, महंगाई या संकट से सुरक्षित निवेश की मांग बढ़े"],result:"मजबूत मांग से तेज उछाल संभव; यह बहुत तेजी वाला परिदृश्य है।"}
  ];
  const fmt=n=>"₹"+Math.round(n).toLocaleString("en-IN");
  const pct=n=>(n>0?"+":"")+n+"%";
  const rows=scenarios.map(sc=>{let prev=base;const vals=[{year:2026,price:base,change:0}];for(let i=0;i<3;i++){const price=Math.round(prev*(1+sc.rates[i]/100));vals.push({year:2027+i,price,change:sc.rates[i]});prev=price;}if(sc.key==="bull"){vals.push({year:2030,low:330000,high:380000,lo:Math.round((330000/prev-1)*100),hi:Math.round((380000/prev-1)*100)});}else{const rate=sc.rates[3];vals.push({year:2030,price:Math.round(prev*(1+rate/100)),change:rate});}return {sc,vals};});
  const cells=year=>rows.map(({sc,vals})=>{const v=vals.find(x=>x.year===year);return `<td style="color:${sc.color};font-weight:900"><b>${v.low?fmt(v.low)+" – "+fmt(v.high):fmt(v.price)}</b><small style="display:block;font-size:12px;margin-top:3px">${v.low?pct(v.lo)+" से "+pct(v.hi):pct(v.change)}</small></td>`;}).join("");
  const logic=rows.map(({sc})=>`<section class="gold-logic ${sc.key}"><h4>${sc.key==="bear"?"🔴":sc.key==="normal"?"🟡":"🟢"} ${sc.title} का लॉजिक</h4><ul>${sc.logic.map(x=>`<li>${x}</li>`).join("")}</ul><p>${sc.result}</p></section>`).join("");
  el.innerHTML=`<summary class="gold-summary"><div class="gold-art" role="img" aria-label="100 ग्राम 999.9 शुद्ध सोने की बटी, बाजार चार्ट और खरा सोना 2026 से 2030 अनुमान"><img src="assets/khara-sona-card.svg" alt="खरा सोना 2026–2030 · पूरा अनुमान और तेजी-मंदी का लॉजिक" loading="eager" /></div><b class="gold-plus">＋</b></summary>
  <div class="gold-body"><div class="gold-base"><span>आधार भाव · 2026</span><b>${fmt(base)} / 10 ग्राम</b><small>दिया गया शुरुआती संदर्भ भाव; लाइव भाव नहीं।</small></div><h3>📊 सालाना अनुमान · ₹ प्रति 10 ग्राम</h3><div class="gold-swipe-hint">👉 मंदी · सामान्य · तेजी — तीनों अनुमान एक साथ देखें</div><div class="gold-table-scroll" tabindex="0" aria-label="सालाना अनुमान की टेबल; दाएँ-बाएँ खिसाएँ"><table class="gold-table"><thead><tr><th>साल</th><th>🔴 मंदी</th><th>🟡 सामान्य</th><th>🟢 तेजी</th></tr></thead><tbody>${[2026,2027,2028,2029,2030].map(y=>`<tr><th>${y}</th>${cells(y)}</tr>`).join("")}</tbody></table></div><h3>🧠 तेजी और मंदी के कारण</h3><div class="gold-logic-grid">${logic}</div><section class="gold-calc"><h4>🧮 गणना का लॉजिक</h4><p><b>अगले साल का भाव = पिछले साल का भाव × (1 + सालाना बदलाव % ÷ 100)</b></p><p>उदाहरण: 2027 सामान्य = ₹1,38,485 × 1.03 = लगभग ₹1,42,640। हर साल प्रतिशत अलग हो सकता है और नकारात्मक भी।</p><p>2030 तेजी का ₹3.30–3.80 लाख लक्ष्य बहुत तेज तेजी वाला परिदृश्य है, निश्चित लक्ष्य नहीं।</p></section><div class="gold-note">ये अनुमानित परिदृश्य हैं, प्रमाणित बाजार पूर्वानुमान या निवेश सलाह नहीं। अंतरराष्ट्रीय सोने की कीमत, USD/INR, ब्याज दर, केंद्रीय बैंक खरीद, महंगाई और भारतीय आयात लागत बदलने पर अनुमान बदलेंगे।</div><section class="gold-calc" style="border-color:#d8a83d;background:linear-gradient(135deg,#30220d,#171a2b)"><h4>🧠 सोना खरीदने का सही माइंडसेट — भीड़ से अलग सोचें</h4><p><b>जब बाजार में सोना गिरता है, तो सोशल मीडिया पर डर फैलने लगता है।</b> कोई कहता है ₹80,000 आएगा, कोई कहता है अभी मत खरीदो, आगे बहुत गिरावट बाकी है। लेकिन सवाल यह है कि क्या हर गिरावट के बाद और गिरावट आती है? और क्या हर तेजी के बाद खरीदना समझदारी है?</p><p><b>1. गिरावट में डर:</b> जब भाव नीचे आते हैं, तब लोग और नीचे जाने का इंतज़ार करते हैं। खरीदने की हिम्मत नहीं करते।</p><p><b>2. तेजी में लालच और पछतावा:</b> जब भाव लगातार ऊपर जाने लगते हैं, तब वही लोग कहते हैं कि काश पहले खरीद लिया होता। फिर ऊँचे भाव पर खरीदने दौड़ते हैं।</p><p>बड़े निवेशक और संस्थाएँ बाजार की खबरों, पोजिशन और भावनाओं से फायदा उठा सकते हैं। लेकिन उनकी हर चाल का अनुमान लगाना संभव नहीं।</p><p><b>हमारा नजरिया:</b> भीड़ के डर या लालच पर नहीं, सोने के वास्तविक भाव, गिरावट, वैश्विक परिस्थितियों और खरीद की योजना पर ध्यान दें। एक ही भाव पर पूरी रकम लगाने के बजाय चरणों में खरीदने पर विचार करें।</p><p style="padding:10px;border-radius:9px;background:#3a2a0b;border:1px solid #e4bd55;color:#fff2bd"><b>जब भीड़ डर रही हो, तब समझदारी से अवसर तलाशें। जब भीड़ लालच में दौड़ रही हो, तब जोखिम जाँचें।</b></p><p>यह एक माइंडसेट है, खरीदने का पक्का संकेत नहीं। कोई भी निश्चित लक्ष्य मानकर फैसला न करें।</p></section></div>`;
  const goldBody = el.querySelector(".gold-body");
  if (goldBody) {
    const chartHeading = document.createElement("h3");
    chartHeading.className = "tv-drawings-heading";
    const chartIcon = document.createElement("span");
    chartIcon.className = "tv-drawings-heading-icon";
    chartIcon.textContent = "📈";
    const chartTitle = document.createElement("span");
    chartTitle.className = "tv-drawings-heading-text";
    chartTitle.textContent = " मेरे खास चार्ट और विश्लेषण";
    chartHeading.append(chartIcon, chartTitle);
    chartHeading.style.cssText = "display:flex;align-items:center;gap:7px;margin:18px 0 8px;color:#35e6a0;font-weight:950;text-shadow:0 0 10px #35e6a044";
    if (!document.getElementById("tv-drawings-heading-animation")) {
      const headingStyle = document.createElement("style");
      headingStyle.id = "tv-drawings-heading-animation";
      headingStyle.textContent = "@keyframes tvDrawingsIconFloat{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px)}}@keyframes tvDrawingsHeadingGlow{0%,100%{text-shadow:0 0 5px #35e6a033}50%{text-shadow:0 0 13px #35e6a088}}@keyframes tvDrawingsTextSweep{0%{background-position:100% 50%;filter:drop-shadow(0 0 3px rgba(54,230,164,.25))}50%{filter:drop-shadow(0 0 9px rgba(255,214,112,.75))}100%{background-position:0% 50%;filter:drop-shadow(0 0 3px rgba(54,230,164,.25))}}.tv-drawings-heading-icon{display:inline-block;animation:tvDrawingsIconFloat 3.5s ease-in-out infinite}.tv-drawings-heading{animation:tvDrawingsHeadingGlow 4s ease-in-out infinite}.tv-drawings-heading-text{background:linear-gradient(90deg,#e4fff2 0%,#38e6a4 24%,#ffe08a 50%,#38e6a4 76%,#e4fff2 100%);background-size:250% auto;-webkit-background-clip:text;background-clip:text;color:transparent;animation:tvDrawingsTextSweep 3.2s ease-in-out infinite;font-weight:950}.tv-drawings-heading-text{white-space:normal}@media(prefers-reduced-motion:reduce){.tv-drawings-heading-icon,.tv-drawings-heading,.tv-drawings-heading-text{animation:none}}";
      document.head.appendChild(headingStyle);
    }
    const causesHeading = Array.from(goldBody.querySelectorAll("h3")).find(h => h.textContent.includes("तेजी और मंदी के कारण"));
    if (causesHeading) goldBody.insertBefore(chartHeading, causesHeading);
    else goldBody.appendChild(chartHeading);
    const silverDrawing = createTradingViewSnapshotCard("👁️ चाँदी का अगला दांव क्या है?", "https://s3.tradingview.com/snapshots/y/YK1cWyz0.png", "#b8d8ef", "https://www.tradingview.com/x/YK1cWyz0/", "📊 चार्ट खोलें — मेरा खास विश्लेषण देखें", "यहाँ टैप करके देखें");
    const goldDrawing = createTradingViewSnapshotCard("👁️ सोने का अगला दांव क्या है?", "https://s3.tradingview.com/snapshots/f/FiUDAV11.png", "#f5c84c", "https://www.tradingview.com/x/FiUDAV11/", "📊 चार्ट खोलें — मेरा खास विश्लेषण देखें", "यहाँ टैप करके देखें");
    if (causesHeading) {
      goldBody.insertBefore(silverDrawing, causesHeading);
      goldBody.insertBefore(goldDrawing, causesHeading);
    } else {
      goldBody.append(silverDrawing, goldDrawing);
    }
    const progress = document.createElement("div");
    progress.textContent = "काम प्रगतिशील है — अभी पूरा नहीं हुआ है।";
    progress.style.cssText = "margin-top:14px;padding:11px 12px;border:1px solid #b88b35;border-radius:10px;background:#211a0d;color:#ffe4a0;font-size:12px;font-weight:800;text-align:center";
    goldBody.appendChild(progress);
  }
  return el;
}
function renderInstruments(instruments, participantOI, observedAt, indexScoreMethod = null) {
  const idx = document.getElementById("indexes");
  const stk = document.getElementById("stocks");
  const stkMore = document.getElementById("stocksMore");
  const glb = document.getElementById("global");
  idx.innerHTML = "";
  stk.innerHTML = "";
  if (stkMore) stkMore.innerHTML = "";
  glb.innerHTML = "";
  glb.style.display = "grid";
  glb.style.gridTemplateColumns = "repeat(2,minmax(0,1fr))";
  glb.style.alignItems = "stretch";

  const globalOrder = ["GOLD", "SILVER", "CRUDEOIL", "BITCOIN", "NASDAQ", "DJI"];
  for (const name of globalOrder) {
    const d = instruments[name];
    if (d) glb.appendChild(card(name, d, participantOI, observedAt));
  }

  // दोनों कॉलम के कार्ड हर grid row में बराबर ऊँचाई लें।
  // इससे GOLD/SILVER और CRUDEOIL/BITCOIN की ऊँचाई एक जैसी रहती है।
  Array.from(glb.children).slice(0, 4).forEach(item => {
    item.style.height = "100%";
    item.style.minHeight = "0";
    item.style.alignSelf = "stretch";
  });

  const silverHost = document.getElementById("silverProjection");
  const goldHost = document.getElementById("goldForecast");
  // Re-rendering must replace these two generated cards, not append duplicates.
  if (silverHost) silverHost.innerHTML = "";
  if (goldHost) goldHost.innerHTML = "";
  const projection = createSilverProjectionCard();
  projection.style.gridColumn = "1 / -1";
  if (silverHost) silverHost.appendChild(projection);
  if (goldHost) goldHost.appendChild(createGoldForecastCard());

  for (const [name, d] of Object.entries(instruments)) {
    if (d.type === "stock") {
      const stockCard = card(name, d, participantOI, observedAt);
      if (name === "RELIANCE" || name === "HDFCBANK") {
        stk.appendChild(stockCard);
      } else if (stkMore) {
        stkMore.appendChild(stockCard);
      } else {
        stk.appendChild(stockCard);
      }
    } else if (INDIAN_INDEXES.includes(name)) {
      idx.appendChild(card(name, d, participantOI, observedAt,
        ["NIFTY", "SENSEX", "BANKNIFTY"].includes(name) ? indexScoreMethod : null));
    }
  }
  // Temporary, opt-in mobile diagnostics. Normal dashboard UI is unchanged unless
  // the URL explicitly contains ?trinetra_diag=1.
  if (new URLSearchParams(window.location.search).get("trinetra_diag") === "1") {
    let diag = document.getElementById("trinetraCardDiag");
    if (!diag) {
      diag = document.createElement("pre");
      diag.id = "trinetraCardDiag";
      diag.style.cssText = "white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 12px;padding:10px;border:1px solid #f0c36d;border-radius:8px;background:#17130a;color:#ffe7a3;font:11px/1.45 monospace";
      const heading = idx.parentElement.querySelector("h2");
      if (heading) heading.insertAdjacentElement("afterend", diag);
      else idx.parentElement.insertBefore(diag, idx);
    }
    requestAnimationFrame(() => {
      const lines = ["TRINETRA CARD DIAGNOSTIC · " + new Date().toISOString()];
      for (const asset of ["NIFTY", "BANKNIFTY"]) {
        const el = idx.querySelector('.card[data-asset-name="' + asset + '"]');
        if (!el) {
          lines.push(asset + ": CARD NOT FOUND");
          continue;
        }
        const cs = getComputedStyle(el);
        const rect = el.getBoundingClientRect();
        const history = el.querySelector(".asset-score-history");
        const details = Array.from(el.querySelectorAll(":scope > details"));
        const allDetails = Array.from(el.querySelectorAll("details"));
        const describe = node => {
          if (!node) return "missing";
          const s = getComputedStyle(node);
          const r = node.getBoundingClientRect();
          return node.tagName.toLowerCase() + (node.className ? "." + String(node.className).replace(/\\s+/g, ".") : "") +
            ":display=" + s.display + ",visibility=" + s.visibility +
            ",h=" + Math.round(r.height) + ",w=" + Math.round(r.width);
        };
        const childSummary = Array.from(el.children).map(node =>
          describe(node) + ",text=" + String(node.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 45)
        ).join(" || ");
        const historyChain = [];
        for (let node = history, depth = 0; node && depth < 5; node = node.parentElement, depth++) {
          historyChain.push(describe(node));
          if (node === el) break;
        }
        lines.push(asset + ": card h=" + Math.round(rect.height) +
          ",w=" + Math.round(rect.width) + ",display=" + cs.display +
          ",visibility=" + cs.visibility + ",overflow=" + cs.overflow);
        lines.push("  chart: " + describe(history) +
          "; svg=" + (history ? history.querySelectorAll("svg").length : 0) +
          "; spark=" + (history ? history.querySelectorAll(".spark").length : 0) +
          "; html=" + (history ? history.innerHTML.slice(0, 120).replace(/\\s+/g, " ") : "missing"));
        lines.push("  details direct=" + details.length + ", total=" + allDetails.length +
          ": " + allDetails.map(describe).join(" | "));
        lines.push("  children: " + childSummary);
        lines.push("  chart ancestors: " + historyChain.join(" <- "));
        lines.push("  detail buttons=" + el.querySelectorAll(".asset-detail-open").length +
          "; detail sources=" + el.querySelectorAll(".asset-detail-source").length);
        const gridStyle = getComputedStyle(idx);
        lines.push("  grid: display=" + gridStyle.display + ",h=" +
          Math.round(idx.getBoundingClientRect().height) +
          "; panel h=" + Math.round(idx.parentElement.getBoundingClientRect().height));
      }
      diag.textContent = lines.join("\n");
    });
  }
}
function renderTrends(t, combinedMood) {
  const box = document.getElementById("trends");
  if (!t) t = { ok: false, error: "अभी कोई Trends डेटा नहीं" };
  const sharedTrendsVisible = isSharedTrendsReadingVisible(t, combinedMood);
  const recovered = !sharedTrendsVisible && t.recovered_reading
    && t.recovered_reading.run_id === 49687666425
    && isRecoveredManualReadingVisible(t.recovered_reading) ? t.recovered_reading : null;
  const trendSourceTime = t.source_data_time || t.as_of;
  const displayTrendSourceTime = recovered ? recovered.source_data_time : trendSourceTime;
  const failed = !recovered && (!t.ok || !!t.stale || !sharedTrendsVisible);
  // Never show a previous source timestamp when the current Trends reading failed
  // or is otherwise hidden. A timestamp is meaningful only with a visible reading.
  const stale = recovered
    ? `<div class="sub">सफल Manual scan की सुरक्षित ऐतिहासिक Reading · स्रोत समय: ${esc(istTime(recovered.source_data_time))} IST · यह वर्तमान/live scan नहीं है।</div>`
    : (t.stale
      ? `<div class="warn">यह reading तय सीमा से पुरानी है; पुराना मूड छिपाया गया है।</div>`
      : (!failed && t.cached
        ? `<div class="sub">हाल की सफल Google Trends reading · स्रोत समय: ${esc(istTime(trendSourceTime))}</div>`
        : ""));
  const pctText = value => value == null || !Number.isFinite(Number(value)) ? "डेटा नहीं" : Number(value).toFixed(1) + "%";
  const bullScore = recovered ? Number(recovered.bullish_pct) : Number(t.bull_score_pct);
  const bearScore = recovered ? Number(recovered.bearish_pct) : Number(t.bear_score_pct);
  const neutralScore = recovered ? Number(recovered.neutral_pct) : Number(t.neutral_score_pct);
  // 7-दिन related-query sample को आज का live crowd mood न दिखाएँ।
  const hasCurrentMood = recovered ? true : (!failed && t.today_bull_pct != null
    && t.today_basis !== "related_queries_7d"
    && Number.isFinite(Number(t.today_bull_pct)));
  const questionData = combinedMood && combinedMood.question_highlights || {};
  const legacyZeroQuestions = !!combinedMood
    && combinedMood.combined_basis === "single_35_phrase_scan_including_market_questions"
    && questionData.ok === true && questionData.source_timeframe === "now 1-d"
    && questionData.source_data_time === combinedMood.source_data_time
    && questionData.anchor === "nifty" && Array.isArray(questionData.items)
    && questionData.items.length === 2
    && questionData.items.every(item => ["kya share market girega", "kya share market upar jayega"].includes(item.term) && Number(item.interest) === 0);
  const questionsExcluded = !!combinedMood && combinedMood.ok === true && !combinedMood.stale
    && Number.isFinite(Date.parse(combinedMood.source_data_time || ""))
    && ((combinedMood.combined_basis === "single_35_phrase_scan_excluding_two_zero_weight_market_questions"
      && questionData.ok === false && Array.isArray(questionData.items) && questionData.items.length === 0) || legacyZeroQuestions);
  const combinedValues = combinedMood ? [
    Number(combinedMood.combined_bullish_pct),
    Number(combinedMood.combined_bearish_pct),
    Number(combinedMood.combined_neutral_pct)
  ] : [];
  const hasCombinedThreeWay = !failed && hasCurrentMood && questionsExcluded
    && combinedMood.ok === true && combinedMood.combined_ok === true
    && combinedValues.every(value => Number.isFinite(value) && value >= 0 && value <= 100)
    && Math.abs(combinedValues.reduce((sum, value) => sum + value, 0) - 100) <= 0.2;
  const displayBullScore = hasCombinedThreeWay ? combinedValues[0] : bullScore;
  const displayBearScore = hasCombinedThreeWay ? combinedValues[1] : bearScore;
  const displayNeutralScore = hasCombinedThreeWay ? combinedValues[2] : neutralScore;
  const dominantTrend = [
    { label: "BULLISH", value: displayBullScore, className: "pos" },
    { label: "BEARISH", value: displayBearScore, className: "neg" },
    { label: "NEUTRAL", value: displayNeutralScore, className: "neutral-score" }
  ].reduce((best, item) => item.value > best.value ? item : best,
    { label: "NEUTRAL", value: displayNeutralScore, className: "neutral-score" });
  const hasScores = recovered
    ? [bullScore, bearScore, neutralScore].every(value => Number.isFinite(value) && value >= 0 && value <= 100)
    : hasCurrentMood && [t.bull_score_pct, t.bear_score_pct, t.neutral_score_pct]
      .every(value => value != null && Number.isFinite(Number(value)));
  const fearValue = recovered ? Number(recovered.bearish_pct) : Number(t.bear_sum_pct);
  const greedValue = recovered ? Number(recovered.bullish_pct) : Number(t.bull_sum_pct);
  const hasFearGreed = recovered
    ? [fearValue, greedValue].every(value => Number.isFinite(value) && value >= 0) && (fearValue + greedValue) > 0
    : hasCurrentMood && Number.isFinite(fearValue) && Number.isFinite(greedValue) && (fearValue + greedValue) > 0;
  const fearShare = hasFearGreed ? fearValue / (fearValue + greedValue) * 100 : null;
  const greedShare = hasFearGreed ? 100 - fearShare : null;
  const fearGreedBlock = hasFearGreed ? `
    <div class="panel" style="padding:14px;margin-top:12px;background:#1b263b;border-color:#2a3b58">
      <div style="font-weight:800;margin-bottom:10px">Fear vs greed search interest${recovered ? " · recovered Manual scan" : " right now"}</div>
      <div style="display:flex;justify-content:space-between;gap:8px;font-weight:800;margin-bottom:7px">
        <span class="neg">Fear ${fearShare.toFixed(1)}%</span><span class="pos">Greed ${greedShare.toFixed(1)}%</span>
      </div>
      <div style="height:12px;border-radius:99px;overflow:hidden;display:flex;background:#29364d">
        <div style="width:${fearShare}%;background:#f04452"></div><div style="width:${greedShare}%;background:#16b364"></div>
      </div>
      <div style="font-weight:800;margin-top:9px">${Math.abs(fearShare-greedShare)<5 ? "BALANCED" : fearShare>greedShare ? "FEAR-LEANING" : "GREED-LEANING"}</div>
      <div class="sub" style="margin-top:6px">${recovered ? "पुराने सफल 35-keyword scan के कुल bearish बनाम bullish हिस्से से निकला अनुपात; स्रोत समय: " + esc(istTime(recovered.source_data_time)) + " IST।" : "Crash/fall खोज बनाम rally/rise खोज की आपसी सापेक्ष रुचि।"} यह वास्तविक खरीद/बिक्री या लोगों की संख्या नहीं है।</div>
    </div>` : "";
  const scoreBlock = hasScores ? `
    <div class="trends-score-layout">
      <div class="trends-donut" style="--bull:${displayBullScore}%;--bear:${displayBearScore}%;--neutral:${displayNeutralScore}%" role="img" aria-label="Bullish ${pctText(displayBullScore)}, Bearish ${pctText(displayBearScore)}, Neutral ${pctText(displayNeutralScore)}">
        <div class="trends-donut-hole"><strong class="${dominantTrend.className}">${dominantTrend.label}</strong><b>${pctText(dominantTrend.value)}</b></div>
      </div>
      <div class="trends-score-legend">
        <div><span class="legend-dot bullish-dot"></span><small>BULLISH</small><strong class="pos">${pctText(displayBullScore)}</strong></div>
        <div><span class="legend-dot bearish-dot"></span><small>BEARISH</small><strong class="neg">${pctText(displayBearScore)}</strong></div>
        <div><span class="legend-dot neutral-dot"></span><small>NEUTRAL</small><strong class="neutral-score">${pctText(displayNeutralScore)}</strong></div>
      </div>
    </div>
` :
    `<div class="trends-score-layout">
       <div class="trends-donut unavailable"><div class="trends-donut-hole"><strong>डेटा</strong><b>—</b></div></div>
       <div class="trends-score-legend"><div><small>BULLISH</small><strong>उपलब्ध नहीं</strong></div><div><small>BEARISH</small><strong>उपलब्ध नहीं</strong></div><div><small>NEUTRAL</small><strong>उपलब्ध नहीं</strong></div></div>
     </div><div class="sub">${failed ? "Google Trends डेटा अभी उपलब्ध नहीं — अगली अपडेट की प्रतीक्षा।" : "अगली सफल Google Trends गणना में तीनों प्रतिशत दिखाई देंगे।"}</div>`;

  const scoreDetails = `
    <details class="trends-details">
      <summary><span class="details-toggle-label"> विवरण खोलें</span></summary>
      <div class="sub" style="margin-top:8px">${recovered ? "यह मूल 16 दिसंबर Manual scan से पुनर्प्राप्त 35-keyword aggregate है: 16 bullish, 16 bearish और 3 neutral शब्दों के कुल प्रतिशत।" : "यहाँ दिखे तीन-भाग प्रतिशत: 35-keyword स्कैन में दो शून्य-भार वाले सवालों को हटाकर शेष 16 bullish, 16 bearish और 1 neutral शब्दों का योग। CROWD TRAP DETECTOR में अलग दिशात्मक गणना है।"}</div>
      ${recovered ? '<div class="sub" style="margin-top:5px">Individual keyword values और दोनों सवालों के indices उस run के रिकॉर्ड में सुरक्षित नहीं मिले; इसलिए उन्हें नहीं दिखाया जा रहा।</div>' : '<div class="sub" style="margin-top:5px">Crowd Bull % का आधार अलग है: केवल BULLISH + BEARISH। इसलिए Crowd Bull % और इस तीन-भाग विभाजन की सीधे तुलना न करें।</div>'}
      <div class="sub" style="margin-top:5px">स्रोत: Google Trends · सापेक्ष खोज-रुचि; वास्तविक लोगों की गिनती नहीं। ${trendSourceTime ? "स्रोत समय: "+esc(istTime(displayTrendSourceTime))+" IST" : "स्रोत समय उपलब्ध नहीं"}</div>
    </details>`;
  // Keep the tracked keyword list visible whenever its own Trends payload is valid.
  // The shared-reading gate controls mood scores, not whether fetched term rows exist.
  const ct = (recovered || !t.ok || t.stale || !Array.isArray(t.crowd_terms)) ? [] : t.crowd_terms.filter(p => !["kya share market girega", "kya share market upar jayega"].includes(String(p.term || "").toLowerCase()));
  // Termux snapshots provide the current 24-hour value as "now"; legacy feeds use "today_pct".
  const currentTrendPct = p => p.today_pct != null ? p.today_pct : p.now;
  const topOf = (dir) => {
    const xs = ct.filter(p => p.dir === dir && currentTrendPct(p) != null);
    if (!xs.length) return null;
    return xs.reduce((a, b) => (Number(currentTrendPct(b)) > Number(currentTrendPct(a))) ? b : a);
  };
  const rowFor = (p) => {
    if (!p) return "";
    const isBull = p.dir === "bull";
    const tag = isBull ? '<span class="tag t-cont">बुलिश</span>' : '<span class="tag t-rev">बियरिश</span>';
    const currentPct = currentTrendPct(p);
    return `<div class="ev"><div>${esc(p.term)} ${tag}<div class="sub">आज ${pctText(currentPct)} · कल ${pctText(p.yesterday_pct)}</div></div><div class="${isBull ? "pos" : "neg"}">${pctText(currentPct)}</div></div>`;
  };
  const topRows = rowFor(topOf("bull")) + rowFor(topOf("bear"));

  const todayBull = (failed || recovered) ? null : t.today_bull_pct;
  const yesterdayBull = (failed || recovered) ? null : t.yesterday_bull_pct;
  // 7-दिन का related-search डेटा आज/कल की दिशा नहीं है; आज का अलग डेटा न हो तो प्रतिशत वाली लाइन छिपाएँ।
  const daySummary = todayBull == null ? "" : `
    <div class="sub" style="margin-top:12px">आज (${esc(t.today_date_ist || "IST")}) की दिशा: <b>बुलिश ${Number(todayBull).toFixed(1)}% · बियरिश ${(100 - Number(todayBull)).toFixed(1)}%</b> — ${esc(t.today_label || "")}</div>
    <div class="sub" style="margin-top:6px">कल (${esc(t.yesterday_date_ist || "IST")}) की दिशा: <b>${yesterdayBull == null ? "डेटा उपलब्ध नहीं" : "बुलिश " + yesterdayBull + "% · बियरिश " + (100 - yesterdayBull).toFixed(1) + "%"}</b> — ${esc(t.yesterday_label || "")}</div>`;
  const fearGreedDetails = hasFearGreed ? `
    <details class="trends-details">
      <summary><span class="details-toggle-label"> विवरण खोलें</span></summary>
      <div class="sub" style="margin-top:8px">स्रोत: Google Trends · ${recovered ? "ऐतिहासिक सफल Manual scan" : "आज की सापेक्ष खोज-रुचि"} · स्रोत समय: ${displayTrendSourceTime ? esc(istTime(displayTrendSourceTime))+" IST" : "उपलब्ध नहीं"}</div>
      ${daySummary}
    </details>` : "";

  const averageLabel = t.average_label || (String(t.source_timeframe || "").includes("7-d") ? "7-दिन औसत" : "अवधि औसत");
  const allRows = ct.map(p => {
    const isBull = p.dir === "bull";
    const isBear = p.dir === "bear";
    const tag = isBull
      ? '<span class="tag t-cont">बुलिश</span>'
      : isBear
        ? '<span class="tag t-rev">बियरिश</span>'
        : '<span class="tag">न्यूट्रल</span>';
    const currentPct = currentTrendPct(p);
    return `<div class="ev"><div>${esc(p.term)} ${tag}<div class="sub">${esc(t.today_date_ist || "आज")} (IST) ${pctText(currentPct)} · ${esc(t.yesterday_date_ist || "कल")} ${pctText(p.yesterday_pct)} · पिछले 24 घंटे ${pctText(p.now)} · ${esc(averageLabel)} ${pctText(p.avg)} (Nifty खोज के सापेक्ष)</div></div></div>`;
  }).join("");

  const spikes = ((failed || recovered) ? [] : (t.spikes || [])).slice(0, 3).map(s => {
    const tag = s.stock ? ` <span class="tag t-rev">${esc(s.stock)}</span>` : "";
    return `<span class="rq">${esc(s.query)}${tag}</span>`;
  }).join("");

  box.innerHTML = `
    ${stale}
    ${scoreBlock}
    ${hasScores ? scoreDetails : ""}
    ${fearGreedBlock}
    ${fearGreedDetails}
    <div style="margin-top:12px;font-weight:700">Google Trends से मिले सभी ट्रैक किए गए शब्द</div>
    <details class="trends-details">
      <summary><span class="details-toggle-label"> विवरण खोलें</span></summary>
      <div class="sub" style="margin-top:6px">स्रोत समय: ${displayTrendSourceTime ? esc(istTime(displayTrendSourceTime)) + " IST" : "उपलब्ध नहीं"}</div>
      <div style="margin-top:6px">${allRows || (recovered ? '<div class="sub">इस सफल Manual run के 35 शब्दों का कुल प्रतिशत सुरक्षित है; अलग-अलग keyword values लॉग में उपलब्ध नहीं हैं।</div>' : '<div class="sub">कोई शब्द-डेटा नहीं</div>')}</div>
      <div class="sub" style="margin-top:10px">उभरती खोजें: ${spikes || 'कोई अलग rising-query सूची उपलब्ध नहीं'}</div>
      <div class="sub" style="margin-top:12px">महत्वपूर्ण: ये Google Trends के सापेक्ष रुचि-अनुपात हैं, वास्तविक लोगों की संख्या या सटीक search count नहीं। 0/डेटा नहीं कम खोज, नमूना सीमा या अनुपलब्ध डेटा की वजह से हो सकता है। यह retail search interest है; analyst/media sentiment अलग से समाचार शीर्षकों से मापा जाता है।</div>
    </details>`;
}

function renderContrarian(c) {
  const box = document.getElementById("contrarian");
  if (!c) { box.innerHTML = '<div class="sub">अभी कोई डेटा नहीं</div>'; return; }

  const rate = c.tracked ? ((c.reversed / c.tracked) * 100).toFixed(1) + "%" : "—";
  const small = c.tracked < 10
    ? '<div class="warn">Small sample size so far — इसे अभी शुरुआती संकेत मानें, पक्का नतीजा नहीं।</div>'
    : "";

  const events = (c.events || []).slice().reverse();
  const instruments = [...new Set(events.map(e => e.instrument || "अन्य"))];
  const groupedRows = instruments.map(instrument => {
    const instrumentEvents = events.filter(e => (e.instrument || "अन्य") === instrument);
    const rows = instrumentEvents.map(e => {
      const isBull = e.score > 0;
      const badge = isBull
        ? '<span style="font-size:11px;font-weight:700;padding:3px 8px;border-radius:4px;background:#1d3a2a;color:#2ecc71">BULLISH</span>'
        : '<span style="font-size:11px;font-weight:700;padding:3px 8px;border-radius:4px;background:#3b1d22;color:#e74c3c">BEARISH</span>';

      let status;
      if (e.outcome === "reversed") {
        status = '<span style="font-size:12px;color:#f5a623">पलटा</span>';
      } else if (e.outcome === "continued") {
        status = '<span style="font-size:12px;color:#2ecc71">जारी रहा</span>';
      } else if (e.outcome === "neutral") {
        status = '<span style="font-size:12px;color:#7b82a0">0.00% चाल — Accuracy में शामिल नहीं</span>';
      } else {
        status = '<span style="font-size:12px;color:#7b82a0">अगले दिन का डेटा अभी उपलब्ध नहीं</span>';
      }

      const move = e.next_change !== null && e.next_change !== undefined && Number.isFinite(Number(e.next_change))
        ? `<span style="font-size:11px;color:#8fb8d8;margin-left:7px">अगला सत्र: ${Number(e.next_change) > 0 ? "+" : ""}${Number(e.next_change).toFixed(2)}%</span>`
        : "";
      const horizonLabel = (field, label) => {
        const h = e[field];
        if (!h || typeof h !== "object") return `${label}: पुराना रिकॉर्ड`;
        if (h.status === "complete") {
          const value = Number(h.change_pct);
          return `${label}: ${value > 0 ? "+" : ""}${value.toFixed(2)}% ${h.outcome === "reversed" ? "पलटा" : h.outcome === "continued" ? "जारी" : "स्थिर"}`;
        }
        return `${label}: ${h.status === "pending" ? "जाँच जारी" : "उपलब्ध नहीं"}`;
      };
      const intradayText = `${horizonLabel("after_30m", "30m")} · ${horizonLabel("after_60m", "60m")}`;
      const sign = e.score > 0 ? "+" : "";
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:10px 12px;margin-top:8px;background:#20263f;border-radius:8px;">
          <div style="font-size:13px;color:#e6e9f2">
            ${esc(e.date)} <span style="color:#7b82a0;font-size:11px">(±6 सीमा पार)</span>
          </div>
          <div style="display:flex;align-items:center;gap:8px;white-space:nowrap">
            <span style="font-size:13px;font-weight:700;color:${isBull ? "#2ecc71" : "#e74c3c"}">${sign}${e.score}</span>
            ${badge}
          </div>
        </div>
        <div style="text-align:right;margin:-4px 12px 2px 0">${status}${move}</div>
        <div style="font-size:10px;color:#8fb8d8;text-align:right;margin:0 12px 4px">${intradayText}</div>`;
    }).join("");
    return `
      <details style="margin-top:8px;background:#1e2540;border-radius:8px;padding:10px 12px">
        <summary style="cursor:pointer;font-weight:700;color:#dfe3ef">${esc(instrument)} — तारीख़ के अनुसार ${instrumentEvents.length} रिकॉर्ड</summary>
        <div style="margin-top:6px">${rows}</div>
      </details>`;
  }).join("");

  box.innerHTML = `
    ${small}
    <div style="display:flex;align-items:center;gap:14px;background:#1e2540;border-radius:8px;padding:12px;margin-bottom:6px">
      <div style="text-align:center;min-width:90px">
        <div class="bigm" style="font-size:28px">${rate}</div>
        <div style="font-size:10px;color:#7b82a0;letter-spacing:0.5px">NEXT-SESSION REVERSAL</div>
      </div>
      <div style="font-size:13px;color:#dfe3ef">
        <b>${c.reversed}</b> पलटे · <b>${c.continued}</b> जारी · <b>${c.neutral || 0}</b> स्थिर (अलग) · <b>${c.tracked}</b> नतीजे जाँचे
      </div>
    </div>
    <details style="margin-top:10px;background:#1e2540;border-radius:8px;padding:10px 12px">
      <summary style="cursor:pointer;font-weight:700;color:#dfe3ef">📂 इंस्ट्रूमेंट के अनुसार रिकॉर्ड खोलें (${(c.events || []).length})</summary>
      <div style="margin-top:8px">${groupedRows || '<div class="sub" style="margin-top:8px">अभी कोई ±6 इवेंट दर्ज नहीं हुआ</div>'}</div>
    </details>`;
}


function renderVerifiedAccuracy(v) {
  const box = document.getElementById("verified-accuracy");
  if (!box) return;

  // Only unique, prospective stock signals with a later verified outcome are counted.
  const evaluated = Number(v && v.evaluated);
  const correct = Number(v && v.correct);
  const incorrect = Number(v && v.incorrect);
  const flat = Number(v && v.flat);
  const pending = Number(v && v.pending);
  const unverified = Number(v && v.unverified);
  const hasCounts = v && [evaluated, correct, incorrect, flat, pending, unverified].every(Number.isFinite)
    && evaluated >= 0 && correct >= 0 && incorrect >= 0 && flat >= 0 && pending >= 0 && unverified >= 0
    && evaluated === correct + incorrect;

  if (!hasCounts || evaluated < 30) {
    const countText = hasCounts
      ? `अभी ${evaluated} संकेतों के नतीजे जाँचे गए हैं।`
      : "अभी अलग से दर्ज और सत्यापित भविष्यवाणी रिकॉर्ड उपलब्ध नहीं हैं।";
    box.innerHTML = `
      <div style="display:flex;align-items:center;gap:12px;background:#1e2540;border-radius:8px;padding:12px;margin-bottom:8px">
        <div style="text-align:center;min-width:100px">
          <div class="bigm" style="font-size:20px;color:#f5a623">INSUFFICIENT DATA</div>
          <div style="font-size:10px;color:#7b82a0;letter-spacing:.4px">VERIFIED ACCURACY</div>
        </div>
        <div style="font-size:13px;color:#dfe3ef">${countText} कम-से-कम 30 सत्यापित नतीजे होने तक Accuracy प्रतिशत नहीं दिखाया जाएगा।</div>
      </div>
      <div class="ev"><div>सही भविष्यवाणियाँ</div><div>${hasCounts ? correct : "—"}</div></div>
      <div class="ev"><div>गलत भविष्यवाणियाँ</div><div>${hasCounts ? incorrect : "—"}</div></div>
      <div class="ev"><div>Flat / बिना स्पष्ट चाल</div><div>${hasCounts ? flat : "—"}</div></div>
      <div class="ev"><div>Pending / नतीजा बाकी</div><div>${hasCounts ? pending : "—"}</div></div>
      <div class="ev"><div>Unverified / जाँच नहीं हो सकी</div><div>${hasCounts ? unverified : "—"}</div></div>
      <div class="sub" style="margin-top:10px">एक ही शेयर और तारीख़ का संकेत एक बार गिना जाता है। Contrarian Watch और सेक्टर के दोहराए गए संकेत इसमें शामिल नहीं हैं।</div>`;
    return;
  }

  const accuracy = evaluated > 0 ? (correct / evaluated) * 100 : null;
  const accuracyText = accuracy == null ? "—" : accuracy.toFixed(1) + "%";
  box.innerHTML = `
    <div style="display:flex;align-items:center;gap:14px;background:#1e2540;border-radius:8px;padding:12px;margin-bottom:8px">
      <div style="text-align:center;min-width:90px">
        <div class="bigm" style="font-size:28px">${accuracyText}</div>
        <div style="font-size:10px;color:#7b82a0;letter-spacing:.5px">VERIFIED ACCURACY</div>
      </div>
      <div style="font-size:13px;color:#dfe3ef">
        <b>${correct}</b> सही · <b>${incorrect}</b> गलत · <b>${evaluated}</b> जाँचे गए
      </div>
    </div>
    <div class="ev"><div>Flat / बिना स्पष्ट चाल</div><div>${flat}</div></div>
    <div class="ev"><div>Pending / नतीजा बाकी</div><div>${pending}</div></div>
    <div class="ev"><div>Unverified / जाँच नहीं हो सकी</div><div>${unverified}</div></div>
    <div class="sub" style="margin-top:10px">Accuracy = सही ÷ (सही + गलत)। एक ही शेयर और तारीख़ का संकेत एक बार गिना जाता है।</div>`;
}

function renderDivergence(dv, instruments = {}) {
  const box = document.getElementById("divergence");
  if (!dv) { box.innerHTML = '<div class="sub">अभी कोई ⚡ डेटा नहीं</div>'; return; }

  const tracked = dv.tracked || 0;
  const sentPct = tracked ? Math.round((dv.sentiment / tracked) * 100) : null;
  const pricePct = tracked ? 100 - sentPct : null;
  const small = tracked < 20
    ? '<div class="warn">नमूना अभी छोटा है। इस पर फ़ैसला न करें।</div>' : "";

  const summary = tracked
    ? `<div class="mood-bar"><div class="mood-bull" style="width:${sentPct}%"></div><div class="mood-bear" style="width:${pricePct}%"></div></div>
       <div class="mood-split"><span class="pos">खबर की दिशा सही: ${dv.sentiment} (${sentPct}%)</span><span class="neg">कीमत की दिशा सही: ${dv.price} (${pricePct}%)</span></div>`
    : '<div class="sub">अभी कोई ⚡ संकेत अगले सत्र से मिलान नहीं हुआ</div>';

  const rows = (dv.events || []).slice().reverse().map((e, i) => {
    let tag = '<span class="tag t-pend">अगला सत्र बाकी</span>';
    if (e.outcome === "sentiment") tag = '<span class="tag t-cont">खबर सही निकली</span>';
    if (e.outcome === "price") tag = '<span class="tag t-rev">कीमत सही निकली</span>';
    const sSign = e.score > 0 ? "+" : "";
    const pSign = e.price_change > 0 ? "+" : "";
    const direction = Number(e.score) > 0 ? "सकारात्मक" : Number(e.score) < 0 ? "नकारात्मक" : "तटस्थ";
    const priceDirection = Number(e.price_change) > 0 ? "ऊपर" : Number(e.price_change) < 0 ? "नीचे" : "बिना बदलाव";
    const nextText = e.next_change == null
      ? "अगले सत्र का मिलान अभी उपलब्ध नहीं है।"
      : `अगले सत्र में दर्ज बदलाव: ${Number(e.next_change) > 0 ? "+" : ""}${e.next_change}%`;
    const inst = instruments[e.instrument];
    const savedHeadlines = Array.isArray(e.headlines) ? e.headlines : [];
    const currentHeadlines = (inst && Array.isArray(inst.headlines)) ? inst.headlines.slice(0, 3) : [];
    const headlines = savedHeadlines.length ? savedHeadlines : currentHeadlines;
    const newsHtml = headlines.length
      ? `<div class="sub" style="margin:8px 0 4px">${savedHeadlines.length ? "इस रिकॉर्ड के साथ सेव की गई खबरें (स्कोर बनाते समय उपलब्ध):" : "पुराने रिकॉर्ड में उस तारीख की खबरें सेव नहीं थीं; ये वर्तमान फ़ीड की खबरें हैं, ऐतिहासिक खबरें नहीं:"}</div>${headlines.map(h => `<div class="hl"><div class="hl-title">${h.link ? `<a href="${esc(h.link)}" target="_blank" rel="noopener noreferrer">${esc(h.title || "शीर्षक उपलब्ध नहीं")} ↗</a>` : esc(h.title || "शीर्षक उपलब्ध नहीं")}</div><div class="hl-meta">${esc(h.source || "स्रोत उपलब्ध नहीं")}${h.age_h != null ? " · लगभग " + esc(h.age_h) + " घंटे पुरानी" : ""}</div></div>`).join("")}`
      : '<div class="sub" style="margin-top:8px">इस इंस्ट्रूमेंट की खबरें अभी उपलब्ध नहीं हैं।</div>';
    return `<details class="divergence-item">
      <summary>
        <div class="divergence-summary">
          <div><b>${esc(e.date)} — ${esc(e.instrument)}</b><div class="sub">खबर ${sSign}${esc(e.score)} · कीमत ${pSign}${esc(e.price_change)}%</div></div>
          <div>${tag}</div>
        </div>
      </summary>
      <div class="divergence-detail">
        <div class="detail-grid">
          <div class="detail-stat"><span>सेंटिमेंट स्कोर</span><b>${sSign}${esc(e.score)} / दिशा ${direction}</b></div>
          <div class="detail-stat"><span>कीमत का बदलाव</span><b>${pSign}${esc(e.price_change)}% · ${priceDirection}</b></div>
          <div class="detail-stat"><span>अगले सत्र का नतीजा</span><b>${e.outcome === "sentiment" ? "खबर की दिशा के पक्ष में" : e.outcome === "price" ? "कीमत की दिशा के पक्ष में" : "अभी तय नहीं"}</b></div>
        </div>
        <div class="sub" style="margin-top:8px">${esc(nextText)}</div>
        <div class="detail-stat" style="margin-top:8px"><span>नतीजा कैसे तय हुआ?</span><b>${e.outcome === "sentiment" ? "अगले सत्र की कीमत खबर के स्कोर वाली दिशा में गई, इसलिए ‘खबर सही निकली’." : e.outcome === "price" ? "अगले सत्र की कीमत खबर के स्कोर वाली दिशा के उलट गई, इसलिए ‘कीमत सही निकली’." : "अगले सत्र की कीमत आने पर ही मिलान होगा."}</b></div>
        <div class="warn" style="margin-top:8px">${savedHeadlines.length ? "नीचे रिकॉर्ड के साथ सेव शीर्षक दिखाए गए हैं।" : "ऐतिहासिक शीर्षक उपलब्ध नहीं है; वर्तमान फ़ीड को उस तारीख की खबर न समझें।"}</div>
        ${newsHtml}
      </div>
    </details>`;
  }).join("");

  box.innerHTML = `
    <div class="sub">जब खबर का लहजा और कीमत की दिशा अलग हों, तब यह संकेत दर्ज होता है। हर रिकॉर्ड पर टैप करें—स्कोर, कीमत, नतीजा और उपलब्ध खबरों का विवरण खुलेगा।</div>
    <div style="margin-top:12px">${summary}</div>
    <details style="margin-top:12px">
      <summary style="cursor:pointer;font-weight:800;color:#4fc3f7;padding:8px 4px"><span style="font-size:24px;vertical-align:middle;line-height:1">👁️🖕</span> विवरण खोलें</summary>
      <div style="padding-top:8px">
        ${small}
        <div style="margin-top:10px">${rows || '<div class="sub">अभी कोई ⚡ संकेत दर्ज नहीं हुआ</div>'}</div>
        <div class="sub" style="margin-top:12px;line-height:1.5">यह इतिहास का मिलान है। इसे खरीद या बिक्री का संकेत न मानें।</div>
      </div>
    </details>`;
}
function renderSignals(sg) {
  const box = document.getElementById("signals");
  if (!sg) { box.innerHTML = '<div class="sub">अभी कोई संकेत डेटा नहीं</div>'; return; }
  const st = sg.state || {};
  const names = sg.watch || Object.keys(st);
  const events = (sg.events || []).slice().reverse();
  const rows = names.map(n => {
    const s = st[n];
    const history = events.filter(e => e.instrument === n);
    let current = '<div class="sub">इस इंस्ट्रूमेंट का वर्तमान संकेत डेटा नहीं है।</div>';
    if (s) {
      const sentTxt = s.sent > 0 ? "सकारात्मक" : s.sent < 0 ? "नकारात्मक" : "तटस्थ";
      const priceTxt = s.price_dir > 0 ? "ऊपर" : s.price_dir < 0 ? "नीचे" : "स्थिर";
      let vwapTxt = "उपलब्ध नहीं";
      if (s.vwap_side === 1) vwapTxt = "VWAP के ऊपर";
      if (s.vwap_side === -1) vwapTxt = "VWAP के नीचे";
      let volTxt = s.vol_ok ? "सामान्य" : "उपलब्ध नहीं";
      if (s.vol_ok && s.vol_hi === true) volTxt = "ऊँचा";
      current = `<div class="ev" style="display:block;margin-top:8px"><b>वर्तमान स्थिति</b><div class="sub">स्कोर ${s.score > 0 ? "+" : ""}${esc(s.score)} · भावना: ${sentTxt} · कीमत: ${priceTxt}</div><div class="sub">${vwapTxt} · वॉल्यूम: ${volTxt}</div><div class="sub">इसी स्थिति में since: ${istTime(s.since)}</div></div>`;
    }
    const historyHtml = history.map(e => {
      const changed = (e.changed || []).map(c => `<span class="tag t-chg">${esc(c)}</span>`).join("");
      const pDir = e.direction ? `${esc(e.direction)} (${e.move_pct > 0 ? "+" : ""}${esc(e.move_pct)}%)` : "बाद का डेटा बाकी";
      const pAfter = e.after_minutes != null ? ` · ${heldText(e.after_minutes)} बाद` : "";
      const volNote = e.vol_data ? "" : ' <span class="sub">(वॉल्यूम/VWAP डेटा नहीं)</span>';
      return `<div class="ev" style="display:block;margin-top:8px"><b>${istTime(e.time)}</b> · स्कोर ${e.prev_score > 0 ? "+" : ""}${esc(e.prev_score)} → ${e.new_score > 0 ? "+" : ""}${esc(e.new_score)}<div style="margin-top:4px">${changed}${volNote}</div><div class="sub">पिछली स्थिति कितनी देर रही: ${heldText(e.held_minutes)}</div><div class="sub">बदलाव पर कीमत: ${e.price_at_change != null ? esc(e.price_at_change) : "—"} · बाद में: ${pDir}${pAfter}</div></div>`;
    }).join("");
    return `<details style="margin-top:8px;background:#1e2540;border-radius:8px;padding:10px 12px"><summary style="cursor:pointer;font-weight:700;color:#dfe3ef">${esc(n)} — वर्तमान स्थिति और इतिहास (${history.length} बदलाव)</summary><div style="margin-top:8px">${current}<div class="sub" style="margin-top:12px">इस इंस्ट्रूमेंट के संकेत-बदलाव</div>${historyHtml || '<div class="sub" style="margin-top:6px">अभी कोई पुराना बदलाव दर्ज नहीं है।</div>'}</div></details>`;
  }).join("");
  box.innerHTML = `<details style="margin-bottom:8px"><summary style="cursor:pointer;font-weight:800;color:#4fc3f7;padding:8px 4px">👁️🖕 विवरण</summary><div class="sub" style="padding:4px 0 8px">हर 30 मिनट के रन पर संकेत की स्थिति देखी जाती है। नीचे NIFTY, BANKNIFTY और वॉचलिस्ट का हर इंस्ट्रूमेंट अलग खोलें; उसके वर्तमान संकेत और उसी इंस्ट्रूमेंट का पुराना इतिहास एक साथ दिखेगा। बदलाव का समय लगभग ±30 मिनट हो सकता है। इंडेक्स का VWAP/वॉल्यूम उपलब्ध न हो तो उसे साफ़ बताया जाएगा।</div></details><div style="margin-top:10px">${rows || '<div class="sub">अभी कोई संकेत रिकॉर्ड नहीं है।</div>'}</div><div class="sub" style="margin-top:12px;line-height:1.5">यह इतिहास का मिलान है, खरीद या बिक्री का संकेत नहीं।</div>`;
}
function renderNews(m) {
  const box = document.getElementById("news");
  if (!m) { box.innerHTML = '<div class="sub">अभी कोई खबर डेटा नहीं</div>'; return; }
  if (!m.ok) {
    box.innerHTML = `<div class="warn">बाज़ार से जुड़ी खबरें इस बार नहीं मिलीं।</div>
      <div class="sub">${esc(m.error || "")}</div>`;
    return;
  }

  const stale = m.stale
    ? `<div class="warn">यह पुरानी खबरें हैं (आख़िरी सफल रन)।</div>`
    : "";

  const items = (m.items || []).map(n => {
    let tagCls = "t-neu";
    let tagText = "तटस्थ";
    let scoreCls = "zero";
    if (n.score >= 2) { tagCls = "t-cont"; tagText = "सकारात्मक"; scoreCls = "pos"; }
    if (n.score <= -2) { tagCls = "t-rev"; tagText = "नकारात्मक"; scoreCls = "neg"; }
    const link = n.link
      ? `<a href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>`
      : esc(n.title);
    return `
      <div class="news-item">
        <div class="news-head">
          <span class="news-topic">${esc(n.topic)}</span>
          <span class="tag ${tagCls}">${tagText}</span>
        </div>
        <div class="hl-title"><span class="hl-score ${scoreCls}">${n.score > 0 ? "+" : ""}${n.score}</span>${link}</div>
        <div class="hl-meta">${esc(n.source) || "स्रोत अज्ञात"}${n.age_h != null ? " · " + ageText(n.age_h) : ""}</div>
      </div>`;
  }).join("");

  box.innerHTML = `
    ${stale}
    <div class="sub" style="margin-bottom:8px">Nifty, कच्चा तेल, Fed, RBI, टैरिफ, सोना और डॉलर से जुड़ी ताज़ा खबरें। असर का अंदाज़ा शब्दों से है, इसलिए इसे पक्का न मानें।</div>
    ${items || '<div class="sub">कोई खबर नहीं मिली</div>'}`;
}

function renderStockAnalysis(sa, asOf) {
  const box = document.getElementById("stockAnalysis");
  if (!sa || Object.keys(sa).length === 0) {
    box.innerHTML = '<div class="sub">अभी कोई कंपनी-डेटा नहीं</div>';
    return;
  }
  const n = (v, unit = "") => (v === null || v === undefined) ? "—" : (v.toLocaleString("en-IN") + unit);
  const rows = Object.entries(sa).map(([name, d]) => {
    if (!d.ok) {
      return `<div class="card"><div class="name">${esc(name)}</div><div class="warn">${esc(d.error || "डेटा नहीं")}</div></div>`;
    }
    const up = d.upside_to_target_pct;
    const upCls = up == null ? "" : (up >= 0 ? "pos" : "neg");
    const pos = d.position_in_52w_pct;
    const cap = d.market_cap_cr == null ? "—" : "₹" + Number(d.market_cap_cr).toLocaleString("en-IN") + " cr";
    return `<div class="card" style="margin-bottom:10px">
      <div class="name">${esc(name)}</div>
      <div class="ev"><div>बाज़ार मूल्य (Market cap)</div><div>${cap}</div></div>
      <div class="ev"><div>P/E (ट्रेलिंग / फ़ॉरवर्ड)</div><div>${n(d.pe_trailing)} / ${n(d.pe_forward)}</div></div>
      <div class="ev"><div>आय प्रति शेयर (EPS)</div><div>${n(d.eps_trailing)}</div></div>
      <div class="ev"><div>ROE / ऑपरेटिंग मार्जिन</div><div>${n(d.roe_pct, "%")} / ${n(d.operating_margin_pct, "%")}</div></div>
      <div class="ev"><div>राजस्व वृद्धि / आय वृद्धि</div><div>${n(d.revenue_growth_pct, "%")} / ${n(d.earnings_growth_pct, "%")}</div></div>
      <div class="ev"><div>Analyst लक्ष्य मूल्य</div><div>${d.analyst_target == null ? "—" : "₹" + d.analyst_target + (up == null ? "" : ` <span class="${upCls}">(${up > 0 ? "+" : ""}${up}%)</span>`)}</div></div>
      <div class="ev"><div>52 हफ़्ते में कहाँ है</div><div>${pos == null ? "—" : pos + "% (नीचे से ऊपर)"}</div></div>
      <div class="ev"><div>शेयरहोल्डिंग: अंदरूनी / संस्थागत</div><div>${n(d.insiders_pct, "%")} / ${n(d.institutions_pct, "%")}</div></div>
      <div class="ev"><div>ग्राहक</div><div class="sub">${esc(d.customers_note)}</div></div>
    </div>`;
  }).join("");
  box.innerHTML = `
    <div class="sub" style="margin-bottom:8px">आँकड़े दिन में दो बार (10:00 और 16:00 IST) अपडेट होते हैं${asOf ? " · आख़िरी अपडेट: " + new Date(asOf).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : ""}। हर कंपनी के आँकड़े Yahoo Finance से। जो आँकड़ा नहीं मिलता, वहाँ "—" दिखता है। यह फ़ैसला नहीं है, सिर्फ़ जानकारी है।</div>
    ${rows}`;
}

let selSector = null;
let selStock = null;
let selIndustry = null;
let lastMapData = null;
let sectorInit = false;
let sectorMapOpen = false;

function toggleSectorMap() {
  sectorMapOpen = !sectorMapOpen;
  if (lastMapData) renderSectorMap(lastMapData);
}

const SECTOR_COLORS = ["#4fc3f7", "#2ecc71", "#f1c40f", "#e74c3c", "#9b59b6", "#e67e22", "#1abc9c", "#95a5a6"];

function donutSvg(parts, total) {
  const cx = 70, cy = 70, r = 60, ri = 34;
  if (total === 0) return "";
  let angle = -Math.PI / 2;
  const paths = parts.map((p, i) => {
    const frac = p.count / total;
    const clickAction = sectorMapOpen ? `pickSector('${esc(p.name)}')` : 'toggleSectorMap()';
    if (frac >= 0.9999) {
      return `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${SECTOR_COLORS[i % SECTOR_COLORS.length]}" opacity="${sectorMapOpen && selSector && selSector !== p.name ? 0.3 : 1}" onclick="${clickAction}" style="cursor:pointer"/>`;
    }
    const a0 = angle, a1 = angle + frac * 2 * Math.PI;
    angle = a1;
    const large = (a1 - a0) > Math.PI ? 1 : 0;
    const x0 = cx + r * Math.cos(a0), y0 = cy + r * Math.sin(a0);
    const x1 = cx + r * Math.cos(a1), y1 = cy + r * Math.sin(a1);
    const xi1 = cx + ri * Math.cos(a1), yi1 = cy + ri * Math.sin(a1);
    const xi0 = cx + ri * Math.cos(a0), yi0 = cy + ri * Math.sin(a0);
    const d = `M ${x0} ${y0} A ${r} ${r} 0 ${large} 1 ${x1} ${y1} L ${xi1} ${yi1} A ${ri} ${ri} 0 ${large} 0 ${xi0} ${yi0} Z`;
    return `<path d="${d}" fill="${SECTOR_COLORS[i % SECTOR_COLORS.length]}" opacity="${sectorMapOpen && selSector && selSector !== p.name ? 0.3 : 1}" onclick="${clickAction}" style="cursor:pointer"/>`;
  }).join("");
  return `<svg width="140" height="140" viewBox="0 0 140 140">${paths}
    <text x="70" y="66" text-anchor="middle" fill="#e6e9f2" font-size="18" font-weight="700" onclick="toggleSectorMap()" style="cursor:pointer;pointer-events:all">${total}</text>
    <text x="70" y="82" text-anchor="middle" fill="#7b82a0" font-size="10" onclick="toggleSectorMap()" style="cursor:pointer;pointer-events:all">कंपनियाँ</text></svg>`;
}

function stockParamCard(name, data) {
  const ins = (data.instruments || {})[name] || {};
  const d = (data.stock_analysis || {})[name] || {};
  if (!d.ok) return `<div class="warn">${esc(name)}: ${esc(d.error || "डेटा नहीं")}</div>`;
  const n = (v, unit = "") => (v === null || v === undefined) ? "—" : (v.toLocaleString("en-IN") + unit);
  const cap = d.market_cap_cr == null ? "—" : "₹" + Number(d.market_cap_cr).toLocaleString("en-IN") + " cr";
  const up = d.upside_to_target_pct;
  const price = ins.price == null ? "—" : "₹" + Number(ins.price).toLocaleString("en-IN");
  return `<div class="card" style="margin-top:10px;cursor:pointer" onclick="openChart('${esc(name)}')">
    <div class="name">${esc(name)} · ${esc(d.sector || "")}</div>
    <div class="ev"><div>कीमत / बदलाव</div><div>${price} · ${ins.change_pct == null ? "—" : ins.change_pct + "%"}</div></div>
    <div class="ev"><div>स्कोर</div><div>${ins.score == null ? "—" : ins.score}</div></div>
    <div class="ev"><div>बाज़ार मूल्य (Market cap)</div><div>${cap}</div></div>
    <div class="ev"><div>P/E (ट्रेलिंग / फ़ॉरवर्ड)</div><div>${n(d.pe_trailing)} / ${n(d.pe_forward)}</div></div>
    <div class="ev"><div>आय प्रति शेयर (EPS)</div><div>${n(d.eps_trailing)}</div></div>
    <div class="ev"><div>ROE / ऑपरेटिंग मार्जिन</div><div>${n(d.roe_pct, "%")} / ${n(d.operating_margin_pct, "%")}</div></div>
    <div class="ev"><div>राजस्व वृद्धि / आय वृद्धि</div><div>${n(d.revenue_growth_pct, "%")} / ${n(d.earnings_growth_pct, "%")}</div></div>
    <div class="ev"><div>Analyst लक्ष्य मूल्य</div><div>${d.analyst_target == null ? "—" : "₹" + d.analyst_target + (up == null ? "" : ` (${up > 0 ? "+" : ""}${up}%)`)}</div></div>
    <div class="ev"><div>52 हफ़्ते में कहाँ है</div><div>${d.position_in_52w_pct == null ? "—" : d.position_in_52w_pct + "% (नीचे से ऊपर)"}</div></div>
    <div class="ev"><div>शेयरहोल्डिंग: अंदरूनी / संस्थागत</div><div>${n(d.insiders_pct, "%")} / ${n(d.institutions_pct, "%")}</div></div>
    <div class="ev"><div>ग्राहक</div><div class="sub">${esc(d.customers_note || "")}</div></div>
    ${extraBlock((data.opportunity || {})[name] || {})}
  </div>`;
}

function medianOf(arr) {
  const a = arr.filter(x => x !== null && x !== undefined && isFinite(x)).sort((x, y) => x - y);
  if (!a.length) return null;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

function renderSectorMap(data) {
  try {
    renderSectorMapInner(data);
  } catch (e) {
    const b = document.getElementById("sectorMap");
    if (b) b.innerHTML = '<div class="warn">सेक्टर नक्शा इस बार नहीं बना: ' + esc(e && e.message ? e.message : e) + '</div>';
  }
}

function renderSectorMapInner(data) {
  lastMapData = data;
  const box = document.getElementById("sectorMap");
  const sa = data.stock_analysis || {};
  const ins = data.instruments || {};
  const names = Object.keys(sa);
  if (names.length === 0) {
    box.innerHTML = '<div class="sub">अभी कोई वॉचलिस्ट डेटा नहीं</div>';
    return;
  }
  const groups = {};
  names.forEach(n => {
    const sec = (sa[n] && sa[n].ok && sa[n].sector) ? sa[n].sector : "अज्ञात";
    (groups[sec] = groups[sec] || []).push(n);
  });
  const parts = Object.keys(groups).map(k => ({ name: k, count: groups[k].length }))
    .sort((a, b) => b.count - a.count);
  const withData = names.filter(n => sa[n] && sa[n].ok).length;

  if (!sectorInit && parts.length) { selSector = parts[0].name; sectorInit = true; }
  if (!sectorMapOpen) {
    box.innerHTML = `<div style="display:flex;justify-content:center;align-items:center;padding:8px 0">
      <div style="width:min(100%,280px)">${donutSvg(parts, names.length).replace('width="140" height="140"', 'width="100%" height="auto" style="display:block;max-width:360px;margin:auto"')}</div>
    </div>`;
    return;
  }

  const tile = (label, val) => `<div style="flex:1;min-width:80px;text-align:center;padding:8px 4px;background:#1e2540;border-radius:8px">
      <div class="bigm" style="font-size:20px">${val}</div><div class="sub" style="font-size:10px">${label}</div></div>`;
  const asOfTxt = data.stock_analysis_as_of
    ? new Date(data.stock_analysis_as_of).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "—";
  const steps = `<div style="display:flex;gap:6px;flex-wrap:wrap;font-size:12px;margin-bottom:10px">
      <span style="padding:4px 8px;border-radius:6px;background:${selSector ? "#20324a" : "#4fc3f7"};color:${selSector ? "#dfe3ef" : "#0f1220"}">1 · सेक्टर</span>
      <span style="padding:4px 8px;border-radius:6px;background:${selIndustry ? "#20324a" : (selSector ? "#4fc3f7" : "#2a2f47")};color:${selIndustry ? "#dfe3ef" : (selSector ? "#0f1220" : "#8a90a8")}">2 · कैटेगरी</span>
      <span style="padding:4px 8px;border-radius:6px;background:${selStock ? "#20324a" : (selIndustry ? "#4fc3f7" : "#2a2f47")};color:${selStock ? "#dfe3ef" : (selIndustry ? "#0f1220" : "#8a90a8")}">3 · स्टॉक</span>
    </div>`;
  const prompt = !selSector ? "👆 नीचे किसी सेक्टर पर क्लिक करें"
    : !selIndustry ? "👆 अब कोई कैटेगरी दबाएँ, उसके स्टॉक खुलेंगे"
    : !selStock ? "👆 अब कोई स्टॉक दबाएँ, उसका पूरा विवरण खुलेगा"
    : "नीचे इस स्टॉक का पूरा विवरण है";
  const header = `
    <div class="sub" style="margin-bottom:8px">कंपनी के आँकड़े दिन में दो बार (10:00 और 16:00 IST) अपडेट होते हैं · आख़िरी अपडेट: ${asOfTxt}</div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
      ${tile("कंपनियाँ", names.length)}
      ${tile("सेक्टर", parts.length)}
      ${tile("लिंक", 0)}
      ${tile("मज़बूत लिंक", 0)}
      ${tile("IPO", 0)}
      ${tile("स्रोत", 0)}
    </div>
`;

  const legendHint = `<div class="sub" style="grid-column:1/3;margin-bottom:2px">सेक्टर पर क्लिक करें ▸</div>`;
  const legend = legendHint + parts.map((p, i) => {
    const active = selSector === p.name;
    return `<div class="ev" style="cursor:pointer;opacity:${selSector && !active ? 0.5 : 1}" onclick="pickSector('${esc(p.name)}')">
      <div><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${SECTOR_COLORS[i % SECTOR_COLORS.length]};margin-right:6px"></span>${esc(p.name)}</div>
      <div><b>${p.count}</b> <span style="color:#4fc3f7">›</span></div></div>`;
  }).join("");

  let detail = "";
  if (selSector && groups[selSector]) {
    const list = groups[selSector];
    const ok = list.filter(n => sa[n] && sa[n].ok);
    const pe = medianOf(ok.map(n => sa[n].pe_trailing));
    const roe = medianOf(ok.map(n => sa[n].roe_pct));
    const mg = medianOf(ok.map(n => sa[n].operating_margin_pct));
    const ig = {};
    list.forEach(n => {
      const ind = (sa[n] && sa[n].ok && sa[n].industry) ? sa[n].industry : "अज्ञात";
      (ig[ind] = ig[ind] || []).push(n);
    });
    const inds = Object.keys(ig).sort((a, b) => ig[b].length - ig[a].length);
    const tile2 = (label, val) => `<div style="flex:1;min-width:70px;text-align:center;padding:8px 4px;background:#1e2540;border-radius:8px">
      <div class="bigm" style="font-size:18px">${val}</div><div class="sub" style="font-size:10px">${label}</div></div>`;
    const chips = inds.map(ind => {
      const act = selIndustry === ind;
      return `<span onclick="pickIndustry('${esc(ind)}')" style="cursor:pointer;font-size:13px;padding:9px 12px;border-radius:10px;border:2px solid ${act ? "#4fc3f7" : "#3a4470"};background:${act ? "#20324a" : "#1e2540"};color:#e6e9f2;font-weight:600">${esc(ind)} <b style="color:#4fc3f7">${ig[ind].length}</b> ▸</span>`;
    }).join("");
    detail += `
      <div style="margin-top:12px;font-weight:700;color:#cfd4e6">${esc(selSector)}</div>
      <div style="display:flex;gap:6px;margin-top:8px;flex-wrap:wrap">
        ${tile2("COMPANIES", list.length)}
        ${tile2("SECTORS", inds.length)}
        ${tile2("LINKS", 0)}
        ${tile2("OPEN IN RANKINGS", 0)}
        ${tile2("IPOS", 0)}
        ${tile2("MEDIAN ROCE", "0%")}
      </div>
      <div class="sub" style="margin-top:10px;letter-spacing:.5px">SECTORS · OPEN IN RANKINGS</div>
      <div class="sub" style="font-size:11px;color:#7b82a0">कैटेगरी पर क्लिक करें, उसके स्टॉक खुलेंगे</div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:6px">${chips}</div>`;
    if (selIndustry && ig[selIndustry]) {
      detail += `<div class="sub" style="margin-top:10px">${esc(selIndustry)} के स्टॉक, विवरण के लिए स्टॉक पर क्लिक करें:</div>` +
        ig[selIndustry].map(n => {
          const i = ins[n] || {};
          const act = selStock === n;
          return `<div class="ev" style="cursor:pointer;padding:12px 10px;margin-top:6px;border-radius:10px;border:2px solid ${act ? "#4fc3f7" : "#3a4470"};background:${act ? "#20324a" : "#1e2540"}" onclick="pickStock('${esc(n)}')">
            <div><b>${esc(n)}</b> <span class="sub">स्कोर ${i.score == null ? "—" : i.score}</span></div>
            <div class="${(i.change_pct || 0) >= 0 ? "pos" : "neg"}">${i.change_pct == null ? "—" : (i.change_pct > 0 ? "+" : "") + i.change_pct + "%"} <span style="color:#4fc3f7">›</span></div>
          </div>`;
        }).join("");
    }
  }
  if (selStock && sa[selStock]) detail += stockParamCard(selStock, data);

  const crumbs = [];
  if (selSector) crumbs.push(`<span style="cursor:pointer;color:#4fc3f7" onclick="pickSector(null)">सभी सेक्टर</span>`);
  if (selSector) crumbs.push(selIndustry ? `<span style="cursor:pointer;color:#4fc3f7" onclick="pickIndustry(null)">${esc(selSector)}</span>` : esc(selSector));
  if (selIndustry) crumbs.push(selStock ? `<span style="cursor:pointer;color:#4fc3f7" onclick="pickStock(null)">${esc(selIndustry)}</span>` : esc(selIndustry));
  if (selStock) crumbs.push(esc(selStock));
  const trail = crumbs.length ? `<div class="sub" style="margin-bottom:6px">${crumbs.join(" › ")}</div>` : "";
  const back = [];
  if (selStock || selIndustry) back.push(`<span style="cursor:pointer" onclick="pickStock(null)">← वापस</span>`);
  if (selSector) back.push(`<span style="cursor:pointer" onclick="pickSector(null)">← सभी सेक्टर</span>`);

  box.innerHTML = `
    ${header}
    ${trail}
    <div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap">
      <div>${donutSvg(parts, names.length)}</div>
      <div style="flex:1;min-width:180px;display:grid;grid-template-columns:1fr 1fr;gap:4px 10px">${legend}</div>
    </div>
    ${detail}
    ${back.length ? `<div class="sub" style="margin-top:10px">${back.join(" &nbsp;·&nbsp; ")}</div>` : ""}
    <div class="sub" style="margin-top:12px;text-align:center;cursor:pointer;color:#4fc3f7" onclick="toggleSectorMap()">↑ गोल नक्शा बंद करें</div>`;
}

function pickSector(name) {
  selSector = name;
  selIndustry = null;
  selStock = null;
  if (lastMapData) renderSectorMap(lastMapData);
}

function pickIndustry(name) {
  selIndustry = (name === null || selIndustry === name) ? null : name;
  selStock = null;
  if (lastMapData) renderSectorMap(lastMapData);
}

function pickStock(name) {
  if (name === null) {
    if (selStock) { selStock = null; }
    else { selIndustry = null; }
  } else {
    selStock = (selStock === name) ? null : name;
  }
  if (lastMapData) renderSectorMap(lastMapData);
}

let oppOpen = null;

function extraBlock(r) {
  const NONE = '<div class="sub" style="padding:4px 0">डेटा नहीं मिला</div>';
  const rowH = (label, val, cls) => `<div class="ev"><div>${label}</div><div class="${cls || ""}">${val}</div></div>`;
  const sgn = v => (v > 0 ? "+" : "") + Number(v).toFixed(2) + "%";
  const cls = v => (v > 0 ? "pos" : v < 0 ? "neg" : "");
  const sec = (t) => `<div class="sub" style="margin-top:10px;font-weight:700;color:#cfd4e6">${t}</div>`;
  let out = "";

  out += sec("रिटर्न (1 वर्ष)");
  if (r.return_1y_pct != null) out += rowH("कंपनी", sgn(r.return_1y_pct), cls(r.return_1y_pct));
  if (r.market_1y_pct != null) out += rowH("बाज़ार (Nifty)", sgn(r.market_1y_pct), cls(r.market_1y_pct));
  if (r.return_1y_pct == null && r.market_1y_pct == null) out += NONE;

  out += sec("तिमाही (करोड़ ₹)");
  if (r.quarterly && r.quarterly.length) {
    out += `<div style="overflow-x:auto"><table style="width:100%;font-size:12px;border-collapse:collapse">
      <tr style="color:#7b82a0"><td>अवधि</td><td style="text-align:right">राजस्व</td><td style="text-align:right">मुनाफ़ा</td></tr>` +
      r.quarterly.map(q => `<tr style="border-top:1px solid #252b45"><td style="padding:4px 0">${esc(q.period)}</td>
        <td style="text-align:right">${q.revenue_cr == null ? "—" : q.revenue_cr.toLocaleString("en-IN")}</td>
        <td style="text-align:right">${q.profit_cr == null ? "—" : q.profit_cr.toLocaleString("en-IN")}</td></tr>`).join("") +
      `</table></div>`;
  } else {
    out += NONE;
  }

  out += sec("वृद्धि");
  const g = r.growth || {};
  const gRows = [
    ["राजस्व (1 वर्ष)", g.revenue_1y_pct], ["मुनाफ़ा (1 वर्ष)", g.profit_1y_pct],
    ["राजस्व (3 वर्ष CAGR)", g.revenue_3y_cagr_pct], ["मुनाफ़ा (3 वर्ष CAGR)", g.profit_3y_cagr_pct],
  ];
  const gShown = gRows.filter(([, v]) => v != null);
  if (gShown.length) gShown.forEach(([l, v]) => { out += rowH(l, sgn(v), cls(v)); });
  else out += NONE;

  out += sec("शेयरहोल्डिंग (उपलब्ध आँकड़े)");
  const hd = r.holding || {};
  const hRows = [["अंदरूनी (Insiders)", hd.insiders_pct], ["संस्थागत (Institutions)", hd.institutions_pct]];
  const hShown = hRows.filter(([, v]) => v != null);
  if (hShown.length) hShown.forEach(([l, v]) => { out += rowH(l, v + "%"); });
  else out += NONE;

  return out;
}

function renderOpportunity(opp, asOf) {
  const box = document.getElementById("opportunity");
  if (!opp || Object.keys(opp).length === 0) {
    box.innerHTML = '<div class="sub">अभी अवसर विश्लेषण का डेटा नहीं है</div>';
    return;
  }
  const asOfTxt = asOf ? new Date(asOf).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "—";
  const rows = Object.entries(opp);
  const labels = { valuation: "मूल्यांकन (P/E)", growth: "वृद्धि (राजस्व/आय)", profitability: "मुनाफ़ा (ROE/मार्जिन)",
    trend: "चाल (50/200 दिन औसत)", rsi: "RSI (14)", analyst_upside: "Analyst लक्ष्य से दूरी" };
  const fmt = (k, v) => {
    if (v === null || v === undefined) return "—";
    if (k === "growth" || k === "profitability") return (v * 100).toFixed(1) + "%";
    if (k === "analyst_upside") return v.toFixed(1) + "%";
    if (k === "trend") return v === 1 ? "दोनों ऊपर" : v === 0.5 ? "एक ऊपर" : v === 0 ? "दोनों नीचे" : "—";
    if (k === "valuation") return v.toFixed(1);
    if (k === "rsi") return v.toFixed(1);
    return String(v);
  };
  const bySector = {};
  rows.forEach(([sym, r]) => {
    const sec = r.ok ? (r.sector || "अज्ञात") : "डेटा नहीं";
    (bySector[sec] = bySector[sec] || []).push([sym, r]);
  });
  const sectorKeys = Object.keys(bySector).sort((a, b) => bySector[b].length - bySector[a].length);

  const detail = (r) => {
    const keys = ["valuation", "growth", "profitability", "trend", "rsi", "analyst_upside"];
    return `<div style="margin-top:8px;padding:10px;background:#1e2540;border-radius:8px">` +
      keys.map(k => {
        const sc = r.scores ? r.scores[k] : null;
        return `<div class="ev"><div>${labels[k]}<div class="sub">${esc(fmt(k, r[k]))}</div></div>
          <div><b>${sc == null ? "—" : sc}</b> / 100</div></div>`;
      }).join("") +
      `<div class="sub" style="margin-top:6px">${r.missing && r.missing.length ? "इस स्टॉक पर नहीं मिले: " + r.missing.map(m => labels[m]).join(", ") : "सभी आँकड़े मिले"}</div>
       <div class="sub">उद्योग: ${esc(r.industry || "—")} · कीमत: ${r.price == null ? "—" : "₹" + r.price}</div>${extraBlock(r)}</div>`;
  };

  const body = sectorKeys.map(sec => {
    const items = bySector[sec].sort((a, b) => (b[1].total ?? -1) - (a[1].total ?? -1));
    const lines = items.map(([sym, r]) => {
      if (!r.ok) {
        return `<div class="ev"><div><b>${esc(r.name || sym)}</b> <span class="sub">(${esc(sym)})</span></div><div class="warn" style="margin:0">${esc(r.error || "डेटा नहीं")}</div></div>`;
      }
      const open = oppOpen === sym;
      return `<div style="border-top:1px solid #252b45;padding:8px 0;cursor:pointer" onclick="toggleOpp('${esc(sym)}')">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
          <div><b>${esc(r.name || sym)}</b> <span class="sub">(${esc(sym)})</span>
            <div class="sub">${esc(r.industry || "")}</div></div>
          <div style="text-align:right"><b style="color:#4fc3f7;font-size:18px">${r.total == null ? "—" : r.total}</b><div class="sub" style="font-size:10px">कुल स्कोर</div></div>
        </div>
        <div class="mood-bar" style="margin:6px 0 0"><div class="mood-bull" style="width:${r.total || 0}%"></div></div>
        ${open ? detail(r) : ""}
      </div>`;
    }).join("");
    return `<div style="margin-top:10px"><div style="font-weight:700;color:#cfd4e6">${esc(sec)} <span class="sub">· ${items.length}</span></div>${lines}</div>`;
  }).join("");

  box.innerHTML = `
    <div class="sub" style="margin-bottom:8px">सिर्फ़ कंपनी के आँकड़े और कीमत की चाल से। इसमें खबर या भीड़ का मूड शामिल नहीं है। हर स्टॉक का स्कोर इसी सूची में बाकी स्टॉक से तुलना करके बनता है। आख़िरी अपडेट: ${asOfTxt}</div>
    ${body}
    <div class="sub" style="margin-top:10px">यह तुलना है, खरीद या बिक्री की सलाह नहीं।</div>`;
}

function toggleOpp(sym) {
  oppOpen = (oppOpen === sym) ? null : sym;
  if (lastOppData) renderOpportunity(lastOppData.opp, lastOppData.asOf);
}

let lastOppData = null;

function foPct(l, s) {
  if (l == null || s == null) return null;
  const t = l + s;
  return t > 0 ? Math.round((l / t) * 1000) / 10 : null;
}

function foRow(label, longPct, shortPct) {
  if (longPct == null || shortPct == null) {
    return `<div class="ev"><div>${label}</div><div class="sub">डेटा नहीं मिला</div></div>`;
  }
  const side = longPct >= shortPct ? "Long" : "Short";
  return `<div style="padding:8px 0;border-top:1px solid #252b45">
    <div style="display:flex;justify-content:space-between;font-size:13px"><span>${label}</span><span class="${side === "Long" ? "pos" : "neg"}">${side}</span></div>
    <div class="mood-bar" style="margin:6px 0 4px"><div class="mood-bull" style="width:${longPct}%"></div><div class="mood-bear" style="width:${shortPct}%"></div></div>
    <div class="mood-split"><span class="pos">Long ${longPct}%</span><span class="neg">Short ${shortPct}%</span></div></div>`;
}

let foSel = null;
let foLast = { po: null, inst: null };
let foParticipantHistory = null;
let foParticipantHistoryPromise = null;

function fmtLakh(v) {
  if (v == null) return "—";
  const sign = v > 0 ? "+" : v < 0 ? "−" : "";
  const a = Math.abs(v);
  return sign + (a >= 100000 ? (a / 100000).toFixed(2) + "L" : a.toLocaleString("en-IN"));
}

function foSumChg(chg, keys, f) {
  if (!chg) return null;
  const vals = keys.map(k => chg[k] && chg[k][f]).filter(v => v != null);
  return vals.length ? vals.reduce((a, b) => a + b, 0) : null;
}

// ऐतिहासिक participant OI snapshots को एक बार पढ़ें; NSE/Yahoo/Trends को कोई कॉल नहीं होती।
async function loadFoParticipantHistory() {
  if (!foParticipantHistoryPromise) {
    foParticipantHistoryPromise = fetch("participant_oi_history.json?t=" + Date.now(), { cache: "no-store" })
      .then(res => res.ok ? res.json() : null)
      .then(data => {
        foParticipantHistory = data && Array.isArray(data.records) ? data : null;
        return foParticipantHistory;
      })
      .catch(() => {
        foParticipantHistory = null;
        return null;
      });
  }
  return foParticipantHistoryPromise;
}

// दो पुराने NSE EOD snapshots के अंतर से उसी मौजूदा CALL/PUT daily-net नियम के मान निकालें।
function getFoHistoricalDailyNet(date, participantKey) {
  const records = foParticipantHistory && Array.isArray(foParticipantHistory.records)
    ? foParticipantHistory.records : [];
  const current = records.find(record => record && record.date === date);
  const previous = records.filter(record => record && record.date && record.date < date)
    .sort((a, b) => a.date.localeCompare(b.date)).pop();
  if (!current || !previous || !current.participants || !previous.participants) return null;
  const now = current.participants[participantKey], before = previous.participants[participantKey];
  if (!now || !before) return null;
  const read = (obj, field) => obj[field] == null || !Number.isFinite(Number(obj[field])) ? null : Number(obj[field]);
  const cLongNow = read(now, "index_call_long"), cShortNow = read(now, "index_call_short");
  const pLongNow = read(now, "index_put_long"), pShortNow = read(now, "index_put_short");
  const cLongBefore = read(before, "index_call_long"), cShortBefore = read(before, "index_call_short");
  const pLongBefore = read(before, "index_put_long"), pShortBefore = read(before, "index_put_short");
  if ([cLongNow,cShortNow,pLongNow,pShortNow,cLongBefore,cShortBefore,pLongBefore,pShortBefore].some(v => v == null)) return null;
  return {
    callNet: (cLongNow - cLongBefore) - (cShortNow - cShortBefore),
    putNet: (pLongNow - pLongBefore) - (pShortNow - pShortBefore)
  };
}

function getFoHistoricalStatuses(date) {
  const result = [];
  for (const key of ["FII", "PRO", "CLIENT"]) {
    const daily = getFoHistoricalDailyNet(date, key);
    if (!daily) return null;
    const callBull = daily.callNet >= 0;
    const putBull = daily.putNet < 0;
    const status = callBull && putBull ? "BULLISH"
      : (!callBull && !putBull ? "BEARISH" : "NEUTRAL");
    result.push({ key, status });
  }
  return { date, statuses: result };
}

async function openFoHistoricalStatus(date, participantKey) {
  const content = document.getElementById("foHistoryModalContent");
  const modal = document.getElementById("foHistoryModal");
  if (!content || !modal || !["FII", "PRO", "CLIENT"].includes(participantKey)) return;
  content.innerHTML = "";
  modal.hidden = false;
  document.body.classList.add("fo-history-modal-open");
  await loadFoParticipantHistory();
  const historical = getFoHistoricalStatuses(date);
  const item = historical && historical.statuses.find(entry => entry.key === participantKey);
  if (!item) {
    closeFoHistoricalStatus();
    return;
  }
  const tone = item.status === "BULLISH" ? "bull" : item.status === "BEARISH" ? "bear" : "neutral";
  content.innerHTML = '<div style="display:flex;justify-content:center;padding:18px 10px"><span class="fo-history-badge ' + tone + '">' + item.status + '</span></div>';
}

function closeFoHistoricalStatus() {
  const modal = document.getElementById("foHistoryModal");
  if (modal) modal.hidden = true;
  document.body.classList.remove("fo-history-modal-open");
}

document.addEventListener("keydown", event => {
  if (event.key === "Escape") closeFoHistoricalStatus();
});

function renderFoDetail() {
  const box = document.getElementById("foDetail");
  if (!box) return;
  if (!foSel) { box.innerHTML = ""; return; }
  const po = foLast.po || {};
  const chg = (po.changes && po.changes.ok && po.changes.by_group) || {};
  const nifty = (foLast.inst || {}).NIFTY || {};
  const cfg = {
    fii: { title: "INSIDER OPTIONS (FII)", keys: ["FII"], call: true },
    pro: { title: "INSIDER OPTIONS (PRO)", keys: ["PRO"], call: true },
    retail: { title: "RETAIL BUILDUP (CLIENT)", keys: ["CLIENT"], call: true },
    inst: { title: "F&O INSTITUTIONAL (FII + DII)", keys: ["FII", "DII"], call: false },
  }[foSel];
  if (!cfg) { box.innerHTML = ""; return; }
  // पुराने participant snapshots केवल static JSON से एक बार पढ़ें; कोई NSE/Yahoo/Trends scan नहीं।
  if (cfg.call && !foParticipantHistory && !foParticipantHistoryPromise) {
    const selected = foSel;
    loadFoParticipantHistory().then(() => {
      if (foSel === selected) renderFoDetail();
    });
  }
  const badge = (t, good) => t
    ? `<span style="font-size:11px;font-weight:700;padding:4px 10px;border-radius:6px;background:${good ? "#1d3a2a" : "#3b1d22"};color:${good ? "#2ecc71" : "#e74c3c"}">${t}</span>`
    : "";
  const signedNum = v => v == null ? "डेटा नहीं" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toLocaleString("en-IN");
  const candlePair = (callToday, putToday, callPrev, putPrev, callDayBefore, putDayBefore) => {
    const vals = [callToday, putToday, callPrev, putPrev, callDayBefore, putDayBefore].filter(v => v != null);
    if (!vals.length) return '<div class="sub">आज का NSE Call/Put OI डेटा उपलब्ध नहीं; असली कैंडल नहीं बनाई जा सकती।</div>';
    const maxAbs = Math.max(1, ...vals.map(v => Math.abs(v)));
    const formatOiDate = value => {
      if (!value || value.length !== 10) return "—";
      const parts = value.split("-");
      return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : "—";
    };
    const dateYesterday = po.changes && po.changes.prev_date ? po.changes.prev_date : null;
    const dateDayBefore = po.two_days_ago_date || null;
    const dateTodayLabel = formatOiDate(po.date);
    const dateYesterdayLabel = formatOiDate(dateYesterday);
    const dateDayBeforeLabel = formatOiDate(dateDayBefore);
    const dayBox = (title, callV, putV, missingDay = false, historicalDate = null) => {
      const oneBar = (label, v, color) => {
        const h = v == null ? 0 : Math.max(3, Math.round(Math.abs(v) / maxAbs * 36));
        const bar = v == null ? "" : `<div style="width:14px;height:${h}px;background:${color};border:1px solid ${color};border-radius:2px"></div>`;
        return `<div style="flex:1;min-width:0;text-align:center;color:${color};font-size:10px;font-weight:700"><div>${label}</div><div style="height:16px;font-size:9px;overflow:hidden">${v == null ? "—" : signedNum(v)}</div><div style="height:40px;display:flex;align-items:flex-end;justify-content:center;padding-bottom:1px">${v != null && v >= 0 ? bar : ""}</div><div style="height:1px;background:#aab2c5"></div><div style="height:40px;display:flex;align-items:flex-start;justify-content:center;padding-top:1px">${v != null && v < 0 ? bar : ""}</div></div>`;
      };
      const canOpenHistory = Boolean(historicalDate && cfg.call && cfg.keys.length === 1);
      const historyAttrs = canOpenHistory
        ? ' role="button" tabindex="0" aria-label="इस प्रतिभागी की पुरानी तारीख का नतीजा देखें" onclick="openFoHistoricalStatus(&quot;' + esc(historicalDate) + '&quot;, &quot;' + esc(cfg.keys[0]) + '&quot;)"'
        : "";
      return `<div${historyAttrs} style="flex:1;min-width:0;border:1px solid #303751;border-radius:7px;padding:6px 4px;background:#111729;text-align:center;${canOpenHistory ? "cursor:pointer;" : ""}"><div style="font-size:11px;font-weight:700;color:#cfd4e6;margin-bottom:5px">${title}</div><div style="display:flex;gap:2px">${oneBar("CALL",callV,"#2ecc71")}${oneBar("PUT",putV,"#e74c3c")}</div></div>`;
    };
    return `<div style="margin:12px 0 8px;padding:8px;background:#151b30;border-radius:10px"><div style="font-size:12px;font-weight:700;color:#cfd4e6;margin-bottom:7px">NET OI · ZERO LINE (केंद्र से)</div><div style="display:flex;flex-direction:row;gap:5px;align-items:stretch">${dayBox(dateDayBeforeLabel,callDayBefore,putDayBefore,callDayBefore == null && putDayBefore == null,dateDayBefore)}${dayBox(dateYesterdayLabel,callPrev,putPrev,callPrev == null && putPrev == null,dateYesterday)}${dayBox(dateTodayLabel,callToday,putToday,callToday == null && putToday == null)}</div><div class="sub" style="margin-top:7px">हर दिन का छोटा बॉक्स · CALL हरा, PUT लाल · शून्य रेखा के ऊपर/नीचे वास्तविक Net Long − Short। परसों की कैंडल तभी बनेगी जब उसका असली डेटा उपलब्ध हो।</div></div>`;
  };
  const dashTxt = '<div class="sub">डेटा नहीं मिला</div>';
  const prevDate = chg && po.changes.prev_date ? po.changes.prev_date : null;
  const headerBox = (netTag, netGood) => `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
      <div style="font-weight:700;color:#cfd4e6;font-size:14px">${cfg.title}</div>${netTag ? badge(netTag, netGood) : ""}</div>
    <div class="sub" style="margin:4px 0 8px">${prevDate ? "बदलाव: " + esc(prevDate) + " से आज तक · " : ""}NSE, कल का डेटा</div>`;
  const niftyLine = nifty.price != null
    ? `<div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-top:1px solid #252b45;margin-top:6px">
         <div><span style="display:inline-block;width:14px;height:3px;background:#c77dff;margin-right:8px;vertical-align:middle"></span>Nifty</div>
         <div><b>${Number(nifty.price).toLocaleString("en-IN")}</b> <span class="${(nifty.change_pct || 0) >= 0 ? "pos" : "neg"}">(${nifty.change_pct > 0 ? "+" : ""}${nifty.change_pct}%)</span></div></div>`
    : "";
  const wrap = (inner) => `<div class="box" style="margin-top:10px">${inner}${niftyLine}
    <div class="sub" style="margin-top:8px">यह NSE का दिन का अंतर है, लाइव नहीं। Chart सहित पूरा ब्यौरा यहाँ नहीं है।</div></div>`;

  if (cfg.call) {
    const cLong = foSumChg(chg, cfg.keys, "index_call_long"), cShort = foSumChg(chg, cfg.keys, "index_call_short");
    const pLong = foSumChg(chg, cfg.keys, "index_put_long"), pShort = foSumChg(chg, cfg.keys, "index_put_short");
    const callNet = (cLong == null || cShort == null) ? null : cLong - cShort;
    const putNet = (pLong == null || pShort == null) ? null : pLong - pShort;
    // Show daily net OI change for every participant. Do not plot cumulative OI
    // totals as if they were today's change; previous-day daily change is not stored.
    const callToday = callNet;
    const putToday = putNet;
    const historyYesterday = getFoHistoricalDailyNet(prevDate, cfg.keys[0]);
    const historyDayBefore = getFoHistoricalDailyNet(po.two_days_ago_date || null, cfg.keys[0]);
    const callPrev = historyYesterday ? historyYesterday.callNet : null;
    const putPrev = historyYesterday ? historyYesterday.putNet : null;
    const callDayBefore = historyDayBefore ? historyDayBefore.callNet : null;
    const putDayBefore = historyDayBefore ? historyDayBefore.putNet : null;
    const callBull = callNet == null ? null : callNet >= 0;
    const putBull = putNet == null ? null : putNet < 0;
    let netTag = "", netGood = true;
    if (callBull != null && putBull != null) {
      if (callBull && putBull) { netTag = "NET BULLISH"; netGood = true; }
      else if (!callBull && !putBull) { netTag = "NET BEARISH"; netGood = false; }
      else { netTag = "NEUTRAL"; netGood = true; }
    }
    const valCls = (v, good) => v == null ? "" : (good ? "pos" : "neg");
    let retailTitleTag = "";
    let retailTitleGood = true;
    if (foSel === "retail") {
      // Retail direction must come from the daily OI change, not old cumulative OI totals.
      if (callNet == null || putNet == null) {
        retailTitleTag = "DATA UNAVAILABLE";
        retailTitleGood = false;
      } else {
        const callBull = callNet >= 0;
        const putBull = putNet < 0;
        retailTitleTag = callBull && putBull ? "BULLISH"
          : (!callBull && !putBull ? "BEARISH" : "NEUTRAL");
        retailTitleGood = retailTitleTag !== "BEARISH";
      }
    }
    const sepRow = `<div style="border-top:1px solid #252b45;margin:8px 0"></div>`;
    box.innerHTML = wrap(
      headerBox(foSel === "retail" ? retailTitleTag : netTag, foSel === "retail" ? retailTitleGood : netGood) +
      candlePair(callToday, putToday, callPrev, putPrev, callDayBefore, putDayBefore) +
      `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0">
         <div><span style="display:inline-block;width:12px;height:12px;border-radius:3px;background:#2ecc71;margin-right:8px"></span>Call Change</div>
         <div style="display:flex;align-items:center;gap:8px"><b class="${valCls(callNet, callBull)}">${fmtLakh(callNet)}</b>${callBull == null ? "" : badge(callBull ? "BULLISH" : "BEARISH", callBull)}</div></div>` +
      `<div style="background:#2a2f47;border-radius:8px;padding:8px 10px;display:flex;justify-content:space-between;font-size:12px;color:#cfd4e6">
         <span>Long OI Chg <b>${fmtLakh(cLong)}</b></span><span>Short OI Chg <b>${fmtLakh(cShort)}</b></span></div>` +
      sepRow +
      `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0">
         <div><span style="display:inline-block;width:12px;height:12px;border-radius:3px;background:#e74c3c;margin-right:8px"></span>Put Change</div>
         <div style="display:flex;align-items:center;gap:8px"><b class="${valCls(putNet, putBull)}">${fmtLakh(putNet)}</b>${putBull == null ? "" : badge(putBull ? "BULLISH" : "BEARISH", putBull)}</div></div>` +
      `<div style="background:#2a2f47;border-radius:8px;padding:8px 10px;display:flex;justify-content:space-between;font-size:12px;color:#cfd4e6">
         <span>Put Long OI Chg <b>${fmtLakh(pLong)}</b></span><span>Put Short OI Chg <b>${fmtLakh(pShort)}</b></span></div>` +
      (foSel === "retail" ? '<div id="clientFuturesValidationPanel"></div>' : '')
    );
    return;
  }
  const fLong = foSumChg(chg, cfg.keys, "future_index_long"), fShort = foSumChg(chg, cfg.keys, "future_index_short");
  const net = (fLong == null || fShort == null) ? null : fLong - fShort;
  const bull = net == null ? null : net >= 0;
  box.innerHTML = wrap(
    headerBox(bull == null ? "" : (bull ? "NET LONG" : "NET SHORT"), bull !== false) +
    `<div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0">
       <div><span style="display:inline-block;width:12px;height:12px;border-radius:3px;background:#4fc3f7;margin-right:8px"></span>Futures Net Change</div>
       <div style="display:flex;align-items:center;gap:8px"><b class="${bull == null ? "" : (bull ? "pos" : "neg")}">${fmtLakh(net)}</b>${bull == null ? "" : badge(bull ? "LONG" : "SHORT", bull)}</div></div>` +
    `<div style="background:#2a2f47;border-radius:8px;padding:8px 10px;display:flex;justify-content:space-between;font-size:12px;color:#cfd4e6">
       <span>Long Chg <b>${fmtLakh(fLong)}</b></span><span>Short Chg <b>${fmtLakh(fShort)}</b></span></div>`
  );
}

function pickFo(k) {
  foSel = (foSel === k) ? null : k;
  renderFoDetail();
  renderFoPanel(foLast.po, foLast.inst);
  if (foSel) {
    requestAnimationFrame(() => {
      const detail = document.getElementById("foDetail");
      if (detail) detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }
}


let clientFuturesValidationPromise = null;
function fmtValidationDate(value) {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return "—";
  const [y,m,d] = value.split("-");
  return d + "/" + m + "/" + y;
}
function renderClientFuturesValidation(report) {
  const box = document.getElementById("clientFuturesValidationPanel");
  if (!box) return;
  const nifty = report && report.indices && report.indices.NIFTY;
  const seven = nifty && nifty.client_futures_recent_7_session_check;
  const fourteen = nifty && nifty.client_futures_new_14_session_check;
  if (!seven || !fourteen) {
    box.innerHTML = '<div class="sub">CLIENT Futures का नया validation report अभी उपलब्ध नहीं है।</div>';
    return;
  }
  const pct = value => value == null ? "—" : Number(value).toFixed(1) + "%";
  const progress = item => Math.min(item.sample_sessions || 0, item.requested_sessions || 0);
  const indexRows = ["NIFTY", "SENSEX", "BANKNIFTY"].map(name => {
    const check = report && report.indices && report.indices[name]
      ? report.indices[name].client_futures_new_14_session_check : null;
    if (!check) return '<tr><td>' + name + '</td><td colspan="4">रिपोर्ट उपलब्ध नहीं</td></tr>';
    const observations = check.observations || [];
    const bulls = observations.filter(row => row.predicted_direction === "BULLISH").length;
    const bears = observations.filter(row => row.predicted_direction === "BEARISH").length;
    return '<tr><td>' + name + '</td><td>' + (check.sample_sessions || 0) + '/14</td><td>' +
      bulls + ' / ' + bears + '</td><td>' + pct(check.directional_hit_rate_pct) +
      '</td><td>' + pct(check.contrarian_hit_rate_pct) + '</td></tr>';
  }).join("");
  const card = (label, item) => {
    const n = progress(item), total = item.requested_sessions;
    const rows = (item.observations || []).map(row =>
      '<tr><td>' + fmtValidationDate(row.signal_date) + '</td><td>' + fmtValidationDate(row.next_session) +
      '</td><td style="text-align:right">' + Number(row.score).toFixed(2) +
      '</td><td>' + row.predicted_direction + '</td><td>' + row.actual_direction +
      '</td><td style="color:' + (row.correct ? '#2ecc71' : '#e74c3c') + '">' + (row.correct ? 'सही' : 'गलत') +
      '</td></tr>').join("");
    return '<div style="border:1px solid #303751;border-radius:9px;padding:10px;margin-top:8px">' +
      '<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><b>' + label + '</b><b>' +
      n + '/' + total + ' नए सत्र</b></div>' +
      '<div style="height:6px;background:#252b45;border-radius:6px;margin:8px 0"><div style="height:6px;width:' +
      (total ? (n / total * 100) : 0) + '%;background:#36c9a0;border-radius:6px"></div></div>' +
      '<div class="sub">सीधा सही: ' + (item.directional_observation_count ? item.correct_signals + '/' + item.directional_observation_count + ' · ' + pct(item.directional_hit_rate_pct) : 'परिणाम प्रतीक्षित') +
      ' · उलटा सही: ' + (item.directional_observation_count ? item.contrarian_correct_signals + '/' + item.directional_observation_count + ' · ' + pct(item.contrarian_hit_rate_pct) : 'परिणाम प्रतीक्षित') + '</div>' +
      '<div class="sub">नए signal: ' + fmtValidationDate(item.first_signal_date) + ' से ' + fmtValidationDate(item.last_signal_date) +
      ' · आधार तारीख के बाद ही गिनती</div>' +
      (rows ? '<div style="overflow-x:auto;margin-top:8px"><table style="width:100%;border-collapse:collapse;font-size:11px;white-space:nowrap"><thead><tr><th>Signal</th><th>Next</th><th>Score</th><th>Futures</th><th>NIFTY</th><th>नतीजा</th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '') +
      '</div>';
  };
  box.innerHTML = '<div class="box" style="margin-top:12px"><div style="font-weight:800;color:#cfd4e6">🧪 CLIENT FUTURES · नए सत्रों का परीक्षण</div>' +
    '<div class="sub" style="margin-top:4px">NSE participant-wise market-wide Futures · आधार तारीख 12/11/2026 · अगले कारोबारी दिन के NIFTY Close-to-Close से तुलना</div>' +
    '<div class="sub" style="margin-top:8px"><b>तीनों इंडेक्स · 14 नए सत्र</b></div>' +
    '<div style="overflow-x:auto;margin-top:6px"><table style="width:100%;border-collapse:collapse;font-size:11px;white-space:nowrap"><thead><tr><th>Index</th><th>सत्र</th><th>Bull/Bear संकेत</th><th>सीधा सही</th><th>उलटा सही</th></tr></thead><tbody>' + indexRows + '</tbody></table></div>' +
    card('NIFTY · पहला चेक', seven) + card('NIFTY · दूसरा चेक', fourteen) +
    '<div class="sub" style="margin-top:8px">Auto-promotion नियम: तीनों indices में 14 नए परिणाम, कम-से-कम 4 bullish + 4 bearish signals, hit-rate ≥60% और 95% Wilson lower bound >50%। नियम पास होने पर Futures अपने आप provisional Final में जुड़ेगा; Published PDMP Main Score नहीं बदलेगा।</div>' +
    (report.client_futures_promotion ? '<div class="sub" style="margin-top:6px"><b>स्वचालित निर्णय: ' + (report.client_futures_promotion.status === 'promoted' ? 'PROMOTED · ' + report.client_futures_promotion.orientation.toUpperCase() : String(report.client_futures_promotion.status || 'जाँच जारी').toUpperCase()) + '</b><br>' + (report.client_futures_promotion.reason || '') + '</div>' : '') +
    '</div>';
}
async function loadClientFuturesValidation() {
  const box = document.getElementById("clientFuturesValidationPanel");
  if (!box) return;
  if (!clientFuturesValidationPromise) {
    clientFuturesValidationPromise = fetch("participant_oi_backtest_summary.json?t=" + Date.now(), { cache: "no-store" })
      .then(res => res.ok ? res.json() : null)
      .catch(() => null);
  }
  renderClientFuturesValidation(await clientFuturesValidationPromise);
}

function renderParticipantFuturesAnalysis(po) {
  const participants = po && po.participants;
  if (!po || !po.ok || !participants) {
    return '<div class="hl-meta">NSE participant-wise Index Futures डेटा उपलब्ध नहीं है।</div>';
  }

  // Existing NSE EOD history is a static JSON file; it does not trigger a new NSE/API request.
  if (!foParticipantHistory && !foParticipantHistoryPromise) {
    loadFoParticipantHistory().then(() => {
      if (foLast.po === po) renderFoPanel(foLast.po, foLast.inst);
    });
  }

  const records = foParticipantHistory && Array.isArray(foParticipantHistory.records)
    ? foParticipantHistory.records.filter(record => record && record.date && record.participants)
        .slice().sort((a, b) => a.date.localeCompare(b.date))
    : [];
  const currentIndex = records.findIndex(record => record.date === (po.date || ""));
  const keys = ["FII", "DII", "PRO", "CLIENT"];
  const labels = {
    FII: "विदेशी संस्थान",
    DII: "घरेलू संस्थान",
    PRO: "प्रोप्राइटरी ट्रेडर",
    CLIENT: "क्लाइंट"
  };
  const signed = value => value == null ? "—" : (value > 0 ? "+" : value < 0 ? "−" : "") + Math.abs(value).toLocaleString("en-IN");
  const dateShort = value => {
    if (!value) return "—";
    const parts = value.split("-");
    return parts.length === 3 ? parts[2] + " " + ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][Number(parts[1])-1] : value;
  };
  // आज + पिछले 15 कारोबारी सत्र: हर कॉलम में उस तारीख का actual Net Position.
  const columns = Array.from({ length: 16 }, (_, offset) => {
    const index = currentIndex - offset;
    const current = index >= 0 ? records[index] : null;
    return {
      date: current ? current.date : null,
      index,
      label: offset === 0 ? "आज" : "−" + offset,
      current
    };
  });
  const netFor = (column, key) => {
    const row = column.current && column.current.participants && column.current.participants[key];
    if (!row) return null;
    const longValue = Number(row.future_index_long);
    const shortValue = Number(row.future_index_short);
    if (!Number.isFinite(longValue) || !Number.isFinite(shortValue)) return null;
    const net = longValue - shortValue;
    return Number.isFinite(net) ? net : null;
  };
  // Build a running total from the oldest visible session to today.
  // Daily delta is the change in Net Position versus the immediately previous NSE session.
  const rows = keys.map(key => {
    const runningByDate = new Map();
    const oldestFirst = columns.slice().reverse();
    let runningTotal = null;
    oldestFirst.forEach((column, position) => {
      const net = netFor(column, key);
      const recordIndex = column.index;
      const previousColumn = recordIndex > 0 ? { current: records[recordIndex - 1] } : null;
      const previousNet = previousColumn ? netFor(previousColumn, key) : null;
      const dailyDelta = net != null && previousNet != null ? net - previousNet : null;
      if (position === 0) runningTotal = net;
      else if (runningTotal != null && dailyDelta != null) runningTotal += dailyDelta;
      else runningTotal = null;
      if (runningTotal != null && net != null && Math.abs(runningTotal - net) > 0.5) runningTotal = null;
      runningByDate.set(column.date, { dailyDelta, total: runningTotal });
    });
    const cells = columns.map(column => {
      const values = column.date ? runningByDate.get(column.date) : null;
      const delta = values ? values.dailyDelta : null;
      const total = values ? values.total : null;
      const tone = total == null ? "neutral" : total > 0 ? "bull" : total < 0 ? "bear" : "neutral";
      const color = tone === "bull" ? "#35c98a" : tone === "bear" ? "#ff7885" : "#d7b64b";
      const deltaColor = delta == null || delta === 0 ? "#91a4bc" : delta > 0 ? "#35c98a" : "#ff7885";
      const arrow = delta == null || delta === 0 ? "•" : delta > 0 ? "↑" : "↓";
      const title = column.date ? column.date + " · दैनिक Net बदलाव " + signed(delta) + " · संचयी Net " + signed(total) : "इस तारीख का NSE इतिहास उपलब्ध नहीं";
      return '<td title="' + esc(title) + '" style="min-width:78px;padding:5px 4px;text-align:center;border-bottom:1px solid #203653;white-space:nowrap">' +
        '<div style="font-size:9px;font-weight:800;color:' + deltaColor + '">' + arrow + ' ' + signed(delta) + '</div>' +
        '<div style="font-size:12px;font-weight:900;color:' + color + ';margin-top:3px">' + signed(total) + '</div></td>';
    }).join("");
    return '<tr><th scope="row" style="position:sticky;left:0;z-index:1;background:#101d34;text-align:left;padding:6px 7px;border-bottom:1px solid #203653;min-width:66px">' +
      '<div style="font-size:12px;font-weight:900;color:#e8f5ff">' + key + '</div><div style="font-size:9px;color:#8fa8c5;font-weight:400">' + labels[key] + '</div></th>' + cells + '</tr>';
  }).join("");
  const headings = columns.map(column =>
    '<th style="min-width:78px;padding:5px 4px;text-align:center;background:#142541;color:#a9c8e8;font-size:9px;border-bottom:1px solid #29415f;white-space:nowrap">' +
    '<div style="font-weight:800">' + column.label + '</div><div style="font-weight:500;margin-top:2px">' + dateShort(column.date) + '</div></th>'
  ).join("");
  const rangeLabel = currentIndex >= 0
    ? dateShort(records[Math.max(0, currentIndex - 15)].date) + " से " + dateShort(records[currentIndex].date)
    : "इतिहास में आज की तारीख का रिकॉर्ड नहीं मिला";
  return '<div style="margin-top:10px">' +
    '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:5px">' +
    '<div><div style="font-size:12px;font-weight:900;color:#dceeff;letter-spacing:.3px">CLIENT FUTURES · PARTICIPANT OI TRACKER</div>' +
    '<div class="sub" style="font-size:10px;margin-top:2px">NSE Index Futures · आज + पिछले 15 कारोबारी सत्र</div></div>' +
    '<span style="font-size:9px;color:#65d9ff;font-weight:800;letter-spacing:.4px">NSE DATA</span></div>' +
    '<div style="font-size:9px;color:#9db4d0;margin:4px 0 6px">ऊपर दैनिक बदलाव (Δ) · नीचे लगातार जुड़ा कुल Net Position · ' + esc(rangeLabel) + '</div>' +
    '<div style="overflow-x:auto;max-width:100%;-webkit-overflow-scrolling:touch">' +
    '<table style="border-collapse:collapse;width:max-content;min-width:100%;font-size:10px"><thead><tr>' +
    '<th style="position:sticky;left:0;z-index:2;background:#142541;text-align:left;padding:5px 7px;min-width:66px;color:#a9c8e8;border-bottom:1px solid #29415f">GROUP</th>' + headings +
    '</tr></thead><tbody>' + rows + '</tbody></table></div>' +
    '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:6px;font-size:9px;color:#9db4d0">' +
    '<span style="color:#35c98a;font-weight:800">↑ बदलाव बढ़ा / NET LONG</span><span style="color:#ff7885;font-weight:800">↓ बदलाव घटा / NET SHORT</span>' +
    '</div><div style="font-size:9px;line-height:1.45;color:#8fa8c5;margin-top:5px">संचयी कुल सबसे पुरानी दिखाई गई तारीख के Net Position से शुरू होकर हर सत्र के दैनिक बदलाव को जोड़ता है। दैनिक बदलाव = आज का Net − पिछले सत्र का Net। इतिहास अधूरा या गणना मेल न खाने पर कुल नहीं दिखाया जाएगा। यह participant positioning है, बाजार की पक्की दिशा नहीं।</div>' +
    '</div>';
}

function renderFoPanel(po, instData) {
  foLast = { po: po || null, inst: instData || null };
  const box = document.getElementById("foPanel");
  if (!po || !po.ok || !po.participants) {
    box.innerHTML = '<div class="sub">NSE participant डेटा: डेटा नहीं मिला</div>';
    return;
  }
  const P = po.participants;
  const chg = (po.changes && po.changes.ok && po.changes.by_group) || {};
  const g = (k, f) => (P[k] && P[k][f] != null) ? P[k][f] : null;
  const sum = (keys, f) => {
    const vals = keys.map(k => g(k, f)).filter(v => v != null);
    return vals.length ? vals.reduce((a, b) => a + b, 0) : null;
  };
  const dash = "डेटा नहीं मिला";
  const signedNum = v => v == null ? dash : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toLocaleString("en-IN");
  const fiiCallL = g("FII", "index_call_long"), fiiCallS = g("FII", "index_call_short");
  const fiiPutL = g("FII", "index_put_long"), fiiPutS = g("FII", "index_put_short");
  const proCallL = g("PRO", "index_call_long"), proCallS = g("PRO", "index_call_short");
  const proPutL = g("PRO", "index_put_long"), proPutS = g("PRO", "index_put_short");
  const fiiNet = g("FII", "future_index_net");
  const proNet = g("PRO", "future_index_net");
  const retCallL = g("CLIENT", "index_call_long"), retCallS = g("CLIENT", "index_call_short");
  const retPutL = g("CLIENT", "index_put_long"), retPutS = g("CLIENT", "index_put_short");
  const inst = ["FII", "DII"];
  const instL = sum(inst, "future_index_long"), instS = sum(inst, "future_index_short");
  const instNet = sum(inst, "future_index_net");
  const pct = (l, s) => {
    if (l == null || s == null) return null;
    const t = l + s;
    return t > 0 ? Math.round((l / t) * 1000) / 10 : null;
  };
  const bar = (v, color) => v == null
    ? `<div class="sub">${dash}</div>`
    : `<div style="display:flex;align-items:center;gap:8px;margin:6px 0"><div style="flex:1;height:8px;border-radius:4px;background:#2a2f47;overflow:hidden"><div style="width:${v}%;height:100%;background:${color}"></div></div><b style="min-width:52px;text-align:right">${v}%</b></div>`;
  const line = (label, body) => `<div style="padding:8px 0;border-top:1px solid #252b45"><div style="font-size:12px;color:#aab">${label}</div>${body}</div>`;
  const netTxt = (v) => v == null ? dash : (v >= 0 ? "Long" : "Short");
  const netCls = (v) => v == null ? "" : (v >= 0 ? "pos" : "neg");
  const card = (k, title, body) => `<div onclick="pickFo('${k}')" style="cursor:pointer;background:${foSel === k ? "#20324a" : "#1e2540"};border:${foSel === k ? "2px solid #4fc3f7" : "2px solid transparent"};border-radius:10px;padding:12px">
    <div style="font-size:12px;letter-spacing:.5px;color:#cfd4e6;font-weight:700;margin-bottom:6px">${title} <span style="color:#4fc3f7;font-weight:400">▸ विवरण</span></div>${body}</div>`;
  // Compact outer cards: show daily Call/Put OI net-change percentages and
  // Futures build-up direction. Keep the existing card layout unchanged.
  const participantOptionBody = (key, callL, callS, putL, putS) => {
    const callLongChg = foSumChg(chg, [key], "index_call_long");
    const callShortChg = foSumChg(chg, [key], "index_call_short");
    const putLongChg = foSumChg(chg, [key], "index_put_long");
    const putShortChg = foSumChg(chg, [key], "index_put_short");
    const futureLongChg = foSumChg(chg, [key], "future_index_long");
    const futureShortChg = foSumChg(chg, [key], "future_index_short");
    const callNetChg = callLongChg == null || callShortChg == null ? null : callLongChg - callShortChg;
    const putNetChg = putLongChg == null || putShortChg == null ? null : putLongChg - putShortChg;
    const futureNetChg = futureLongChg == null || futureShortChg == null ? null : futureLongChg - futureShortChg;
    const changePct = (netChange, longOi, shortOi, longChange, shortChange) => {
      if (netChange == null || longOi == null || shortOi == null || longChange == null || shortChange == null) return null;
      const priorTotalOi = (longOi + shortOi) - (longChange + shortChange);
      return priorTotalOi > 0 ? Math.round((netChange / priorTotalOi) * 10000) / 100 : null;
    };
    const callPct = changePct(callNetChg, callL, callS, callLongChg, callShortChg);
    const putPct = changePct(putNetChg, putL, putS, putLongChg, putShortChg);
    const pctTxt = v => v == null ? dash : (v > 0 ? "+" : "") + v.toFixed(2) + "%";
    const buildup = futureNetChg == null ? "डेटा नहीं मिला" : futureNetChg >= 0 ? "LONG" : "SHORT";
    const buildupCls = futureNetChg == null ? "zero" : futureNetChg >= 0 ? "pos" : "neg";
    const oiRow = (label, value, netChange) => line(label, `<div style="display:flex;align-items:center;justify-content:flex-end;gap:7px;min-height:24px"><svg aria-hidden="true" viewBox="0 0 48 20" width="48" height="20" style="flex:0 0 48px"><rect x="1" y="2" width="46" height="16" rx="1" fill="${netChange == null ? "#778099" : netChange >= 0 ? "#25c99a" : "#ff6678"}"/></svg><b class="sub ${netChange == null ? "" : netChange >= 0 ? "pos" : "neg"}" style="white-space:nowrap">${pctTxt(value)}</b></div>`);
    return oiRow("Call OI ·", callPct, callNetChg) +
      oiRow("Put OI ·", putPct, putNetChg) +
      `<div class="ev" style="margin-top:6px"><div>Build-up</div><div class="${buildupCls}"><b>${buildup}</b></div></div>`;
  };
  const fiiBody = participantOptionBody("FII", fiiCallL, fiiCallS, fiiPutL, fiiPutS);
  const proBody = participantOptionBody("PRO", proCallL, proCallS, proPutL, proPutS);
  // Retail daily net OI change is sourced from NSE Participant-wise OI changes.
  // This is OI change (Long change - Short change), not actual traded buy/sell volume.
  const clientCallLongChg = foSumChg((po.changes && po.changes.ok && po.changes.by_group) || {}, ["CLIENT"], "index_call_long");
  const clientCallShortChg = foSumChg((po.changes && po.changes.ok && po.changes.by_group) || {}, ["CLIENT"], "index_call_short");
  const clientPutLongChg = foSumChg((po.changes && po.changes.ok && po.changes.by_group) || {}, ["CLIENT"], "index_put_long");
  const clientPutShortChg = foSumChg((po.changes && po.changes.ok && po.changes.by_group) || {}, ["CLIENT"], "index_put_short");
  const clientCallNetChg = clientCallLongChg == null || clientCallShortChg == null ? null : clientCallLongChg - clientCallShortChg;
  const clientPutNetChg = clientPutLongChg == null || clientPutShortChg == null ? null : clientPutLongChg - clientPutShortChg;
  const ceBuildupPct = pct(retCallL, retCallS);
  const peBuildupPct = pct(retPutL, retPutS);
  const clientSkew = ceBuildupPct == null || peBuildupPct == null
    ? null
    : (peBuildupPct >= ceBuildupPct ? "BULLISH" : "BEARISH");
  const retailBody =
    line("CE Buildup %", bar(ceBuildupPct, "#2ecc71")) +
    line("PE Buildup %", bar(peBuildupPct, "#e74c3c")) +
    `<div class="ev" style="margin-top:6px"><div>Net <b class="${clientSkew == null ? "zero" : clientSkew === "BULLISH" ? "pos" : "neg"}">${clientSkew == null ? "डेटा नहीं मिला" : clientSkew === "BULLISH" ? "Long" : "Short"}</b></div><div class="${clientSkew == null ? "zero" : clientSkew === "BULLISH" ? "pos" : "neg"}"><b>${clientSkew || dash}</b></div></div>`;
  const instPct = pct(instL, instS);
  const instBody =
    line("Long", bar(instPct, "#2ecc71")) +
    line("Short", bar(instPct == null ? null : Math.round((100 - instPct) * 10) / 10, "#e74c3c")) +
    `<div class="ev" style="margin-top:6px"><div>Net</div><div class="${netCls(instNet)}"><b>${netTxt(instNet)}</b></div></div>`;
  box.innerHTML = `
    <div class="sub" style="margin-bottom:8px">स्रोत: ${esc(po.source || "NSE")} · तारीख ${esc(po.date || "—")} · कल का (EOD) डेटा, लाइव नहीं</div>
    <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px">
      ${card("fii", "INSIDER OPTIONS (FII)", fiiBody)}
      ${card("pro", "INSIDER OPTIONS (PRO)", proBody)}
      ${card("retail", "RETAIL BUILDUP (CLIENT)", retailBody)}
      ${card("inst", "F&amp;O INSTITUTIONAL (FII + DII)", instBody)}
    </div>
    ${renderParticipantFuturesAnalysis(po)}
    <div id="foDetail"></div>
    <div class="sub" style="margin-top:8px">PCR / OI बदलाव: ${dash} (option chain का स्रोत नहीं जुड़ा)</div>`;
  renderFoDetail();
  if (foSel === "retail") {
    clientFuturesValidationPromise = null;
    loadClientFuturesValidation();
  }
}

const CHART_SYMBOLS = {
  NIFTY: "NSE:NIFTY", SENSEX: "BSE:SENSEX", BANKNIFTY: "NSE:BANKNIFTY",
  GOLD: "MCX:GOLD1!", SILVER: "MCX:SILVER1!", CRUDEOIL: "TVC:USOIL",
  BITCOIN: "BINANCE:BTCUSDT", NASDAQ: "NASDAQ:IXIC", DJI: "TVC:DJI", USDINR: "FX_IDC:USDINR"
};

function openChart(name) {
  const sym = CHART_SYMBOLS[name] || ("NSE:" + name);
  window.open("https://www.tradingview.com/chart/?symbol=" + encodeURIComponent(sym), "_blank", "noopener");
}

let fpiSectorCache = null;
let fpiSectorFetchedAt = 0;
let fpiStockMapCache = null;

function renderStockFpiTags(dashboardData, payload, sectorMap) {
  document.querySelectorAll(".fpi-stock-tag").forEach(node => node.remove());
  if (!dashboardData || !payload || !sectorMap || !sectorMap.stocks) return;
  const observedAt = Date.parse(dashboardData.updated || "");
  const latest = Array.isArray(payload.history) ? payload.history[0] : null;
  const latestDate = Date.parse((latest && latest.end_date || "") + "T00:00:00Z");
  const mapDate = Date.parse((sectorMap.verified_on || "") + "T00:00:00Z");
  const now = Date.now();
  if (!Number.isFinite(observedAt) || now - observedAt > 48 * 3600000 || observedAt > now + 3600000) return;
  if (!Number.isFinite(latestDate) || now - latestDate > 45 * 86400000 || latestDate > now + 86400000) return;
  if (!Number.isFinite(mapDate) || now - mapDate > 180 * 86400000 || mapDate > now + 86400000) return;

  const flows = new Map((latest.sectors || []).map(item => [item.name, Number(item.net_equity_cr)]));
  const instruments = dashboardData.instruments || {};
  for (const [symbol, mapping] of Object.entries(sectorMap.stocks)) {
    const instrument = instruments[symbol];
    if (!instrument || !mapping || !mapping.sector) continue;
    const flow = flows.get(mapping.sector);
    if (!Number.isFinite(flow) || Math.abs(flow) < 50) continue;
    const recent = (Array.isArray(instrument.headlines) ? instrument.headlines : []).filter(item =>
      item && item.age_h != null && item.score != null
      && Number.isFinite(Number(item.age_h)) && Number(item.age_h) >= 0 && Number(item.age_h) <= 48
      && Number.isFinite(Number(item.score))
    );
    const directional = recent.filter(item => Number(item.score) !== 0);
    if (directional.length < 2) continue;
    const newsScore = recent.reduce((sum, item) => sum + Number(item.score), 0);
    const newsDirection = newsScore >= 2 ? "bullish" : newsScore <= -2 ? "bearish" : null;
    if (!newsDirection) continue;
    const fpiDirection = flow > 0 ? "bullish" : "bearish";
    const aligned = newsDirection === fpiDirection;
    const label = aligned ? "हवा साथ" : "हवा उल्टी";
    const cardNode = Array.from(document.querySelectorAll(".card[data-asset-name]"))
      .find(node => node.dataset.assetName === symbol);
    const nameNode = cardNode && cardNode.querySelector(".name");
    if (!nameNode) continue;

    const detail = document.createElement("details");
    detail.className = "fpi-stock-tag";
    const summary = document.createElement("summary");
    summary.textContent = label + " 👁️";
    summary.title = "खोलकर खबरों और FPI सेक्टर प्रवाह का अलग-अलग संदर्भ देखें";
    const body = document.createElement("div");
    body.className = "fpi-stock-tag-body";
    const newsLine = document.createElement("div");
    newsLine.textContent = "खबरों का रुख: " + (newsDirection === "bullish" ? "बुलिश" : "बेयरिश");
    const flowLine = document.createElement("div");
    flowLine.textContent = "FPI सेक्टर प्रवाह: " + (flow > 0 ? "+" : "−") +
      "₹" + Math.abs(flow).toLocaleString("en-IN", {maximumFractionDigits:0}) +
      " करोड़ · " + (flow > 0 ? "खरीदारी" : "बिकवाली");
    const periodLine = document.createElement("small");
    periodLine.textContent = "अवधि: " + String(latest.label || latest.end_date || "—");
    const explanation = document.createElement("p");
    explanation.textContent = aligned
      ? "खबरों और सेक्टर प्रवाह की दिशा एक जैसी है। यह संदर्भ है, अपने-आप में खरीदने का संकेत नहीं।"
      : "खबरों का रुख और सेक्टर में विदेशी निवेशकों का पैसा विपरीत दिशा में है। यह विरोधाभास है, अपने-आप में बेचने का संकेत नहीं।";
    body.append(newsLine, flowLine, periodLine, explanation);
    detail.append(summary, body);
    detail.setAttribute("aria-label", symbol + " · " + label + " · " + newsLine.textContent + " · " + flowLine.textContent);
    nameNode.insertAdjacentElement("afterend", detail);
  }
}

function renderFpiSectorTilt(payload) {
  const box = document.getElementById("fpi-sector-tilt");
  if (!box) return;
  const history = payload && Array.isArray(payload.history) ? payload.history : [];
  const latest = history[0];
  if (!latest || !Array.isArray(latest.sectors) || !latest.sectors.length) {
    box.innerHTML = '<div class="sub">NSDL का सत्यापित Equity सेक्टर डेटा अभी उपलब्ध नहीं। कोई अनुमानित आँकड़ा नहीं दिखाया गया।</div>';
    return;
  }
  const fmt = value => {
    const n = Number(value);
    if (!Number.isFinite(n)) return "—";
    return (n > 0 ? "+" : n < 0 ? "−" : "") + "₹" + Math.abs(n).toLocaleString("en-IN", {maximumFractionDigits: 0}) + " Cr";
  };
  const top = latest.sectors.filter(x => Number.isFinite(Number(x.net_equity_cr)));
  const buys = top.filter(x => Number(x.net_equity_cr) > 0).sort((a,b) => Number(b.net_equity_cr)-Number(a.net_equity_cr)).slice(0,3);
  const sells = top.filter(x => Number(x.net_equity_cr) < 0).sort((a,b) => Number(a.net_equity_cr)-Number(b.net_equity_cr)).slice(0,3);
  const row = (item, i) => '<div class="ev"><div>' + (i+1) + '. ' + esc(item.name) + '</div><button type="button" class="fpi-eye" data-fpi-sector-eye="' + esc(item.name) + '" aria-label="' + esc(item.name) + ' के स्टॉक देखें" title="इस सेक्टर के स्टॉक देखें">👁️</button><b class="' + (Number(item.net_equity_cr)>0 ? "pos" : "neg") + '">' + fmt(item.net_equity_cr) + '</b></div>';
  const previous = history[1];
  const prevMap = new Map((previous && Array.isArray(previous.sectors) ? previous.sectors : []).map(x => [x.name, Number(x.net_equity_cr)]));
  const reversals = previous ? top.map(x => {
    const before = prevMap.get(x.name), now = Number(x.net_equity_cr);
    return {name:x.name,before,now};
  }).filter(x => Number.isFinite(x.before) && ((x.before < 0 && x.now > 0) || (x.before > 0 && x.now < 0)))
    .sort((a,b) => Math.abs(b.now-b.before)-Math.abs(a.now-a.before)).slice(0,4) : [];
  const historyRows = top.slice().sort((a,b)=>a.name.localeCompare(b.name)).map(x => {
    const cells = history.map(period => {
      const found = (period.sectors || []).find(y => y.name === x.name);
      const n = found ? Number(found.net_equity_cr) : NaN;
      return '<td style="text-align:right;white-space:nowrap" class="' + (n>0 ? "pos" : n<0 ? "neg" : "zero") + '">' + fmt(n).replace("₹","") + '</td>';
    }).join("");
    return '<tr><td style="white-space:nowrap">' + esc(x.name) + '</td>' + cells + '</tr>';
  }).join("");
  const headings = history.map(p => '<th style="text-align:right;white-space:nowrap">' + esc(p.end_date.slice(5)) + '</th>').join("");
  box.innerHTML =
    '<div class="hl-title">इक्विटी · ' + esc(latest.label || latest.end_date) + '</div>' +
    '<div class="sub">NSDL · Equity net investment · ₹ करोड़ · रिपोर्ट अवधि समाप्त: ' + esc(latest.end_date) + '</div>' +
    '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin-top:9px">' +
      '<div class="hl"><b>सबसे ज़्यादा खरीदारी</b>' + (buys.length ? buys.map(row).join("") : '<div class="sub">इस अवधि में कोई शुद्ध खरीदारी वाला उद्योग सेक्टर नहीं।</div>') + '</div>' +
      '<div class="hl"><b>सबसे ज़्यादा बिकवाली</b>' + (sells.length ? sells.map(row).join("") : '<div class="sub">इस अवधि में कोई शुद्ध बिकवाली वाला उद्योग सेक्टर नहीं।</div>') + '</div>' +
    '</div>' +
    '<div class="hl" style="margin-top:9px"><b>पलटाव और पिछली चाल</b>' +
      (previous ? (reversals.length ? reversals.map(x => '<div class="ev"><div><b>' + esc(x.name) + '</b><div class="sub">' + fmt(x.before) + ' → ' + fmt(x.now) + '</div></div><b class="' + (x.now>0 ? "pos" : "neg") + '">' + (x.now>0 ? "खरीदारी" : "बिकवाली") + '</b></div>').join("") : '<div class="sub">पिछले पखवाड़े से इस अवधि में कोई स्पष्ट खरीद-बिक्री पलटाव नहीं।</div>') : '<div class="sub">पिछले पखवाड़े का डेटा अभी जमा हो रहा है।</div>') +
    '</div>' +
    '<div class="sub" style="margin-top:9px">पिछले ' + history.length + ' उपलब्ध पखवाड़ों का रुझान: हर सेक्टर की अपनी अलग चाल।</div>' +
    '<details style="margin-top:7px"><summary style="cursor:pointer;color:#4fc3f7;font-weight:800">सेक्टर की पूरी सूची और इतिहास खोलें</summary>' +
      '<div style="overflow-x:auto;margin-top:8px"><table style="width:100%;border-collapse:collapse;font-size:11px"><thead><tr><th style="text-align:left">सेक्टर</th>' + headings + '</tr></thead><tbody>' + historyRows + '</tbody></table></div>' +
      '<div class="sub" style="margin-top:7px">डेटा स्रोत: <a href="' + esc(payload.source_url || "https://pilot.fpi.nsdl.co.in/") + '" target="_blank" rel="noopener">NSDL की आधिकारिक रिपोर्ट</a> · ' + esc(payload.source || "") + '</div>' +
      '<div class="sub">' + esc(payload.note || "केवल Equity net investment; PDMP Final Score से अलग।") + '</div>' +
    '</details>';
}

async function loadFpiSectorTilt(dashboardData, force = false) {
  const now = Date.now();
  if (!force && fpiSectorCache && now - fpiSectorFetchedAt < 6 * 60 * 60 * 1000) {
    renderFpiSectorTilt(fpiSectorCache);
    if (fpiStockMapCache) renderStockFpiTags(dashboardData, fpiSectorCache, fpiStockMapCache);
    return;
  }
  try {
    const sectorResponse = await fetch("fpi-sector-data.json?t=" + now, {cache:"no-store"});
    if (!sectorResponse.ok) throw new Error("FPI data HTTP " + sectorResponse.status);
    const payload = await sectorResponse.json();
    fpiSectorCache = payload;
    fpiSectorFetchedAt = now;
    renderFpiSectorTilt(payload);
    try {
      const mapResponse = await fetch("fpi-stock-sector-map.json?t=" + now, {cache:"no-store"});
      if (!mapResponse.ok) throw new Error("sector map HTTP " + mapResponse.status);
      fpiStockMapCache = await mapResponse.json();
      renderStockFpiTags(dashboardData, payload, fpiStockMapCache);
    } catch (mapError) {
      fpiStockMapCache = null;
      document.querySelectorAll(".fpi-stock-tag").forEach(node => node.remove());
    }
  } catch (error) {
    if (fpiSectorCache) renderFpiSectorTilt(fpiSectorCache);
    if (fpiSectorCache && fpiStockMapCache) renderStockFpiTags(dashboardData, fpiSectorCache, fpiStockMapCache);
    else document.querySelectorAll(".fpi-stock-tag").forEach(node => node.remove());
    if (!fpiSectorCache) {
      const box = document.getElementById("fpi-sector-tilt");
      if (box) box.innerHTML = '<div class="sub">FPI सेक्टर संदर्भ अभी लोड नहीं हुआ। दैनिक PDMP डेटा और Final Score इससे प्रभावित नहीं हैं।</div>';
    }
  }
}

async function load() {
  if (loading) return;
  loading = true;
  try {
    const dashboardDataPromise = fetch("data.json?t=" + Date.now(), { cache: "no-store" }).then(res => {
      if (!res.ok) throw new Error("HTTP " + res.status);
      return res.json();
    });
    window.__TRINETRA_DASHBOARD_DATA_PROMISE__ = dashboardDataPromise;
    const data = await dashboardDataPromise;
    window.__TRINETRA_DASHBOARD_DATA__ = data;
    updateTradeGuard(data);

    // Crowd Mood, Trap Detector, and Trends panel use the PDMP-published
    // Google Trends reading from data.json. Termux snapshots do not override it.
    const crowdRenderData = { ...data, trends: { ...(data.trends || {}) } };

    const updatedEl = document.getElementById("last-updated");
    const updatedDate = new Date(data.updated);
    if (updatedEl && Number.isFinite(updatedDate.getTime())) {
      const parts = new Intl.DateTimeFormat("en-GB", {
        timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric",
        hour: "2-digit", minute: "2-digit", hour12: true
      }).formatToParts(updatedDate);
      const part = type => parts.find(p => p.type === type)?.value || "";
      const time = part("hour") + ":" + part("minute") + " " + part("dayPeriod").toUpperCase();
      updatedEl.textContent = part("day") + "-" + part("month") + "-" + part("year") + "/" + time;
    }

    // Render the dashboard as soon as the primary data.json is ready.
    // Historical sparkline data is non-critical and must not block first paint.
    const dashboardDataForHistory = data;
    renderRange(data.range);
    renderCrowd(crowdRenderData);
    if (typeof window.renderTrinetraCrowdGauge === "function") window.renderTrinetraCrowdGauge(crowdRenderData);
    renderTrapDetector(crowdRenderData);
    renderFlow(data.fii_dii);
    renderInstruments(data.instruments, data.participant_oi, data.updated, data.index_score_method);
    renderTrends(crowdRenderData.trends, crowdRenderData.crowd_mood);
    renderContrarian(data.contrarian);
    renderVerifiedAccuracy(data.verified_prediction_accuracy);
    renderDivergence(data.divergence, data.instruments);
    loadFpiSectorTilt(data);
    renderNews(data.market_news);
    renderSectorMap(data);
    renderNiftyPremiumRadar(data);
    const participantOiForFo = data.participant_oi ? {
      ...data.participant_oi,
      two_days_ago: data.participant_oi_two_days_ago || null
    } : null;
    renderFoPanel(participantOiForFo, data.instruments);

    // Load score history in the background, then refresh only the cards that
    // display sparklines. Do not delay the primary dashboard render.
    loadHistory().then(history => {
      scoreHistory = history;
      if (lastRenderedDashboardData === dashboardDataForHistory) {
        renderInstruments(data.instruments, data.participant_oi, data.updated, data.index_score_method);
      }
    });
    lastRenderedDashboardData = dashboardDataForHistory;
  } catch (err) {
    document.getElementById("status").textContent = "डेटा लोड नहीं हुआ: " + err.message;
    const guard = document.getElementById("trade-guard");
    if (guard) {
      guard.className = "block";
      guard.setAttribute("aria-label", "NO TRADE — डेटा लोड विफल");
      guard.innerHTML = '<div class="guard-title">⛔ NO TRADE — डेटा लोड विफल</div>पुराना डेटा देखकर ट्रेड न करें। पेज रीफ्रेश करें और डेटा स्रोत की जाँच करें।';
    }
  } finally {
    loading = false;
  }
}

load();
setInterval(load, REFRESH_MS);

// फ़ोन पर ऐप या टैब वापस खोलने पर तुरंत ताज़ा करें
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) load();
});
window.addEventListener("focus", load);
window.addEventListener("pageshow", load);