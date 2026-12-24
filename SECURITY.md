# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `main` / `0.1.x` | Yes |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report security issues privately using **GitHub Security Advisories** (**Security -> Advisories -> Report a vulnerability** on this repository) or contact the maintainer directly.

Please include:
- A clear description of the issue and potential impact.
- Minimal steps or a proof-of-concept to reproduce it.
- Any affected endpoints, headers, or configuration settings.

You can expect an initial response within 72 hours.

## Deployment & Privacy Notes

- **API keys:** `GEMINI_API_KEY` is read from `.env` or environment variables at runtime and is never exposed to the browser frontend.
- **Network exposure:** By default, bind to `127.0.0.1` for local use. If exposing the app on a local Wi-Fi network or behind a reverse proxy, set `APP_PASSCODE` in `.env` and serve over HTTPS (`getUserMedia` camera access requires HTTPS outside `localhost`).
- **Uploaded photos:** Photos sent in `SCAN_MODE=vision_api` are transmitted to Google Gemini according to your API key settings. In `SCAN_MODE=mock`, photos remain strictly local.
