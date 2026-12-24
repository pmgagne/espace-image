"""Find the important part of a photo from its edges and contrast."""

import logging
from bisect import bisect_left
from io import BytesIO
from itertools import accumulate

from PIL import Image, ImageFilter, ImageOps, ImageStat

from app.modules.media.api.contracts import FocusArea

logger = logging.getLogger(__name__)

ANALYSIS_MAX_DIMENSION = 640
EDGE_PERCENTILE = 90  # only the strongest 10% of the edges count
KEEP_SHARE = 0.80  # share of those edges the keep area must hold
PLAIN_IMAGE_STD = 2.0  # below this grey-level spread there is nothing to find
BORDER = 2  # the filter reports false edges along the image border

# Analyzed, with nothing to protect: any crop is fine, centred.
NOTHING_TO_KEEP = FocusArea(keep_left=0.5, keep_top=0.5, keep_right=0.5, keep_bottom=0.5)


def analyze_focus(image_bytes: bytes) -> FocusArea | None:
    """Return the focus point and keep area of a photo.

    Never raises: returns None on failure, so that the photo is analyzed again later.
    """
    try:
        gray = _load_gray(image_bytes)
        if ImageStat.Stat(gray).stddev[0] < PLAIN_IMAGE_STD:
            return NOTHING_TO_KEEP
        return _describe(_strong_edges(gray))
    except Exception:
        logger.exception("Focus detection failed")
        return None


def _load_gray(image_bytes: bytes) -> Image.Image:
    """Decode to a reduced, upright greyscale image."""
    with Image.open(BytesIO(image_bytes)) as img:
        gray = ImageOps.exif_transpose(img).convert("L")
    gray.thumbnail((ANALYSIS_MAX_DIMENSION, ANALYSIS_MAX_DIMENSION))
    return gray


def _strong_edges(gray: Image.Image) -> Image.Image:
    """Return the strongest edges of the image, everything else black."""
    # The light blur keeps sensor noise from counting as detail.
    edges = gray.filter(ImageFilter.GaussianBlur(1)).filter(ImageFilter.FIND_EDGES)
    inner = edges.crop((BORDER, BORDER, edges.width - BORDER, edges.height - BORDER))
    edges = ImageOps.expand(inner, border=BORDER, fill=0)

    counts = accumulate(edges.histogram())
    target = edges.width * edges.height * EDGE_PERCENTILE / 100
    threshold = next(level for level, count in enumerate(counts) if count >= target)
    return edges.point(lambda value: value if value >= threshold else 0)


def _narrowest_span(profile: list[int], share: float) -> tuple[float, float]:
    """Return the shortest stretch of `profile` holding `share` of its total."""
    cumulative = [0, *accumulate(profile)]
    needed = cumulative[-1] * share
    spans = (
        (start, bisect_left(cumulative, cumulative[start] + needed))
        for start in range(len(profile))
    )
    start, end = min(
        (span for span in spans if span[1] <= len(profile)),
        key=lambda span: span[1] - span[0],
    )
    return start / len(profile), end / len(profile)


def _centroid(profile: list[int]) -> float:
    weighted = sum((index + 0.5) * value for index, value in enumerate(profile))
    return weighted / len(profile) / sum(profile)


def _describe(edges: Image.Image) -> FocusArea:
    width, height = edges.size
    data = edges.tobytes()
    columns = [sum(data[x::width]) for x in range(width)]
    rows = [sum(data[y * width : (y + 1) * width]) for y in range(height)]
    if not sum(columns):
        return NOTHING_TO_KEEP

    left, right = _narrowest_span(columns, KEEP_SHARE)
    top, bottom = _narrowest_span(rows, KEEP_SHARE)
    values = (_centroid(columns), _centroid(rows), left, top, right, bottom)
    return FocusArea(*(round(value, 4) for value in values))
