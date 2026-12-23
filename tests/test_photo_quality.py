"""Tests for the local photo quality check (blur, glare, light, size).

All images are made in memory with Pillow, so no AI call or CV package is used.
"""

from io import BytesIO
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

import backend.main as main_module
from backend.photo_quality import check_photo_quality


def _to_jpeg(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _watch_image(size: int = 900) -> Image.Image:
    """A plain grey photo with a detailed dark 'watch' in the middle."""
    img = Image.new("RGB", (size, size), (150, 140, 130))
    draw = ImageDraw.Draw(img)
    cx, cy, r = size // 2, size // 2, int(size * 0.28)
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(25, 28, 35), outline=(200, 200, 210), width=6)
    draw.ellipse((cx - r // 2, cy - r // 2, cx + r // 2, cy + r // 2), fill=(240, 240, 238), outline=(40, 40, 40), width=3)
    for i in range(12):
        angle = math.radians(i * 30)
        draw.line(
            (cx, cy, cx + int(math.cos(angle) * r * 0.75), cy + int(math.sin(angle) * r * 0.75)),
            fill=(220, 220, 220),
            width=2,
        )
    return img


def _codes(image_bytes: bytes) -> list[str]:
    return [issue["code"] for issue in check_photo_quality(image_bytes).issues]


class PhotoQualityUnitTests(unittest.TestCase):
    """Direct checks on the image analysis."""

    def test_good_watch_photo_passes(self) -> None:
        report = check_photo_quality(_to_jpeg(_watch_image()))
        self.assertTrue(report.ok)
        self.assertEqual(report.issues, [])

    def test_dark_photo_is_flagged(self) -> None:
        dark = ImageEnhance.Brightness(_watch_image()).enhance(0.1)
        self.assertEqual(_codes(_to_jpeg(dark)), ["too_dark"])

    def test_white_photo_is_flagged_as_too_bright(self) -> None:
        white = Image.new("RGB", (600, 600), (255, 255, 255))
        self.assertEqual(_codes(_to_jpeg(white)), ["too_bright"])

    def test_blurry_photo_is_flagged(self) -> None:
        blurry = _watch_image().filter(ImageFilter.GaussianBlur(8))
        self.assertIn("blurry", _codes(_to_jpeg(blurry)))

    def test_flat_single_colour_photo_is_blurry(self) -> None:
        flat = Image.new("RGB", (600, 600), (120, 120, 120))
        self.assertEqual(_codes(_to_jpeg(flat)), ["blurry"])

    def test_tiny_photo_is_flagged(self) -> None:
        tiny = _watch_image().resize((200, 200))
        self.assertIn("too_small", _codes(_to_jpeg(tiny)))

    def test_small_watch_on_plain_background_is_flagged(self) -> None:
        sheet = Image.new("RGB", (900, 900), (250, 250, 248))
        sheet.paste(_watch_image().resize((200, 200)), (350, 350))
        self.assertEqual(_codes(_to_jpeg(sheet)), ["watch_too_small"])

    def test_glare_in_the_middle_is_flagged(self) -> None:
        img = Image.new("RGB", (800, 800), (70, 70, 70))
        draw = ImageDraw.Draw(img)
        draw.ellipse((160, 160, 640, 640), fill=(255, 255, 255))
        self.assertEqual(_codes(_to_jpeg(img)), ["glare"])

    def test_busy_background_skips_the_small_watch_check(self) -> None:
        # Stripes on the border mean "busy scene", so subject size is not judged.
        img = Image.new("RGB", (900, 900), (150, 140, 130))
        draw = ImageDraw.Draw(img)
        for x in range(0, 900, 12):
            draw.line((x, 0, x, 900), fill=(50, 40, 30), width=4)
        img.paste(_watch_image().resize((160, 160)), (370, 370))
        self.assertNotIn("watch_too_small", _codes(_to_jpeg(img)))

    def test_bad_bytes_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            check_photo_quality(b"not an image")
        with self.assertRaises(ValueError):
            check_photo_quality(b"")

    def test_issue_messages_are_plain_text(self) -> None:
        report = check_photo_quality(_to_jpeg(ImageEnhance.Brightness(_watch_image()).enhance(0.1)))
        message = report.issues[0]["message"]
        self.assertTrue(message.endswith("."))
        self.assertIn("dark", message.lower())


class PhotoCheckEndpointTests(unittest.TestCase):
    """Tests for POST /api/check-photo."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_scans = Path(self.tmpdir.name) / "scans.json"
        self.env_patch = patch.dict(os.environ, {"SCAN_MODE": "mock"}, clear=False)
        self.data_patch = patch.object(main_module, "DATA_FILE", self.tmp_scans)
        self.env_patch.start()
        self.data_patch.start()
        self.client = TestClient(main_module.app)

    def tearDown(self) -> None:
        self.data_patch.stop()
        self.env_patch.stop()
        self.tmpdir.cleanup()

    def _post(self, image_bytes: bytes, name: str = "dial.jpg"):
        return self.client.post(
            "/api/check-photo",
            files={"dial_photo": (name, image_bytes, "image/jpeg")},
        )

    def test_good_photo_returns_ok(self) -> None:
        resp = self._post(_to_jpeg(_watch_image()))
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json(), {"ok": True, "issues": []})

    def test_bad_photo_returns_plain_messages(self) -> None:
        blurry = _watch_image().filter(ImageFilter.GaussianBlur(8))
        resp = self._post(_to_jpeg(blurry))
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        self.assertFalse(data["ok"])
        self.assertEqual([issue["code"] for issue in data["issues"]], ["blurry"])
        self.assertIn("blurry", data["issues"][0]["message"].lower())

    def test_invalid_image_returns_400(self) -> None:
        resp = self._post(b"not an image", "dial.jpg")
        self.assertEqual(resp.status_code, 400)

    def test_missing_file_returns_422(self) -> None:
        resp = self.client.post("/api/check-photo")
        self.assertEqual(resp.status_code, 422)

    def test_check_does_not_save_history_or_call_the_scanner(self) -> None:
        with patch.object(main_module, "scan_watch") as scan_mock:
            resp = self._post(_to_jpeg(_watch_image()))
        self.assertEqual(resp.status_code, 200)
        scan_mock.assert_not_called()
        self.assertFalse(self.tmp_scans.exists())


if __name__ == "__main__":
    unittest.main()
