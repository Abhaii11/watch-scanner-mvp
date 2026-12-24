# Project Rules — Watch Scanner MVP

## Stack & Environment
- OS/Shell: Windows (PowerShell) / macOS (zsh). Provide compatible venv & run commands.
- Backend: Python + FastAPI + Uvicorn + Pydantic.
- Frontend: Single-page vanilla HTML/CSS/JS served by FastAPI (no heavy build tools for v1).
- Beginner-friendly code: Keep modules small, well-commented, and easy to read.

## Core Guardrails
- Default to `SCAN_MODE=mock` in `.env.example` so the app runs cleanly with zero API cost.
- Never hardcode API keys, secrets, or session cookies. Read them from `.env` via `python-dotenv`.
- Never fabricate precision metrics like "97% original" or "78% condition" from a photo. Return realistic `resale_working_range`, `resale_parts_range`, `confidence` (`low` | `medium` | `high`), and a manual `inspection_checklist` instead.
- Separate visual estimation from profit math: always compute net profit deterministically in `backend/pricing.py` using configurable fee % and repair buffer.
- Always run `python -m unittest discover -s tests` and `node --check frontend/app.js` after changes, and update `CHANGELOG.md` for releases.
