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
- **Video overlay script** (optional): draw the same HUD on a recorded tray
  clip with YOLO-World + ByteTrack.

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

## Optional video overlay

```bash
.venv/bin/pip install -r requirements-video.txt
.venv/bin/python scripts/annotate_video.py sample_clips/tray_watches_red.mp4 --ask 1000
```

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
| `scripts/annotate_video.py` | Optional tray clip HUD renderer |
| `sample_images/`, `sample_clips/` | Test media with credits in each README |

## Not committed to git

`.env`, `data/scans.json` (local scan history), `.venv/`, `__pycache__/`,
model weights (`*.pt`), `out/` renders, and `.freebuff/`. See `.gitignore`.

## Notes

- No fake precision scores like "97% original". Prices are rough estimates,
  not live sold comps, unless you add your own rows in `data/comps.json`.
- Test photos in `sample_images/` are CC BY-SA 4.0. Test clip in
  `sample_clips/` is under the Pexels License. See the README in each folder.

## Dev docs

`HANDOVER.md` keeps the build log and decisions. `CLAUDE.md` keeps the project
rules.
