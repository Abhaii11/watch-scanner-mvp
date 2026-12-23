#!/usr/bin/env python3
"""Phase 3: track watches in a recorded tray clip and draw the Market scan HUD.

What it does:
1. Reads every frame of a recorded tray clip with OpenCV.
2. Finds each watch with YOLO-World (open-vocabulary model, prompt "wristwatch").
3. Keeps one ID per watch across frames with ByteTrack (trackers package).
4. Draws a Market scan HUD on each tracked watch: watch ID, working resale
   range, net profit, and a BUY / CHECK FIRST / PASS / RETAKE badge.
5. Writes the annotated video to --output.

Profit math comes from backend/pricing.py, so the clip uses the same fee,
repair buffer, and verdict rules as the live app. Every watch in the clip
uses the same asking price and resale estimate (see the CLI options).

Install the optional video packages first:
    .venv/bin/pip install -r requirements-video.txt

Example:
    .venv/bin/python scripts/annotate_video.py sample_clips/tray_watches_red.mp4 \\
        --ask 1000
"""

from __future__ import annotations

import argparse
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
    from ultralytics import YOLOWorld
except ImportError as exc:
    print(f"Missing video dependency: {exc}")
    print("Install them with: .venv/bin/pip install -r requirements-video.txt")
    raise SystemExit(1)

from backend.pricing import calculate_profit_and_verdict
from backend.schemas import CurrencyCode

load_dotenv(BASE_DIR / ".env")

# Two overlapping boxes on the same watch (IoU above this) count as one watch.
NMS_IOU_THRESHOLD = 0.5
# A new detection must overlap a track's predicted box by at least this much to
# keep that track's ID. A higher value stops a track from hopping to a
# neighbouring watch when the camera pans.
TRACK_MIN_IOU = 0.2
# Keep a lost track alive for 120 frames (4 s at 30 fps). If the detector misses
# a watch for a moment, it gets the same ID back instead of a new one.
TRACK_LOST_BUFFER_FRAMES = 120
# Step 10: bigger YOLO-World model + 0.12 confidence + tiny-box filter.
# On sample_clips/tray_watches_red.mp4 (232 frames) this tracked 188 frames
# (old: 139) with 10 unique IDs (old: 4). imgsz 1280/960, a second prompt
# ("watch"), and TTA did not help on this clip, so 640 + "wristwatch" stays.
DEFAULT_MODEL_FILE = "yolov8m-worldv2.pt"
DEFAULT_CONF = 0.12
DEFAULT_MIN_BOX_AREA = 0.06

# BGR colors copied from frontend/style.css so the video matches the app.
PANEL = (14, 10, 8)           # #080b10 dark glass background
BORDER = (92, 70, 54)         # faint light border on dark
TEXT = (247, 242, 238)        # #eef2f7
MUTED_TEXT = (181, 161, 147)  # #93a1b5
ACCENT = (255, 140, 79)       # #4f8cff blue reticle
CYAN = (248, 189, 56)         # #38bdf8 live scan bar
GREEN = (94, 197, 34)         # #22c55e
RED = (68, 68, 239)           # #ef4444

# (background, text) colors for each verdict badge.
VERDICT_COLORS = {
    "BUY": (GREEN, (8, 22, 8)),
    "CHECK_FIRST": ((11, 158, 245), (10, 14, 20)),
    "PASS": (RED, (255, 255, 255)),
    "RETAKE": ((139, 116, 100), (10, 14, 20)),
}
VERDICT_LABELS = {
    "BUY": "BUY",
    "CHECK_FIRST": "CHECK FIRST",
    "PASS": "PASS",
    "RETAKE": "RETAKE",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Read command-line options."""
    parser = argparse.ArgumentParser(
        description="Track watches in a tray clip and draw the Market scan HUD.",
    )
    parser.add_argument("input", help="Path to the recorded tray clip (mp4/mov).")
    parser.add_argument(
        "--output",
        default=None,
        help="Output video path (default: out/<clip name>_hud.mp4).",
    )
    parser.add_argument(
        "--ask",
        type=float,
        default=1000.0,
        help="Seller asking price for every tracked watch (default: 1000).",
    )
    parser.add_argument(
        "--currency",
        choices=["INR", "USD"],
        default=os.getenv("DEFAULT_CURRENCY", "INR"),
        help="Display currency (default: DEFAULT_CURRENCY from .env).",
    )
    # Demo estimate defaults match the mock Ruhla watch in backend/scanner.py.
    parser.add_argument("--working-min", type=float, default=185.0, help="Working resale low, USD.")
    parser.add_argument("--working-max", type=float, default=235.0, help="Working resale high, USD.")
    parser.add_argument("--parts-min", type=float, default=60.0, help="Parts resale low, USD.")
    parser.add_argument("--parts-max", type=float, default=100.0, help="Parts resale high, USD.")
    parser.add_argument(
        "--confidence",
        choices=["low", "medium", "high"],
        default="medium",
        help="Estimate confidence used for the verdict (default: medium).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL_FILE,
        help=f"YOLO-World weights file (default: {DEFAULT_MODEL_FILE}).",
    )
    parser.add_argument(
        "--prompt",
        default="wristwatch",
        help='Open-vocabulary class names, comma-separated (default: "wristwatch").',
    )
    parser.add_argument(
        "--conf",
        type=float,
        default=DEFAULT_CONF,
        help=f"Minimum detection confidence, 0-1 (default: {DEFAULT_CONF}; watches score low).",
    )
    parser.add_argument(
        "--imgsz",
        type=int,
        default=640,
        help="Detection image size in pixels (default: 640; 1280 tested worse on the tray clip).",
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
        "--min-box-area",
        type=float,
        default=DEFAULT_MIN_BOX_AREA,
        help=(
            f"Drop boxes smaller than this share of the frame (0-1, default: {DEFAULT_MIN_BOX_AREA}; "
            "drops strap buckles and reflections)."
        ),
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


def format_money(amount: float, currency: str) -> str:
    """Format a price the same way the app does (no decimals for INR)."""
    if currency == "INR":
        return f"₹{amount:,.0f}"
    return f"${amount:,.2f}"


def _ui_scale(width: int) -> float:
    """Scale text and padding so the HUD fits small and large videos."""
    return max(0.75, min(1.5, width / 1280.0))


def _text_size(text: str, scale: float, thickness: int) -> tuple[int, int]:
    """Return the pixel width and height of a text line."""
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thickness)
    return w, h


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


def _corner_brackets(
    frame: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    size: int,
    color: tuple,
    thickness: int,
) -> None:
    """Draw four L-shaped reticle corners around a box."""
    corners = ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1))
    for cx, cy, dx, dy in corners:
        cv2.line(frame, (cx, cy), (cx + dx * size, cy), color, thickness, cv2.LINE_AA)
        cv2.line(frame, (cx, cy), (cx, cy + dy * size), color, thickness, cv2.LINE_AA)


def draw_watch_hud(
    frame: np.ndarray,
    box: np.ndarray,
    track_id: int,
    result,
    currency: str,
    frame_index: int,
    scale: float,
) -> None:
    """Draw the reticle, scanline, ID chip, and Market scan card for one watch."""
    x1, y1, x2, y2 = (int(v) for v in box)
    fh, fw = frame.shape[:2]
    box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
    thickness = max(2, int(round(2 * scale)))

    # 1. Reticle corners and box.
    corner = int(max(14 * scale, min(box_w, box_h) * 0.22))
    corner = min(corner, box_w // 2, box_h // 2)
    _corner_brackets(frame, x1, y1, x2, y2, corner, ACCENT, thickness)

    # 2. Scanline that moves down the watch as the clip plays.
    scan_y = y1 + (frame_index * max(2, box_h // 45)) % box_h
    cv2.line(
        frame,
        (x1 + corner // 2, scan_y),
        (x2 - corner // 2, scan_y),
        CYAN,
        max(1, thickness - 1),
        cv2.LINE_AA,
    )

    # 3. Small watch ID chip inside the top-left corner of the box.
    f_chip = 0.46 * scale
    chip_text = f"W-{track_id:02d}"
    cw, ch = _text_size(chip_text, f_chip, thickness)
    chip_pad = int(6 * scale)
    chip_x, chip_y = x1 + 4, y1 + 4
    _blend_panel(frame, chip_x, chip_y, cw + chip_pad * 2, ch + chip_pad * 2, PANEL, 0.85)
    cv2.putText(
        frame,
        chip_text,
        (chip_x + chip_pad, chip_y + chip_pad + ch),
        cv2.FONT_HERSHEY_SIMPLEX,
        f_chip,
        ACCENT,
        thickness,
        cv2.LINE_AA,
    )

    # 4. Market scan card text.
    f_small = 0.5 * scale
    f_head = 0.66 * scale
    th = max(1, int(round(scale)))
    pad = int(12 * scale)
    gap = int(8 * scale)
    row_gap = int(6 * scale)

    scan_text = "MARKET SCAN"
    title_text = f"WATCH #{track_id:02d}"
    range_text = (
        "Range  "
        f"{format_money(result.resale_working_min, currency)} – "
        f"{format_money(result.resale_working_max, currency)}"
    )
    profit = result.estimated_net_profit_working
    if profit is None:
        net_text, net_color = "Net    N/A", MUTED_TEXT
    else:
        net_text = f"Net    {format_money(profit, currency)}"
        net_color = GREEN if profit > 0 else RED

    pill_bg, pill_fg = VERDICT_COLORS[result.verdict]
    pill_text = VERDICT_LABELS[result.verdict]
    sw, sh = _text_size(scan_text, f_small, th)
    pw, ph = _text_size(pill_text, f_small, th)
    tw, thh = _text_size(title_text, f_head, th + 1)
    rw, rh = _text_size(range_text, f_small, th)
    nw, nh = _text_size(net_text, f_small, th)
    pill_w, pill_h = pw + int(18 * scale), ph + int(10 * scale)

    row1_h = max(sh, pill_h)
    card_w = max(sw + gap + pill_w, tw, rw, nw) + pad * 2
    card_h = pad * 2 + row1_h + row_gap + thh + row_gap + rh + row_gap + nh

    # Prefer the card above the watch; move it below if it hits the top bar.
    top_margin = int(56 * scale)
    card_x = max(gap, min(x1, fw - card_w - gap))
    card_y = y1 - card_h - gap
    if card_y < top_margin:
        card_y = y2 + gap
    card_y = max(top_margin, min(card_y, fh - card_h - gap))

    # 5. Card panel + border.
    _blend_panel(frame, card_x, card_y, card_w, card_h, PANEL, 0.86)
    cv2.rectangle(
        frame,
        (card_x, card_y),
        (card_x + card_w, card_y + card_h),
        BORDER,
        1,
        cv2.LINE_AA,
    )

    # Row 1: "MARKET SCAN" on the left, verdict badge on the right.
    cur_y = card_y + pad
    cv2.putText(
        frame, scan_text, (card_x + pad, cur_y + sh),
        cv2.FONT_HERSHEY_SIMPLEX, f_small, CYAN, th, cv2.LINE_AA,
    )
    pill_x = card_x + card_w - pad - pill_w
    pill_y = cur_y + (row1_h - pill_h) // 2
    cv2.rectangle(
        frame, (pill_x, pill_y), (pill_x + pill_w, pill_y + pill_h), pill_bg, -1, cv2.LINE_AA
    )
    cv2.putText(
        frame, pill_text,
        (pill_x + int(9 * scale), pill_y + int(5 * scale) + ph),
        cv2.FONT_HERSHEY_SIMPLEX, f_small, pill_fg, th, cv2.LINE_AA,
    )

    # Row 2: watch ID.
    cur_y += row1_h + row_gap
    cv2.putText(
        frame, title_text, (card_x + pad, cur_y + thh),
        cv2.FONT_HERSHEY_SIMPLEX, f_head, TEXT, th + 1, cv2.LINE_AA,
    )

    # Row 3: working resale range.
    cur_y += thh + row_gap
    cv2.putText(
        frame, range_text, (card_x + pad, cur_y + rh),
        cv2.FONT_HERSHEY_SIMPLEX, f_small, MUTED_TEXT, th, cv2.LINE_AA,
    )

    # Row 4: net profit (working condition).
    cur_y += rh + row_gap
    cv2.putText(
        frame, net_text, (card_x + pad, cur_y + nh),
        cv2.FONT_HERSHEY_SIMPLEX, f_small, net_color, th, cv2.LINE_AA,
    )


def draw_top_bar(frame: np.ndarray, tracked_count: int, result, currency: str, scale: float) -> None:
    """Draw the Market scan header bar across the top of the frame."""
    fw = frame.shape[1]
    bar_h = int(46 * scale)
    _blend_panel(frame, 0, 0, fw, bar_h, PANEL, 0.82)

    mid_y = bar_h // 2
    dot_x = int(16 * scale)
    cv2.circle(frame, (dot_x, mid_y), max(4, int(5 * scale)), RED, -1, cv2.LINE_AA)

    font = 0.55 * scale
    th = max(1, int(round(scale)))
    if tracked_count == 0:
        label = "MARKET SCAN  ·  SCANNING TRAY..."
    else:
        noun = "WATCH" if tracked_count == 1 else "WATCHES"
        label = f"MARKET SCAN  ·  TRACKING {tracked_count} {noun}"

    _, lh = _text_size(label, font, th)
    cv2.putText(
        frame, label, (int(30 * scale), mid_y + lh // 2),
        cv2.FONT_HERSHEY_SIMPLEX, font, TEXT, th, cv2.LINE_AA,
    )

    right_text = f"ASK {format_money(result.asking_price, currency)}"
    rw, rh = _text_size(right_text, font, th)
    cv2.putText(
        frame, right_text, (fw - rw - int(16 * scale), mid_y + rh // 2),
        cv2.FONT_HERSHEY_SIMPLEX, font, MUTED_TEXT, th, cv2.LINE_AA,
    )


def detect_watches(
    model,
    frame: np.ndarray,
    conf: float,
    imgsz: int = 640,
    min_box_area: float = 0.0,
) -> sv.Detections:
    """Run YOLO-World on one frame and return supervision Detections."""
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
    # Remove duplicate boxes on the same watch. Without this, two boxes on one
    # watch can start two tracks and make the watch ID switch.
    detections = detections.with_nms(threshold=NMS_IOU_THRESHOLD, class_agnostic=True)
    if min_box_area > 0 and len(detections) > 0:
        # Drop tiny boxes (strap buckles, reflections).
        fh, fw = frame.shape[:2]
        boxes_xyxy = detections.xyxy
        areas = (boxes_xyxy[:, 2] - boxes_xyxy[:, 0]) * (boxes_xyxy[:, 3] - boxes_xyxy[:, 1])
        keep = areas >= min_box_area * fw * fh
        detections = detections[keep]
    return detections


def annotate_video(args: argparse.Namespace) -> Path:
    """Read the clip frame by frame, track watches, draw the HUD, and save it."""
    input_path = Path(args.input)
    if not input_path.exists():
        raise SystemExit(f"Input video not found: {input_path}")

    output_path = (
        Path(args.output)
        if args.output
        else BASE_DIR / "out" / f"{input_path.stem}_hud.mp4"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    currency: CurrencyCode = args.currency
    result = calculate_profit_and_verdict(
        asking_price=args.ask,
        currency=currency,
        resale_working_min_usd=args.working_min,
        resale_working_max_usd=args.working_max,
        resale_parts_min_usd=args.parts_min,
        resale_parts_max_usd=args.parts_max,
        confidence=args.confidence,
        is_single_watch=True,
    )

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        raise SystemExit(f"Could not open video: {input_path}")
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) or None
    if width <= 0 or height <= 0:
        raise SystemExit("Video has no readable frames.")

    prompt_terms = [term.strip() for term in args.prompt.split(",") if term.strip()]
    if not prompt_terms:
        raise SystemExit("Give at least one prompt term with --prompt.")
    print(
        f"Loading YOLO-World model: {args.model} "
        f"(prompts: {prompt_terms!r}, imgsz: {args.imgsz})"
    )
    model = YOLOWorld(args.model)
    model.set_classes(prompt_terms)

    # ByteTrack needs a low starting threshold, because watch boxes score low.
    # Both thresholds use --conf. If high_conf_det_threshold is higher than
    # --conf, low-score watches pass the filter but can never start a track.
    tracker = ByteTrackTracker(
        frame_rate=fps,
        track_activation_threshold=args.conf,
        high_conf_det_threshold=args.conf,
        minimum_iou_threshold=args.track_iou,
        lost_track_buffer=args.lost_buffer,
        minimum_consecutive_frames=args.min_frames,
    )

    video_info = sv.VideoInfo(
        width=width, height=height, fps=fps, total_frames=total_frames
    )
    print(
        f"Rendering {total_frames or '?'} frames at {width}x{height} "
        f"-> {output_path} (verdict: {result.verdict})"
    )

    frame_index = 0
    tracked_frames = 0
    seen_ids: set[int] = set()
    with sv.VideoSink(str(output_path), video_info, codec=args.codec) as sink:
        while True:
            ok, frame = capture.read()
            if not ok:
                break

            detections = detect_watches(
                model, frame, args.conf, args.imgsz, args.min_box_area
            )
            tracked = tracker.update(detections)
            if tracked.tracker_id is not None and len(tracked) > 0:
                tracked = tracked[tracked.tracker_id >= 0]

            if len(tracked) > 0:
                tracked_frames += 1
                seen_ids.update(int(tid) for tid in tracked.tracker_id)

            scale = _ui_scale(width)
            for i in range(len(tracked)):
                draw_watch_hud(
                    frame,
                    tracked.xyxy[i],
                    int(tracked.tracker_id[i]),
                    result,
                    currency,
                    frame_index,
                    scale,
                )
            draw_top_bar(frame, len(tracked), result, currency, scale)
            sink.write_frame(frame)

            frame_index += 1
            if frame_index % 30 == 0 or frame_index == total_frames:
                print(f"  frame {frame_index}/{total_frames or '?'}", end="\r", flush=True)

    capture.release()
    print(
        f"\nTracked {tracked_frames}/{frame_index} frames with {len(seen_ids)} unique watch IDs"
    )
    print(f"Saved: {output_path}")
    return output_path


def main(argv: list[str] | None = None) -> None:
    """Entry point for the CLI."""
    annotate_video(parse_args(argv))


if __name__ == "__main__":
    main()
