"""Tests for focus point and keep area detection."""

from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw

from app.modules.media.internal.infrastructure import focus


def _jpeg(img: Image.Image) -> bytes:
    buffer = BytesIO()
    img.save(buffer, format="JPEG", quality=92)
    return buffer.getvalue()


def _with_object(box: tuple[int, int, int, int]) -> bytes:
    img = Image.new("RGB", (640, 400), "gray")
    ImageDraw.Draw(img).ellipse(box, fill="red")
    return _jpeg(img)


def test_object_on_one_side_pulls_focus_and_narrows_keep_area():
    result = focus.analyze_focus(_with_object((480, 150, 560, 230)))

    assert result.focus_x > 0.7
    assert result.keep_left > 0.6
    assert result.keep_right - result.keep_left < 0.3


def test_detail_everywhere_gives_a_wide_keep_area():
    noise = np.random.default_rng(0).integers(0, 255, (400, 640, 3), dtype=np.uint8)

    result = focus.analyze_focus(_jpeg(Image.fromarray(noise)))

    assert result.keep_right - result.keep_left > 0.6
    assert result.keep_bottom - result.keep_top > 0.6


def test_faces_win_over_saliency_and_stay_in_keep_area():
    result = focus.analyze_focus(
        _with_object((480, 150, 560, 230)),
        detect_faces=lambda _image: [(0.1, 0.2, 0.2, 0.4)],
    )

    assert (result.focus_x, result.focus_y) == (0.15, 0.3)
    assert result.keep_left <= 0.1
    assert result.keep_right > 0.7  # the salient object is still kept


def test_plain_image_has_nothing_to_keep():
    result = focus.analyze_focus(_jpeg(Image.new("RGB", (640, 400), "blue")))

    assert result == focus.NOTHING_TO_KEEP
    assert result.keep_right - result.keep_left == 0


def test_detector_error_gives_none():
    def _fail(_image):
        raise RuntimeError("boom")

    assert focus.analyze_focus(_with_object((10, 10, 90, 90)), detect_faces=_fail) is None


def test_face_model_loads_and_runs():
    assert focus._detect_faces(np.zeros((320, 480, 3), dtype=np.uint8)) == []
