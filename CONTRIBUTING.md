# Contributing to Watch Scanner MVP

Thank you for helping improve Watch Scanner MVP!

## Development Setup

```bash
git clone https://github.com/Abhaii11/watch-scanner-mvp.git
cd watch-scanner-mvp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

By default `.env` uses `SCAN_MODE=mock`, so everything runs locally with zero API keys or billing.

Start the local server:

```bash
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

## Running Tests & Checks

Before opening a pull request, verify all checks pass locally:

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m compileall -q backend scripts tests
node --check frontend/app.js
```

All tests run offline in mock mode with no external API keys or optional CV dependencies required.

## Core Design Guardrails

- **Deterministic profit math stays in `backend/pricing.py`:** Never calculate fees, repair buffers, net profit, or verdicts inside AI prompts or frontend code.
- **No fabricated precision:** Never generate fake percentage scores like `"97% original"`. Return realistic ranges, `confidence` (`low` | `medium` | `high`), and a manual inspection checklist.
- **Keep dependencies lightweight:** Optional computer-vision dependencies stay strictly isolated in `requirements-cv.txt` with lazy imports so core FastAPI boots without heavy ML packages.
- **Never commit secrets or personal data:** Keep `.env` and `data/scans.json` untracked. Use `.env.example` with empty keys for configuration changes.

## Pull Request Process

1. Fork the repository and create a branch (`git checkout -b feat/your-change`).
2. Keep commits focused and update documentation/tests when behavior changes.
3. Verify `unittest`, syntax checks, and mock-mode UI behavior still pass cleanly.
4. Open a Pull Request describing the problem, solution, and verification steps.
