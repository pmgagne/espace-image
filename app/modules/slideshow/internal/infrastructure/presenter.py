"""GUI presenter adapter for slideshow module."""

from app.modules.media.api.schemas import FocusArea
from app.template_config import templates


def render_slide_fragment(
    *,
    img_url: str | None,
    error_msg: str | None,
    focus: FocusArea | None = None,
    display_mode: str = "auto",
) -> str:
    """Render the slideshow component fragment.

    Args:
        img_url: Optional URL for the selected slide image.
        error_msg: Optional error message when no slide is available.
        focus: Important content of the photo; defaults to not analyzed.
        display_mode: How the page should fit the photo to the screen.

    Returns:
        Rendered HTML string for the slide partial.
    """
    tpl = templates.env.get_template("partials/slide.html")
    if error_msg:
        return tpl.render(error_msg=error_msg)
    return tpl.render(img_url=img_url, focus=focus or FocusArea(), display_mode=display_mode)
