"""Automated smoke tests for Watch Scanner MVP (Phase 1 polish)."""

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
    """Create a minimal valid in-memory PNG for upload tests."""
    buf = BytesIO()
    Image.new("RGB", (48, 48), color=(24, 32, 48)).save(buf, format="PNG")
    return buf.getvalue()


class WatchScannerSmokeTests(unittest.TestCase):
    """End-to-end API smoke tests using an isolated scans.json file."""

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

    def _post_scan(self, asking_price: float, currency: str) -> dict:
        resp = self.client.post(
            "/api/scan",
            files={"dial_photo": ("dial.png", self.png_bytes, "image/png")},
            data={"asking_price": str(asking_price), "currency": currency},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()

    def test_buy_verdict_at_1000_inr(self) -> None:
        data = self._post_scan(1000, "INR")
        self.assertEqual(data["verdict"], "BUY")
        self.assertEqual(data["model"], "Chronograph (Cal. 24-35 Pin-Lever)")
        self.assertTrue(data["is_mock"])
        self.assertEqual(data["resale_working_min"], 17125.0)
        self.assertEqual(data["resale_parts_min"], 5554.0)
        self.assertGreater(data["marketplace_fee_parts_amount"], 0)
        self.assertGreater(data["estimated_net_profit_working"], 0)
        self.assertGreater(data["estimated_net_profit_parts"], 0)
        # Walk-away: 17125 low working - 2605.78 fee - 1500 repair - 30% margin 5137.5 = 7881.72 -> 7881
        self.assertEqual(data["target_margin_pct"], 30.0)
        self.assertEqual(data["walk_away_price"], 7881.0)

    def test_pass_verdict_at_16000_inr(self) -> None:
        data = self._post_scan(16000, "INR")
        self.assertEqual(data["verdict"], "PASS")
        self.assertLessEqual(data["estimated_net_profit_working"], 0)
        self.assertLess(data["estimated_net_profit_parts"], 0)

    def test_currency_switching_usd_vs_inr(self) -> None:
        inr = self._post_scan(4500, "INR")
        usd = self._post_scan(50, "USD")

        self.assertEqual(inr["currency"], "INR")
        self.assertEqual(inr["repair_buffer"], 1500.0)
        self.assertEqual(inr["resale_working_min"], 17125.0)

        self.assertEqual(usd["currency"], "USD")
        self.assertEqual(usd["repair_buffer"], 25.0)
        self.assertEqual(usd["resale_working_min"], 185.0)
        self.assertEqual(usd["resale_parts_min"], 60.0)
        # Walk-away USD: 185 - 28.15 fee - 25 repair - 30% margin 55.5 = 76.35
        self.assertEqual(usd["walk_away_price"], 76.35)

    def test_history_persistence_and_delete(self) -> None:
        created = self._post_scan(1000, "INR")
        scan_id = created["scan_id"]

        listed = self.client.get("/api/scans")
        self.assertEqual(listed.status_code, 200)
        ids = [item["scan_id"] for item in listed.json()]
        self.assertIn(scan_id, ids)

        deleted = self.client.delete(f"/api/scans/{scan_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["deleted"], scan_id)

        listed_after = self.client.get("/api/scans")
        self.assertNotIn(scan_id, [item["scan_id"] for item in listed_after.json()])

        missing = self.client.delete(f"/api/scans/{scan_id}")
        self.assertEqual(missing.status_code, 404)

    def test_legacy_scan_record_without_parts_fee_loads_cleanly(self) -> None:
        legacy_record = {
            "scan_id": "legacy123",
            "created_at": "2026-12-22T06:31:02+00:00",
            "brand": "Ruhla (UMF)",
            "model": "Chronograph (Cal. 24 Pin-Lever)",
            "era": "1970s (East Germany / GDR)",
            "confidence": "medium",
            "resale_working_min": 15725.0,
            "resale_working_max": 19975.0,
            "resale_parts_min": 5100.0,
            "resale_parts_max": 8500.0,
            "currency": "INR",
            "asking_price": 1000.0,
            "marketplace_fee_pct": 13.0,
            "marketplace_fee_amount": 2044.25,
            "repair_buffer": 1500.0,
            "estimated_net_profit_working": 11180.75,
            "estimated_net_profit_parts": 3437.0,
            "verdict": "BUY",
            "red_flags": [],
            "inspection_checklist": [],
            "comps_source": "DEMO DATA",
            "ebay_query": "Ruhla Chronograph",
            "is_mock": True,
        }
        import json
        self.tmp_scans.write_text(json.dumps([legacy_record]), encoding="utf-8")
        listed = self.client.get("/api/scans")
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual(listed.json()[0]["scan_id"], "legacy123")
        self.assertEqual(listed.json()[0]["marketplace_fee_parts_amount"], 0.0)


if __name__ == "__main__":
    unittest.main()
