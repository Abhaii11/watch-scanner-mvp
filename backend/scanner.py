"""Watch identification adapter supporting mock, vision_api, and lens modes."""

import base64
from io import BytesIO
import os
import re

from google import genai
from google.genai import errors as genai_errors
import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

try:
    from google.genai import _interactions_errors as _genai_interactions_errors
except ImportError:  # google-genai < 3.0 (e.g. Python 3.10)
    _genai_interactions_errors = None

try:
    from google.genai._gaos.errors import GenAiError as _GaosGenAiError
except ImportError:
    _GaosGenAiError = None

from backend.schemas import ScanIdentification, WatchTrayPayload, WatchVisionPayload

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
# A tray photo returns at most this many watches (step 6).
MAX_TRAY_WATCHES = 12
# Smaller images make Gemini scans faster.
MAX_IMAGE_DIM = 768

# Model that worked in real tests. gemini-3.8-flash returned 503.
DEFAULT_VISION_MODEL = "gemini-3.5-flash-lite"

# The interactions endpoint raises its own error classes depending on the
# installed google-genai version (2.x vs 3.x), separate from google.genai.errors.
_API_ERROR_TYPES: tuple[type[BaseException], ...] = tuple(
    cls
    for cls in (
        genai_errors.APIError,
        getattr(_genai_interactions_errors, "APIError", None),
        _GaosGenAiError,
    )
    if cls is not None
)
_TIMEOUT_ERROR_TYPES: tuple[type[BaseException], ...] = tuple(
    cls
    for cls in (
        TimeoutError,
        httpx.TimeoutException,
        getattr(_genai_interactions_errors, "APITimeoutError", None),
    )
    if cls is not None
)

# Status codes that mean "try the fallback model": rate limit or server busy.
RETRYABLE_STATUS_CODES = (429, 503)

DEFAULT_TIMEOUT_SECONDS = 45.0

VISION_SYSTEM_PROMPT = """You are a vintage & secondhand watch appraiser helping a buyer at a flea market.
Inspect the provided watch dial photo (and optional case-back photo) and return strict JSON matching the schema.

Rules:
1. Single-watch check: If the photo is a collage, shows multiple watches, or shows no watch at all, set is_single_watch=false, confidence="low", all resale_*_usd fields to 0, ebay_query="", and explain in uncertainty_note to upload a single watch close-up.
2. Identify ONLY what is visually legible on the dial/caseback. If text is blurry or obscured, set confidence="low", explain what is unclear in uncertainty_note, and provide wide, conservative USD ranges.
3. NEVER invent fake precision scores like "97% original" or "78% condition".
4. Prices (resale_working_min_usd, resale_working_max_usd, resale_parts_min_usd, resale_parts_max_usd) are rough AI training-data estimates ONLY, NOT live sold comps. Keep them realistic and conservative.
5. Provide a concise, practical ebay_query (e.g. "1970s Ruhla chronograph watch") for checking live sold listings when is_single_watch=true.
6. List realistic watch-specific red_flags and physical inspection_checklist items (movement running, pusher snap, crown winding, dial/hands wear, caseback/redial signs)."""


VISION_TRAY_PROMPT = """You help a flea-market buyer check a tray photo with several watches.
Return strict JSON with a "watches" list, one entry per visible watch (max 12).
Each entry uses the same fields as a single-watch report.

Rules:
1. One entry per watch. Do not merge two watches into one entry.
2. Identify ONLY what is visually legible on each dial/caseback. If text is blurry, set confidence="low" and give wide, conservative USD ranges.
3. NEVER invent fake precision scores like "97% original" or "78% condition".
4. Prices are rough AI training-data estimates ONLY, NOT live sold comps. Keep them realistic and conservative.
5. Set is_single_watch=true for each entry (the entry covers one watch). Give a short ebay_query per watch.
6. List realistic watch-specific red_flags and physical inspection_checklist items.
7. If no watch is visible, return an empty "watches" list."""


class ScannerConfigError(RuntimeError):
    """Raised when required scanner configuration (e.g. API key) is missing."""


class ScannerUpstreamError(RuntimeError):
    """Raised when an upstream vision/search provider fails or rate-limits."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def preprocess_image(
    image_bytes: bytes,
    label: str = "image",
    max_dim: int = MAX_IMAGE_DIM,
    max_upload_bytes: int = MAX_UPLOAD_BYTES,
) -> str:
    """Validate, EXIF-orient, resize to <=max_dim, and JPEG-encode image bytes to base64."""
    if not image_bytes:
        raise ValueError(f"{label} file is empty.")
    if len(image_bytes) > max_upload_bytes:
        raise ValueError(f"{label} exceeds maximum upload size of {max_upload_bytes // (1024 * 1024)} MB.")

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            oriented = ImageOps.exif_transpose(img)
            rgb = oriented.convert("RGB")
            if max(rgb.size) > max_dim:
                rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=85)
            return base64.b64encode(out.getvalue()).decode("ascii")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError(f"Invalid image for {label}.") from exc


def _mock_scan() -> ScanIdentification:
    """Return seeded demo data for a 1970s East German Ruhla Chronograph."""
    return ScanIdentification(
        brand="Ruhla (UMF)",
        model="Chronograph (Cal. 24-35 Pin-Lever)",
        era="1970s (East Germany / GDR)",
        confidence="medium",
        resale_working_min_usd=185.0,
        resale_working_max_usd=235.0,
        resale_parts_min_usd=60.0,
        resale_parts_max_usd=100.0,
        red_flags=[
            "Unjeweled pin-lever movement (Cal. 24-35) is difficult and costly to service.",
            "Chrome-plated brass case commonly shows pitting on lugs and caseback edge.",
            "Chronograph pushers frequently stick or fail to reset hands cleanly to 12:00.",
        ],
        inspection_checklist=[
            "Movement running: watch ticks steadily for 30+ seconds without stopping.",
            "Chronograph pusher snap: top starts/stops cleanly; bottom resets to 12:00.",
            "Crown & winding: winds smoothly with no slipping mainspring or gritty stem.",
            "Dial & hands wear: check 'Ruhla' / 'Made in GDR' print for moisture or redial signs.",
            "Case & caseback: inspect chrome plating wear and verify caseback closes flush.",
        ],
        comps_source="DEMO DATA — 1970s Ruhla Chronograph sample (verify live eBay sold comps)",
        ebay_query="Ruhla Chronograph 1970s vintage GDR",
        is_mock=True,
        movement_hint="UMF Ruhla Cal. 24-35 unjeweled pin-lever chronograph",
        uncertainty_note="Demo fixture: inspect movement and pushers in person before buying.",
        model_used="mock",
    )


def _call_gemini_interaction(
    client: genai.Client,
    model_name: str,
    dial_b64: str,
    caseback_b64: str | None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    *,
    system_prompt: str = VISION_SYSTEM_PROMPT,
    schema: type[WatchVisionPayload] | type[WatchTrayPayload] = WatchVisionPayload,
    text_prompt: str | None = None,
    max_output_tokens: int = 2048,
):
    """Call Gemini Interactions API with inline JPEG base64 and strict JSON schema."""
    prompt_text = text_prompt or (
        "Identify this watch from the dial photo"
        + (" and case-back photo." if caseback_b64 else ".")
    )
    content_parts: list[dict[str, str]] = [{"type": "text", "text": prompt_text}]
    content_parts.append({"type": "image", "data": dial_b64, "mime_type": "image/jpeg"})
    if caseback_b64:
        content_parts.append({"type": "image", "data": caseback_b64, "mime_type": "image/jpeg"})

    interaction = client.interactions.create(
        model=model_name,
        store=False,
        system_instruction=system_prompt,
        input=content_parts,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": schema.model_json_schema(),
        },
        generation_config={
            "thinking_level": "low",
            "max_output_tokens": max_output_tokens,
        },
        timeout=timeout_seconds,
    )

    raw_text = (getattr(interaction, "output_text", None) or "").strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`").removeprefix("json").strip()
    if not raw_text:
        raise ScannerUpstreamError("Gemini returned an empty response.", status_code=502)

    try:
        return schema.model_validate_json(raw_text)
    except ValidationError as exc:
        raise ScannerUpstreamError(
            "Gemini returned malformed JSON that did not match the watch schema.",
            status_code=502,
        ) from exc


def _extract_status_code(exc: Exception) -> int | None:
    """Best-effort extraction of HTTP status code from google-genai APIError."""
    for attr in ("status_code", "code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    status = getattr(exc, "status", None)
    if isinstance(status, int):
        return status
    match = re.search(r"Error code: (\d{3})", str(exc))
    if match:
        return int(match.group(1))
    msg = str(exc)
    for code in (401, 403, 429, 503):
        if str(code) in msg:
            return code
    return None


def _is_timeout_error(exc: Exception) -> bool:
    """Return True when the request hit the client-side timeout."""
    return isinstance(exc, _TIMEOUT_ERROR_TYPES)


def _timeout_seconds() -> float:
    """Read the Gemini request timeout from the environment (default 45s)."""
    raw = os.getenv("GEMINI_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        return max(1.0, float(raw))
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS


def _require_api_key() -> str:
    """Return the Gemini API key or raise a config error."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ScannerConfigError(
            "GEMINI_API_KEY is not configured. Add it to your local .env file or switch SCAN_MODE=mock."
        )
    return api_key


def _model_names() -> tuple[str, str]:
    """Return the primary and fallback Gemini model names from the env."""
    primary_model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_VISION_MODEL
    fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", "").strip() or DEFAULT_VISION_MODEL
    return primary_model, fallback_model


def _call_with_fallback(primary_model: str, fallback_model: str, timeout_seconds: float, call):
    """Call the primary model. Try the fallback on 429, 503, or timeout."""
    try:
        return call(primary_model), primary_model
    except (*_API_ERROR_TYPES, *_TIMEOUT_ERROR_TYPES) as exc:
        status_code = _extract_status_code(exc)
        timed_out = _is_timeout_error(exc)
        if status_code in (401, 403):
            raise ScannerUpstreamError(
                "Gemini API authentication failed (401/403). Check GEMINI_API_KEY in .env.",
                status_code=status_code,
            ) from exc

        # Rate limits (429), busy servers (503) and timeouts all try the fallback model.
        is_retryable = status_code in RETRYABLE_STATUS_CODES or timed_out
        if is_retryable and fallback_model and fallback_model != primary_model:
            try:
                return call(fallback_model), fallback_model
            except (*_API_ERROR_TYPES, *_TIMEOUT_ERROR_TYPES) as retry_exc:
                retry_code = _extract_status_code(retry_exc)
                if retry_code in RETRYABLE_STATUS_CODES:
                    raise ScannerUpstreamError(
                        f"Gemini primary and fallback models are unavailable ({retry_code}: "
                        "rate limit or high demand). Try again later.",
                        status_code=retry_code,
                    ) from retry_exc
                if _is_timeout_error(retry_exc):
                    raise ScannerUpstreamError(
                        f"Gemini request timed out after {timeout_seconds:g}s on both primary and fallback models.",
                        status_code=504,
                    ) from retry_exc
                raise ScannerUpstreamError(
                    f"Gemini fallback model failed: {retry_exc}",
                    status_code=retry_code or 502,
                ) from retry_exc
        if status_code in RETRYABLE_STATUS_CODES:
            raise ScannerUpstreamError(
                f"Gemini model is unavailable ({status_code}: rate limit or high demand). "
                "Free-tier limits reset daily at midnight Pacific time. Try again later.",
                status_code=status_code,
            ) from exc
        if timed_out:
            raise ScannerUpstreamError(
                f"Gemini request timed out after {timeout_seconds:g}s.",
                status_code=504,
            ) from exc
        raise ScannerUpstreamError(
            f"Gemini API request failed: {exc}",
            status_code=status_code or 502,
        ) from exc


def _identification_from_payload(
    payload: WatchVisionPayload, used_model: str
) -> ScanIdentification:
    """Turn a Gemini single-watch payload into ScanIdentification."""
    working_min = payload.resale_working_min_usd
    working_max = max(working_min, payload.resale_working_max_usd)
    parts_min = payload.resale_parts_min_usd
    parts_max = max(parts_min, payload.resale_parts_max_usd)

    return ScanIdentification(
        brand=payload.brand,
        model=payload.model,
        era=payload.era,
        confidence=payload.confidence,
        resale_working_min_usd=working_min,
        resale_working_max_usd=working_max,
        resale_parts_min_usd=parts_min,
        resale_parts_max_usd=parts_max,
        red_flags=payload.red_flags,
        inspection_checklist=payload.inspection_checklist,
        comps_source="AI Estimate (Gemini Vision — verify live eBay sold comps)",
        ebay_query="" if not payload.is_single_watch else payload.ebay_query,
        is_mock=False,
        is_single_watch=payload.is_single_watch,
        movement_hint=payload.movement_hint,
        uncertainty_note=payload.uncertainty_note,
        model_used=used_model,
    )


def _vision_api_scan(dial_bytes: bytes, caseback_bytes: bytes | None) -> ScanIdentification:
    """Identify a watch using Google's Gemini Vision Interactions API."""
    api_key = _require_api_key()
    primary_model, fallback_model = _model_names()
    dial_b64 = preprocess_image(dial_bytes, label="dial_photo")
    caseback_b64 = preprocess_image(caseback_bytes, label="caseback_photo") if caseback_bytes else None
    timeout_seconds = _timeout_seconds()
    client = genai.Client(api_key=api_key)

    def call(model_name: str) -> WatchVisionPayload:
        return _call_gemini_interaction(
            client, model_name, dial_b64, caseback_b64, timeout_seconds
        )

    payload, used_model = _call_with_fallback(
        primary_model, fallback_model, timeout_seconds, call
    )
    return _identification_from_payload(payload, used_model)


def _vision_tray_scan(dial_bytes: bytes) -> list[ScanIdentification]:
    """List the watches in a tray photo using the Gemini Vision API (step 6)."""
    api_key = _require_api_key()
    primary_model, fallback_model = _model_names()
    dial_b64 = preprocess_image(dial_bytes, label="dial_photo")
    timeout_seconds = _timeout_seconds()
    client = genai.Client(api_key=api_key)

    def call(model_name: str) -> WatchTrayPayload:
        return _call_gemini_interaction(
            client,
            model_name,
            dial_b64,
            None,
            timeout_seconds,
            system_prompt=VISION_TRAY_PROMPT,
            schema=WatchTrayPayload,
            text_prompt="List every watch in this tray photo.",
            max_output_tokens=4096,
        )

    payload, used_model = _call_with_fallback(
        primary_model, fallback_model, timeout_seconds, call
    )
    watches = payload.watches[:MAX_TRAY_WATCHES]
    return [
        _identification_from_payload(watch.model_copy(update={"is_single_watch": True}), used_model)
        for watch in watches
    ]


def _mock_watch(
    brand: str,
    model: str,
    era: str,
    working: tuple[float, float],
    parts: tuple[float, float],
    confidence: str,
    ebay_query: str,
    movement_hint: str,
    note: str,
) -> ScanIdentification:
    """Build one demo watch for the mock tray list (step 6)."""
    return ScanIdentification(
        brand=brand,
        model=model,
        era=era,
        confidence=confidence,
        resale_working_min_usd=working[0],
        resale_working_max_usd=working[1],
        resale_parts_min_usd=parts[0],
        resale_parts_max_usd=parts[1],
        red_flags=[
            "Demo tray item: check that the movement runs for 30+ seconds.",
            "Demo tray item: check crystal scratches and crown operation.",
        ],
        inspection_checklist=[
            "Movement running: watch ticks steadily for 30+ seconds.",
            "Crown & winding: winds smoothly with no slipping stem.",
            "Dial & hands wear: check print, moisture, and redial signs.",
        ],
        comps_source="DEMO DATA — mock tray item (verify live eBay sold comps)",
        ebay_query=ebay_query,
        is_mock=True,
        movement_hint=movement_hint,
        uncertainty_note=note,
        model_used="mock",
    )


def _mock_tray() -> list[ScanIdentification]:
    """Return three seeded demo watches for the tray list (step 6)."""
    return [
        _mock_scan(),
        _mock_watch(
            "Seiko",
            "5 Automatic (Demo)",
            "1970s–1980s (Japan)",
            (70.0, 110.0),
            (25.0, 45.0),
            "medium",
            "Seiko 5 automatic vintage watch",
            "Seiko 7S26 / 6309 automatic",
            "Demo fixture: check day/date quickset and rotor noise.",
        ),
        _mock_watch(
            "Citizen",
            "Eagle 7 (Demo)",
            "1980s (Japan)",
            (45.0, 80.0),
            (18.0, 35.0),
            "low",
            "Citizen Eagle 7 vintage watch",
            "Citizen 8200 automatic",
            "Demo fixture: dial text is often faded on this model.",
        ),
    ]


def scan_tray(dial_bytes: bytes, mode: str | None = None) -> list[ScanIdentification]:
    """List watches in one tray photo (step 6)."""
    active_mode = (mode or os.getenv("SCAN_MODE", "mock")).strip().lower()
    if active_mode == "mock":
        return _mock_tray()
    if active_mode == "vision_api":
        return _vision_tray_scan(dial_bytes)
    if active_mode == "lens":
        raise NotImplementedError(
            "SCAN_MODE=lens is not implemented yet (Phase 2B). "
            "Set SCAN_MODE=mock or SCAN_MODE=vision_api in .env."
        )
    raise ValueError(
        f"Unsupported SCAN_MODE '{active_mode}'. Expected one of: mock, vision_api, lens."
    )


def _lens_scan(dial_bytes: bytes, caseback_bytes: bytes | None) -> ScanIdentification:
    """Placeholder for Phase 2B visual search (google-lens-pro) adapter."""
    raise NotImplementedError(
        "SCAN_MODE=lens is not implemented yet (Phase 2B). "
        "Set SCAN_MODE=mock or SCAN_MODE=vision_api in .env."
    )


def scan_watch(
    dial_bytes: bytes,
    caseback_bytes: bytes | None = None,
    mode: str | None = None,
) -> ScanIdentification:
    """Dispatch watch identification to the configured scanner adapter."""
    active_mode = (mode or os.getenv("SCAN_MODE", "mock")).strip().lower()

    if active_mode == "mock":
        return _mock_scan()
    if active_mode == "vision_api":
        return _vision_api_scan(dial_bytes, caseback_bytes)
    if active_mode == "lens":
        return _lens_scan(dial_bytes, caseback_bytes)

    raise ValueError(
        f"Unsupported SCAN_MODE '{active_mode}'. Expected one of: mock, vision_api, lens."
    )
