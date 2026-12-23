"""Pydantic schemas for Watch Scanner MVP."""

from typing import Literal
from pydantic import BaseModel, Field

ConfidenceLevel = Literal["low", "medium", "high"]
CurrencyCode = Literal["USD", "INR"]
VerdictType = Literal["BUY", "CHECK_FIRST", "PASS", "RETAKE"]


class WatchVisionPayload(BaseModel):
    """Flat structured JSON schema requested from Gemini Vision."""

    brand: str
    model: str
    era: str
    movement_hint: str
    is_single_watch: bool = True
    confidence: ConfidenceLevel
    resale_working_min_usd: float = Field(ge=0)
    resale_working_max_usd: float = Field(ge=0)
    resale_parts_min_usd: float = Field(ge=0)
    resale_parts_max_usd: float = Field(ge=0)
    ebay_query: str
    red_flags: list[str]
    inspection_checklist: list[str]
    uncertainty_note: str


class WatchTrayPayload(BaseModel):
    """Structured JSON schema for a tray photo with several watches."""

    watches: list[WatchVisionPayload] = Field(default_factory=list)


class SoldComp(BaseModel):
    """One real sold listing saved in data/comps.json."""

    title: str
    price_usd: float = Field(ge=0)
    sold_date: str
    source: str
    url: str = ""


class ScanIdentification(BaseModel):
    """Raw visual/comps identification returned by a scanner adapter (in USD)."""

    brand: str
    model: str
    era: str
    confidence: ConfidenceLevel
    resale_working_min_usd: float = Field(ge=0)
    resale_working_max_usd: float = Field(ge=0)
    resale_parts_min_usd: float = Field(ge=0)
    resale_parts_max_usd: float = Field(ge=0)
    red_flags: list[str]
    inspection_checklist: list[str]
    comps_source: str
    ebay_query: str
    is_mock: bool
    is_single_watch: bool = True
    movement_hint: str | None = None
    uncertainty_note: str | None = None
    model_used: str | None = None
    comps: list[SoldComp] = Field(default_factory=list)


class ScanResult(BaseModel):
    """Complete scan response including deterministic profit math and metadata."""

    scan_id: str
    created_at: str
    brand: str
    model: str
    era: str
    confidence: ConfidenceLevel
    resale_working_min: float
    resale_working_max: float
    resale_parts_min: float
    resale_parts_max: float
    currency: CurrencyCode
    asking_price: float
    marketplace_fee_pct: float
    fixed_order_fee_usd: float = 0.0
    marketplace_fee_amount: float
    marketplace_fee_parts_amount: float = 0.0
    repair_buffer: float
    estimated_net_profit_working: float | None = None
    estimated_net_profit_parts: float | None = None
    target_margin_pct: float = 30.0
    walk_away_price: float | None = None
    verdict: VerdictType
    red_flags: list[str]
    inspection_checklist: list[str]
    comps_source: str
    ebay_query: str
    is_mock: bool
    is_single_watch: bool = True
    movement_hint: str | None = None
    uncertainty_note: str | None = None
    model_used: str | None = None
    dial_filename: str | None = None
    caseback_filename: str | None = None
    # Small JPEG thumbnail (data URL) saved with the scan for history (step 7).
    thumbnail: str | None = None
    # Deal tracking: what the user paid and what it sold for (step 7).
    bought_price: float | None = None
    sold_price: float | None = None
    # Real sold comps used for the working resale range (step 2).
    comps: list[SoldComp] = Field(default_factory=list)


class PhotoIssue(BaseModel):
    """One problem found in a photo before a scan (blur, glare, light, size)."""

    code: str
    message: str


class PhotoCheckResponse(BaseModel):
    """Result of POST /api/check-photo. No AI call is made."""

    ok: bool
    issues: list[PhotoIssue] = Field(default_factory=list)


class TrayBox(BaseModel):
    """One watch box in a tray photo, as a share of the image (0..1)."""

    index: int
    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)


class TrayDetectResponse(BaseModel):
    """Watch boxes found in a wide tray photo (Track A)."""

    image_width: int
    image_height: int
    default_ask: float
    currency: CurrencyCode
    high_density: bool = False
    watches: list[TrayBox] = Field(default_factory=list)


class ScanUpdate(BaseModel):
    """Editable deal fields for a saved scan (step 7)."""

    bought_price: float | None = Field(default=None, ge=0)
    sold_price: float | None = Field(default=None, ge=0)
