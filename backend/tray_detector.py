"""Optional watch detector for wide tray photos (Track A).

This module is optional. The FastAPI server starts without the computer-vision
packages. When they are missing, detect_tray() raises DetectorUnavailable and
the API answers 503, so the frontend can fall back to the older tray list.

Install the optional packages (requirements-cv.txt):
    ultralytics (YOLOE-26), supervision, trackers, opencv-python

How it works:
1. Open the tray photo, keep EXIF rotation, and do not shrink it (small dials
   must stay sharp).
2. Run the open-vocabulary YOLOE-26 model with the text prompts
   "watch", "watch face" and "clock" at confidence 0.08. The first run
   downloads yoloe-26n-seg.pt and mobileclip2_b.ts into the current working
   directory. Small tray watches score low; raise TRAY_CONF only if you see
   false boxes, lower it if watches are missed.
3. For wide photos (width > 1400 px) or when high_density is asked, cut the
   photo into overlapping square tiles with supervision.InferenceSlicer, so
   small watches in a wide tray are still found.
4. Return each box as a share of the image (0..1), clamped to the image edges.

It only finds boxes. It does not guess a price or a brand. The user enters one
tray asking price, and each tapped box is sent to POST /api/scan as usual.
"""

from __future__ import annotations

from io import BytesIO
import os
import threading

from PIL import Image, ImageOps, UnidentifiedImageError

# Tested on sample_clips/tray_watches_red.mp4 (1080x1920): YOLOE-26n scores
# small tray watches low, about 0.03-0.10, so conf 0.08 and these prompts find
# 1-2 watches per frame. "wristwatch" alone finds almost nothing. At conf 0.12
# or higher it found zero watches on the sample clip.
DEFAULT_TRAY_MODEL = "yoloe-26n-seg.pt"
DEFAULT_TRAY_PROMPT = "watch,watch face,clock"
DEFAULT_TRAY_CONF = 0.08
DEFAULT_TRAY_IMGSZ = 640

# Tiling settings for wide tray photos.
SLICE_SIZE = 1024
SLICE_OVERLAP = 128
SLICE_TRIGGER_WIDTH = 1400

# Boxes smaller than this (in pixels) are noise (strap buckles, reflections).
MIN_BOX_SIDE_PX = 12
# Safety cap, so one busy frame cannot return hundreds of boxes.
MAX_DETECTIONS = 80

_INSTALL_HINT = (
    "Tray photo detection needs the optional CV packages. "
    "Install them with: pip install -r requirements-cv.txt"
)


class DetectorUnavailable(RuntimeError):
    """Raised when the optional CV packages or model weights cannot be used."""


_model_lock = threading.Lock()
_cached_model = None
_cached_key: tuple[str, tuple[str, ...]] | None = None


def _model_name() -> str:
    """Return the YOLOE weights file name from TRAY_MODEL or the default."""
    return os.getenv("TRAY_MODEL", "").strip() or DEFAULT_TRAY_MODEL


def _prompt_terms() -> list[str]:
    """Return the open-vocabulary prompts from TRAY_PROMPT or the default."""
    raw = os.getenv("TRAY_PROMPT", DEFAULT_TRAY_PROMPT)
    terms = [term.strip() for term in raw.split(",") if term.strip()]
    return terms or ["watch"]


def _confidence() -> float:
    """Return the minimum detection confidence from TRAY_CONF (default 0.08)."""
    raw = os.getenv("TRAY_CONF", "").strip()
    if not raw:
        return DEFAULT_TRAY_CONF
    try:
        return min(1.0, max(0.0, float(raw)))
    except ValueError:
        return DEFAULT_TRAY_CONF


def _imgsz() -> int:
    """Return the inference image size from TRAY_IMGSZ (default 640)."""
    raw = os.getenv("TRAY_IMGSZ", "").strip()
    if not raw:
        return DEFAULT_TRAY_IMGSZ
    try:
        return max(320, int(raw))
    except ValueError:
        return DEFAULT_TRAY_IMGSZ


def normalize_boxes(
    boxes: list[tuple[float, float, float, float, float]] | list,
    width: int,
    height: int,
    min_side_px: int = MIN_BOX_SIDE_PX,
    max_boxes: int = MAX_DETECTIONS,
) -> list[dict]:
    """Turn pixel boxes into clamped 0..1 boxes, sorted top-to-bottom then left.

    Each input box is (x1, y1, x2, y2, confidence) in pixels. Boxes that fall
    partly outside the image are cut to the image edges. Tiny boxes are dropped.
    """
    if width <= 0 or height <= 0:
        return []

    cleaned: list[tuple[float, float, float, float, float]] = []
    for box in boxes:
        values = [float(v) for v in box[:4]]
        conf = float(box[4]) if len(box) > 4 else 0.0
        x1, x2 = sorted((values[0], values[2]))
        y1, y2 = sorted((values[1], values[3]))
        # Clamp to the image edges.
        x1 = min(max(x1, 0.0), float(width))
        x2 = min(max(x2, 0.0), float(width))
        y1 = min(max(y1, 0.0), float(height))
        y2 = min(max(y2, 0.0), float(height))
        if (x2 - x1) < min_side_px or (y2 - y1) < min_side_px:
            continue
        cleaned.append((x1, y1, x2, y2, conf))

    # Group boxes into rough rows (5% of the image height), then sort left to right.
    row_band = max(1.0, height * 0.05)
    cleaned.sort(key=lambda b: (int(b[1] // row_band), b[0]))
    cleaned = cleaned[:max_boxes]

    return [
        {
            "index": i,
            "x1": round(x1 / width, 4),
            "y1": round(y1 / height, 4),
            "x2": round(x2 / width, 4),
            "y2": round(y2 / height, 4),
            "confidence": round(min(max(conf, 0.0), 1.0), 3),
        }
        for i, (x1, y1, x2, y2, conf) in enumerate(cleaned)
    ]


def _load_model():
    """Load and cache the YOLOE model with the text prompts (lazy import)."""
    global _cached_model, _cached_key
    try:
        from ultralytics import YOLOE
    except ImportError as exc:
        raise DetectorUnavailable(_INSTALL_HINT) from exc

    name = _model_name()
    terms = _prompt_terms()
    key = (name, tuple(terms))
    with _model_lock:
        if _cached_model is not None and _cached_key == key:
            return _cached_model
        try:
            model = YOLOE(name)
            model.set_classes(terms)
        except Exception as exc:  # download problem, bad weights file, no torch
            raise DetectorUnavailable(
                f"Could not load the tray detector ({name}): {exc}"
            ) from exc
        _cached_model = model
        _cached_key = key
        return model


def _detect_pixel_boxes(image_bgr, high_density: bool) -> list[dict]:
    """Run YOLOE on one BGR image and return normalized boxes."""
    try:
        import numpy as np
        import supervision as sv
    except ImportError as exc:
        raise DetectorUnavailable(_INSTALL_HINT) from exc

    model = _load_model()
    conf = _confidence()
    imgsz = _imgsz()

    def run_on_tile(tile) -> "sv.Detections":
        """Detect watches on one image or tile and wrap them for supervision."""
        prediction = model.predict(tile, conf=conf, imgsz=imgsz, verbose=False)[0]
        boxes = prediction.boxes
        if boxes is None or len(boxes) == 0:
            return sv.Detections(
                xyxy=np.empty((0, 4), dtype=float),
                confidence=np.empty((0,), dtype=float),
            )
        return sv.Detections(
            xyxy=boxes.xyxy.cpu().numpy().astype(float),
            confidence=boxes.conf.cpu().numpy().astype(float),
        )

    height, width = image_bgr.shape[:2]
    high_density = bool(high_density) or width > SLICE_TRIGGER_WIDTH
    try:
        if high_density:
            # InferenceSlicer tiles the image and moves boxes back to full-image pixels.
            slicer = sv.InferenceSlicer(
                callback=run_on_tile,
                slice_wh=(SLICE_SIZE, SLICE_SIZE),
                overlap_wh=(SLICE_OVERLAP, SLICE_OVERLAP),
            )
            detections = slicer(image_bgr)
        else:
            detections = run_on_tile(image_bgr)
    except DetectorUnavailable:
        raise
    except Exception as exc:
        raise DetectorUnavailable(f"Tray detection failed: {exc}") from exc

    pixel_boxes: list[tuple[float, float, float, float, float]] = []
    if detections is not None and len(detections) > 0:
        for i in range(len(detections)):
            x1, y1, x2, y2 = (float(v) for v in detections.xyxy[i])
            box_conf = (
                float(detections.confidence[i])
                if detections.confidence is not None
                else 0.0
            )
            pixel_boxes.append((x1, y1, x2, y2, box_conf))
    return normalize_boxes(pixel_boxes, width, height)


def detect_tray(image_bytes: bytes, high_density: bool = False) -> dict:
    """Find watches in a wide tray photo and return normalized boxes.

    Returns {"image_width", "image_height", "high_density", "watches"} where
    each watch is {"index", "x1", "y1", "x2", "y2", "confidence"} with 0..1
    coordinates. Raises DetectorUnavailable when CV packages are missing and
    ValueError for a bad image.
    """
    try:
        import numpy as np
    except ImportError as exc:
        raise DetectorUnavailable(_INSTALL_HINT) from exc

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Invalid image for tray detection.") from exc

    # Ultralytics expects BGR (like OpenCV).
    image_bgr = np.ascontiguousarray(np.asarray(rgb)[:, :, ::-1])
    watches = _detect_pixel_boxes(image_bgr, high_density)
    return {
        "image_width": rgb.width,
        "image_height": rgb.height,
        "high_density": bool(high_density) or rgb.width > SLICE_TRIGGER_WIDTH,
        "watches": watches,
    }
