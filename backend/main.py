"""FastAPI server, local JSON persistence, and static frontend host."""

import base64
from dataclasses import asdict
from datetime import datetime, timezone
import hmac
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import threading
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from backend.comps import apply_saved_comps
from backend.photo_quality import check_photo_quality
from backend.pricing import calculate_profit_and_verdict
from backend.scanner import (
    DEFAULT_VISION_MODEL,
    ScannerConfigError,
    ScannerUpstreamError,
    scan_tray,
    scan_watch,
)
from backend.schemas import (
    CurrencyCode,
    PhotoCheckResponse,
    PhotoIssue,
    ScanIdentification,
    ScanResult,
    ScanUpdate,
    TrayDetectResponse,
)
from backend.tray_detector import DetectorUnavailable, detect_tray

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "scans.json"
FRONTEND_DIR = BASE_DIR / "frontend"

# Step 8: simple limits before sharing the local server.
MAX_SCANS = 50
MAX_DATA_FILE_BYTES = 2 * 1024 * 1024  # 2 MB for data/scans.json
MAX_REQUEST_BYTES = 20 * 1024 * 1024  # 20 MB per API request (15 MB photo + form)
THUMBNAIL_MAX_SIDE = 160
_SCANS_LOCK = threading.RLock()

app = FastAPI(title="Watch Scanner MVP", version="0.1.0")


def _ensure_data_file() -> None:
    """Create data/scans.json if it does not exist yet."""
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists():
        DATA_FILE.write_text("[]", encoding="utf-8")


def _load_scans() -> list[dict]:
    """Read saved scans from local JSON storage."""
    with _SCANS_LOCK:
        _ensure_data_file()
        try:
            raw = DATA_FILE.read_text(encoding="utf-8").strip()
            return json.loads(raw) if raw else []
        except json.JSONDecodeError:
            return []


def _trim_scans(scans: list[dict]) -> list[dict]:
    """Keep only the newest scans, within both the count and file size limits."""
    trimmed = list(scans[:MAX_SCANS])
    while trimmed and len(json.dumps(trimmed, indent=2).encode("utf-8")) > MAX_DATA_FILE_BYTES:
        # Drop the oldest scan until the file fits.
        trimmed.pop()
    return trimmed


def _save_scans(scans: list[dict]) -> None:
    """Persist scan list to local JSON storage atomically, trimmed to limits."""
    with _SCANS_LOCK:
        _ensure_data_file()
        trimmed = _trim_scans(scans)
        payload = json.dumps(trimmed, indent=2)
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=DATA_FILE.parent,
                prefix=".scans.",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp.write(payload)
                tmp.flush()
                tmp_path = tmp.name
            os.replace(tmp_path, DATA_FILE)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass


async def _read_upload_bytes(upload: UploadFile, label: str) -> bytes:
    """Read an uploaded file in bounded chunks so chunked transfers cannot exceed MAX_REQUEST_BYTES."""
    limit = MAX_REQUEST_BYTES
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status_code=413,
                detail=f"{label} exceeds maximum request size ({limit} bytes).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _validate_image(image_bytes: bytes, label: str) -> None:
    """Verify uploaded bytes decode as a valid image."""
    if not image_bytes:
        raise HTTPException(status_code=400, detail=f"{label} file is empty.")
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image for {label}.") from exc


def _thumbnail_data_url(image_bytes: bytes) -> str | None:
    """Make a small JPEG thumbnail (data URL) to save with each scan (step 7)."""
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            rgb.thumbnail((THUMBNAIL_MAX_SIDE, THUMBNAIL_MAX_SIDE), Image.Resampling.LANCZOS)
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=70)
            return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    except (UnidentifiedImageError, OSError):
        return None


def _build_result(
    ident: ScanIdentification,
    *,
    asking_price: float,
    currency: CurrencyCode,
    scan_id: str,
    created_at: str,
    dial_filename: str | None,
    caseback_filename: str | None = None,
    thumbnail: str | None = None,
) -> ScanResult:
    """Run deterministic pricing and build one ScanResult."""
    # Step 2: replace the AI working range with saved real sold comps when matched.
    ident = apply_saved_comps(ident)
    profit = calculate_profit_and_verdict(
        asking_price=asking_price,
        currency=currency,
        resale_working_min_usd=ident.resale_working_min_usd,
        resale_working_max_usd=ident.resale_working_max_usd,
        resale_parts_min_usd=ident.resale_parts_min_usd,
        resale_parts_max_usd=ident.resale_parts_max_usd,
        confidence=ident.confidence,
        is_single_watch=ident.is_single_watch,
    )
    # asdict(profit) fills every pricing field; the rest come from the scanner.
    return ScanResult(
        **asdict(profit),
        scan_id=scan_id,
        created_at=created_at,
        brand=ident.brand,
        model=ident.model,
        era=ident.era,
        confidence=ident.confidence,
        red_flags=ident.red_flags,
        inspection_checklist=ident.inspection_checklist,
        comps_source=ident.comps_source,
        ebay_query=ident.ebay_query,
        is_mock=ident.is_mock,
        is_single_watch=ident.is_single_watch,
        movement_hint=ident.movement_hint,
        uncertainty_note=ident.uncertainty_note,
        model_used=ident.model_used,
        dial_filename=dial_filename,
        caseback_filename=caseback_filename,
        thumbnail=thumbnail,
        comps=ident.comps,
    )


def _scanner_call(func) -> list[ScanIdentification] | ScanIdentification:
    """Call a scanner function and turn its errors into HTTP errors."""
    try:
        return func()
    except ScannerConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ScannerUpstreamError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.middleware("http")
async def guard_api(request: Request, call_next):
    """Enforce API request limits, optional passcode, and baseline security headers."""
    if request.url.path.startswith("/api/"):
        content_length = request.headers.get("content-length", "")
        if content_length.isdigit() and int(content_length) > MAX_REQUEST_BYTES:
            response = JSONResponse(
                {"detail": "Request is too large (max 20 MB)."}, status_code=413
            )
        else:
            required_passcode = os.getenv("APP_PASSCODE", "").strip()
            if required_passcode and request.url.path != "/api/health":
                supplied = request.headers.get("x-app-passcode", "").strip()
                if not hmac.compare_digest(supplied, required_passcode):
                    response = JSONResponse({"detail": "Passcode required."}, status_code=401)
                else:
                    response = await call_next(request)
            else:
                response = await call_next(request)
    else:
        response = await call_next(request)

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    return response


@app.get("/api/health")
def health() -> dict:
    """Return server health and active scan mode."""
    return {
        "status": "ok",
        "scan_mode": os.getenv("SCAN_MODE", "mock"),
        "default_currency": os.getenv("DEFAULT_CURRENCY", "INR"),
        "gemini_model": os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_VISION_MODEL,
        "passcode_required": bool(os.getenv("APP_PASSCODE", "").strip()),
    }


@app.post("/api/scan", response_model=ScanResult)
async def create_scan(
    dial_photo: UploadFile = File(...),
    caseback_photo: UploadFile | None = File(None),
    asking_price: float = Form(..., ge=0),
    currency: CurrencyCode = Form("INR"),
) -> ScanResult:
    """Identify a watch photo, compute conservative profit math, and save locally."""
    dial_bytes = await _read_upload_bytes(dial_photo, "dial_photo")
    _validate_image(dial_bytes, "dial_photo")

    caseback_bytes: bytes | None = None
    caseback_name: str | None = None
    if caseback_photo is not None and caseback_photo.filename:
        caseback_bytes = await _read_upload_bytes(caseback_photo, "caseback_photo")
        _validate_image(caseback_bytes, "caseback_photo")
        caseback_name = caseback_photo.filename

    ident = _scanner_call(lambda: scan_watch(dial_bytes, caseback_bytes))
    result = _build_result(
        ident,
        asking_price=asking_price,
        currency=currency,
        scan_id=uuid4().hex[:10],
        created_at=datetime.now(timezone.utc).isoformat(),
        dial_filename=dial_photo.filename,
        caseback_filename=caseback_name,
        thumbnail=_thumbnail_data_url(dial_bytes),
    )

    with _SCANS_LOCK:
        scans = _load_scans()
        scans.insert(0, result.model_dump())
        _save_scans(scans)
    return result


@app.post("/api/scan-tray", response_model=list[ScanResult])
async def create_tray_scan(
    dial_photo: UploadFile = File(...),
    asking_price: float = Form(..., ge=0),
    currency: CurrencyCode = Form("INR"),
) -> list[ScanResult]:
    """List watches in one tray photo with a quick verdict each (step 6).

    The lot asking price is split equally across the watches found, so each row
    shows the net profit if one watch costs that share. Rows are not saved to
    history; pick one row to view the full card.
    """
    dial_bytes = await _read_upload_bytes(dial_photo, "dial_photo")
    _validate_image(dial_bytes, "dial_photo")
    watches = _scanner_call(lambda: scan_tray(dial_bytes))

    if not watches:
        return []
    share = round(asking_price / len(watches), 2)
    created_at = datetime.now(timezone.utc).isoformat()
    thumbnail = _thumbnail_data_url(dial_bytes)
    return [
        _build_result(
            ident,
            asking_price=share,
            currency=currency,
            scan_id=f"tray-{uuid4().hex[:8]}",
            created_at=created_at,
            dial_filename=dial_photo.filename,
            thumbnail=thumbnail,
        )
        for ident in watches
    ]


@app.post("/api/check-photo", response_model=PhotoCheckResponse)
async def check_photo(dial_photo: UploadFile = File(...)) -> PhotoCheckResponse:
    """Check one watch photo for blur, glare, light, and size before a scan.

    Runs on the local server with Pillow only and makes no AI call. The page
    calls this before POST /api/scan so a bad photo does not waste an API call.
    """
    image_bytes = await _read_upload_bytes(dial_photo, "dial_photo")
    _validate_image(image_bytes, "dial_photo")
    try:
        report = await run_in_threadpool(check_photo_quality, image_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PhotoCheckResponse(
        ok=report.ok,
        issues=[PhotoIssue(**issue) for issue in report.issues],
    )


@app.post("/api/detect-tray", response_model=TrayDetectResponse)
async def detect_tray_watches(
    dial_photo: UploadFile = File(...),
    default_ask: float = Form(..., ge=0),
    currency: CurrencyCode = Form("INR"),
    high_density: bool = Form(False),
) -> TrayDetectResponse:
    """Find watch boxes in a wide tray photo (Track A).

    Only finds boxes. The user still enters one tray asking price, and each
    tapped box is sent to POST /api/scan for the full watch card. Returns 503
    when the optional CV packages are not installed.
    """
    image_bytes = await _read_upload_bytes(dial_photo, "dial_photo")
    _validate_image(image_bytes, "dial_photo")
    try:
        found = await run_in_threadpool(
            detect_tray, image_bytes, high_density=high_density
        )
    except DetectorUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TrayDetectResponse(
        image_width=found["image_width"],
        image_height=found["image_height"],
        default_ask=default_ask,
        currency=currency,
        high_density=found["high_density"],
        watches=found["watches"],
    )


@app.get("/api/scans", response_model=list[ScanResult])
def list_scans() -> list[dict]:
    """Return saved scan history (newest first)."""
    return _load_scans()


@app.patch("/api/scans/{scan_id}", response_model=ScanResult)
def update_scan(scan_id: str, update: ScanUpdate) -> dict:
    """Save what the user bought and sold a watch for (step 7 trip tracking)."""
    with _SCANS_LOCK:
        scans = _load_scans()
        for scan in scans:
            if scan.get("scan_id") == scan_id:
                scan["bought_price"] = update.bought_price
                scan["sold_price"] = update.sold_price
                _save_scans(scans)
                return scan
    raise HTTPException(status_code=404, detail=f"Scan '{scan_id}' not found.")


@app.delete("/api/scans/{scan_id}")
def delete_scan(scan_id: str) -> JSONResponse:
    """Delete a saved scan by ID."""
    with _SCANS_LOCK:
        scans = _load_scans()
        remaining = [s for s in scans if s.get("scan_id") != scan_id]
        if len(remaining) == len(scans):
            raise HTTPException(status_code=404, detail=f"Scan '{scan_id}' not found.")
        _save_scans(remaining)
    return JSONResponse({"deleted": scan_id})


# Mount frontend last so /api/* routes always take precedence
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
