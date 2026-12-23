# Watch Scanner MVP

Snap a watch photo, enter the asking price, and get a quick buy / check / pass
verdict for flea-market hunting. The app shows the watch ID, a conservative
resale range, estimated net profit after fees and repair buffer, and a manual
inspection checklist.

Runs fully offline in mock mode with no API key. Switch to Gemini Vision for
real watch identification.

## Features

- **Live Scan**: phone camera view with a reticle, then a frozen frame with
  AR-style tags (watch name, resale range, net profit, asking price).
- **Upload form**: one watch photo (plus an optional case-back photo), or a
  tray photo that lists several watches at once.
- **Tray photo scan (optional CV)**: with the extra CV packages, a tray photo
  shows a dark "Market scan" frame with a box and "Tray ask" pill on every
  watch it finds. Tap a box to crop that watch and scan it with the normal
  scan flow. Each pill shows the tray ask you entered, never a guessed price.
  Without the CV packages, the tray list falls back to the text list.
- **Profit math**: done in one place (`backend/pricing.py`), with configurable
  fee %, repair buffer, and a walk-away price.
- **Saved sold comps**: add real sold prices in `data/comps.json` to replace
  the AI resale guess for a watch.
- **History and trip tracking**: saved scans with thumbnails, bought/sold
  prices, and a trip summary.
- **Offline queue**: scans made with no signal are stored on the phone and
  sent when the signal returns.
- **Optional shared passcode** and request limits for sharing on a local
  network.
- **Video overlay script** (optional): render the reel-style clip with
  YOLOE-26 + ByteTrack: tray pan with "Tray ask" pills, caseback reticle, dial
  ring, then the pop-in Market scan card with a midpoint pill.

## Quick start (macOS / zsh)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

On Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open <http://localhost:8000>. The default is `SCAN_MODE=mock`, so it works with
no API key and no cost. The phone camera needs `localhost` or HTTPS.

## Real AI scans

1. Put your key in `.env`: `GEMINI_API_KEY=...`
2. Set `SCAN_MODE=vision_api` in `.env`.

`GEMINI_MODEL` and `GEMINI_FALLBACK_MODEL` pick the Gemini models.
`GEMINI_API_KEY` is read from `.env` only. Never commit `.env`.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests
node --check frontend/app.js
```

## Optional tray photo detection (Track A)

Install the extra CV packages (first run downloads `yoloe-26n-seg.pt` and
`mobileclip2_b.ts`, about 254 MB, into the current folder):

```bash
.venv/bin/pip install -r requirements-cv.txt
```

Then pick **Tray list**, add a tray photo and the tray asking price, and scan.
The server runs YOLOE-26 (`yoloe-26n-seg.pt`, prompts `watch,watch face,clock`,
conf 0.08 by default; set `TRAY_MODEL`, `TRAY_PROMPT`, `TRAY_CONF`, `TRAY_IMGSZ`
in `.env`). Wide photos (over 1400 px) are cut into overlapping tiles. If the CV
packages are not installed, `POST /api/detect-tray` returns 503 and the page
falls back to the older text tray list.

## Optional video overlay (Track B)

```bash
.venv/bin/pip install -r requirements-cv.txt
.venv/bin/python scripts/annotate_video.py sample_clips/tray_watches_red.mp4 \
    --ask 500 --currency INR --mode mock
```

The clip runs through three beats: tray pan (tracked watches with "Tray ask"
pills), caseback reticle then dial ring, and the Market scan card with a
midpoint pill. Beat times come from `--caseback-start`, `--dial-start`,
`--card-start` (seconds) or a JSON config (`--config`, keys `caseback_start`,
`dial_start`, `card_start`, `watch_box`). Without a config the beats start at
40%, 55% and 70% of the clip.

Card data comes from `--mode mock` (default, no API call), `--mode vision_api`
(one real Gemini scan of `--scan-image` or of the dial frame; uses one API
request) or `--mode json --scan-json PATH` (a saved scan row from
`data/scans.json`, no API call).

## Project layout

| Path | What it is |
| --- | --- |
| `backend/main.py` | FastAPI routes, local JSON history, static frontend |
| `backend/scanner.py` | Mock and Gemini Vision adapters |
| `backend/pricing.py` | Deterministic fees, net profit, verdict, walk-away price |
| `backend/comps.py` | Saved sold comps matching (`data/comps.json`) |
| `backend/schemas.py` | Pydantic request/response models |
| `frontend/` | Vanilla HTML/CSS/JS single page |
| `tests/` | Unit tests (mock mode, no real API calls) |
| `backend/tray_detector.py` | Optional YOLOE-26 watch box finder for tray photos |
| `scripts/annotate_video.py` | Optional reel-style clip renderer |
| `sample_images/`, `sample_clips/` | Test media with credits in each README |

## Not committed to git

`.env`, `data/scans.json` (local scan history), `.venv/`, `__pycache__/`,
model weights (`*.pt`), text-encoder files (`mobileclip*.ts`), `out/` renders,
and `.freebuff/`. See `.gitignore`.

## Notes

- No fake precision scores like "97% original". Prices are rough estimates,
  not live sold comps, unless you add your own rows in `data/comps.json`.
- Test photos in `sample_images/` are CC BY-SA 4.0. Test clip in
  `sample_clips/` is under the Pexels License. See the README in each folder.

## Dev docs

`HANDOVER.md` keeps the build log and decisions. `CLAUDE.md` keeps the project
rules.
