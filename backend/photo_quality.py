"""Photo quality check before a scan (no AI call, Pillow only).

A blurry, dark, glaring, or very small photo gives a bad watch ID and costs an
API call. This module looks at the photo on the local server first and returns
plain-English issues so the user can retake it.

It is a rough guide, not a perfection check:
- "too dark" / "too bright" look at the average brightness.
- "glare" looks at very bright pixels in the middle of the photo.
- "blurry" looks at how strong the edges are in the middle of the photo.
- "watch too small" only fires on a plain background, when the subject covers
  a small part of the photo. Busy backgrounds skip this check.
"""

from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

# Analysis copy size: small enough to be fast, big enough to judge the photo.
ANALYSIS_MAX_DIM = 512

# Photo size: a very small photo cannot show dial text.
MIN_SIDE_PX = 300

# Brightness (average grey level, 0..255).
DARK_MEAN_LUMA = 42.0
BRIGHT_MEAN_LUMA = 250.0

# Glare: share of near-white pixels in the middle 60% of the photo.
GLARE_PIXEL_LUMA = 248
GLARE_MAX_SHARE = 0.22

# Blur: variance of a Laplacian (edge finder) on the middle 60% of the photo.
# Low variance means few clear edges, so the photo is likely soft or blurry.
BLUR_EDGE_VARIANCE = 120.0

# "Watch too small": plain background and subject covers less than this share.
PLAIN_BACKGROUND_MAX_STD = 18.0
SMALL_SUBJECT_MAX_SHARE = 0.10
SUBJECT_DIFF = 45


ISSUE_MESSAGES = {
    "too_small": "Photo is too small. Move closer or upload a larger photo.",
    "too_dark": "Photo is too dark. Move to better light and retake.",
    "too_bright": "Photo is too bright. Turn off the flash and retake.",
    "glare": "Strong glare on the watch. Tilt the phone or the watch and retake.",
    "blurry": "Photo looks blurry. Hold still, tap the watch to focus, and retake.",
    "watch_too_small": "The watch looks small in the photo. Move closer or crop to one watch.",
}


@dataclass
class PhotoQuality:
    """Result of the local photo check. `issues` holds short codes and messages."""

    ok: bool
    issues: list[dict] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def _issue(code: str) -> dict:
    return {"code": code, "message": ISSUE_MESSAGES[code]}


def _center_crop(gray: Image.Image) -> Image.Image:
    """Return the middle 60% box of an image, where the watch should be."""
    w, h = gray.size
    dx, dy = int(w * 0.2), int(h * 0.2)
    return gray.crop((dx, dy, max(dx + 1, w - dx), max(dy + 1, h - dy)))


def _edge_variance(center: Image.Image) -> float:
    """Variance of a Laplacian edge image. Higher means sharper."""
    edges = center.filter(
        ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
    )
    return float(ImageStat.Stat(edges).var[0])


def _plain_background_border(rgb: Image.Image) -> bool:
    """True when the outer border looks like one plain color (not a busy scene)."""
    w, h = rgb.size
    band = max(2, min(w, h) // 20)
    strips = [
        rgb.crop((0, 0, w, band)),
        rgb.crop((0, h - band, w, h)),
        rgb.crop((0, 0, band, h)),
        rgb.crop((w - band, 0, w, h)),
    ]
    for strip in strips:
        stats = ImageStat.Stat(strip)
        # Use the mean of the per-channel standard deviations.
        if sum(stats.stddev) / 3.0 > PLAIN_BACKGROUND_MAX_STD:
            return False
    return True


def _subject_share(rgb: Image.Image) -> float:
    """Share of pixels that differ from the plain background color (border mean)."""
    w, h = rgb.size
    band = max(2, min(w, h) // 20)
    border_pixels = [
        rgb.crop((0, 0, w, band)),
        rgb.crop((0, h - band, w, h)),
        rgb.crop((0, 0, band, h)),
        rgb.crop((w - band, 0, w, h)),
    ]
    bg = [int(round(sum(ImageStat.Stat(p).mean[i] for p in border_pixels) / 4)) for i in range(3)]

    # Max channel difference from the background color.
    diff = None
    for index, channel in enumerate(rgb.split()):
        d = ImageChops.difference(channel, Image.new("L", rgb.size, bg[index]))
        diff = d if diff is None else ImageChops.lighter(diff, d)
    mask = diff.point(lambda value: 255 if value > SUBJECT_DIFF else 0)
    subject = sum(mask.histogram()[255:])
    return subject / float(w * h)


def check_photo_quality(image_bytes: bytes) -> PhotoQuality:
    """Check one watch photo and return the issues that may spoil the scan."""
    if not image_bytes:
        raise ValueError("Photo file is empty.")
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            oriented = ImageOps.exif_transpose(img)
            rgb = oriented.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Invalid image for dial_photo.") from exc

    width, height = rgb.size
    small_size = [(_issue("too_small"))] if min(width, height) < MIN_SIDE_PX else []

    # Work on a smaller copy for speed.
    work = rgb.copy()
    if max(work.size) > ANALYSIS_MAX_DIM:
        work.thumbnail((ANALYSIS_MAX_DIM, ANALYSIS_MAX_DIM), Image.Resampling.LANCZOS)

    gray = ImageOps.grayscale(work)
    mean_luma = float(ImageStat.Stat(gray).mean[0])
    center = _center_crop(gray)
    center_mean = float(ImageStat.Stat(center).mean[0])
    center_hist = center.histogram()
    center_pixels = max(1, center.size[0] * center.size[1])
    glare_share = sum(center_hist[GLARE_PIXEL_LUMA:]) / float(center_pixels)
    edge_variance = _edge_variance(center)
    plain_bg = _plain_background_border(work)
    subject_share = _subject_share(work) if plain_bg else 1.0

    metrics = {
        "width": width,
        "height": height,
        "mean_luma": round(mean_luma, 1),
        "center_mean": round(center_mean, 1),
        "glare_share": round(glare_share, 3),
        "edge_variance": round(edge_variance, 1),
        "plain_background": plain_bg,
        "subject_share": round(subject_share, 3),
    }

    issues = list(small_size)

    # Bad light: stop after the light issue, because blur and size look wrong
    # on a nearly black or nearly white photo.
    if mean_luma < DARK_MEAN_LUMA:
        issues.append(_issue("too_dark"))
        return PhotoQuality(ok=False, issues=issues, metrics=metrics)
    if mean_luma > BRIGHT_MEAN_LUMA:
        issues.append(_issue("too_bright"))
        return PhotoQuality(ok=False, issues=issues, metrics=metrics)

    # A small subject on a plain background: most of the frame is background,
    # so a glare check on the middle of the photo would be wrong.
    tiny_subject = plain_bg and 0.002 < subject_share < SMALL_SUBJECT_MAX_SHARE
    if tiny_subject:
        issues.append(_issue("watch_too_small"))
    elif glare_share >= GLARE_MAX_SHARE and center_mean >= 170.0:
        issues.append(_issue("glare"))
    if edge_variance < BLUR_EDGE_VARIANCE:
        issues.append(_issue("blurry"))

    return PhotoQuality(ok=not issues, issues=issues, metrics=metrics)
