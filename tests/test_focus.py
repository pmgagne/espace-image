"""Tests for focus point and keep area detection."""

import random
from io import BytesIO

from PIL import Image, ImageDraw

from app.modules.media.internal.infrastructure import focus


def _jpeg(img: Image.Image) -> bytes:
    buffer = BytesIO()
    img.save(buffer, format="JPEG", quality=92)
    return buffer.getvalue()


def test_object_on_one_side_pulls_focus_and_narrows_keep_area():
    img = Image.new("RGB", (640, 400), "gray")
    ImageDraw.Draw(img).ellipse((480, 150, 560, 230), fill="red")

    result = focus.analyze_focus(_jpeg(img))

    assert result.focus_x > 0.7
    assert result.keep_left > 0.6
    assert result.keep_right - result.keep_left < 0.3


def test_detail_everywhere_gives_a_wide_keep_area():
    noise = Image.frombytes("L", (640, 400), random.Random(0).randbytes(640 * 400))

    result = focus.analyze_focus(_jpeg(noise))

    assert result.keep_right - result.keep_left > 0.6
    assert result.keep_bottom - result.keep_top > 0.6


def test_plain_image_has_nothing_to_keep():
    result = focus.analyze_focus(_jpeg(Image.new("RGB", (640, 400), "blue")))

    assert result == focus.NOTHING_TO_KEEP
    assert result.keep_right - result.keep_left == 0


def test_unreadable_image_gives_none():
    assert focus.analyze_focus(b"not an image") is None
