<div align="center">

# ⌚ Watch Scanner MVP

**Snap a watch. Get a quick buy / check / pass verdict before you pay.**

A local-first web app for flea-market and vintage watch hunting.
Take a photo, enter the asking price, and get a watch ID, a conservative
resale range, an estimated net profit, and a manual inspection checklist.

**[▶ Try the browser demo](https://abhaii11.github.io/watch-scanner-mvp/demo/)** — no server, no install. Runs the mock scan flow fully in your browser.
On supported phones, use your browser’s **Add to Home Screen** option to open the demo in a standalone window.

[![CI](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/codeql.yml/badge.svg)](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/scorecard.yml/badge.svg)](https://github.com/Abhaii11/watch-scanner-mvp/actions/workflows/scorecard.yml)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![No build tools](https://img.shields.io/badge/frontend-vanilla%20HTML%2FCSS%2FJS-f7df1e?logo=javascript&logoColor=black)](frontend/index.html)
[![Runs offline](https://img.shields.io/badge/mock%20mode-no%20API%20key%20needed-2ea043)](#-quick-start)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

</div>

---

## 🖼️ Preview

Watch Scanner supports three workflows: **One watch**, **Tray list**, and **Live Scan**.
By default (`SCAN_MODE=mock`), every scan runs locally at zero API cost and shows the
sample watch with two **DEMO** sold comps. Enable `SCAN_MODE=vision_api` for real Gemini Vision IDs.

| Home screen | Result card (profit, comps & checklist) |
| --- | --- |
| <img src="docs/screenshots/01-home.jpg" width="420" alt="Watch Scanner home screen with a watch photo and asking price filled in"> | <img src="docs/screenshots/02-result-card.png" width="420" alt="Scan result card with verdict, resale range, sold comps, walk-away price, net profit, red flags, and inspection checklist"> |

<details>
<summary>🎞️ GIF demos, Tray scan, Live Scan HUD & MP4 videos</summary>

### One-watch demo

![Demo: scan one watch and get a verdict](docs/media/demo-scan.gif)

▶ [Watch the one-watch demo video (MP4)](docs/media/demo-scan.mp4)

### Tray scan (optional CV tap-to-crop)

Pick **Tray list**, add a tray photo and the tray asking price, and scan. With
the optional CV packages, the app opens a **Market scan** view: every detected
watch gets a box and a **Tray ask** pill. Tap a box to crop and scan that watch.
Without the CV packages, the app falls back to the text tray list.

<img src="docs/screenshots/03-tray-scan.jpg" width="680" alt="Market scan view of a watch tray with detection boxes and Tray ask pills">

![Demo: scan a tray photo, tap a watch box, and get the result card](docs/media/demo-tray.gif)

▶ [Watch the tray demo video (MP4)](docs/media/demo-tray.mp4)

*(The demo tray photo is a rotated frame from `sample_clips/tray_watches_red.mp4`.)*

### Live Scan (phone camera HUD)

Tap **Live Scan** for a full-screen camera. Enter the asking price and press the shutter.
The frozen frame locks a box around the watch with AR-style tags (name, era, resale range,
net profit, and offer price) alongside a glass verdict sheet.

<img src="docs/screenshots/04-live-scan.jpg" width="640" alt="Live Scan camera view with a locked watch box, AR-style tags, and the verdict sheet">

### Sample media included in repo

| Rolex Datejust (1987) | Seiko SKX007 | Vacheron Patrimony |
| :---: | :---: | :---: |
| <img src="sample_images/rolex_datejust_1987.jpg" width="210" alt="Rolex Datejust 1987"> | <img src="sample_images/seiko_skx007.jpg" width="210" alt="Seiko SKX007"> | <img src="sample_images/vacheron_patrimony.jpg" width="210" alt="Vacheron Patrimony"> |

▶ [Open sample tray clip (MP4)](sample_clips/tray_watches_red.mp4) — rendered in [Optional video overlay](#-optional-video-overlay-track-b).

</details>

---

## ✨ What it does

| Step | What happens |
| --- | --- |
| 📸 **1. Capture** | Use **Live Scan** on your phone camera, upload one watch photo, or upload a tray photo. |
| 💰 **2. Add the ask** | Type the seller's asking price. The app never guesses this from pixels. |
| 🔎 **3. Identify** | Mock mode returns a seeded sample watch for free. Gemini Vision mode identifies the real watch. |
| 🧮 **4. Do the math** | `backend/pricing.py` computes marketplace fees, repair buffer, net profit, verdict, and walk-away price deterministically. |
| 🏷️ **5. Decide** | Get **BUY**, **CHECK_FIRST**, **PASS**, or **RETAKE**, plus watch-specific red flags and a manual checklist. |

> **No fake precision.** The app never claims `"97% original"` or `"78% condition"`.
> It reports conservative working/parts resale ranges, confidence (`low` / `medium` / `high`),
> and what to inspect physically with your hands and a loupe.

---

## ⚡ Quick start

**Prerequisites:** Python 3.10 or newer (or Docker) and a modern browser.
Every mode starts in `SCAN_MODE=mock` by default with **no API key and no cost**.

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

### Docker (one command)

```bash
docker compose up --build
```

The container runs as a non-root user (`UID 10001`) with a healthcheck on `/api/health`. To run Docker with real Gemini Vision scans:

```bash
SCAN_MODE=vision_api GEMINI_API_KEY=your_key docker compose up --build
```

Open **<http://localhost:8000>** to scan (interactive API docs at **<http://localhost:8000/docs>**).

> 📷 Mobile camera access (`getUserMedia`) requires `localhost` or HTTPS and is blocked by browsers on plain HTTP LAN URLs. Over USB on Android, forward the port with `adb reverse tcp:8000 tcp:8000`.

---

## 🚀 Features

- **Live Scan (phone camera HUD)** — full-screen rear camera with scan reticle, scanline, frozen-frame error recovery, and locked AR-style deal tags (`watch + era`, `Est. resale`, `Est. net profit`, `You pay`).
- **Pre-scan photo quality check (`backend/photo_quality.py`)** — checks blur, center glare, brightness, resolution, and small framing locally with Pillow *before* spending any AI API call.
- **Deterministic profit & walk-away pricing (`backend/pricing.py`)** — one module computes marketplace fee %, tiered fixed order fee (`$0.30` up to `$10`, configured fee above `$10`), optional international fee, repair buffer, worst-case parts profit, and max walk-away offer at your target margin.
- **Real sold comps (`data/comps.json`)** — keyword-matched sold listings override the AI working resale range and display dates/sources on the card.
- **Tray scan (`POST /api/scan-tray` & optional `POST /api/detect-tray`)** — splits lot ask across visible watches; with optional CV packages installed, renders tappable bounding boxes with 15% padded crops.
- **History, trip P&L & offline queue** — saves scan thumbnails (`data/scans.json`), bought/sold profit tracking (`PATCH /api/scans/{id}`), and queues offline phone scans in `localStorage` until signal returns.
- **Export CSV** in History downloads the saved scans and their deal prices. Missing prices appear as blank cells.
- **LAN security & upload limits** — bounded 20 MB upload streaming, atomic lock-guarded JSON writes, defensive security headers, and optional `APP_PASSCODE`.
- **Reel-style video overlay (`scripts/annotate_video.py`)** — optional YOLOE-26 + ByteTrack three-beat video renderer.

---

## 🔑 Real AI scans (Gemini Vision)

1. Open `.env` and add your key: `GEMINI_API_KEY=...`
2. Set `SCAN_MODE=vision_api`.

`GEMINI_API_KEY` stays server-side in `.env` and is never exposed to the browser frontend. If `GEMINI_MODEL` hits a `429`, `503`, or request timeout, the scanner automatically retries with `GEMINI_FALLBACK_MODEL`.

---

## ⚙️ Configuration

All settings live in `.env` (copied from `.env.example`).

| Variable | Default | What it does |
| --- | --- | --- |
| `SCAN_MODE` | `mock` | `mock`, `vision_api`, or `lens` *(planned — returns `501`)* |
| `DEFAULT_CURRENCY` | `INR` | `INR` or `USD` |
| `USD_TO_INR` | `92.57` | Converts USD comps to INR |
| `MARKETPLACE_FEE_PCT` | `15` | Marketplace fee % |
| `FIXED_ORDER_FEE_USD` | `0.40` | Fixed per-order fee above `$10` (`$0.30` at or below `$10`) |
| `INTL_FEE_PCT` | `0` | Optional extra international fee % |
| `REPAIR_BUFFER_INR` / `REPAIR_BUFFER_USD` | `1500` / `25` | Repair and service buffer |
| `TARGET_MARGIN_PCT` | `30` | Target margin for the walk-away price |
| `GEMINI_API_KEY` | empty | API key for `vision_api` mode |
| `GEMINI_MODEL` / `GEMINI_FALLBACK_MODEL` | `gemini-3.5-flash-lite` | Primary and fallback models |
| `GEMINI_TIMEOUT_SECONDS` | `45` | Per-request Gemini timeout |
| `APP_PASSCODE` | empty | Optional shared passcode header check (`X-App-Passcode`) |
| `COMPS_FILE` | `data/comps.json` | Sold comps JSON file path |
| `TRAY_MODEL` | `yoloe-26n-seg.pt` | Tray detector weights |
| `TRAY_PROMPT` | `watch,watch face,clock` | YOLOE-26 open-vocabulary prompts |
| `TRAY_CONF` | `0.08` | Detector confidence threshold |
| `TRAY_IMGSZ` | `640` | Detector image size |

---

## 🧩 Optional tray photo detection (Track A)

Install the optional computer-vision packages:

```bash
.venv/bin/pip install -r requirements-cv.txt
```

First run downloads `yoloe-26n-seg.pt` and `mobileclip2_b.ts` (about 254 MiB combined) into the working directory; both are gitignored. Wide photos (`> 1400 px`) are sliced into overlapping tiles automatically. If CV packages are omitted, `POST /api/detect-tray` returns `503` and the UI falls back to text **Tray list**.

> 💡 YOLOE-26n scores small tray watches low, so the defaults use `watch,watch face,clock` at confidence `0.08`. Try `yoloe-26s-seg.pt` or tune `TRAY_CONF` for denser trays.

---

## 🎬 Optional video overlay (Track B)

```bash
.venv/bin/pip install -r requirements-cv.txt
.venv/bin/python scripts/annotate_video.py sample_clips/tray_watches_red.mp4 \
    --ask 500 --currency INR --mode mock
```

Renders three beats into `out/<clip>_hud.mp4`:
1. **Tray pan** — tracked watches with **Tray ask** pills.
2. **Caseback & dial** — caseback reticle followed by dial ring highlight.
3. **Market card** — pop-in card with brand/model/era, ask, confidence, resale range, net profit, verdict badge, and midpoint pill.

Beat timing defaults to 40%, 55%, and 70% of clip duration or can be set via `--caseback-start`, `--dial-start`, `--card-start`, or `--config`. Card data supports `--mode mock`, `--mode vision_api` (plus optional `--scan-image`), and `--mode json --scan-json PATH`.

---

## 🔌 API reference

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/api/health` | Mode, passcode flag, model names |
| `POST` | `/api/scan` | Scan one watch (`dial_photo`, optional `caseback_photo`, `asking_price`) and save it |
| `POST` | `/api/check-photo` | Local Pillow photo quality check (no AI call) |
| `POST` | `/api/scan-tray` | Text tray list with equally split ask (not saved) |
| `POST` | `/api/detect-tray` | Detect watch bounding boxes in a tray photo (`503` without CV packages) |
| `GET` | `/api/scans` | Saved scan history (newest first) |
| `PATCH` | `/api/scans/{id}` | Save `bought_price` / `sold_price` on a scan |
| `DELETE` | `/api/scans/{id}` | Delete one saved scan |

---

## 🧱 Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| Backend | Python, FastAPI, Uvicorn, Pydantic | Small, typed API with OpenAPI docs at `/docs` |
| AI | `google-genai` (Gemini Vision), optional | Real watch ID only when `SCAN_MODE=vision_api` |
| Frontend | Vanilla HTML / CSS / JS | Zero build step, no npm, served directly by FastAPI |
| Optional CV | `ultralytics` (YOLOE-26), `supervision`, `trackers`, OpenCV | Tray bounding boxes and Track B video overlay only |
| Storage | Local JSON (`data/scans.json`, `data/comps.json`) | Portable and zero database setup |

---

## ✅ Tests & checks

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q backend scripts tests
node --check frontend/app.js
```

All 53 unit tests run offline in `mock` mode with no API key or optional CV packages required. GitHub Actions also runs `ruff check backend scripts tests` and verifies the Docker build on Python `3.10`, `3.12`, and `3.13`.

---

## 📁 Project layout

```text
watch-scanner-mvp/
├── .github/
│   ├── workflows/         # CI (test + Docker), CodeQL, OpenSSF Scorecard
│   ├── ISSUE_TEMPLATE/    # Bug report & feature request forms
│   └── dependabot.yml     # Weekly pip, Actions, and Docker updates
├── backend/
│   ├── main.py            # FastAPI routes, upload limits, JSON persistence, headers
│   ├── scanner.py         # Mock & Gemini Vision adapters (2.x/3.x SDK compatible)
│   ├── pricing.py         # Deterministic fees, net profit, verdict, walk-away price
│   ├── comps.py           # Saved sold comps matching
│   ├── photo_quality.py   # Pre-scan blur/glare/light check (Pillow only)
│   ├── schemas.py         # Pydantic request/response models
│   └── tray_detector.py   # Optional YOLOE-26 tray detector
├── frontend/              # Vanilla HTML / CSS / JS single page
├── scripts/
│   └── annotate_video.py  # Optional reel-style video renderer
├── tests/                 # Unit tests (mock mode)
├── data/
│   ├── comps.json         # Sample sold comps (DEMO rows)
│   └── scans.json         # Local scan history (gitignored)
├── docs/
│   ├── demo/              # Static browser demo: one watch + tray list (GitHub Pages)
│   ├── screenshots/       # App screenshots
│   └── media/             # Demo GIFs and MP4 clips
├── sample_images/         # CC BY-SA test watch photos (credits inside)
├── sample_clips/          # Pexels test tray clip (credits inside)
├── .env.example           # Default configuration template
├── requirements.txt       # Core runtime dependencies
├── requirements-cv.txt    # Optional CV & video dependencies
├── requirements-video.txt # Alias pointing to requirements-cv.txt
├── pyproject.toml         # Project metadata & Ruff config
├── Dockerfile             # Non-root container image (UID 10001)
├── docker-compose.yml     # One-command Docker setup
├── CHANGELOG.md           # Release history
├── ROADMAP.md             # What's next and where help is welcome
├── CONTRIBUTING.md        # Development setup & PR guide
├── SECURITY.md            # Private vulnerability reporting policy
├── CODE_OF_CONDUCT.md     # Community standards
├── CLAUDE.md              # Architecture guardrails
└── LICENSE                # MIT License
```

---

## 🙈 Ignored local files

`.env`, `data/scans.json`, `.venv/`, `__pycache__/`, `.ruff_cache/`, `*.pt`, `*.onnx`, `mobileclip*.ts`, and `out/` renders stay local and are excluded by [.gitignore](.gitignore).

---

## 📝 Credits & license

- Prices are rough estimates unless matched in `data/comps.json` (seed rows are marked **DEMO**).
- Sample photos in `sample_images/` are **CC BY-SA 4.0** (authors credited in [sample_images/README.md](sample_images/README.md)).
- Sample video in `sample_clips/` uses the **Pexels License** (credited in [sample_clips/README.md](sample_clips/README.md)).
- Released under the [MIT License](LICENSE).

## 🤝 Contributing & Docs

Thanks to everyone who helped: [@sahillshah](https://github.com/sahillshah) (copy summary button, demo manifest, mobile top bar) and [@shi1720](https://github.com/shi1720) (CSV export, report a wrong result), plus Dependabot.

- [ROADMAP.md](ROADMAP.md) — what is planned and where help is welcome. Start with a [`good first issue`](https://github.com/Abhaii11/watch-scanner-mvp/labels/good%20first%20issue).
- [Discussions](https://github.com/Abhaii11/watch-scanner-mvp/discussions) — ask questions, share ideas and show your finds.
- [CHANGELOG.md](CHANGELOG.md) — release history and notable changes.
- [CONTRIBUTING.md](CONTRIBUTING.md) — setup, coding guardrails, and pull request workflow.
- [SECURITY.md](SECURITY.md) — private vulnerability reporting and deployment notes.
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community guidelines.
- [CLAUDE.md](CLAUDE.md) — project engineering rules.
