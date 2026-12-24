"""Find the important part of a photo: faces first, then visual saliency."""

import logging
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.modules.media.api.contracts import FocusArea

logger = logging.getLogger(__name__)

FACE_MODEL_PATH = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
FACE_MIN_CONFIDENCE = 0.8
FACE_MARGIN = 0.25  # added around each face, as a share of the face size
ANALYSIS_MAX_DIMENSION = 640
SALIENT_PERCENTILE = 90  # only the strongest 10% of the saliency map counts
KEEP_SHARE = 0.80  # share of that saliency the keep area must hold
PLAIN_IMAGE_STD = 2.0  # below this grey-level spread there is nothing to find

Box = tuple[float, float, float, float]  # left, top, right, bottom as fractions

# Analyzed, with nothing to protect: any crop is fine, centred.
NOTHING_TO_KEEP = FocusArea(keep_left=0.5, keep_top=0.5, keep_right=0.5, keep_bottom=0.5)


def _load_bgr(image_bytes: bytes) -> np.ndarray:
    """Decode to a reduced, upright BGR array, the layout OpenCV expects."""
    with Image.open(BytesIO(image_bytes)) as img:
        image = ImageOps.exif_transpose(img).convert("RGB")
    image.thumbnail((ANALYSIS_MAX_DIMENSION, ANALYSIS_MAX_DIMENSION))
    return np.ascontiguousarray(np.asarray(image)[:, :, ::-1])


def _detect_faces(image: np.ndarray) -> list[Box]:
    height, width = image.shape[:2]
    # One detector per call: its input size is mutable and calls run in threads.
    detector = cv2.FaceDetectorYN.create(
        str(FACE_MODEL_PATH), "", (width, height), FACE_MIN_CONFIDENCE
    )
    _, faces = detector.detect(image)
    if faces is None:
        return []
    return [
        (x / width, y / height, (x + w) / width, (y + h) / height)
        for x, y, w, h in (face[:4] for face in faces.tolist())
    ]


def _salient_weights(image: np.ndarray) -> np.ndarray | None:
    """Return the strongest part of the saliency map, or None for a plain image."""
    if cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).std() < PLAIN_IMAGE_STD:
        return None
    ok, saliency = cv2.saliency.StaticSaliencySpectralResidual_create().computeSaliency(image)
    if not ok:
        raise RuntimeError("Saliency computation failed")
    weights = np.where(saliency >= np.percentile(saliency, SALIENT_PERCENTILE), saliency, 0.0)
    weights = weights.astype(np.float64)
    total = weights.sum()
    return weights if np.isfinite(total) and total > 0 else None


def _narrowest_span(profile: np.ndarray, share: float) -> tuple[float, float]:
    """Return the shortest stretch of `profile` holding `share` of its total."""
    size = len(profile)
    cumulative = np.concatenate(([0.0], np.cumsum(profile))) / profile.sum()
    ends = np.searchsorted(cumulative, cumulative[:-1] + share - 1e-9)
    starts = np.flatnonzero(ends <= size)
    best = starts[np.argmin(ends[starts] - starts)]
    return float(best / size), float(ends[best] / size)


def _centroid(profile: np.ndarray) -> float:
    positions = (np.arange(len(profile)) + 0.5) / len(profile)
    return float((profile * positions).sum() / profile.sum())


def _combine(faces: list[Box], weights: np.ndarray | None) -> FocusArea:
    boxes: list[Box] = []
    focus_x = focus_y = 0.5

    if weights is not None:
        columns, rows = weights.sum(axis=0), weights.sum(axis=1)
        left, right = _narrowest_span(columns, KEEP_SHARE)
        top, bottom = _narrowest_span(rows, KEEP_SHARE)
        boxes.append((left, top, right, bottom))
        focus_x, focus_y = _centroid(columns), _centroid(rows)

    if faces:
        areas = [(r - left) * (b - top) for left, top, r, b in faces]
        focus_x = sum((f[0] + f[2]) / 2 * a for f, a in zip(faces, areas, strict=True)) / sum(areas)
        focus_y = sum((f[1] + f[3]) / 2 * a for f, a in zip(faces, areas, strict=True)) / sum(areas)
        for left, top, right, bottom in faces:
            dx, dy = (right - left) * FACE_MARGIN, (bottom - top) * FACE_MARGIN
            boxes.append((left - dx, top - dy, right + dx, bottom + dy))

    if not boxes:
        return NOTHING_TO_KEEP

    lefts, tops, rights, bottoms = zip(*boxes, strict=True)
    values = (focus_x, focus_y, min(lefts), min(tops), max(rights), max(bottoms))
    return FocusArea(*(round(min(max(v, 0.0), 1.0), 4) for v in values))


def analyze_focus(
    image_bytes: bytes,
    detect_faces: Callable[[np.ndarray], list[Box]] = _detect_faces,
) -> FocusArea | None:
    """Return the focus point and keep area of a photo.

    Never raises: returns None on failure, so that the photo is analyzed again later.
    """
    try:
        image = _load_bgr(image_bytes)
        return _combine(detect_faces(image), _salient_weights(image))
    except Exception:
        logger.exception("Focus detection failed")
        return None
