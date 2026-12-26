# Roadmap — Watch Scanner MVP

This file shows where the project is going and where help is welcome.
Every "Next" item has (or will get) a matching issue. Look for the
[`good first issue`](https://github.com/Abhaii11/watch-scanner-mvp/labels/good%20first%20issue)
and [`help wanted`](https://github.com/Abhaii11/watch-scanner-mvp/labels/help%20wanted) labels.

## Done

- Mock mode, deterministic pricing (`backend/pricing.py`), verdicts, walk-away offer
- Photo quality check before any AI call
- Gemini Vision mode (`SCAN_MODE=vision_api`) with fallback model
- Saved sold comps (`data/comps.json`)
- Tray scan: text list, optional CV boxes and tap-to-crop
- Live Scan phone camera HUD, history, trip P&L, offline queue
- Static browser demo (one watch + tray list) on GitHub Pages
- CI, CodeQL, Scorecard, Dependabot, Docker, security policy

## Next (help wanted)

- **Add sold comps from the UI** — a small form that appends to `data/comps.json` instead of editing JSON by hand
- **Fix the top bar on 320 px phones** — the History button pushes the page wider than the screen
- **Tune the photo check for tray crops** — small cropped watches should not fail with "too small / retake"
- **Test the browser demo in CI** — a headless-browser check that the demo numbers still match `backend/pricing.py`
- **Split the tray ask by value, not equally** — optional mode that gives each watch a share based on its resale range
- **Add a web app manifest** — lets the demo install to a phone home screen
- **Share button** — copy a short text summary of a scan result

## Later

- `SCAN_MODE=lens` adapter (currently returns `501`)
- Playwright end-to-end tests for the real app on desktop and phone sizes
- Vision accuracy test set (photos with known watch IDs) to measure real-world hit rate
- Release automation from `CHANGELOG.md`

## How to help

1. Read [CONTRIBUTING.md](CONTRIBUTING.md) and set up the app in mock mode (no API key needed).
2. Pick a "good first issue", or open a feature request with your use case.
3. Share ideas in [Discussions](https://github.com/Abhaii11/watch-scanner-mvp/discussions).
