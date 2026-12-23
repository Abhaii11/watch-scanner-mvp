"""Tests for Track A: POST /api/detect-tray and box coordinate clamping."""

from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

import backend.main as main_module
from backend.tray_detector import DetectorUnavailable, normalize_boxes


def _make_test_png(width: int = 640, height: int = 480) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), color=(24, 32, 48)).save(buf, format="PNG")
    return buf.getvalue()


# A normal answer from the detector, as backend.tray_detector.detect_tray gives it.
_SAMPLE_DETECTION = {
    "image_width": 1600,
    "image_height": 1200,
    "high_density": False,
    "watches": [
        {"index": 0, "x1": 0.1, "y1": 0.2, "x2": 0.3, "y2": 0.5, "confidence": 0.71},
        {"index": 1, "x1": 0.6, "y1": 0.2, "x2": 0.8, "y2": 0.55, "confidence": 0.64},
    ],
}


class TrayDetectApiTests(unittest.TestCase):
    """API tests with a mocked detector (no real model run)."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_scans = Path(self.tmpdir.name) / "scans.json"
        self.env_patch = patch.dict(
            os.environ,
            {"SCAN_MODE": "mock", "APP_PASSCODE": "", "DEFAULT_CURRENCY": "INR"},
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

    def _post_detect(self, **data: str):
        form = {"default_ask": "500", "currency": "INR"}
        form.update(data)
        return self.client.post(
            "/api/detect-tray",
            files={"dial_photo": ("tray.png", self.png_bytes, "image/png")},
            data=form,
        )

    def test_returns_boxes_and_echoes_ask(self) -> None:
        with patch.object(
            main_module, "detect_tray", return_value=_SAMPLE_DETECTION
        ) as fake_detect:
            resp = self._post_detect()
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertEqual(data["image_width"], 1600)
        self.assertEqual(data["image_height"], 1200)
        self.assertEqual(data["default_ask"], 500.0)
        self.assertEqual(data["currency"], "INR")
        self.assertEqual(len(data["watches"]), 2)
        self.assertEqual(data["watches"][0]["index"], 0)
        self.assertEqual(data["watches"][0]["x1"], 0.1)
        self.assertEqual(data["watches"][1]["confidence"], 0.64)
        # high_density defaults to False and is passed to the detector.
        self.assertFalse(fake_detect.call_args.kwargs["high_density"])

    def test_high_density_flag_is_passed(self) -> None:
        with patch.object(
            main_module, "detect_tray", return_value=_SAMPLE_DETECTION
        ) as fake_detect:
            resp = self._post_detect(high_density="true")
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertTrue(fake_detect.call_args.kwargs["high_density"])

    def test_missing_cv_packages_return_503(self) -> None:
        with patch.object(
            main_module,
            "detect_tray",
            side_effect=DetectorUnavailable(
                "Tray photo detection needs the optional CV packages. "
                "Install them with: pip install -r requirements-cv.txt"
            ),
        ):
            resp = self._post_detect()
        self.assertEqual(resp.status_code, 503)
        self.assertIn("requirements-cv.txt", resp.json()["detail"])

    def test_invalid_image_returns_400(self) -> None:
        resp = self.client.post(
            "/api/detect-tray",
            files={"dial_photo": ("tray.png", b"not an image", "image/png")},
            data={"default_ask": "500", "currency": "INR"},
        )
        self.assertEqual(resp.status_code, 400)

    def test_negative_ask_is_rejected(self) -> None:
        resp = self._post_detect(default_ask="-1")
        self.assertEqual(resp.status_code, 422)


class NormalizeBoxesTests(unittest.TestCase):
    """Pure box math, no CV packages needed."""

    def test_clamps_to_image_and_makes_shares(self) -> None:
        boxes = [(-20.0, 100.0, 220.0, 400.0, 0.9)]
        result = normalize_boxes(boxes, width=1000, height=1000)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["x1"], 0.0)
        self.assertEqual(result[0]["y1"], 0.1)
        self.assertEqual(result[0]["x2"], 0.22)
        self.assertEqual(result[0]["y2"], 0.4)
        self.assertEqual(result[0]["confidence"], 0.9)

    def test_clamps_box_outside_right_and_bottom(self) -> None:
        boxes = [(800.0, 700.0, 1400.0, 1500.0, 0.5)]
        result = normalize_boxes(boxes, width=1000, height=1000)
        self.assertEqual(result[0]["x2"], 1.0)
        self.assertEqual(result[0]["y2"], 1.0)

    def test_reversed_corners_are_fixed(self) -> None:
        boxes = [(300.0, 400.0, 100.0, 200.0, 0.8)]
        result = normalize_boxes(boxes, width=1000, height=1000)
        self.assertEqual(result[0]["x1"], 0.1)
        self.assertEqual(result[0]["y1"], 0.2)
        self.assertEqual(result[0]["x2"], 0.3)
        self.assertEqual(result[0]["y2"], 0.4)

    def test_tiny_boxes_are_dropped(self) -> None:
        boxes = [(10.0, 10.0, 15.0, 15.0, 0.9), (100.0, 100.0, 200.0, 200.0, 0.7)]
        result = normalize_boxes(boxes, width=1000, height=1000)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["index"], 0)
        self.assertEqual(result[0]["x1"], 0.1)

    def test_sorted_top_to_bottom_then_left_to_right(self) -> None:
        boxes = [
            (500.0, 500.0, 700.0, 700.0, 0.6),
            (100.0, 500.0, 300.0, 700.0, 0.7),
            (100.0, 100.0, 300.0, 300.0, 0.8),
        ]
        result = normalize_boxes(boxes, width=1000, height=1000)
        self.assertEqual([(b["x1"], b["y1"]) for b in result], [(0.1, 0.1), (0.1, 0.5), (0.5, 0.5)])
        self.assertEqual([b["index"] for b in result], [0, 1, 2])

    def test_zero_size_image_returns_empty(self) -> None:
        self.assertEqual(normalize_boxes([(1, 1, 50, 50, 0.5)], 0, 100), [])


if __name__ == "__main__":
    unittest.main()
