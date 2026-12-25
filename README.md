<div align="center">

# ⌚ Watch Scanner MVP

**Snap a watch. Get a quick buy / check / pass verdict before you pay.**

A local-first web app for flea-market and vintage watch hunting.
Take a photo, enter the asking price, and get a watch ID, a conservative
resale range, an estimated net profit, and a manual inspection checklist.

**▶ [Try the browser demo](https://abhaii11.github.io/watch-scanner-mvp/demo/)**
— no server, no install. It runs the mock scan flow fully in your browser.

[![CI](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![No build tools](https://img.shields.io/badge/frontend-vanilla%20HTML%2FCSS%2FJS-f7df1e?logo=javascript&logoColor=black)](frontend/index.html)
[![Runs offline](https://img.shields.io/badge/mock%20mode-no%20API%20key%20needed-2ea043](#)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

</div>

---

## 🖼️ Preview

The app has three scan modes: **One watch**, **Tray list**, and **Live Scan**.
The demos run in **mock mode** (no API key needed), so every result card shows
the same sample watch and the two **DEMO** sold comps.
Turn on `SCAN_MODE=vision_api` for real watch ID.

Want to click through it now? Open the
**[browser demo](https://abhaii11.github.io/watch-scanner-mvp/demo/)**. It needs
no server and no install, and it shows the same mock result card.

### One watch scan

Add a watch photo, type the seller's asking price, and scan:

<img src="docs/screenshots/01-home.png" width="720" alt="Watch Scanner home screen with a watch photo and asking price filled in">

The app checks the photo, then shows the result card with the verdict, resale
range, walk-away price, net profit, red flags, and checklist:

![Demo: scan one watch and get a verdict](docs/media/demo-scan.gif)

▶ [Watch the one-watch demo video (MP4)](docs/media/demo-scan.mp4)

<img src="docs/screenshots/02-result-card.png" width="620" alt="Scan result card with verdict, resale range, sold comps, walk-away price, net profit, red flags, and inspection checklist">

### Tray scan

Pick **Tray list**, add a tray photo and the tray asking price, and scan. With
the optional CV packages, the app opens a **Market scan** view: every detected
watch gets a box and a **Tray ask** pill. Tap a box to scan that watch. Without
the CV packages, the app falls back to the text tray list.

<img src="docs/screenshots/03-tray-scan.png" width="720" alt="Market scan view of a watch tray with detection boxes and Tray ask pills">

![Demo: scan a tray photo, tap a watch box, and get the result card](docs/media/demo-tray.gif)

▶ [Watch the tray demo video (MP4)](docs/media/demo-tray.mp4)

The demo tray photo is a rotated frame from `sample_clips/tray_watches_red.mp4`.

### Live Scan (phone camera)

Tap **Live Scan** for a full-screen camera. Enter the ask and press the shutter.
The frozen frame gets a locked box with the watch name, era, resale range, net
profit, and the price you pay, plus a result sheet with the full verdict:

<img src="docs/screenshots/04-live-scan.png" width="640" alt="Live Scan camera view with a locked watch box, AR-style tags, and the verdict sheet">

The Live Scan screenshot uses a camera image from `sample_images/`.

### Sample media

Sample watch photos used by the scanner:

| Rolex Datejust (1987) | Seiko SKX007 | Vacheron Patrimony |
| --- | --- | --- |
| ![Rolex Datejust 1987](sample_images/rolex_datejust_1987.jpg) | ![Seiko SKX007](sample_images/seiko_skx007.jpg) | ![Vacheron Patrimony](sample_images/vacheron_patrimony.jpg) |

Sample tray clip for the optional video overlay (Track B):

▶ [Open the sample tray clip](sample_clips/tray_watches_red.mp4)

The clip shows the three overlay beats: tray pan with **Tray ask** pills,
caseback reticle and dial ring, then the **Market scan** card.
See [Optional video overlay](#-optional-video-overlay-track-b) to render it yourself.

---

## ✨ What it does

| Step | What happens |
| --- | --- |
| 📸 **1. Capture** | Use **Live Scan** on your phone camera, upload one watch photo, or upload a tray photo. |
| 💰 **2. Add the ask** | Type the seller's asking price. The app never guesses this from pixels. |
| 🔎 **3. Identify** | Mock mode returns a sample watch for free. Gemini Vision mode reads the real watch. |
| 🧮 **4. Do the math** | `backend/pricing.py` computes fees, repair buffer, net profit, verdict, and walk-away price in one place. |
| 🏷️ **5. Decide** | Get **BUY**, **CHECK_FIRST**, or **RETAKE**, plus a manual inspection checklist. |

> **No fake precision.** The app never says "97% original" or "78% condition".
> It shows a rough resale range, a confidence level (`low` / `medium` / `high`),
> and a checklist of things you check with your hands and a loupe.

---

## 🚀 Features

- **Live Scan (phone camera)** — full-screen rear camera with a scan reticle and
  scanline, a shutter button, and a glass result sheet. After a normal scan, the
  frozen frame gets a locked watch box with AR-style tags: watch name + era,
  estimated resale range, net profit, and the price you pay.
- **One watch upload** — one watch photo, plus an optional case-back photo.
- **Tray list** — a sheet of many watches; each row opens a full card.
- **Tray photo scan (optional CV)** — with the extra CV packages, a tray photo
  opens in a dark **Market scan** frame. Every watch the detector finds gets a
  box and a **Tray ask** pill. Tap a box to crop that watch (15% padding) and
  send it through the normal scan flow. Each pill shows the tray ask you entered,
  never a guessed price. Without the CV packages, the page falls back to the
  text tray list.
- **Deterministic profit math** — one module (`backend/pricing.py`) handles
  marketplace fee %, fixed order fee, optional international fee, repair buffer,
  walk-away price, and the verdict.
- **Photo check before scan** — the server checks the photo for blur, glare,
  dark or bright light, and a too-small watch before any AI call. A bad photo
  gets a clear retake card with plain hints, and no API call or history entry
  is made. The check runs locally with Pillow only and works in mock mode too.
- **Saved sold comps** — add real sold prices in `data/comps.json`. Matching
  rows replace the AI resale guess for that watch.
- **History and trip tracking** — saved scans with thumbnails, bought/sold
  prices, and a trip summary.
- **Offline queue** — scans made with no signal wait on the phone and send when
  the signal returns.
- **Optional shared passcode** and request size limits for local network use.
- **Reel-style video overlay script (optional)** — YOLOE-26 + ByteTrack render
  with three beats: tray pan with **Tray ask** pills, caseback reticle then dial
  ring, and a pop-in **Market scan** card with a midpoint pill.

---

## 🧱 Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| Backend | Python, FastAPI, Uvicorn, Pydantic | Small, typed API with automatic docs at `/docs` |
| AI | `google-genai` (Gemini Vision), optional | Real watch ID only when you turn it on |
| Frontend | Vanilla HTML / CSS / JS | No build step, no npm, served by FastAPI |
| Optional CV | `ultralytics` (YOLOE-26), `supervision`, `trackers`, OpenCV | Tray boxes and video overlay only |
| Storage | Local JSON (`data/scans.json`, `data/comps.json`) | No database to set up |

---

## ⚡ Quick start

**Prerequisites:** Python 3.10 or newer, and a modern browser.

### macOS / Linux (zsh / bash)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Windows (PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### Docker (optional)

```bash
docker compose up --build
```

Open <http://localhost:8000> and scan. The container runs as a non-root user in `SCAN_MODE=mock` by default with zero API keys needed.

The default is `SCAN_MODE=mock`, so the app works with **no API key and no cost**.

> 📷 The phone camera needs `localhost` or HTTPS. `getUserMedia` is blocked on
> plain HTTP LAN addresses. For a real phone on USB, use `adb reverse`.

---

## 🔑 Real AI scans (Gemini Vision)

1. Open `.env` and set your key: `GEMINI_API_KEY=...`
2. Set `SCAN_MODE=vision_api`.

`GEMINI_API_KEY` is read from `.env` only. Never commit `.env`.
`GEMINI_MODEL` and `GEMINI_FALLBACK_MODEL` pick the Gemini models.
If the primary model is busy or times out, the app retries with the fallback.

---

## ⚙️ Configuration

All settings live in `.env` (copy from `.env.example`).

| Variable | Default | What it does |
| --- | --- | --- |
| `SCAN_MODE` | `mock` | `mock`, `vision_api`, or `lens` |
| `DEFAULT_CURRENCY` | `INR` | `INR` or `USD` |
| `USD_TO_INR` | `92.57` | Converts USD comps to INR |
| `MARKETPLACE_FEE_PCT` | `15` | Marketplace fee % |
| `FIXED_ORDER_FEE_USD` | `0.40` | Fixed order fee |
| `INTL_FEE_PCT` | `0` | Optional extra international fee % |
| `REPAIR_BUFFER_INR` / `REPAIR_BUFFER_USD` | `1500` / `25` | Repair and service buffer |
| `TARGET_MARGIN_PCT` | `30` | Target margin for the walk-away price |
| `GEMINI_API_KEY` | empty | Key for `vision_api` mode |
| `GEMINI_MODEL` / `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite` | Primary and fallback models |
| `GEMINI_TIMEOUT_SECONDS` | `45` | Per-request timeout |
| `APP_PASSCODE` | empty | Shared passcode (empty = off) |
| `COMPS_FILE` | `data/comps.json` | Sold comps table path |
| `TRAY_MODEL` | `yoloe-26n-seg.pt` | Tray detector weights |
| `TRAY_PROMPT` | `watch,watch face,clock` | YOLOE-26 text prompts |
| `TRAY_CONF` | `0.08` | Detector confidence threshold |
| `TRAY_IMGSZ` | `640` | Detector image size |

---

## 🧩 Optional tray photo detection (Track A)

Install the extra CV packages:

```bash
.venv/bin/pip install -r requirements-cv.txt
```

The first run downloads `yoloe-26n-seg.pt` and `mobileclip2_b.ts` (about
254 MB) into the current folder. Both files are gitignored.

Then pick **Tray list**, add a tray photo and the tray asking price, and scan.
Wide photos (over 1400 px) are cut into overlapping tiles before detection.
If the CV packages are not installed, `POST /api/detect-tray` returns `503` and
the page falls back to the older text tray list.

> 💡 YOLOE-26n scores small tray watches low. The defaults use prompt
> `watch,watch face,clock` at conf `0.08`. For sharper detection, try a larger
> model (`yoloe-26s-seg.pt`) or tune `TRAY_CONF`.

---

## 🎬 Optional video overlay (Track B)

```bash
.venv/bin/pip install -r requirements-cv.txt
.venv/bin/python scripts/annotate_video.py sample_clips/tray_watches_red.mp4 \
    --ask 500 --currency INR --mode mock
```

The clip runs through three beats:

1. **Tray pan** — tracked watches get a box and a **Tray ask** pill.
2. **Caseback and dial** — a caseback reticle, then a dial ring.
3. **Market card** — a pop-in card with brand/model/era, asking price,
   confidence, resale range, estimated net profit, a verdict badge, and a
   midpoint pill.

Beat times come from `--caseback-start`, `--dial-start`, `--card-start`
(seconds) or a JSON config (`--config`, keys `caseback_start`, `dial_start`,
`card_start`, `watch_box`). Without a config, the beats start at 40%, 55%, and
70% of the clip.

Card data comes from:

- `--mode mock` (default, no API call)
- `--mode vision_api` (one real Gemini scan of `--scan-image` or the dial frame)
- `--mode json --scan-json PATH` (a saved row from `data/scans.json`, no API call)

---

## 🔌 API reference

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/api/health` | Mode, passcode flag, model names |
| `POST` | `/api/scan` | Scan one watch (photo + ask) and save it |
| `POST` | `/api/check-photo` | Local photo check before a scan (no AI call) |
| `POST` | `/api/scan-tray` | Text tray list (not saved) |
| `POST` | `/api/detect-tray` | Find watch boxes in a tray photo (503 without CV packages) |
| `GET` | `/api/scans` | Saved scan history (newest first) |
| `PATCH` | `/api/scans/{id}` | Save bought / sold price on a scan |
| `DELETE` | `/api/scans/{id}` | Delete one saved scan |

Interactive docs are at <http://localhost:8000/docs>.

---

## ✅ Tests

```bash
.venv/bin/python -m unittest discover -s tests
node --check frontend/app.js
```

Tests run in mock mode with no real API calls and no CV packages needed.

---

## 📁 Project layout

```text
watch-scanner-mvp/
├── backend/
│   ├── main.py            # FastAPI routes, history, static files
│   ├── scanner.py         # Mock and Gemini Vision adapters
│   ├── pricing.py         # Fees, net profit, verdict, walk-away price
│   ├── comps.py           # Saved sold comps matching
│   ├── photo_quality.py   # Pre-scan photo check (Pillow only)
│   ├── schemas.py         # Pydantic models
│   └── tray_detector.py   # Optional YOLOE-26 tray box finder
├── frontend/              # Vanilla HTML / CSS / JS single page
├── scripts/
│   └── annotate_video.py  # Optional reel-style video renderer
├── tests/                 # Unit tests (mock mode)
├── data/
│   ├── comps.json         # Sample sold comps (DEMO rows)
│   └── scans.json         # Local history (gitignored)
├── docs/
│   ├── demo/              # Static browser demo (no server, mock mode)
│   ├── screenshots/       # App screenshots for the README
│   └── media/             # Demo GIF and MP4 (mock mode)
├── sample_images/         # Test watch photos (credits inside)
├── sample_clips/          # Test tray clip (credits inside)
├── requirements.txt       # Core app
├── requirements-cv.txt    # Optional CV and video packages
├── requirements-video.txt # Old name, points to requirements-cv.txt
├── pyproject.toml         # Project & Ruff lint config
├── Dockerfile             # Non-root container image
├── docker-compose.yml     # One-command local deployment
├── CHANGELOG.md           # Release history
├── CONTRIBUTING.md        # Contribution guide
├── SECURITY.md            # Security policy & reporting
└── CODE_OF_CONDUCT.md     # Community standards
```

---

## 🙈 Not committed to git

`.env`, `data/scans.json` (your local history), `.venv/`, `__pycache__/`,
model weights (`*.pt`, `*.onnx`), text-encoder files (`mobileclip*.ts`),
`out/` renders, and `.freebuff/`. See `.gitignore`.

---

## 📝 Notes and credits

- Prices are rough estimates, not live sold comps, unless you add your own rows
  in `data/comps.json`. The two seed rows are clearly marked **DEMO**.
- Test photos in `sample_images/` are CC BY-SA 4.0 (authors in
  `sample_images/README.md`).
- The test clip in `sample_clips/` is under the Pexels License (credit in
  `sample_clips/README.md`).
- Code is under the MIT License (`LICENSE`).

## 🤝 Contributing & Docs

- [CHANGELOG.md](CHANGELOG.md) — release history and notable changes.
- [CONTRIBUTING.md](CONTRIBUTING.md) — development setup, guardrails, and PR workflow.
- [SECURITY.md](SECURITY.md) — private vulnerability reporting and deployment notes.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community guidelines.
- [CLAUDE.md](CLAUDE.md) — architecture & engineering rules.
