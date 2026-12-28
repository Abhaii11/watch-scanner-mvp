# Changelog

All notable changes to Watch Scanner MVP are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- Copy summary and Share buttons in the browser demo. The copied text ends with the demo link, so a shared result brings new people to the page ([#16](https://github.com/Abhaii11/watch-scanner-mvp/issues/16)).
- Report a wrong result from the scan card. The link prefills a GitHub bug report with the scan mode, watch, verdict and currency ([#21](https://github.com/Abhaii11/watch-scanner-mvp/pull/21)).
- Copy a scan summary from the result card, including the watch, ask, working resale range, estimated net profit, walk-away price and verdict ([#14](https://github.com/Abhaii11/watch-scanner-mvp/pull/14)).
- Export saved scans to CSV from History: date, watch, verdict, currency, asking price, bought price and sold price ([#20](https://github.com/Abhaii11/watch-scanner-mvp/pull/20)).
- Web app manifest and icons for the browser demo, so it can be added to a phone home screen ([#15](https://github.com/Abhaii11/watch-scanner-mvp/pull/15)).

### Fixed
- Top bar no longer overflows on 320 px wide phones ([#13](https://github.com/Abhaii11/watch-scanner-mvp/pull/13)).

## [0.2.0] - 2026-12-26

### Added
- Static browser demo (`docs/demo/`) that runs the mock scan flow fully in the browser with no server, linked from the README. It covers both **One watch** and **Tray list** (three demo watches, equal ask split), an INR/USD toggle, a clear "sample numbers" note, and link-preview (Open Graph / Twitter) tags with a 1280×640 preview image (`docs/demo/og-image.png`).
- [ROADMAP.md](ROADMAP.md) with done, next (help wanted) and later items, linked from the README and the Discussions.
- Labels, issue templates and a Discussions setup that point new contributors to good first issues.
- Security response headers (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`), bounded chunked upload checks (`413`), and atomic lock-guarded `data/scans.json` persistence in `backend/main.py`.
- Frontend HTML escaping, `verdict` allowlisting, and safe URL/data-URL validation in `frontend/app.js`.
- Community & open-source standards (`CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue/PR templates), GitHub Actions CI + CodeQL + Dependabot, `pyproject.toml`, and non-root Docker setup.
- Package version bumped to `0.2.0` in `pyproject.toml`.

### Changed
- README preview now shows light screenshots at the top (JPG, downscaled) and keeps the GIF demos and MP4 links inside a collapsible section, so the page loads faster on phones.
- GitHub Actions: `codeql-action` group and `docker/setup-buildx-action` updated by Dependabot.

## [0.1.0] - 2026-12-23

### Added
- **Single-Watch Scan (`POST /api/scan`)**: Upload dial and optional caseback photos with an asking price to get a watch ID, conservative resale ranges (`working` and `parts`), deterministic profit breakdown (`BUY`, `CHECK_FIRST`, `PASS`, `RETAKE`), walk-away offer price, and manual inspection checklist.
- **Pre-Scan Photo Quality Check (`POST /api/check-photo`)**: Pillow-based local check for small dimensions, dark/overexposed lighting, center glare, blur, and tiny watch framing before any AI API call.
- **Live Mobile Camera HUD (`frontend/`)**: Full-screen `getUserMedia` camera overlay with reticle scan animation, locked verdict overlays, and frozen snapshot error recovery.
- **Offline / Weak-Signal Support**: `localStorage` caching for last result, history, and health status plus automatic scan queuing and flush when connectivity returns.
- **Saved Sold Comps (`data/comps.json`, `backend/comps.py`)**: Match real sold listings to override AI working resale ranges with verifiable comps and dates.
- **Tray Scan & Tap-to-Crop (`POST /api/scan-tray`, `POST /api/detect-tray`)**: Multi-watch text listing and optional open-vocabulary YOLOE-26 tray box detection with interactive tap-to-crop scanning.
- **Trip Tracking & Hardening**: Scan thumbnails, `PATCH /api/scans/{id}` bought/sold profit tracking, trip summary, 20 MB upload caps, history trimming, and optional `APP_PASSCODE` protection.
- **Reel-Style Video Overlay (`scripts/annotate_video.py`)**: Optional YOLOE-26 + ByteTrack + OpenCV three-beat annotation script.
