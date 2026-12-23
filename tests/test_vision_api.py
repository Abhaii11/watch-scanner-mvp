"""Mocked unit tests for SCAN_MODE=vision_api (Gemini Interactions API)."""

import base64
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from PIL import Image

import backend.main as main_module
from backend.pricing import calculate_profit_and_verdict
from backend.scanner import preprocess_image


def _make_png(width: int = 64, height: int = 64) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(18, 24, 34)).save(buf, format="PNG")
    return buf.getvalue()


def _sample_gemini_json(**overrides: object) -> str:
    payload = {
        "brand": "Ruhla",
        "model": "Antimagnetic Chronograph",
        "era": "1970s (East Germany)",
        "movement_hint": "Cal. 24-35 pin-lever",
        "confidence": "medium",
        "resale_working_min_usd": 180.0,
        "resale_working_max_usd": 240.0,
        "resale_parts_min_usd": 55.0,
        "resale_parts_max_usd": 90.0,
        "ebay_query": "1970s Ruhla chronograph watch",
        "red_flags": ["Pin-lever movement can be costly to service."],
        "inspection_checklist": ["Verify chronograph start/stop/reset pushers."],
        "uncertainty_note": "Caseback not shown; verify movement condition in person.",
    }
    payload.update(overrides)
    return json.dumps(payload)


class VisionApiTests(unittest.TestCase):
    """Tests for image preprocessing, Gemini Interactions API mocking, and error handling."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_scans = Path(self.tmpdir.name) / "scans.json"
        self.data_patch = patch.object(main_module, "DATA_FILE", self.tmp_scans)
        self.data_patch.start()
        self.client = TestClient(main_module.app)

    def tearDown(self) -> None:
        self.data_patch.stop()
        self.tmpdir.cleanup()

    def test_preprocess_resizes_large_image_to_768(self) -> None:
        large_png = _make_png(2400, 1600)
        b64 = preprocess_image(large_png, label="dial_photo")
        decoded = Image.open(BytesIO(base64.b64decode(b64)))
        self.assertEqual(decoded.format, "JPEG")
        self.assertLessEqual(max(decoded.size), 768)
        self.assertEqual(decoded.size, (768, 512))

    def test_default_model_is_the_working_fallback_model(self) -> None:
        fake_interaction = MagicMock()
        fake_interaction.output_text = _sample_gemini_json()
        fake_client = MagicMock()
        fake_client.interactions.create.return_value = fake_interaction

        with (
            patch.dict(
                os.environ,
                {
                    "SCAN_MODE": "vision_api",
                    "GEMINI_API_KEY": "test-key",
                    "GEMINI_MODEL": "",
                    "GEMINI_FALLBACK_MODEL": "",
                },
                clear=False,
            ),
            patch("backend.scanner.genai.Client", return_value=fake_client),
        ):
            resp = self.client.post(
                "/api/scan",
                files={"dial_photo": ("dial.png", _make_png(), "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )
            health = self.client.get("/api/health")

        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["model_used"], "gemini-3.5-flash-lite")
        self.assertEqual(health.json()["gemini_model"], "gemini-3.5-flash-lite")
        self.assertEqual(fake_client.interactions.create.call_count, 1)
        self.assertEqual(
            fake_client.interactions.create.call_args.kwargs["model"], "gemini-3.5-flash-lite"
        )

    def test_missing_api_key_returns_503(self) -> None:
        with patch.dict(
            os.environ,
            {"SCAN_MODE": "vision_api", "GEMINI_API_KEY": ""},
            clear=False,
        ):
            resp = self.client.post(
                "/api/scan",
                files={"dial_photo": ("dial.png", _make_png(), "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )
        self.assertEqual(resp.status_code, 503)
        self.assertIn("GEMINI_API_KEY", resp.json()["detail"])

    def test_valid_gemini_response_buy_and_pass(self) -> None:
        fake_interaction = MagicMock()
        fake_interaction.output_text = _sample_gemini_json()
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
                    "USD_TO_INR": "92.57",
                    "MARKETPLACE_FEE_PCT": "15",
                    "FIXED_ORDER_FEE_USD": "0.40",
                    "INTL_FEE_PCT": "0",
                    "REPAIR_BUFFER_INR": "1500",
                },
                clear=False,
            ),
            patch("backend.scanner.genai.Client", return_value=fake_client),
        ):
            buy_resp = self.client.post(
                "/api/scan",
                files={
                    "dial_photo": ("dial.png", _make_png(), "image/png"),
                    "caseback_photo": ("back.png", _make_png(), "image/png"),
                },
                data={"asking_price": "1000", "currency": "INR"},
            )
            pass_resp = self.client.post(
                "/api/scan",
                files={"dial_photo": ("dial.png", _make_png(), "image/png")},
                data={"asking_price": "16000", "currency": "INR"},
            )

        self.assertEqual(buy_resp.status_code, 200, buy_resp.text)
        buy_data = buy_resp.json()
        self.assertFalse(buy_data["is_mock"])
        self.assertEqual(buy_data["model_used"], "gemini-3.8-flash")
        self.assertEqual(buy_data["comps_source"], "AI Estimate (Gemini Vision — verify live eBay sold comps)")
        self.assertEqual(buy_data["verdict"], "BUY")
        self.assertEqual(buy_data["resale_working_min"], round(180.0 * 92.57, 0))
        self.assertEqual(buy_data["ebay_query"], "1970s Ruhla chronograph watch")

        self.assertEqual(pass_resp.status_code, 200)
        self.assertEqual(pass_resp.json()["verdict"], "PASS")

        call_kwargs = fake_client.interactions.create.call_args.kwargs
        self.assertIs(call_kwargs["store"], False)
        self.assertEqual(call_kwargs["generation_config"]["thinking_level"], "low")

    def test_429_falls_back_to_fallback_model(self) -> None:
        rate_limit_err = genai_errors.APIError(429, {"error": {"message": "429 Too Many Requests"}})
        fallback_interaction = MagicMock()
        fallback_interaction.output_text = _sample_gemini_json()

        fake_client = MagicMock()
        fake_client.interactions.create.side_effect = [rate_limit_err, fallback_interaction]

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
                "/api/scan",
                files={"dial_photo": ("dial.png", _make_png(), "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )

        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["model_used"], "gemini-3.5-flash-lite")
        self.assertEqual(fake_client.interactions.create.call_count, 2)

    def test_malformed_json_returns_502(self) -> None:
        bad_interaction = MagicMock()
        bad_interaction.output_text = "{not valid json"
        fake_client = MagicMock()
        fake_client.interactions.create.return_value = bad_interaction

        with (
            patch.dict(
                os.environ,
                {
                    "SCAN_MODE": "vision_api",
                    "GEMINI_API_KEY": "test-key",
                    "GEMINI_MODEL": "gemini-3.8-flash",
                },
                clear=False,
            ),
            patch("backend.scanner.genai.Client", return_value=fake_client),
        ):
            resp = self.client.post(
                "/api/scan",
                files={"dial_photo": ("dial.png", _make_png(), "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )

        self.assertEqual(resp.status_code, 502)
        self.assertIn("malformed JSON", resp.json()["detail"])

    def test_collage_zero_resale_returns_retake_and_zero_fees(self) -> None:
        collage_json = _sample_gemini_json(
            brand="Multiple Brands (Collage)",
            model="Multi-watch grid",
            is_single_watch=False,
            confidence="low",
            resale_working_min_usd=0.0,
            resale_working_max_usd=0.0,
            resale_parts_min_usd=0.0,
            resale_parts_max_usd=0.0,
            ebay_query="Multiple Brands (Collage)",
            uncertainty_note="Multiple watches detected; upload a single watch photo.",
        )
        fake_interaction = MagicMock()
        fake_interaction.output_text = collage_json
        fake_client = MagicMock()
        fake_client.interactions.create.return_value = fake_interaction

        with (
            patch.dict(
                os.environ,
                {
                    "SCAN_MODE": "vision_api",
                    "GEMINI_API_KEY": "test-key",
                    "GEMINI_MODEL": "gemini-3.8-flash",
                },
                clear=False,
            ),
            patch("backend.scanner.genai.Client", return_value=fake_client),
        ):
            resp = self.client.post(
                "/api/scan",
                files={"dial_photo": ("collage.png", _make_png(), "image/png")},
                data={"asking_price": "1000", "currency": "INR"},
            )

        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertFalse(data["is_single_watch"])
        self.assertEqual(data["verdict"], "RETAKE")
        self.assertEqual(data["marketplace_fee_amount"], 0.0)
        self.assertEqual(data["marketplace_fee_parts_amount"], 0.0)
        self.assertIsNone(data["estimated_net_profit_working"])
        self.assertIsNone(data["estimated_net_profit_parts"])
        self.assertIsNone(data["walk_away_price"])
        self.assertEqual(data["ebay_query"], "")

    def test_walk_away_price_uses_target_margin(self) -> None:
        base_env = {
            "MARKETPLACE_FEE_PCT": "15",
            "FIXED_ORDER_FEE_USD": "0.40",
            "INTL_FEE_PCT": "0",
            "REPAIR_BUFFER_INR": "1500",
            "USD_TO_INR": "92.57",
        }
        common = dict(
            asking_price=1000.0,
            currency="INR",
            resale_working_min_usd=185.0,
            resale_working_max_usd=235.0,
            resale_parts_min_usd=60.0,
            resale_parts_max_usd=100.0,
            confidence="medium",
            is_single_watch=True,
        )
        with patch.dict(os.environ, {**base_env, "TARGET_MARGIN_PCT": "30"}, clear=False):
            default = calculate_profit_and_verdict(**common)
        with patch.dict(os.environ, {**base_env, "TARGET_MARGIN_PCT": "0"}, clear=False):
            no_margin = calculate_profit_and_verdict(**common)

        # 17125 - 2605.78 fee - 1500 repair - 5137.5 (30%) = 7881.72 -> 7881
        self.assertEqual(default.walk_away_price, 7881.0)
        self.assertEqual(default.target_margin_pct, 30.0)
        # Net at the walk-away price still reaches the target margin.
        net_at_walk_away = 17125.0 - 7881.0 - 2605.78 - 1500.0
        self.assertGreaterEqual(net_at_walk_away, 17125.0 * 0.30)
        # With 0% target margin: 17125 - 2605.78 - 1500 = 13019.22 -> 13019
        self.assertEqual(no_margin.walk_away_price, 13019.0)

    def test_tiered_fixed_order_fee_under_and_over_10_usd(self) -> None:
        with patch.dict(
            os.environ,
            {
                "MARKETPLACE_FEE_PCT": "15",
                "FIXED_ORDER_FEE_USD": "0.40",
                "INTL_FEE_PCT": "0",
                "REPAIR_BUFFER_USD": "2",
            },
            clear=False,
        ):
            under_or_eq_10 = calculate_profit_and_verdict(
                asking_price=3.0,
                currency="USD",
                resale_working_min_usd=10.0,
                resale_working_max_usd=15.0,
                resale_parts_min_usd=5.0,
                resale_parts_max_usd=8.0,
                confidence="medium",
                is_single_watch=True,
            )
            over_10 = calculate_profit_and_verdict(
                asking_price=5.0,
                currency="USD",
                resale_working_min_usd=20.0,
                resale_working_max_usd=30.0,
                resale_parts_min_usd=12.0,
                resale_parts_max_usd=15.0,
                confidence="medium",
                is_single_watch=True,
            )

        # $10 * 15% + $0.30 = $1.80
        self.assertEqual(under_or_eq_10.fixed_order_fee_usd, 0.30)
        self.assertEqual(under_or_eq_10.marketplace_fee_amount, 1.80)
        # $5 * 15% + $0.30 = $1.05
        self.assertEqual(under_or_eq_10.marketplace_fee_parts_amount, 1.05)

        # $20 * 15% + $0.40 = $3.40
        self.assertEqual(over_10.fixed_order_fee_usd, 0.40)
        self.assertEqual(over_10.marketplace_fee_amount, 3.40)
        # $12 * 15% + $0.40 = $2.20
        self.assertEqual(over_10.marketplace_fee_parts_amount, 2.20)


if __name__ == "__main__":
    unittest.main()
