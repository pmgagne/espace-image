"""Media module service implementation."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlmodel import Session

from app.db.models import Photo, Preset
from app.db.session_factory import SessionFactory
from app.modules.media.api.contracts import FocusArea, PhotoDTO, PresetDTO
from app.modules.media.api.interfaces import IMediaService
from app.modules.media.api.repositories import IMediaRepository
from app.modules.media.api.storage import IMediaStorage
from app.modules.media.internal.infrastructure.focus import analyze_focus
from app.modules.media.internal.infrastructure.image_ops import (
    ImageOptimizer,
    get_legacy_max_dimension,
)

logger = logging.getLogger(__name__)

FocusAnalyzer = Callable[[bytes], FocusArea | None]


class MediaModuleService(IMediaService):
    """Media service implementing `IMediaService`.

    Coordinates repository and storage to handle uploads,
    presets, and photo lifecycle operations.
    """

    def __init__(
        self,
        session_factory: SessionFactory,
        repository: IMediaRepository,
        storage: IMediaStorage,
        analyzer: FocusAnalyzer = analyze_focus,
    ) -> None:
        """Initialize media adapters with session factory and storage settings."""
        self._session_factory = session_factory
        self._repository = repository
        self._storage = storage
        self._analyzer = analyzer
        self._upload_dir = Path("data/uploads")

    @contextmanager
    def _session_scope(self, session: Session | None = None):
        """Yield provided session or create a local database session."""
        if session is not None:
            yield session
            return
        with self._session_factory.session_scope() as local_session:
            yield local_session

    @staticmethod
    def _preset_to_dto(preset: Preset) -> PresetDTO:
        """Convert Preset ORM to PresetDTO."""
        return PresetDTO(id=preset.id, name=preset.name)

    @staticmethod
    def _photo_to_dto(photo: Photo) -> PhotoDTO:
        """Convert Photo ORM to PhotoDTO."""
        return PhotoDTO(id=photo.id, preset_id=photo.preset_id, filename=photo.filename)

    def optimize_path(self, image_path: str | Path, max_dimension: int | None = None) -> bytes:
        """Return optimized image bytes for a given image path."""
        return ImageOptimizer.optimize_path(image_path, max_dimension=max_dimension)

    def save_upload(
        self,
        file_content: bytes,
        filename: str,
        preset_name: str = "Default",
    ) -> tuple[Path, str]:
        """Save upload and return stored path and filename."""
        return self._storage.save_upload(file_content, filename, preset_name)

    def delete_photo(self, filename: str, preset_name: str = "Default") -> bool:
        """Delete file from storage and return deletion status."""
        return self._storage.delete_photo(filename, preset_name)

    async def create_preset(self, name: str, session: Session | None = None) -> PresetDTO:
        """Create a new preset."""
        with self._session_scope(session) as active_session:
            preset = self._repository.create_preset(active_session, name)
            return self._preset_to_dto(preset)

    async def list_presets(self, session: Session | None = None) -> list[PresetDTO]:
        """Return all presets as DTOs."""
        with self._session_scope(session) as active_session:
            presets = self._repository.list_presets(active_session)
            return [self._preset_to_dto(p) for p in presets]

    async def list_photos_for_preset(
        self, preset_id: int, page: int = 1, size: int = 50, session: Session | None = None
    ) -> tuple[list[PhotoDTO], int]:
        """Return photo DTOs for a preset and total count (pagination).

        Repository currently returns all photos; this method applies simple in-memory
        pagination and returns (items, total_count).
        """
        with self._session_scope(session) as active_session:
            photos = self._repository.list_photos_for_preset(active_session, preset_id)
            total = len(photos)
            # Simple pagination in memory (repository currently returns all)
            start = (page - 1) * size
            end = start + size
            items = [self._photo_to_dto(p) for p in photos[start:end]]
            return items, total

    async def upload_photos(
        self,
        preset_id: int,
        files: list[UploadFile],
        session: Session | None = None,
    ) -> list[PhotoDTO]:
        """Upload photos to a preset."""
        with self._session_scope(session) as active_session:
            preset = self._repository.get_preset(active_session, preset_id)
            if not preset:
                msg = f"Preset {preset_id} not found"
                raise ValueError(msg)

            photos: list[Photo] = []
            for file in files:
                if not file.filename:
                    continue
                content = await file.read()
                path, stored_filename = self.save_upload(content, file.filename, preset.name)
                focus = await asyncio.to_thread(self._analyze_file, path)
                photo = self._repository.add_photo(
                    active_session, stored_filename, preset_id, focus
                )
                photos.append(photo)

            self._repository.commit(active_session)
            for photo in photos:
                self._repository.refresh_photo(active_session, photo)
            return [self._photo_to_dto(p) for p in photos]

    def _analyze_file(self, path: Path) -> FocusArea | None:
        """Analyze one stored photo; None when the file cannot be read."""
        try:
            content = path.read_bytes()
        except OSError as err:
            logger.warning("Cannot read %s for focus detection: %s", path, err)
            return None
        return self._analyzer(content)

    async def analyze_missing_focus(self, force: bool = False) -> int:
        """Analyze photos without a focus point (all photos with `force`).

        Each photo is committed on its own, so an interrupted run resumes where
        it stopped. Returns the number of photos updated.
        """
        with self._session_scope() as session:
            photo_ids = self._repository.list_photo_ids_to_analyze(session, force)

        updated = 0
        for photo_id in photo_ids:
            try:
                updated += await self._analyze_photo(photo_id)
            except Exception:
                logger.exception("Focus analysis failed for photo %s", photo_id)
        return updated

    async def _analyze_photo(self, photo_id: int) -> bool:
        """Analyze and commit one photo; False when there is nothing to store."""
        with self._session_scope() as session:
            photo = self._repository.get_photo_with_preset(session, photo_id)
            if photo is None:
                return False
            preset_name = photo.preset.name if photo.preset else "Default"
            path = self._upload_dir / preset_name / photo.filename
            focus = await asyncio.to_thread(self._analyze_file, path)
            if focus is None:
                return False
            self._repository.set_focus(session, photo, focus)
            self._repository.commit(session)
            return True

    async def delete_photo_from_db(self, photo_id: int, session: Session | None = None) -> bool:
        """Delete a photo record from database."""
        with self._session_scope(session) as active_session:
            photo = self._repository.get_photo(active_session, photo_id)
            if not photo:
                return False

            # Delete from disk
            preset_name = photo.preset.name if photo.preset else "Default"
            self.delete_photo(photo.filename, preset_name)

            # Delete from DB
            self._repository.delete_photo(active_session, photo)
            self._repository.commit(active_session)
            return True

    async def get_gallery_for_ui(
        self,
        preset_id: int | None = None,
        session: Session | None = None,
    ) -> dict[str, Any]:
        """Get presets and photos formatted for gallery UI rendering."""
        with self._session_scope(session) as active_session:
            presets = self._repository.list_presets(active_session)
            selected_preset = None
            photos: list[Photo] = []

            if preset_id:
                selected_preset = self._repository.get_preset(active_session, preset_id)
                if selected_preset:
                    photos = self._repository.list_photos_for_preset(
                        active_session,
                        selected_preset.id,
                    )
            elif presets:
                # Default to first preset if available
                selected_preset = presets[0]
                photos = self._repository.list_photos_for_preset(
                    active_session,
                    selected_preset.id,
                )

            return {
                "presets": [self._preset_to_dto(p) for p in presets],
                "selected_preset": self._preset_to_dto(selected_preset)
                if selected_preset
                else None,
                "photos": [self._photo_to_dto(p) for p in photos],
            }

    async def get_photo_for_download(
        self, photo_id: int, session: Session | None = None
    ) -> dict[str, Any]:
        """Get photo with eager-loaded preset relationship for download."""
        with self._session_scope(session) as active_session:
            photo = self._repository.get_photo_with_preset(active_session, photo_id)

            if not photo:
                raise ValueError(f"Photo {photo_id} not found")

            preset_name = photo.preset.name if photo.preset else "Default"
            file_path = f"data/uploads/{preset_name}/{photo.filename}"

            return {
                "photo": photo,
                "preset_name": preset_name,
                "file_path": file_path,
            }

    async def get_photo_by_id(
        self, photo_id: int, session: Session | None = None
    ) -> PhotoDTO | None:
        """Get a photo by ID without eager-loading (for validation)."""
        with self._session_scope(session) as active_session:
            photo = self._repository.get_photo(active_session, photo_id)
            return self._photo_to_dto(photo) if photo else None

    async def get_image_payload(self, photo_id: int, legacy: bool = False) -> dict[str, bytes]:
        """Resolve and validate file path, then return optimized image bytes.

        When `legacy` is True, the image is additionally downscaled to a
        memory-safe pixel cap for low-memory clients (e.g. the iPad 2
        slideshow display), which otherwise crash decoding full-resolution
        photos.
        """
        photo_data = await self.get_photo_for_download(photo_id)
        photo = photo_data["photo"]
        preset_name = photo_data["preset_name"]
        file_path = self._upload_dir / preset_name / photo.filename

        # Enforce upload directory sandbox at the service boundary.
        if not file_path.resolve().is_relative_to(self._upload_dir.resolve()):
            raise PermissionError("Forbidden")
        if not file_path.exists():
            raise FileNotFoundError("File not found on disk")

        max_dimension = get_legacy_max_dimension() if legacy else None
        return {"bytes": self.optimize_path(file_path, max_dimension=max_dimension)}

    async def delete_preset(self, preset_id: int, session: Session | None = None) -> bool:
        """Delete a preset and its associated photos from storage and DB."""
        with self._session_scope(session) as active_session:
            preset = self._repository.get_preset(active_session, preset_id)
            if not preset:
                return False

            photos = self._repository.list_photos_for_preset(active_session, preset_id)
            from contextlib import suppress

            for photo in photos:
                # Delete file from storage (best-effort)
                with suppress(Exception):
                    self.delete_photo(photo.filename, preset.name if preset else "Default")
                # Delete DB row
                self._repository.delete_photo(active_session, photo)

            # Remove preset row
            active_session.delete(preset)
            self._repository.commit(active_session)
            return True


def create_media_service(
    session_factory: SessionFactory,
    repository: IMediaRepository,
    storage: IMediaStorage,
    analyzer: FocusAnalyzer = analyze_focus,
) -> IMediaService:
    """Factory that returns the media service implementation."""
    return MediaModuleService(session_factory, repository, storage, analyzer)
