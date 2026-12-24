"""Security and hardening tests for public release readiness."""

from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

import backend.main as main_module


def _make_test_png() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (48, 48), color=(24, 32, 48)).save(buf, format="PNG")
    return buf.getvalue()


class SecurityAndHardeningTests(unittest.TestCase):
    """Verify security headers, chunked upload limits, and frontend XSS safeguards."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_scans = Path(self.tmpdir.name) / "scans.json"
        self.env_patch = patch.dict(
            os.environ,
            {
                "SCAN_MODE": "mock",
                "APP_PASSCODE": "",
            },
            clear=False,
        )
        self.data_patch = patch.object(main_module, "DATA_FILE", self.tmp_scans)
        self.env_patch.start()
        self.data_patch.start()
        self.client = TestClient(main_module.app)
        self.png_bytes = _make_test_png()

    def tearDown(self) -> None:
        self.data_patch.stop()
        self.env_patch.stop()
        self.tmpdir.cleanup()

    def test_security_headers_present_on_api_and_static(self) -> None:
        api_resp = self.client.get("/api/health")
        self.assertEqual(api_resp.status_code, 200)
        self.assertEqual(api_resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(api_resp.headers.get("referrer-policy"), "no-referrer")
        self.assertEqual(api_resp.headers.get("x-frame-options"), "DENY")

        page_resp = self.client.get("/")
        self.assertEqual(page_resp.status_code, 200)
        self.assertEqual(page_resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(page_resp.headers.get("referrer-policy"), "no-referrer")
        self.assertEqual(page_resp.headers.get("x-frame-options"), "DENY")

    def test_bounded_upload_reader_rejects_oversized_file_without_content_length_match(self) -> None:
        with patch.object(main_module, "MAX_REQUEST_BYTES", 10):
            # TestClient / ASGI still routes through _read_upload_bytes if Content-Length is small/absent.
            resp = self.client.post(
                "/api/check-photo",
                files={"dial_photo": ("dial.png", self.png_bytes, "image/png")},
            )
        self.assertEqual(resp.status_code, 413)

    def test_atomic_save_scans_creates_valid_json_without_stray_temp_files(self) -> None:
        main_module._save_scans([{"scan_id": "abc123", "brand": "Test"}])
        self.assertTrue(self.tmp_scans.exists())
        leftovers = [p for p in self.tmp_scans.parent.iterdir() if p.name.startswith(".scans.")]
        self.assertEqual(leftovers, [])

    def test_frontend_uses_html_escaping_and_safe_url_validation(self) -> None:
        app_js = (Path(__file__).resolve().parent.parent / "frontend" / "app.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("function escapeHtml(", app_js)
        self.assertIn("function safeHttpUrl(", app_js)
        self.assertIn("function safeImageDataUrl(", app_js)
        self.assertIn("escapeHtml(scan.brand)", app_js)
        self.assertIn("escapeHtml(item.brand)", app_js)


if __name__ == "__main__":
    unittest.main()
