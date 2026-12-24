"""Repository adapter for media module persistence."""

from dataclasses import asdict

from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from app.db.models import Photo, Preset
from app.modules.media.api.contracts import FocusArea
from app.modules.media.api.repositories import IMediaRepository


class MediaRepository(IMediaRepository):
    """SQLModel-backed repository for media use cases."""

    def create_preset(self, session: Session, name: str) -> Preset:
        """Create and persist a preset."""
        preset = Preset(name=name)
        session.add(preset)
        session.commit()
        session.refresh(preset)
        return preset

    def get_preset(self, session: Session, preset_id: int) -> Preset | None:
        """Return one preset by identifier."""
        return session.get(Preset, preset_id)

    def add_photo(
        self,
        session: Session,
        filename: str,
        preset_id: int,
        focus: FocusArea | None = None,
    ) -> Photo:
        """Stage a photo row in the current session."""
        photo = Photo(filename=filename, preset_id=preset_id)
        if focus is not None:
            self.set_focus(session, photo, focus)
        session.add(photo)
        return photo

    def set_focus(self, session: Session, photo: Photo, focus: FocusArea) -> None:
        """Stage the focus point and keep area of a photo."""
        for name, value in asdict(focus).items():
            setattr(photo, name, value)
        session.add(photo)

    def list_photo_ids_to_analyze(self, session: Session, force: bool = False) -> list[int]:
        """Return ids of photos without a focus point, or of all photos."""
        statement = select(Photo.id)
        if not force:
            statement = statement.where(col(Photo.focus_x).is_(None))
        return list(session.exec(statement).all())

    def commit(self, session: Session) -> None:
        """Commit current transaction."""
        session.commit()

    def refresh_photo(self, session: Session, photo: Photo) -> None:
        """Refresh one photo row in-place."""
        session.refresh(photo)

    def get_photo(self, session: Session, photo_id: int) -> Photo | None:
        """Return one photo by identifier."""
        return session.get(Photo, photo_id)

    def delete_photo(self, session: Session, photo: Photo) -> None:
        """Delete one photo row."""
        session.delete(photo)

    def list_presets(self, session: Session) -> list[Preset]:
        """Return all presets."""
        return list(session.exec(select(Preset)).all())

    def list_photos_for_preset(self, session: Session, preset_id: int) -> list[Photo]:
        """Return all photos for one preset."""
        return list(session.exec(select(Photo).where(Photo.preset_id == preset_id)).all())

    def get_photo_with_preset(self, session: Session, photo_id: int) -> Photo | None:
        """Return one photo with eager-loaded preset relationship."""
        statement = select(Photo).where(Photo.id == photo_id).options(selectinload(Photo.preset))
        return session.exec(statement).first()
