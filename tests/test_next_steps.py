"""Tests for next-step list items 2, 6, 7, 8 (comps, tray list, tracking, limits)."""

from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from PIL import Image

import backend.main as main_module


def _make_test_png(width: int = 48, height: int = 48) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(24, 32, 48)).save(buf, format="PNG")
    return buf.getvalue()


class NextStepTests(unittest.TestCase):
    """API tests with an isolated scans.json file and mock scan mode."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_scans = Path(self.tmpdir.name) / "scans.json"
        self.env_patch = patch.dict(
            os.environ,
            {
                "SCAN_MODE": "mock",
                "DEFAULT_CURRENCY": "INR",
                "USD_TO_INR": "92.57",
                "MARKETPLACE_FEE_PCT": "15",
                "FIXED_ORDER_FEE_USD": "0.40",
                "INTL_FEE_PCT": "0",
                "REPAIR_BUFFER_INR": "1500",
                "REPAIR_BUFFER_USD": "25",
                "APP_PASSCODE": "",
                "COMPS_FILE": "",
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

    def _post_scan(self, asking_price: float = 1000, currency: str = "INR") -> dict:
        resp = self.client.post(
            "/api/scan",
            files={"dial_photo": ("dial.png", self.png_bytes, "image/png")},
            data={"asking_price": str(asking_price), "currency": currency},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    # Step 2: saved sold comps
    def test_saved_comps_replace_ai_working_range(self) -> None:
        comps_file = Path(self.tmpdir.name) / "comps.json"
        comps_file.write_text(
            json.dumps(
                [
                    {
                        "match": ["ruhla", "gdr"],
                        "title": "Ruhla Chronograph sold listing A",
                        "price_usd": 200.0,
                        "sold_date": "2026-11-01",
                        "source": "eBay sold",
                        "url": "https://example.com/a",
                    },
                    {
                        "match": ["ruhla", "gdr"],
                        "title": "Ruhla Chronograph sold listing B",
                        "price_usd": 240.0,
                        "sold_date": "2026-12-01",
                        "source": "eBay sold",
                        "url": "https://example.com/b",
                    },
                ]
            ),
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"COMPS_FILE": str(comps_file)}, clear=False):
            data = self._post_scan(1000, "INR")

        self.assertEqual(data["resale_working_min"], round(200.0 * 92.57))
        self.assertEqual(data["resale_working_max"], round(240.0 * 92.57))
        self.assertIn("Saved sold comps: 2 listing(s)", data["comps_source"])
        self.assertEqual(len(data["comps"]), 2)
        # Newest comp first, with date and source shown.
        self.assertEqual(data["comps"][0]["sold_date"], "2026-12-01")
        self.assertEqual(data["comps"][0]["source"], "eBay sold")

    def test_unmatched_watch_keeps_ai_range(self) -> None:
        comps_file = Path(self.tmpdir.name) / "comps.json"
        comps_file.write_text(
            json.dumps(
                [
                    {
                        "match": ["rolex", "datejust"],
                        "title": "Rolex Datejust",
                        "price_usd": 5000.0,
                        "sold_date": "2026-12-01",
                        "source": "eBay sold",
                    }
                ]
            ),
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"COMPS_FILE": str(comps_file)}, clear=False):
            data = self._post_scan(1000, "INR")
        self.assertEqual(data["resale_working_min"], 17125.0)
        self.assertEqual(data["comps"], [])

    # Step 6: tray list
    def test_tray_mock_returns_rows_with_split_ask(self) -> None:
        resp = self.client.post(
            "/api/scan-tray",
            files={"dial_photo": ("tray.png", self.png_bytes, "image/png")},
            data={"asking_price": "3000", "currency": "INR"},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        items = resp.json()
        self.assertEqual(len(items), 3)
        for item in items:
            self.assertEqual(item["asking_price"], 1000.0)
            self.assertIn(item["verdict"], {"BUY", "CHECK_FIRST", "PASS", "RETAKE"})
            self.assertTrue(item["is_single_watch"])
            self.assertTrue(item["scan_id"].startswith("tray-"))
        # Tray rows are not saved to history.
        self.assertEqual(self.client.get("/api/scans").json(), [])

    def test_tray_vision_api_parses_watch_list(self) -> None:
        payload = {
            "watches": [
                {
                    "brand": "Seiko",
                    "model": "SKX007",
                    "era": "1990s",
                    "movement_hint": "7S26 automatic",
                    "is_single_watch": True,
                    "confidence": "high",
                    "resale_working_min_usd": 150.0,
                    "resale_working_max_usd": 220.0,
                    "resale_parts_min_usd": 40.0,
                    "resale_parts_max_usd": 70.0,
                    "ebay_query": "Seiko SKX007",
                    "red_flags": ["Aftermarket bezel insert."],
                    "inspection_checklist": ["Check crown."],
                    "uncertainty_note": "Check bezel in person.",
                }
            ]
        }
        fake_interaction = MagicMock()
        fake_interaction.output_text = json.dumps(payload)
        fake_client = MagicMock()
        fake_client.interactions.create.return_value = fake_interaction

        with (
            patch.dict(
                os.environ,
                {
                    "SCAN_MODE": "vision_api",
                    "GEMINI_API_KEY": "test-key",
                    "GEMINI_MODEL": "gemini-3.8-flash",
                    "GEMINI_FALLBACK_MODEL": "gemini-3.5-flash-lite",
                },
                clear=False,
            ),
            patch("backend.scanner.genai.Client", return_value=fake_client),
        ):
            resp = self.client.post(
                "/api/scan-tray",
                files={"dial_photo": ("tray.png", self.png_bytes, "image/png")},
                data={"asking_price": "5000", "currency": "INR"},
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        items = resp.json()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["brand"], "Seiko")
        self.assertEqual(items[0]["asking_price"], 5000.0)
        self.assertEqual(items[0]["model_used"], "gemini-3.8-flash")

    # Step 7: photo thumbnail + deal tracking
    def test_scan_saves_thumbnail_and_patch_updates_deal(self) -> None:
        created = self._post_scan(1000, "INR")
        self.assertTrue(created["thumbnail"].startswith("data:image/jpeg;base64,"))

        updated = self.client.patch(
            f"/api/scans/{created['scan_id']}",
            json={"bought_price": 1000, "sold_price": 2500},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["bought_price"], 1000.0)
        self.assertEqual(updated.json()["sold_price"], 2500.0)
        self.assertEqual(updated.json()["thumbnail"], created["thumbnail"])

        listed = self.client.get("/api/scans").json()
        self.assertEqual(listed[0]["sold_price"], 2500.0)

        bad = self.client.patch(f"/api/scans/{created['scan_id']}", json={"sold_price": -5})
        self.assertEqual(bad.status_code, 422)
        missing = self.client.patch("/api/scans/nope", json={"sold_price": 10})
        self.assertEqual(missing.status_code, 404)

    # Step 8: server limits and passcode
    def test_passcode_required_when_set(self) -> None:
        with patch.dict(os.environ, {"APP_PASSCODE": "open-sesame"}, clear=False):
            health = self.client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            self.assertTrue(health.json()["passcode_required"])

            blocked = self.client.get("/api/scans")
            self.assertEqual(blocked.status_code, 401)

            wrong = self.client.get("/api/scans", headers={"X-App-Passcode": "nope"})
            self.assertEqual(wrong.status_code, 401)

            allowed = self.client.get("/api/scans", headers={"X-App-Passcode": "open-sesame"})
            self.assertEqual(allowed.status_code, 200)

            blocked_post = self.client.post(
                "/api/scan",
                files={"dial_photo": ("dial.png", self.png_bytes, "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )
            self.assertEqual(blocked_post.status_code, 401)

    def test_oversized_request_returns_413(self) -> None:
        with patch.object(main_module, "MAX_REQUEST_BYTES", 10):
            resp = self.client.post(
                "/api/scan",
                files={"dial_photo": ("dial.png", self.png_bytes, "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )
        self.assertEqual(resp.status_code, 413)

    def test_saved_scans_trimmed_by_count_and_size(self) -> None:
        scans = [{"scan_id": f"s{i}", "blob": "x" * 80} for i in range(4)]
        with patch.object(main_module, "MAX_SCANS", 2):
            main_module._save_scans(scans)
        kept = json.loads(self.tmp_scans.read_text(encoding="utf-8"))
        self.assertEqual([s["scan_id"] for s in kept], ["s0", "s1"])

        with patch.object(main_module, "MAX_SCANS", 50), patch.object(
            main_module, "MAX_DATA_FILE_BYTES", 200
        ):
            main_module._save_scans(scans)
            raw = self.tmp_scans.read_text(encoding="utf-8")
        kept = json.loads(raw)
        self.assertLess(len(raw.encode("utf-8")), 200)
        self.assertEqual(kept[0]["scan_id"], "s0")
        self.assertLess(len(kept), 4)


if __name__ == "__main__":
    unittest.main()
