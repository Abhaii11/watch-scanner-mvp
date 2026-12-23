#!/usr/bin/env python3
"""Track B: render the reel-style Market scan from one recorded watch clip.

Three beats, in order, all from the same clip:
  1. Tray pan: find watches with YOLOE-26 (open-vocabulary text prompts),
     track each watch with ByteTrack, and draw floating "Tray ask" pills.
     The ask is one number the user enters. It is never read from pixels.
  2. Caseback and dial reticle: a corner-bracket reticle for "Scanning case
     back...", then a round ring highlight for the front dial.
  3. Market scan card: a dark glass card with brand, model, era, ASKING,
     CONFIDENCE, RESALE range, EST. NET PROFIT, and the verdict badge, plus a
     floating midpoint pill beside the dial. No invented originality scores.

Beat times come from CLI flags or a JSON config file:
    {
      "caseback_start": 3.0,
      "dial_start": 4.5,
      "card_start": 6.0,
      "watch_box": [0.20, 0.25, 0.80, 0.75]
    }
"watch_box" is x1,y1,x2,y2 as 0..1 shares of the frame. It says where the
caseback / dial sits in the clip. Without it, the script uses the largest watch
found in beat 1, or a box in the middle of the frame.

Without a config, the beats start at 40%, 55% and 70% of the clip length.

Scan data for the card has three modes:
  --mode mock        demo Ruhla watch, no API call (default)
  --mode vision_api  one real Gemini scan of --scan-image, or of the dial
                     frame from the clip (this uses one API request)
  --mode json        read a saved scan, e.g. one row from data/scans.json
                     (pass --scan-json PATH; no API call)

Install the optional CV packages first:
    .venv/bin/pip install -r requirements-cv.txt
The first YOLOE run downloads yoloe-26n-seg.pt and mobileclip2_b.ts.

Examples:
    .venv/bin/python scripts/annotate_video.py sample_clips/tray_watches_red.mp4 \\
        --ask 500 --currency INR --mode mock
    .venv/bin/python scripts/annotate_video.py my_clip.mp4 \\
        --config my_reel.json --mode json --scan-json my_scan.json
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    import cv2
    import numpy as np
    import supervision as sv
    from dotenv import load_dotenv
    from trackers import ByteTrackTracker
    from ultralytics import YOLOE
except ImportError as exc:
    print(f"Missing CV dependency: {exc}")
    print("Install them with: .venv/bin/pip install -r requirements-cv.txt")
    raise SystemExit(1)

from backend.pricing import calculate_profit_and_verdict
from backend.scanner import ScannerConfigError, ScannerUpstreamError, scan_watch
from backend.schemas import CurrencyCode

load_dotenv(BASE_DIR / ".env")

# Detector and tracker defaults. On the sample tray clip (1080x1920), YOLOE-26n
# scores small watches low (about 0.03-0.10). With these prompts and conf 0.08
# it finds 1-2 watches per frame; at conf 0.12 or higher it found zero.
# If a clip has very tiny watches, try a larger model (yoloe-26s-seg.pt) or a
# lower --min-box-area.
DEFAULT_MODEL_FILE = "yoloe-26n-seg.pt"
DEFAULT_PROMPT = "watch,watch face,clock"
DEFAULT_CONF = 0.08
DEFAULT_IMGSZ = 640
DEFAULT_MIN_BOX_AREA = 0.01

# Two overlapping boxes on the same watch (IoU above this) count as one watch.
NMS_IOU_THRESHOLD = 0.5
TRACK_MIN_IOU = 0.2
TRACK_LOST_BUFFER_FRAMES = 120

# The card slides in over this many seconds (pop-in).
CARD_POP_SECONDS = 0.4
# Beat starts as a share of the clip when no config file is given.
DEFAULT_CASEBACK_START_SHARE = 0.40
DEFAULT_DIAL_START_SHARE = 0.55
DEFAULT_CARD_START_SHARE = 0.70

# BGR colors copied from frontend/style.css so the video matches the app.
PANEL = (14, 10, 8)           # #080b10 dark glass background
BORDER = (92, 70, 54)         # faint light border on dark
TEXT = (247, 242, 238)        # #eef2f7
MUTED_TEXT = (181, 161, 147)  # #93a1b5
ACCENT = (255, 140, 79)       # #4f8cff blue reticle
CYAN = (248, 189, 56)         # #38bdf8 live scan bar
GREEN = (94, 197, 34)         # #22c55e
RED = (68, 68, 239)           # #ef4444
DARK_TEXT = (10, 14, 20)

# (background, text) colors for each verdict badge.
VERDICT_COLORS = {
    "BUY": (GREEN, (8, 22, 8)),
    "CHECK_FIRST": ((11, 158, 245), DARK_TEXT),
    "PASS": (RED, (255, 255, 255)),
    "RETAKE": ((139, 116, 100), DARK_TEXT),
}
VERDICT_LABELS = {
    "BUY": "BUY",
    "CHECK_FIRST": "CHECK FIRST",
    "PASS": "PASS",
    "RETAKE": "RETAKE",
}


@dataclass
class ClipScan:
    """Everything the renderer needs to draw the card, in display currency."""

    brand: str
    model: str
    era: str
    confidence: str
    asking_price: float
    currency: str
    resale_working_min: float
    resale_working_max: float
    estimated_net_profit_working: float | None
    verdict: str
    source: str


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Read command-line options."""
    parser = argparse.ArgumentParser(
        description="Render the reel-style Market scan from a recorded watch clip.",
    )
    parser.add_argument("input", help="Path to the recorded clip (mp4/mov).")
    parser.add_argument(
        "--output",
        default=None,
        help="Output video path (default: out/<clip name>_hud.mp4).",
    )
    parser.add_argument(
        "--mode",
        choices=["mock", "vision_api", "json"],
        default="mock",
        help="Where the card's scan data comes from (default: mock, no API call).",
    )
    parser.add_argument(
        "--scan-json",
        default=None,
        help="Saved scan JSON for --mode json (a ScanResult, or a list of them).",
    )
    parser.add_argument(
        "--scan-image",
        default=None,
        help="Watch photo for --mode vision_api (default: the dial frame from the clip).",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="JSON file with caseback_start, dial_start, card_start, watch_box.",
    )
    parser.add_argument(
        "--caseback-start",
        type=float,
        default=None,
        help="Seconds when the caseback reticle starts (overrides config).",
    )
    parser.add_argument(
        "--dial-start",
        type=float,
        default=None,
        help="Seconds when the dial ring starts (overrides config).",
    )
    parser.add_argument(
        "--card-start",
        type=float,
        default=None,
        help="Seconds when the Market scan card pops in (overrides config).",
    )
    parser.add_argument(
        "--watch-box",
        default=None,
        help="Box for the caseback/dial beats: x1,y1,x2,y2 as 0..1 shares of the frame.",
    )
    parser.add_argument(
        "--ask",
        type=float,
        default=1000.0,
        help="Seller asking price for the watch (default: 1000).",
    )
    parser.add_argument(
        "--currency",
        choices=["INR", "USD"],
        default=os.getenv("DEFAULT_CURRENCY", "INR"),
        help="Display currency (default: DEFAULT_CURRENCY from .env).",
    )
    parser.add_argument(
        "--confidence",
        choices=["low", "medium", "high"],
        default="medium",
        help="Estimate confidence for --mode mock (default: medium).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL_FILE,
        help=f"YOLOE weights file (default: {DEFAULT_MODEL_FILE}).",
    )
    parser.add_argument(
        "--prompt",
        default=DEFAULT_PROMPT,
        help=f'Open-vocabulary class names, comma-separated (default: "{DEFAULT_PROMPT}").',
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=DEFAULT_CONF,
        help=f"Minimum detection confidence, 0-1 (default: {DEFAULT_CONF}).",
    )
    parser.add_argument(
        "--imgsz",
        type=int,
        default=DEFAULT_IMGSZ,
        help=f"Detection image size in pixels (default: {DEFAULT_IMGSZ}).",
    )
    parser.add_argument(
        "--min-box-area",
        type=float,
        default=DEFAULT_MIN_BOX_AREA,
        help=(
            f"Drop boxes smaller than this share of the frame (0-1, default: "
            f"{DEFAULT_MIN_BOX_AREA}; drops strap buckles and reflections)."
        ),
    )
    parser.add_argument(
        "--track-iou",
        type=float,
        default=TRACK_MIN_IOU,
        help=f"Min box overlap to keep a track ID (default: {TRACK_MIN_IOU}).",
    )
    parser.add_argument(
        "--lost-buffer",
        type=int,
        default=TRACK_LOST_BUFFER_FRAMES,
        help=f"Frames a lost track stays alive (default: {TRACK_LOST_BUFFER_FRAMES}).",
    )
    parser.add_argument(
        "--min-frames",
        type=int,
        default=2,
        help="Frames a watch must be seen before it gets an ID (default: 2).",
    )
    parser.add_argument(
        "--codec",
        default="mp4v",
        help='OpenCV video codec fourcc (default: mp4v; try avc1 for H.264).',
    )
    return parser.parse_args(argv)


# ---------- Small drawing helpers ----------

def format_money(amount: float, currency: str) -> str:
    """Format a price with ASCII only (cv2.putText cannot draw the rupee sign)."""
    if currency == "INR":
        return f"Rs {amount:,.0f}"
    return f"${amount:,.2f}"


def _ui_scale(width: int) -> float:
    """Scale text and padding so the HUD fits small and large videos."""
    return max(0.75, min(2.0, width / 1080.0))


def _text_size(text: str, scale: float, thickness: int) -> tuple[int, int]:
    """Return the pixel width and height of a text line."""
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    return w, h


def _fit_font(text: str, font: float, thickness: int, max_w: int) -> float:
    """Shrink a font size until the text fits in max_w pixels."""
    while font > 0.3 and _text_size(text, font, thickness)[0] > max_w:
        font -= 0.04
    return font


def _blend_panel(frame: np.ndarray, x: int, y: int, w: int, h: int, color: tuple, alpha: float) -> None:
    """Paint a semi-transparent dark panel, clipped to the frame edges."""
    fh, fw = frame.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(fw, x + w), min(fh, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    region = frame[y0:y1, x0:x1]
    panel = np.full_like(region, color, dtype=np.uint8)
    frame[y0:y1, x0:x1] = cv2.addWeighted(region, 1.0 - alpha, panel, alpha, 0)


def _rounded_rect(frame: np.ndarray, x1: int, y1: int, x2: int, y2: int, radius: int, color: tuple) -> None:
    """Fill a rounded rectangle (used for pills)."""
    x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
    if x2 <= x1 or y2 <= y1:
        return
    radius = int(max(0, min(radius, (x2 - x1) // 2, (y2 - y1) // 2)))
    if radius == 0:
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, -1, cv2.LINE_AA)
        return
    cv2.rectangle(frame, (x1 + radius, y1), (x2 - radius, y2), color, -1, cv2.LINE_AA)
    cv2.rectangle(frame, (x1, y1 + radius), (x2, y2 - radius), color, -1, cv2.LINE_AA)
    for cx, cy in (
        (x1 + radius, y1 + radius),
        (x2 - radius, y1 + radius),
        (x1 + radius, y2 - radius),
        (x2 - radius, y2 - radius),
    ):
        cv2.circle(frame, (cx, cy), radius, color, -1, cv2.LINE_AA)


def _rounded_border(
    frame: np.ndarray, x1: int, y1: int, x2: int, y2: int, radius: int, color: tuple, thickness: int = 1
) -> None:
    """Draw a thin rounded outline around a panel."""
    radius = int(min(radius, (x2 - x1) // 2, (y2 - y1) // 2))
    cv2.line(frame, (x1 + radius, y1), (x2 - radius, y1), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x1 + radius, y2), (x2 - radius, y2), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x1, y1 + radius), (x1, y2 - radius), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (x2, y1 + radius), (x2, y2 - radius), color, thickness, cv2.LINE_AA)
    cv2.ellipse(frame, (x1 + radius, y1 + radius), (radius, radius), 0, 180, 270, color, thickness, cv2.LINE_AA)
    cv2.ellipse(frame, (x2 - radius, y1 + radius), (radius, radius), 0, 270, 360, color, thickness, cv2.LINE_AA)
    cv2.ellipse(frame, (x2 - radius, y2 - radius), (radius, radius), 0, 0, 90, color, thickness, cv2.LINE_AA)
    cv2.ellipse(frame, (x1 + radius, y2 - radius), (radius, radius), 0, 90, 180, color, thickness, cv2.LINE_AA)


def _pill_size(text: str, scale: float) -> tuple[int, int, float, int]:
    """Return (box_w, box_h, font, thickness) for one rounded pill."""
    font = 0.52 * scale
    thickness = max(1, int(round(scale)))
    tw, th = _text_size(text, font, thickness)
    return tw + int(20 * scale), th + int(12 * scale), font, thickness


def _draw_pill(
    frame: np.ndarray, x: int, y: int, text: str, bg: tuple, fg: tuple, scale: float
) -> tuple[int, int]:
    """Draw a rounded pill at top-left (x, y). Returns its (width, height)."""
    box_w, box_h, font, thickness = _pill_size(text, scale)
    _, th = _text_size(text, font, thickness)
    _rounded_rect(frame, x, y, x + box_w, y + box_h, box_h // 2, bg)
    cv2.putText(
        frame,
        text,
        (x + int(10 * scale), y + (box_h + th) // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        font,
        fg,
        thickness,
        cv2.LINE_AA,
    )
    return box_w, box_h


def _corner_brackets(
    frame: np.ndarray, x1: int, y1: int, x2: int, y2: int, size: int, color: tuple, thickness: int
) -> None:
    """Draw four L-shaped reticle corners around a box."""
    corners = ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1))
    for cx, cy, dx, dy in corners:
        cv2.line(frame, (cx, cy), (cx + dx * size, cy), color, thickness, cv2.LINE_AA)
        cv2.line(frame, (cx, cy), (cx, cy + dy * size), color, thickness, cv2.LINE_AA)


def draw_top_bar(frame: np.ndarray, left_text: str, right_text: str, scale: float) -> None:
    """Draw the Market scan header bar across the top of the frame."""
    fw = frame.shape[1]
    bar_h = int(46 * scale)
    _blend_panel(frame, 0, 0, fw, bar_h, PANEL, 0.82)

    mid_y = bar_h // 2
    cv2.circle(frame, (int(18 * scale), mid_y), max(4, int(5 * scale)), RED, -1, cv2.LINE_AA)
    font = 0.52 * scale
    thickness = max(1, int(round(scale)))
    _, lh = _text_size(left_text, font, thickness)
    cv2.putText(
        frame,
        left_text,
        (int(32 * scale), mid_y + lh // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        font,
        TEXT,
        thickness,
        cv2.LINE_AA,
    )
    if right_text:
        rw, rh = _text_size(right_text, font, thickness)
        cv2.putText(
            frame,
            right_text,
            (fw - rw - int(16 * scale), mid_y + rh // 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            font,
            MUTED_TEXT,
            thickness,
            cv2.LINE_AA,
        )


# ---------- Beat 1: tray pan with floating pills ----------

def draw_tray_frame(
    frame: np.ndarray, tracked, ask: float, currency: str, scale: float
) -> None:
    """Draw a thin box and a 'Tray ask' pill on every tracked watch."""
    count = len(tracked) if tracked is not None else 0
    fh, fw = frame.shape[:2]
    thickness = max(2, int(round(2 * scale)))
    ask_text = f"Tray ask {format_money(ask, currency)}"
    pill_w, pill_h, _, _ = _pill_size(ask_text, scale)

    for i in range(count):
        x1, y1, x2, y2 = (int(v) for v in tracked.xyxy[i])
        box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
        corner = int(max(14 * scale, min(box_w, box_h) * 0.22))
        corner = min(corner, box_w // 2, box_h // 2)
        _corner_brackets(frame, x1, y1, x2, y2, corner, CYAN, thickness)

        px = max(int(4 * scale), min(x1, fw - pill_w - int(4 * scale)))
        py = y1 - pill_h - int(4 * scale)
        if py < int(50 * scale):
            py = min(y2 + int(4 * scale), fh - pill_h - int(4 * scale))
        _draw_pill(frame, px, py, ask_text, PANEL, TEXT, scale)

    if count == 0:
        left = "MARKET SCAN  |  SCANNING TRAY..."
    else:
        noun = "WATCH" if count == 1 else "WATCHES"
        left = f"MARKET SCAN  |  {count} {noun} DETECTED"
    draw_top_bar(frame, left, f"TRAY ASK {format_money(ask, currency)}", scale)


# ---------- Beat 2: caseback reticle and dial ring ----------

def draw_scan_reticle(
    frame: np.ndarray,
    box_px: tuple[int, int, int, int],
    label: str,
    scale: float,
    frame_index: int,
    ring: bool,
) -> None:
    """Draw the caseback corner reticle (ring=False) or the dial ring (ring=True)."""
    x1, y1, x2, y2 = box_px
    fh, fw = frame.shape[:2]
    box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
    thickness = max(2, int(round(2 * scale)))

    if ring:
        center = ((x1 + x2) // 2, (y1 + y2) // 2)
        axes = (max(8, int(box_w * 0.40)), max(8, int(box_h * 0.40)))
        cv2.ellipse(frame, center, axes, 0, 0, 360, ACCENT, thickness, cv2.LINE_AA)
        start = (frame_index * 5) % 360
        cv2.ellipse(frame, center, axes, 0, start, start + 70, CYAN, thickness + 1, cv2.LINE_AA)
    else:
        corner = int(max(16 * scale, min(box_w, box_h) * 0.22))
        corner = min(corner, box_w // 2, box_h // 2)
        _corner_brackets(frame, x1, y1, x2, y2, corner, ACCENT, thickness)
        scan_y = y1 + (frame_index * max(2, box_h // 45)) % box_h
        cv2.line(
            frame,
            (x1 + corner // 2, scan_y),
            (x2 - corner // 2, scan_y),
            CYAN,
            max(1, thickness - 1),
            cv2.LINE_AA,
        )

    pill_w, pill_h, _, _ = _pill_size(label, scale)
    px = max(int(6 * scale), min(x1, fw - pill_w - int(6 * scale)))
    py = y2 + int(8 * scale)
    if py + pill_h > fh - int(6 * scale):
        py = max(int(52 * scale), y1 - pill_h - int(8 * scale))
    _draw_pill(frame, px, py, label, PANEL, TEXT, scale)


# ---------- Beat 3: Market scan card + midpoint pill ----------

def draw_market_card(
    frame: np.ndarray,
    scan: ClipScan,
    box_px: tuple[int, int, int, int],
    progress: float,
    scale: float,
) -> None:
    """Draw the dark glass Market scan card that slides up, plus midpoint pill."""
    fh, fw = frame.shape[:2]
    gap = int(14 * scale)
    pad = int(20 * scale)
    thickness = max(1, int(round(scale)))
    big_thickness = thickness + 1
    label_font = 0.48 * scale
    value_font = 0.70 * scale
    era_font = 0.50 * scale
    row_h = int(38 * scale)

    card_w = min(fw - 2 * gap, int(640 * scale))
    inner_w = card_w - 2 * pad

    title = f"{scan.brand} - {scan.model}"
    head_font = _fit_font(title, 0.95 * scale, big_thickness, inner_w)
    _, title_h = _text_size(title, head_font, big_thickness)
    era_text = scan.era or " "
    _, era_h = _text_size(era_text, era_font, thickness)

    top_row_h = int(32 * scale)
    card_h = (
        pad
        + top_row_h
        + int(8 * scale)
        + title_h
        + int(6 * scale)
        + era_h
        + int(16 * scale)
        + 1
        + int(14 * scale)
        + row_h * 4
        + pad
        - int(6 * scale)
    )

    # Pop-in: slide up from a little below the final spot.
    clamped = max(0.0, min(1.0, progress))
    slide = int((1.0 - clamped) * 46 * scale)
    card_x = (fw - card_w) // 2
    card_y = int(58 * scale) + slide
    card_y = max(int(52 * scale), min(card_y, fh - card_h - gap))

    _blend_panel(frame, card_x, card_y, card_w, card_h, PANEL, 0.9)
    _rounded_border(frame, card_x, card_y, card_x + card_w, card_y + card_h, int(16 * scale), BORDER)

    cur_y = card_y + pad

    # Header row: "MARKET SCAN" on the left, verdict badge on the right.
    header_text = "MARKET SCAN"
    _, header_h = _text_size(header_text, label_font, thickness)
    cv2.putText(
        frame,
        header_text,
        (card_x + pad, cur_y + header_h),
        cv2.FONT_HERSHEY_SIMPLEX,
        label_font,
        CYAN,
        thickness,
        cv2.LINE_AA,
    )
    pill_bg, pill_fg = VERDICT_COLORS.get(scan.verdict, VERDICT_COLORS["RETAKE"])
    pill_text = VERDICT_LABELS.get(scan.verdict, "PASS")
    badge_w, badge_h, _, _ = _pill_size(pill_text, scale)
    _draw_pill(
        frame,
        card_x + card_w - pad - badge_w,
        cur_y + (top_row_h - badge_h) // 2,
        pill_text,
        pill_bg,
        pill_fg,
        scale,
    )
    cur_y += top_row_h + int(8 * scale)

    # Brand - model, then era.
    cv2.putText(
        frame,
        title,
        (card_x + pad, cur_y + title_h),
        cv2.FONT_HERSHEY_SIMPLEX,
        head_font,
        TEXT,
        big_thickness,
        cv2.LINE_AA,
    )
    cur_y += title_h + int(6 * scale)
    cv2.putText(
        frame,
        era_text,
        (card_x + pad, cur_y + era_h),
        cv2.FONT_HERSHEY_SIMPLEX,
        era_font,
        MUTED_TEXT,
        thickness,
        cv2.LINE_AA,
    )
    cur_y += era_h + int(16 * scale)
    cv2.line(frame, (card_x + pad, cur_y), (card_x + card_w - pad, cur_y), BORDER, 1, cv2.LINE_AA)
    cur_y += int(14 * scale)

    # Four data rows: label left, value right.
    if scan.resale_working_max > 0 and scan.verdict != "RETAKE":
        range_text = (
            f"{format_money(scan.resale_working_min, scan.currency)} - "
            f"{format_money(scan.resale_working_max, scan.currency)}"
        )
    else:
        range_text = "N/A"
    profit = scan.estimated_net_profit_working
    if profit is None:
        profit_text, profit_color = "N/A", MUTED_TEXT
    else:
        profit_text = format_money(profit, scan.currency)
        profit_color = GREEN if profit >= 0 else RED

    rows = [
        ("ASKING", format_money(scan.asking_price, scan.currency), TEXT),
        ("CONFIDENCE", str(scan.confidence).upper(), TEXT),
        ("RESALE", range_text, TEXT),
        ("EST. NET PROFIT", profit_text, profit_color),
    ]
    for label, value, value_color in rows:
        _, lh = _text_size(label, label_font, thickness)
        max_value_w = inner_w - _text_size(label, label_font, thickness)[0] - int(12 * scale)
        v_font = _fit_font(value, value_font, thickness + 1, max(10, max_value_w))
        vw, vh = _text_size(value, v_font, thickness + 1)
        cv2.putText(
            frame,
            label,
            (card_x + pad, cur_y + (row_h + lh) // 2 - int(2 * scale)),
            cv2.FONT_HERSHEY_SIMPLEX,
            label_font,
            MUTED_TEXT,
            thickness,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            value,
            (card_x + card_w - pad - vw, cur_y + (row_h + vh) // 2 - int(2 * scale)),
            cv2.FONT_HERSHEY_SIMPLEX,
            v_font,
            value_color,
            thickness + 1,
            cv2.LINE_AA,
        )
        cur_y += row_h

    # Floating midpoint pill beside the dial.
    if scan.resale_working_max > 0 and scan.resale_working_min > 0 and scan.verdict != "RETAKE":
        midpoint = (scan.resale_working_min + scan.resale_working_max) / 2.0
        mid_text = f"~ {format_money(midpoint, scan.currency)}"
        mid_w, mid_h, _, _ = _pill_size(mid_text, scale)
        bx1, by1, bx2, by2 = box_px
        px = bx2 + int(10 * scale)
        if px + mid_w > fw - int(6 * scale):
            px = bx1 - mid_w - int(10 * scale)
        px = max(int(6 * scale), min(px, fw - mid_w - int(6 * scale)))
        py = max(int(52 * scale), min(by1, fh - mid_h - int(6 * scale)))
        _draw_pill(frame, px, py, mid_text, CYAN, DARK_TEXT, scale)


# ---------- Config, scan data, and detection ----------

def load_config(path: str | None) -> dict:
    """Read the optional JSON clip config (beat times and watch box)."""
    if not path:
        return {}
    config_path = Path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Config file is not valid JSON: {config_path} ({exc})") from exc
    if not isinstance(data, dict):
        raise SystemExit("Config file must contain a JSON object.")
    return data


def parse_watch_box(raw) -> tuple[float, float, float, float] | None:
    """Parse x1,y1,x2,y2 (0..1) from a string or list, clamped to the frame."""
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)) and len(raw) == 4:
        values = [float(v) for v in raw]
    else:
        parts = [p.strip() for p in str(raw).split(",") if p.strip()]
        if len(parts) != 4:
            raise SystemExit("--watch-box needs four numbers: x1,y1,x2,y2 (0..1).")
        values = [float(p) for p in parts]
    x1, x2 = sorted((values[0], values[2]))
    y1, y2 = sorted((values[1], values[3]))
    x1, x2 = min(max(x1, 0.0), 1.0), min(max(x2, 0.0), 1.0)
    y1, y2 = min(max(y1, 0.0), 1.0), min(max(y2, 0.0), 1.0)
    if (x2 - x1) < 0.02 or (y2 - y1) < 0.02:
        raise SystemExit("--watch-box is too small or outside the frame (use 0..1 shares).")
    return (x1, y1, x2, y2)


def resolve_timeline(args: argparse.Namespace, config: dict, duration: float) -> dict:
    """Return caseback_start, dial_start, card_start (seconds) with checks."""
    def pick(cli_value, key: str, share: float) -> float:
        if cli_value is not None:
            return float(cli_value)
        if key in config and config[key] is not None:
            return float(config[key])
        return round(duration * share, 3)

    caseback_start = pick(args.caseback_start, "caseback_start", DEFAULT_CASEBACK_START_SHARE)
    dial_start = pick(args.dial_start, "dial_start", DEFAULT_DIAL_START_SHARE)
    card_start = pick(args.card_start, "card_start", DEFAULT_CARD_START_SHARE)

    if caseback_start < 0 or dial_start < 0 or card_start < 0:
        raise SystemExit("Beat start times must be 0 or more.")
    if not (caseback_start <= dial_start <= card_start):
        raise SystemExit(
            "Beat times must be in order: caseback_start <= dial_start <= card_start "
            f"(got {caseback_start}, {dial_start}, {card_start})."
        )
    if duration > 0 and card_start >= duration:
        raise SystemExit(
            f"card_start ({card_start}s) must be inside the clip ({duration:.2f}s)."
        )
    return {
        "caseback_start": caseback_start,
        "dial_start": dial_start,
        "card_start": card_start,
    }


def _scan_from_ident(ident, ask: float, currency: CurrencyCode, source: str, ask_override=None) -> ClipScan:
    """Run deterministic pricing on a scanner result and wrap it for drawing."""
    asking = ask if ask_override is None else ask_override
    profit = calculate_profit_and_verdict(
        asking_price=asking,
        currency=currency,
        resale_working_min_usd=ident.resale_working_min_usd,
        resale_working_max_usd=ident.resale_working_max_usd,
        resale_parts_min_usd=ident.resale_parts_min_usd,
        resale_parts_max_usd=ident.resale_parts_max_usd,
        confidence=ident.confidence,
        is_single_watch=ident.is_single_watch,
    )
    return ClipScan(
        brand=ident.brand,
        model=ident.model,
        era=ident.era,
        confidence=ident.confidence,
        asking_price=profit.asking_price,
        currency=currency,
        resale_working_min=profit.resale_working_min,
        resale_working_max=profit.resale_working_max,
        estimated_net_profit_working=profit.estimated_net_profit_working,
        verdict=profit.verdict,
        source=source,
    )


def _frame_jpeg_bytes(input_path: Path, seconds: float) -> bytes | None:
    """Grab one frame at 'seconds' from the clip as JPEG bytes (separate reader)."""
    capture = cv2.VideoCapture(str(input_path))
    try:
        if not capture.isOpened():
            return None
        capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, seconds) * 1000.0)
        ok, frame = capture.read()
        if not ok or frame is None:
            return None
        ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return encoded.tobytes() if ok else None
    finally:
        capture.release()


def build_clip_scan(
    args: argparse.Namespace, input_path: Path, dial_start: float, card_start: float
) -> ClipScan:
    """Build the card data for mock, vision_api, or json mode."""
    currency: CurrencyCode = args.currency

    if args.mode == "json":
        if not args.scan_json:
            raise SystemExit("--mode json needs --scan-json PATH (a saved scan JSON file).")
        scan_path = Path(args.scan_json)
        if not scan_path.exists():
            raise SystemExit(f"Scan JSON not found: {scan_path}")
        try:
            raw = json.loads(scan_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Scan JSON is not valid JSON: {scan_path} ({exc})") from exc
        if isinstance(raw, list):
            if not raw:
                raise SystemExit("Scan JSON list is empty.")
            raw = raw[0]
        if not isinstance(raw, dict) or "resale_working_min" not in raw:
            raise SystemExit(
                "--scan-json must be a saved scan object (for example one row from data/scans.json)."
            )
        profit = raw.get("estimated_net_profit_working")
        return ClipScan(
            brand=str(raw.get("brand", "Unknown")),
            model=str(raw.get("model", "")),
            era=str(raw.get("era", "")),
            confidence=str(raw.get("confidence", "low")),
            asking_price=float(raw.get("asking_price", 0.0)),
            currency=str(raw.get("currency", currency)),
            resale_working_min=float(raw.get("resale_working_min", 0.0)),
            resale_working_max=float(raw.get("resale_working_max", 0.0)),
            estimated_net_profit_working=float(profit) if isinstance(profit, (int, float)) else None,
            verdict=str(raw.get("verdict", "RETAKE")),
            source="json",
        )

    if args.mode == "mock":
        ident = scan_watch(b"", None, mode="mock")
        return _scan_from_ident(ident, args.ask, currency, "mock")

    # mode == "vision_api": one real Gemini scan for the whole clip.
    if args.scan_image:
        image_path = Path(args.scan_image)
        if not image_path.exists():
            raise SystemExit(f"Scan image not found: {image_path}")
        image_bytes = image_path.read_bytes()
    else:
        image_bytes = _frame_jpeg_bytes(input_path, (dial_start + card_start) / 2.0)
        if not image_bytes:
            raise SystemExit(
                "Could not read a frame for the vision_api scan. Pass --scan-image or --mode mock."
            )
    try:
        ident = scan_watch(image_bytes, None, mode="vision_api")
    except (ScannerConfigError, ScannerUpstreamError, ValueError, NotImplementedError) as exc:
        raise SystemExit(f"vision_api scan failed: {exc}") from exc
    return _scan_from_ident(ident, args.ask, currency, ident.model_used or "vision_api")


def detect_watches(
    model, frame: np.ndarray, conf: float, imgsz: int, min_box_area: float = 0.0
) -> sv.Detections:
    """Run YOLOE-26 on one frame and return supervision Detections."""
    prediction = model.predict(frame, conf=conf, imgsz=imgsz, verbose=False)[0]
    boxes = prediction.boxes
    if boxes is None or len(boxes) == 0:
        return sv.Detections(
            xyxy=np.empty((0, 4), dtype=float),
            confidence=np.empty((0,), dtype=float),
        )
    detections = sv.Detections(
        xyxy=boxes.xyxy.cpu().numpy().astype(float),
        confidence=boxes.conf.cpu().numpy().astype(float),
    )
    # Remove duplicate boxes on the same watch before tracking.
    detections = detections.with_nms(threshold=NMS_IOU_THRESHOLD, class_agnostic=True)
    if min_box_area > 0 and len(detections) > 0:
        fh, fw = frame.shape[:2]
        xyxy = detections.xyxy
        areas = (xyxy[:, 2] - xyxy[:, 0]) * (xyxy[:, 3] - xyxy[:, 1])
        detections = detections[areas >= min_box_area * fw * fh]
    return detections


def _largest_box(tracked) -> tuple[int, int, int, int] | None:
    """Return the pixel box of the largest tracked watch, or None."""
    if tracked is None or len(tracked) == 0:
        return None
    areas = (tracked.xyxy[:, 2] - tracked.xyxy[:, 0]) * (tracked.xyxy[:, 3] - tracked.xyxy[:, 1])
    i = int(np.argmax(areas))
    return tuple(int(v) for v in tracked.xyxy[i])


def annotate_video(args: argparse.Namespace) -> Path:
    """Read the clip frame by frame, draw the three beats, and save the MP4."""
    input_path = Path(args.input)
    if not input_path.exists():
        raise SystemExit(f"Input video not found: {input_path}")

    output_path = (
        Path(args.output)
        if args.output
        else BASE_DIR / "out" / f"{input_path.stem}_hud.mp4"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        raise SystemExit(f"Could not open video: {input_path}")
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) or None
    if width <= 0 or height <= 0:
        raise SystemExit("Video has no readable frames.")
    duration = (total_frames / fps) if total_frames else 20.0

    config = load_config(args.config)
    timeline = resolve_timeline(args, config, duration)
    watch_box_cfg = parse_watch_box(
        args.watch_box if args.watch_box is not None else config.get("watch_box")
    )

    scan = build_clip_scan(
        args, input_path, timeline["dial_start"], timeline["card_start"]
    )

    prompt_terms = [term.strip() for term in args.prompt.split(",") if term.strip()]
    if not prompt_terms:
        raise SystemExit("Give at least one prompt term with --prompt.")
    print(
        f"Loading YOLOE model: {args.model} (prompts: {prompt_terms!r}, "
        f"conf: {args.conf}, imgsz: {args.imgsz})"
    )
    model = YOLOE(args.model)
    model.set_classes(prompt_terms)

    # ByteTrack needs the same low threshold for starting and keeping tracks.
    tracker = ByteTrackTracker(
        frame_rate=fps,
        track_activation_threshold=args.conf,
        high_conf_det_threshold=args.conf,
        minimum_iou_threshold=args.track_iou,
        lost_track_buffer=args.lost_buffer,
        minimum_consecutive_frames=args.min_frames,
    )

    print(
        f"Scan source: {scan.source} | {scan.brand} {scan.model} | "
        f"ask {format_money(scan.asking_price, scan.currency)} | verdict {scan.verdict}"
    )
    print(
        "Beats (seconds): tray 0-{cb:.2f}, caseback {cb:.2f}-{ds:.2f}, "
        "dial {ds:.2f}-{cs:.2f}, card {cs:.2f}-end".format(
            cb=timeline["caseback_start"],
            ds=timeline["dial_start"],
            cs=timeline["card_start"],
        )
    )
    video_info = sv.VideoInfo(width=width, height=height, fps=fps, total_frames=total_frames)
    print(f"Rendering {total_frames or '?'} frames at {width}x{height} -> {output_path}")

    scale = _ui_scale(width)
    default_focus = (int(width * 0.18), int(height * 0.25), int(width * 0.82), int(height * 0.78))
    focus_box: tuple[int, int, int, int] = default_focus
    if watch_box_cfg:
        focus_box = (
            int(watch_box_cfg[0] * width),
            int(watch_box_cfg[1] * height),
            int(watch_box_cfg[2] * width),
            int(watch_box_cfg[3] * height),
        )

    frame_index = 0
    tracked_frames = 0
    tray_frames = 0
    seen_ids: set[int] = set()
    card_shown = False

    with sv.VideoSink(str(output_path), video_info, codec=args.codec) as sink:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            t = frame_index / fps

            if t < timeline["caseback_start"]:
                # Beat 1: tray pan with tracked watches and Tray ask pills.
                tray_frames += 1
                detections = detect_watches(
                    model, frame, args.conf, args.imgsz, args.min_box_area
                )
                tracked = tracker.update(detections)
                if tracked.tracker_id is not None and len(tracked) > 0:
                    tracked = tracked[tracked.tracker_id >= 0]
                if len(tracked) > 0:
                    tracked_frames += 1
                    seen_ids.update(int(tid) for tid in tracked.tracker_id)
                    if not watch_box_cfg:
                        largest = _largest_box(tracked)
                        if largest:
                            focus_box = largest
                draw_tray_frame(frame, tracked, scan.asking_price, scan.currency, scale)
            elif t < timeline["dial_start"]:
                # Beat 2a: caseback corner-bracket reticle.
                draw_scan_reticle(frame, focus_box, "Scanning case back...", scale, frame_index, ring=False)
                draw_top_bar(frame, "MARKET SCAN  |  CASE BACK", "SCANNING", scale)
            elif t < timeline["card_start"]:
                # Beat 2b: front dial ring highlight.
                draw_scan_reticle(frame, focus_box, "Scanning dial...", scale, frame_index, ring=True)
                draw_top_bar(frame, "MARKET SCAN  |  DIAL", "SCANNING", scale)
            else:
                # Beat 3: Market scan card pops in, midpoint pill beside the dial.
                card_shown = True
                progress = (t - timeline["card_start"]) / CARD_POP_SECONDS
                draw_market_card(frame, scan, focus_box, progress, scale)
                draw_top_bar(frame, "MARKET SCAN", f"ASK {format_money(scan.asking_price, scan.currency)}", scale)

            sink.write_frame(frame)
            frame_index += 1
            if frame_index % 30 == 0 or frame_index == total_frames:
                print(f"  frame {frame_index}/{total_frames or '?'}", end="\r", flush=True)

    capture.release()
    print()
    print(
        f"Tray beat: {tray_frames} frame(s), {tracked_frames} tracked with "
        f"{len(seen_ids)} unique watch IDs"
    )
    print(f"Caseback/dial beats: {'yes' if timeline['dial_start'] > timeline['caseback_start'] or timeline['card_start'] > 0 else 'no'}")
    print(f"Card beat: {'drawn' if card_shown else 'not reached (clip is shorter than card_start)'}")
    print(f"Saved: {output_path}")
    return output_path


def main(argv: list[str] | None = None) -> None:
    """Entry point for the CLI."""
    annotate_video(parse_args(argv))


if __name__ == "__main__":
    main()
