/* Static browser demo of Watch Scanner in mock mode. No server, no network.
 *
 * The mock watch data below is a copy of backend/scanner.py (_mock_scan) and
 * backend/comps.py (data/comps.json match), and the small pricing function is
 * a copy of backend/pricing.py with the default settings. The real app keeps
 * profit math in backend/pricing.py; this copy exists only so the demo page
 * can run with no server.
 */

const state = { currency: "INR", mode: "single" };

const SAMPLE_PHOTO_URL = "sample-watch.jpg";

// Default pricing settings (same as the real app defaults).
const FEE_PCT = 15; // MARKETPLACE_FEE_PCT + INTL_FEE_PCT
const FIXED_ORDER_FEE_USD = 0.40; // FIXED_ORDER_FEE_USD
const REPAIR_BUFFER_INR = 1500; // REPAIR_BUFFER_INR
const REPAIR_BUFFER_USD = 25; // REPAIR_BUFFER_USD
const USD_TO_INR = 92.57; // USD_TO_INR
const TARGET_MARGIN_PCT = 30; // TARGET_MARGIN_PCT

// Mock watch from backend/scanner.py (_mock_scan).
const MOCK_WATCH = {
  brand: "Ruhla (UMF)",
  model: "Chronograph (Cal. 24-35 Pin-Lever)",
  era: "1970s (East Germany / GDR)",
  confidence: "medium",
  working: { minUsd: 185, maxUsd: 235 },
  parts: { minUsd: 60, maxUsd: 100 },
  movementHint: "UMF Ruhla Cal. 24-35 unjeweled pin-lever chronograph",
  compsSource: "Saved sold comps: 2 listing(s), sold 2026-11-18 to 2026-12-02 (edit data/comps.json)",
  ebayQuery: "Ruhla Chronograph 1970s vintage GDR",
  redFlags: [
    "Unjeweled pin-lever movement (Cal. 24-35) is difficult and costly to service.",
    "Chrome-plated brass case commonly shows pitting on lugs and caseback edge.",
    "Chronograph pushers frequently stick or fail to reset hands cleanly to 12:00.",
  ],
  checklist: [
    "Movement running: watch ticks steadily for 30+ seconds without stopping.",
    "Chronograph pusher snap: top starts/stops cleanly; bottom resets to 12:00.",
    "Crown & winding: winds smoothly with no slipping mainspring or gritty stem.",
    "Dial & hands wear: check 'Ruhla' / 'Made in GDR' print for moisture or redial signs.",
    "Case & caseback: inspect chrome plating wear and verify caseback closes flush.",
  ],
  comps: [
    {
      title: "DEMO Ruhla Chronograph 1970s GDR — replace this row with a real sold listing",
      price_usd: 235.0,
      sold_date: "2026-12-02",
      source: "DEMO saved comp (replace in data/comps.json)",
    },
    {
      title: "DEMO Ruhla Chronograph 1970s GDR — replace this row with a real sold listing",
      price_usd: 185.0,
      sold_date: "2026-11-18",
      source: "DEMO saved comp (replace in data/comps.json)",
    },
  ],
  uncertaintyNote: "Demo fixture: inspect movement and pushers in person before buying.",
};

// Mock tray from backend/scanner.py (_mock_tray): the Ruhla above plus two more.
const TRAY_WATCHES = [
  MOCK_WATCH,
  {
    brand: "Seiko",
    model: "5 Automatic (Demo)",
    era: "1970s–1980s (Japan)",
    confidence: "medium",
    working: { minUsd: 70, maxUsd: 110 },
    parts: { minUsd: 25, maxUsd: 45 },
    movementHint: "Seiko 7S26 / 6309 automatic",
    compsSource: "DEMO DATA — mock tray item (verify live eBay sold comps)",
    ebayQuery: "Seiko 5 automatic vintage watch",
    redFlags: [
      "Demo tray item: check that the movement runs for 30+ seconds.",
      "Demo tray item: check crystal scratches and crown operation.",
    ],
    checklist: [
      "Movement running: watch ticks steadily for 30+ seconds.",
      "Crown & winding: winds smoothly with no slipping stem.",
      "Dial & hands wear: check print, moisture, and redial signs.",
    ],
    comps: [],
    uncertaintyNote: "Demo fixture: check day/date quickset and rotor noise.",
  },
  {
    brand: "Citizen",
    model: "Eagle 7 (Demo)",
    era: "1980s (Japan)",
    confidence: "low",
    working: { minUsd: 45, maxUsd: 80 },
    parts: { minUsd: 18, maxUsd: 35 },
    movementHint: "Citizen 8200 automatic",
    compsSource: "DEMO DATA — mock tray item (verify live eBay sold comps)",
    ebayQuery: "Citizen Eagle 7 vintage watch",
    redFlags: [
      "Demo tray item: check that the movement runs for 30+ seconds.",
      "Demo tray item: check crystal scratches and crown operation.",
    ],
    checklist: [
      "Movement running: watch ticks steadily for 30+ seconds.",
      "Crown & winding: winds smoothly with no slipping stem.",
      "Dial & hands wear: check print, moisture, and redial signs.",
    ],
    comps: [],
    uncertaintyNote: "Demo fixture: dial text is often faded on this model.",
  },
];

/* ===== Pricing copy (see backend/pricing.py for the source version) ===== */

function round2(value) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

function convertUsd(amountUsd, currency) {
  if (currency === "USD") return round2(amountUsd);
  return Math.round(amountUsd * USD_TO_INR);
}

function tieredFixedFeeUsd(saleUsd, configuredFeeUsd) {
  if (saleUsd <= 0 || configuredFeeUsd <= 0) return 0;
  if (saleUsd <= 10) return 0.30;
  return configuredFeeUsd;
}

function roundDown(amount, currency) {
  if (currency === "USD") {
    // Round to 6 decimals first so values like 76.35 do not floor to 76.34.
    const cents = Math.floor(Math.round(amount * 100 * 1e6) / 1e6);
    return Math.max(0, cents / 100);
  }
  return Math.max(0, Math.floor(Math.round(amount * 1e6) / 1e6));
}

function calculateResult(askingPrice, currency, watch = MOCK_WATCH) {
  const feePct = FEE_PCT;
  const feeRate = feePct / 100;
  const workingMin = convertUsd(watch.working.minUsd, currency);
  const workingMax = convertUsd(watch.working.maxUsd, currency);
  const partsMin = convertUsd(watch.parts.minUsd, currency);
  const partsMax = convertUsd(watch.parts.maxUsd, currency);
  const repairBuffer = currency === "INR" ? REPAIR_BUFFER_INR : REPAIR_BUFFER_USD;

  const workingFixedUsd = tieredFixedFeeUsd(watch.working.minUsd, FIXED_ORDER_FEE_USD);
  const partsFixedUsd = tieredFixedFeeUsd(watch.parts.minUsd, FIXED_ORDER_FEE_USD);
  const workingFixedLocal = convertUsd(workingFixedUsd, currency);
  const partsFixedLocal = convertUsd(partsFixedUsd, currency);

  const marketplaceFeeWorking = round2(workingMin * feeRate + workingFixedLocal);
  const marketplaceFeeParts = partsMin > 0 ? round2(partsMin * feeRate + partsFixedLocal) : 0;

  const netWorking = round2(workingMin - askingPrice - marketplaceFeeWorking - repairBuffer);
  const netParts = partsMin > 0 ? round2(partsMin - askingPrice - marketplaceFeeParts) : round2(-askingPrice);

  const targetMarginAmount = (workingMin * TARGET_MARGIN_PCT) / 100;
  const rawWalkAway = workingMin - marketplaceFeeWorking - repairBuffer - targetMarginAmount;
  const walkAwayPrice = roundDown(rawWalkAway, currency);

  let verdict;
  if (netWorking <= 0) verdict = "PASS";
  else if (netParts >= 0 && watch.confidence !== "low") verdict = "BUY";
  else verdict = "CHECK_FIRST";

  return {
    currency,
    askingPrice,
    resaleWorkingMin: workingMin,
    resaleWorkingMax: workingMax,
    resalePartsMin: partsMin,
    resalePartsMax: partsMax,
    marketplaceFeePct: feePct,
    fixedOrderFeeUsd: workingFixedUsd,
    marketplaceFeeAmount: marketplaceFeeWorking,
    marketplaceFeePartsAmount: marketplaceFeeParts,
    repairBuffer,
    estimatedNetProfitWorking: netWorking,
    estimatedNetProfitParts: netParts,
    targetMarginPct: TARGET_MARGIN_PCT,
    walkAwayPrice,
    verdict,
  };
}

/* ===== Page wiring ===== */

const $ = (id) => document.getElementById(id);

const scanForm = $("scanForm");
const dialInput = $("dialInput");
const dialPreview = $("dialPreview");
const dialPlaceholder = $("dialPlaceholder");
const useSampleBtn = $("useSampleBtn");
const askingPriceInput = $("askingPrice");
const currencyPrefix = $("currencyPrefix");
const scanBtn = $("scanBtn");
const scanSpinner = $("scanSpinner");
const scanBtnText = $("scanBtnText");
const formError = $("formError");
const resultCard = $("resultCard");
const trayCard = $("trayCard");
const traySummary = $("traySummary");
const trayList = $("trayList");

// Share text ends with this link, so a shared result brings people to the demo.
const DEMO_URL = "https://abhaii11.github.io/watch-scanner-mvp/demo/";
const copySummary = $("copySummary");
const copySummaryBtn = $("copySummaryBtn");
const shareResultBtn = $("shareResultBtn");
const copyStatus = $("copyStatus");
let copyTimer;

// Build the summary from the text on screen, so it uses the current currency.
function resultSummary() {
  return [
    $("watchTitle").textContent,
    `Ask: ${$("dealAsk").textContent}`,
    `Resale (working): ${$("workingRangeText").textContent}`,
    `Est. net profit (working): ${$("netProfitWorking").textContent}`,
    `Walk-away price: ${$("walkAwayPrice").textContent}`,
    `Verdict: ${$("verdictBadge").textContent}`,
    `Sample numbers from the Watch Scanner browser demo: ${DEMO_URL}`,
  ].join("\n");
}

copySummaryBtn.addEventListener("click", async () => {
  clearTimeout(copyTimer);
  copyStatus.textContent = "";
  let message;
  try {
    await navigator.clipboard.writeText(resultSummary());
    message = "Copied";
  } catch {
    message = "Could not copy. Check clipboard access.";
  }
  copyStatus.textContent = message;
  copyTimer = setTimeout(() => { copyStatus.textContent = ""; }, 3000);
});

if (typeof navigator.share === "function") {
  shareResultBtn.classList.remove("hidden");
  shareResultBtn.addEventListener("click", async () => {
    try {
      await navigator.share({ title: $("watchTitle").textContent, text: resultSummary() });
    } catch {
      // The user closed the share sheet. Nothing to do.
    }
  });
}

function formatMoney(value, currency) {
  const symbol = currency === "USD" ? "$" : "₹";
  const rounded = currency === "USD"
    ? Number(value).toFixed(2)
    : Math.round(Number(value)).toLocaleString("en-IN");
  const abs = currency === "USD"
    ? Math.abs(Number(value)).toFixed(2)
    : Math.abs(Math.round(Number(value))).toLocaleString("en-IN");
  return value < 0 ? `-${symbol}${abs}` : `${symbol}${rounded}`;
}

function setCurrency(nextCurrency) {
  state.currency = nextCurrency;
  currencyPrefix.textContent = nextCurrency === "USD" ? "$" : "₹";
  askingPriceInput.placeholder = nextCurrency === "USD" ? "30" : "3000";
  document.querySelectorAll(".seg-btn[data-currency]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.currency === nextCurrency);
  });
}

document.querySelectorAll(".seg-btn[data-currency]").forEach((btn) => {
  btn.addEventListener("click", () => setCurrency(btn.dataset.currency));
});

function showPhoto(src) {
  dialPreview.src = src;
  dialPreview.classList.remove("hidden");
  dialPlaceholder.classList.add("hidden");
}

dialInput.addEventListener("change", () => {
  const file = dialInput.files && dialInput.files[0];
  if (!file) return;
  showPhoto(URL.createObjectURL(file));
});

useSampleBtn.addEventListener("click", () => {
  dialInput.value = "";
  showPhoto(SAMPLE_PHOTO_URL);
});

function renderResult(result, watch = MOCK_WATCH) {
  resultCard.classList.remove("hidden");
  copySummary.classList.remove("hidden");
  clearTimeout(copyTimer);
  copyStatus.textContent = "";

  $("watchTitle").textContent = `${watch.brand} — ${watch.model}`;
  $("watchEra").textContent = watch.era;
  $("movementHint").textContent = `Movement hint: ${watch.movementHint}`;

  const verdictBadge = $("verdictBadge");
  verdictBadge.textContent = result.verdict.replace("_", " ");
  verdictBadge.className = `verdict-badge verdict-${result.verdict}`;

  $("dealAsk").textContent = formatMoney(result.askingPrice, result.currency);
  $("dealResale").textContent =
    `${formatMoney(result.resaleWorkingMin, result.currency)} – ${formatMoney(result.resaleWorkingMax, result.currency)}`;

  $("workingRangeText").textContent =
    `${formatMoney(result.resaleWorkingMin, result.currency)} – ${formatMoney(result.resaleWorkingMax, result.currency)}`;
  $("partsRangeText").textContent =
    `${formatMoney(result.resalePartsMin, result.currency)} – ${formatMoney(result.resalePartsMax, result.currency)}`;

  const maxRange = Math.max(result.resaleWorkingMax, 1);
  $("workingBar").style.width = `${Math.min(100, (result.resaleWorkingMax / maxRange) * 100)}%`;
  $("partsBar").style.width = `${Math.max(12, Math.min(100, (result.resalePartsMax / maxRange) * 100))}%`;

  $("compsSource").textContent = watch.compsSource;
  const ebayLink = $("ebayLink");
  ebayLink.href = `https://www.ebay.com/sch/i.html?_nkw=${encodeURIComponent(watch.ebayQuery)}&LH_Sold=1&LH_Complete=1`;

  const compsList = $("compsList");
  compsList.innerHTML = "";
  if (!watch.comps.length) {
    const li = document.createElement("li");
    li.textContent = "No saved sold comps for this demo watch. The range above is a rough estimate.";
    compsList.appendChild(li);
  }
  watch.comps.forEach((comp) => {
    const li = document.createElement("li");
    const title = document.createElement("span");
    title.textContent = comp.title;
    const meta = document.createElement("span");
    meta.className = "comp-meta";
    meta.textContent = `$${Number(comp.price_usd).toFixed(2)} USD • sold ${comp.sold_date} • ${comp.source}`;
    li.appendChild(title);
    li.appendChild(meta);
    compsList.appendChild(li);
  });

  $("walkAwayPrice").textContent = formatMoney(result.walkAwayPrice, result.currency);
  $("walkAwayPrice").className = "profit-value";
  $("walkAwaySub").textContent =
    `Highest offer that keeps a ${result.targetMarginPct}% target margin (from low working resale)`;

  const netWorkingEl = $("netProfitWorking");
  netWorkingEl.textContent = formatMoney(result.estimatedNetProfitWorking, result.currency);
  netWorkingEl.className = `profit-value ${result.estimatedNetProfitWorking >= 0 ? "profit-positive" : "profit-negative"}`;

  const netPartsEl = $("netProfitParts");
  netPartsEl.textContent = formatMoney(result.estimatedNetProfitParts, result.currency);
  netPartsEl.className = `profit-value ${result.estimatedNetProfitParts >= 0 ? "profit-positive" : "profit-negative"}`;

  const fixedLabel =
    result.fixedOrderFeeUsd > 0 ? ` + $${Number(result.fixedOrderFeeUsd).toFixed(2)}` : "";
  $("breakdownStrip").textContent =
    `Ask: ${formatMoney(result.askingPrice, result.currency)} • ` +
    `Working fee (${result.marketplaceFeePct}%${fixedLabel}): ${formatMoney(result.marketplaceFeeAmount, result.currency)} • ` +
    `Parts fee: ${formatMoney(result.marketplaceFeePartsAmount, result.currency)} • ` +
    `Repair buffer: ${formatMoney(result.repairBuffer, result.currency)} • ` +
    `Target margin: ${result.targetMarginPct}%`;

  $("uncertaintyNote").textContent = `Note: ${watch.uncertaintyNote}`;

  const redFlagsList = $("redFlagsList");
  redFlagsList.innerHTML = "";
  watch.redFlags.forEach((flag) => {
    const li = document.createElement("li");
    li.textContent = flag;
    redFlagsList.appendChild(li);
  });

  const checklistList = $("checklistList");
  const checklistProgress = $("checklistProgress");
  const total = watch.checklist.length;
  const updateProgress = () => {
    const checked = checklistList.querySelectorAll("input:checked").length;
    checklistProgress.textContent = `${checked}/${total} checked`;
  };
  checklistList.innerHTML = "";
  watch.checklist.forEach((item) => {
    const li = document.createElement("li");
    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.addEventListener("change", updateProgress);
    const span = document.createElement("span");
    span.textContent = item;
    label.appendChild(checkbox);
    label.appendChild(span);
    li.appendChild(label);
    checklistList.appendChild(li);
  });
  updateProgress();
}

function renderTray(lotAsk, currency) {
  trayCard.classList.remove("hidden");
  const share = lotAsk / TRAY_WATCHES.length;
  traySummary.textContent =
    `${TRAY_WATCHES.length} watches • lot ask split: ${formatMoney(share, currency)} per watch`;
  trayList.innerHTML = "";
  TRAY_WATCHES.forEach((watch) => {
    const item = calculateResult(share, currency, watch);
    const row = document.createElement("button");
    row.type = "button";
    row.className = "tray-row";

    const main = document.createElement("div");
    main.className = "tray-row-main";
    const name = document.createElement("strong");
    name.textContent = `${watch.brand} — ${watch.model}`;
    const conf = document.createElement("span");
    conf.textContent = `${watch.confidence.toUpperCase()} confidence`;
    main.appendChild(name);
    main.appendChild(conf);

    const nums = document.createElement("div");
    nums.className = "tray-row-nums";
    const range = document.createElement("span");
    range.textContent = `Working ${formatMoney(item.resaleWorkingMin, currency)} – ${formatMoney(item.resaleWorkingMax, currency)}`;
    const net = document.createElement("span");
    net.className = item.estimatedNetProfitWorking >= 0 ? "profit-positive" : "profit-negative";
    net.textContent = `Net ${formatMoney(item.estimatedNetProfitWorking, currency)}`;
    const badge = document.createElement("span");
    badge.className = `verdict-badge verdict-${item.verdict}`;
    badge.textContent = item.verdict.replace("_", " ");
    nums.appendChild(range);
    nums.appendChild(net);
    nums.appendChild(badge);

    row.appendChild(main);
    row.appendChild(nums);
    row.addEventListener("click", () => {
      renderResult(item, watch);
      resultCard.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    trayList.appendChild(row);
  });
}

document.querySelectorAll(".mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.mode = btn.dataset.mode;
    document.querySelectorAll(".mode-btn").forEach((b) => {
      b.classList.toggle("active", b === btn);
    });
    const isTray = state.mode === "tray";
    scanBtnText.textContent = isTray ? "Scan Tray & List Watches" : "Scan Watch & Check Margin";
    if (!isTray) {
      trayCard.classList.add("hidden");
    }
  });
});

scanForm.addEventListener("submit", (e) => {
  e.preventDefault();
  formError.classList.add("hidden");

  const rawAsk = askingPriceInput.value.trim();
  const ask = Number(rawAsk);
  if (rawAsk === "" || Number.isNaN(ask) || ask < 0) {
    formError.textContent = "Enter the seller's asking price first.";
    formError.classList.remove("hidden");
    return;
  }

  const isTray = state.mode === "tray";

  // Short pause so the demo feels like a scan, then show the result.
  scanBtn.disabled = true;
  scanSpinner.classList.remove("hidden");
  scanBtnText.textContent = isTray ? "Listing tray watches…" : "Analyzing watch…";
  window.setTimeout(() => {
    if (isTray) {
      resultCard.classList.add("hidden");
      renderTray(ask, state.currency);
      trayCard.scrollIntoView({ behavior: "smooth", block: "start" });
    } else {
      trayCard.classList.add("hidden");
      renderResult(calculateResult(ask, state.currency));
      resultCard.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    scanBtn.disabled = false;
    scanSpinner.classList.add("hidden");
    scanBtnText.textContent = isTray ? "Scan Tray & List Watches" : "Scan Watch & Check Margin";
  }, 600);
});
