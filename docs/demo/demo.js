/* Static browser demo of Watch Scanner in mock mode. No server, no network.
 *
 * The mock watch data below is a copy of backend/scanner.py (_mock_scan) and
 * backend/comps.py (data/comps.json match), and the small pricing function is
 * a copy of backend/pricing.py with the default settings. The real app keeps
 * profit math in backend/pricing.py; this copy exists only so the demo page
 * can run with no server.
 */

const state = { currency: "INR" };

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

function calculateResult(askingPrice, currency) {
  const feePct = FEE_PCT;
  const feeRate = feePct / 100;
  const workingMin = convertUsd(MOCK_WATCH.working.minUsd, currency);
  const workingMax = convertUsd(MOCK_WATCH.working.maxUsd, currency);
  const partsMin = convertUsd(MOCK_WATCH.parts.minUsd, currency);
  const partsMax = convertUsd(MOCK_WATCH.parts.maxUsd, currency);
  const repairBuffer = currency === "INR" ? REPAIR_BUFFER_INR : REPAIR_BUFFER_USD;

  const workingFixedUsd = tieredFixedFeeUsd(MOCK_WATCH.working.minUsd, FIXED_ORDER_FEE_USD);
  const partsFixedUsd = tieredFixedFeeUsd(MOCK_WATCH.parts.minUsd, FIXED_ORDER_FEE_USD);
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
  else if (netParts >= 0 && MOCK_WATCH.confidence !== "low") verdict = "BUY";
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

function renderResult(result) {
  resultCard.classList.remove("hidden");

  $("watchTitle").textContent = `${MOCK_WATCH.brand} — ${MOCK_WATCH.model}`;
  $("watchEra").textContent = MOCK_WATCH.era;
  $("movementHint").textContent = `Movement hint: ${MOCK_WATCH.movementHint}`;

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

  $("compsSource").textContent = MOCK_WATCH.compsSource;
  const ebayLink = $("ebayLink");
  ebayLink.href = `https://www.ebay.com/sch/i.html?_nkw=${encodeURIComponent(MOCK_WATCH.ebayQuery)}&LH_Sold=1&LH_Complete=1`;

  const compsList = $("compsList");
  compsList.innerHTML = "";
  MOCK_WATCH.comps.forEach((comp) => {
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

  $("uncertaintyNote").textContent = `Note: ${MOCK_WATCH.uncertaintyNote}`;

  const redFlagsList = $("redFlagsList");
  redFlagsList.innerHTML = "";
  MOCK_WATCH.redFlags.forEach((flag) => {
    const li = document.createElement("li");
    li.textContent = flag;
    redFlagsList.appendChild(li);
  });

  const checklistList = $("checklistList");
  const checklistProgress = $("checklistProgress");
  const total = MOCK_WATCH.checklist.length;
  const updateProgress = () => {
    const checked = checklistList.querySelectorAll("input:checked").length;
    checklistProgress.textContent = `${checked}/${total} checked`;
  };
  checklistList.innerHTML = "";
  MOCK_WATCH.checklist.forEach((item) => {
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

  // Short pause so the demo feels like a scan, then show the result.
  scanBtn.disabled = true;
  scanSpinner.classList.remove("hidden");
  scanBtnText.textContent = "Analyzing watch…";
  window.setTimeout(() => {
    renderResult(calculateResult(ask, state.currency));
    scanBtn.disabled = false;
    scanSpinner.classList.add("hidden");
    scanBtnText.textContent = "Scan Watch & Check Margin";
    resultCard.scrollIntoView({ behavior: "smooth", block: "start" });
  }, 600);
});
