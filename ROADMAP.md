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
- Top bar fits 320 px phones ([#13](https://github.com/Abhaii11/watch-scanner-mvp/pull/13))
- Share button: copy a short text summary of a scan result ([#14](https://github.com/Abhaii11/watch-scanner-mvp/pull/14))
- Installable browser demo with web app manifest and icons ([#15](https://github.com/Abhaii11/watch-scanner-mvp/pull/15))
- Report a wrong result link with a prefilled GitHub issue ([#21](https://github.com/Abhaii11/watch-scanner-mvp/pull/21), fixes [#17](https://github.com/Abhaii11/watch-scanner-mvp/issues/17))
- Export saved scans to CSV from History ([#20](https://github.com/Abhaii11/watch-scanner-mvp/pull/20), fixes [#18](https://github.com/Abhaii11/watch-scanner-mvp/issues/18))
- Copy summary and Share buttons in the browser demo, with the demo link in the shared text (fixes [#16](https://github.com/Abhaii11/watch-scanner-mvp/issues/16))

## Next (help wanted)

- **Add sold comps from the UI** ([#5](https://github.com/Abhaii11/watch-scanner-mvp/issues/5)) — a small form that appends to `data/comps.json` instead of editing JSON by hand
- **Tune the photo check for tray crops** ([#6](https://github.com/Abhaii11/watch-scanner-mvp/issues/6)) — small cropped watches should not fail with "too small / retake"
- **Test the browser demo in CI** ([#7](https://github.com/Abhaii11/watch-scanner-mvp/issues/7)) — a headless-browser check that the demo numbers still match `backend/pricing.py`
- **Split the tray ask by value, not equally** ([#8](https://github.com/Abhaii11/watch-scanner-mvp/issues/8)) — optional mode that gives each watch a share based on its resale range
- **Offline browser demo** ([#19](https://github.com/Abhaii11/watch-scanner-mvp/issues/19)) — service worker so the demo opens without a network after the first visit
- **Reset button in the browser demo** ([#22](https://github.com/Abhaii11/watch-scanner-mvp/issues/22)) — clear the form and results and start over
- **One command for all local checks** ([#23](https://github.com/Abhaii11/watch-scanner-mvp/issues/23)) — a small script that runs tests, compile check, `node --check` and ruff

## Later

- `SCAN_MODE=lens` adapter (currently returns `501`)
- Playwright end-to-end tests for the real app on desktop and phone sizes
- Vision accuracy test set (photos with known watch IDs) to measure real-world hit rate
- Release automation from `CHANGELOG.md`

## How to help

1. Read [CONTRIBUTING.md](CONTRIBUTING.md) and set up the app in mock mode (no API key needed).
2. Pick a "good first issue", or open a feature request with your use case.
3. Share ideas in [Discussions](https://github.com/Abhaii11/watch-scanner-mvp/discussions).
4. Star the repo and share the [browser demo](https://abhaii11.github.io/watch-scanner-mvp/demo/) with one friend or group. More eyes mean more real watch photos and better fixes.
