"""Deterministic profit math and verdict calculation for Watch Scanner MVP."""

import math
import os
from dataclasses import dataclass
from backend.schemas import ConfidenceLevel, CurrencyCode, VerdictType


@dataclass(frozen=True)
class ProfitBreakdown:
    """Computed profit figures and verdict in the target currency."""

    currency: CurrencyCode
    asking_price: float
    resale_working_min: float
    resale_working_max: float
    resale_parts_min: float
    resale_parts_max: float
    marketplace_fee_pct: float
    fixed_order_fee_usd: float
    marketplace_fee_amount: float
    marketplace_fee_parts_amount: float
    repair_buffer: float
    estimated_net_profit_working: float | None
    estimated_net_profit_parts: float | None
    target_margin_pct: float
    walk_away_price: float | None
    verdict: VerdictType


def get_pricing_config() -> tuple[float, float, float, float, float]:
    """Read fee %, fixed order fee toggle, repair buffers, and USD->INR rate from env."""
    base_fee_pct = float(os.getenv("MARKETPLACE_FEE_PCT", "15"))
    intl_fee_pct = float(os.getenv("INTL_FEE_PCT", "0"))
    effective_fee_pct = base_fee_pct + intl_fee_pct

    fixed_order_fee_usd = float(os.getenv("FIXED_ORDER_FEE_USD", "0.40"))
    repair_buffer_inr = float(os.getenv("REPAIR_BUFFER_INR", "1500"))
    repair_buffer_usd = float(os.getenv("REPAIR_BUFFER_USD", "25"))
    usd_to_inr = float(os.getenv("USD_TO_INR", os.getenv("USD_TO_INR_RATE", "92.57")))
    return effective_fee_pct, fixed_order_fee_usd, repair_buffer_inr, repair_buffer_usd, usd_to_inr


def get_target_margin_pct() -> float:
    """Read the target profit margin % (of the low working resale) from env."""
    return float(os.getenv("TARGET_MARGIN_PCT", "30"))


def _round_down(amount: float, currency: CurrencyCode) -> float:
    """Round a price down: whole rupees for INR, whole cents for USD."""
    if currency == "USD":
        # Round to 6 decimals first so values like 76.35 do not floor to 76.34.
        return max(0.0, math.floor(round(amount * 100, 6)) / 100)
    return max(0.0, float(math.floor(round(amount, 6))))


def convert_usd(amount_usd: float, currency: CurrencyCode, usd_to_inr: float) -> float:
    """Convert a USD amount into the target currency with clean rounding."""
    if currency == "USD":
        return round(amount_usd, 2)
    return round(amount_usd * usd_to_inr, 0)


def _tiered_fixed_fee_usd(sale_usd: float, configured_fee_usd: float) -> float:
    """Return eBay tiered per-order fee: $0 on non-sale, $0.30 <= $10, $0.40 > $10."""
    if sale_usd <= 0 or configured_fee_usd <= 0:
        return 0.0
    if sale_usd <= 10.0:
        return 0.30
    return configured_fee_usd


def calculate_profit_and_verdict(
    *,
    asking_price: float,
    currency: CurrencyCode,
    resale_working_min_usd: float,
    resale_working_max_usd: float,
    resale_parts_min_usd: float,
    resale_parts_max_usd: float,
    confidence: ConfidenceLevel,
    is_single_watch: bool = True,
) -> ProfitBreakdown:
    """Compute conservative working and worst-case parts net profit deterministically.

    - If is_single_watch is False or resale_working_max_usd <= 0, returns 0 fees,
      None profit estimates, and verdict="RETAKE".
    - Working profit uses the *low end* of the working resale range minus asking price,
      marketplace fee % (+ tiered fixed order fee), and the configured repair buffer.
    - Parts profit uses the *low end* of the parts resale range minus asking price and
      marketplace fee % (+ tiered fixed order fee), with no repair buffer.
    """
    fee_pct, configured_fixed_usd, repair_buffer_inr, repair_buffer_usd, usd_to_inr = get_pricing_config()
    target_margin_pct = get_target_margin_pct()

    working_min = convert_usd(resale_working_min_usd, currency, usd_to_inr)
    working_max = convert_usd(resale_working_max_usd, currency, usd_to_inr)
    parts_min = convert_usd(resale_parts_min_usd, currency, usd_to_inr)
    parts_max = convert_usd(resale_parts_max_usd, currency, usd_to_inr)
    repair_buffer = repair_buffer_inr if currency == "INR" else repair_buffer_usd

    if not is_single_watch or resale_working_max_usd <= 0:
        return ProfitBreakdown(
            currency=currency,
            asking_price=round(asking_price, 2),
            resale_working_min=working_min,
            resale_working_max=working_max,
            resale_parts_min=parts_min,
            resale_parts_max=parts_max,
            marketplace_fee_pct=fee_pct,
            fixed_order_fee_usd=0.0,
            marketplace_fee_amount=0.0,
            marketplace_fee_parts_amount=0.0,
            repair_buffer=repair_buffer,
            estimated_net_profit_working=None,
            estimated_net_profit_parts=None,
            target_margin_pct=target_margin_pct,
            walk_away_price=None,
            verdict="RETAKE",
        )

    fee_rate = fee_pct / 100.0
    working_fixed_usd = _tiered_fixed_fee_usd(resale_working_min_usd, configured_fixed_usd)
    parts_fixed_usd = _tiered_fixed_fee_usd(resale_parts_min_usd, configured_fixed_usd)

    working_fixed_local = convert_usd(working_fixed_usd, currency, usd_to_inr)
    parts_fixed_local = convert_usd(parts_fixed_usd, currency, usd_to_inr)

    marketplace_fee_working = round(working_min * fee_rate + working_fixed_local, 2)
    marketplace_fee_parts = round(parts_min * fee_rate + parts_fixed_local, 2) if parts_min > 0 else 0.0

    net_working = round(working_min - asking_price - marketplace_fee_working - repair_buffer, 2)
    net_parts = round(parts_min - asking_price - marketplace_fee_parts, 2) if parts_min > 0 else round(-asking_price, 2)

    # Walk-away price = highest offer that keeps the target profit margin.
    # Based on the LOW working resale, the same fee as the working profit, and
    # the repair buffer. Target margin is a % of the low working resale.
    target_margin_amount = working_min * target_margin_pct / 100.0
    raw_walk_away = working_min - marketplace_fee_working - repair_buffer - target_margin_amount
    walk_away_price = _round_down(raw_walk_away, currency)

    if net_working <= 0:
        verdict: VerdictType = "PASS"
    elif net_parts >= 0 and confidence != "low":
        verdict = "BUY"
    else:
        verdict = "CHECK_FIRST"

    return ProfitBreakdown(
        currency=currency,
        asking_price=round(asking_price, 2),
        resale_working_min=working_min,
        resale_working_max=working_max,
        resale_parts_min=parts_min,
        resale_parts_max=parts_max,
        marketplace_fee_pct=fee_pct,
        fixed_order_fee_usd=working_fixed_usd,
        marketplace_fee_amount=marketplace_fee_working,
        marketplace_fee_parts_amount=marketplace_fee_parts,
        repair_buffer=repair_buffer,
        estimated_net_profit_working=net_working,
        estimated_net_profit_parts=net_parts,
        target_margin_pct=target_margin_pct,
        walk_away_price=walk_away_price,
        verdict=verdict,
    )
