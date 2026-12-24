"""Data contracts for media module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PresetDTO:
    """Data transfer object for a preset."""

    id: int
    name: str


@dataclass(frozen=True)
class FocusArea:
    """Where a photo's important content is, as fractions of its width and height.

    The focus point is where to centre a crop; the keep area is what should stay
    visible. The defaults describe a photo that has not been analysed.
    """

    focus_x: float = 0.5
    focus_y: float = 0.5
    keep_left: float = 0.0
    keep_top: float = 0.0
    keep_right: float = 1.0
    keep_bottom: float = 1.0


@dataclass(frozen=True)
class PhotoDTO:
    """Data transfer object for a photo."""

    id: int
    preset_id: int
    filename: str


@dataclass(frozen=True)
class GalleryContextDTO:
    """Data transfer object for gallery UI context."""

    presets: list[PresetDTO]
    selected_preset: PresetDTO | None
    photos: list[PhotoDTO]
