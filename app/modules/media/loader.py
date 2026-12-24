"""Media module dependency wiring."""

from fastapi import FastAPI

from app.db.engine import engine
from app.db.session_factory import SessionFactory

from .api.interfaces import IMediaService, get_media_service
from .internal.application.service import create_media_service
from .internal.infrastructure.image_ops import GalleryManager
from .internal.infrastructure.repository import MediaRepository


def build_media_service(session_factory: SessionFactory) -> IMediaService:
    """Build the media service with its concrete adapters."""
    return create_media_service(
        session_factory,
        MediaRepository(),
        GalleryManager(),
    )


async def init(app: FastAPI) -> None:
    """Initialize media module dependencies."""
    service = build_media_service(SessionFactory(engine))
    app.dependency_overrides[get_media_service] = lambda: service


def post_init(_app: FastAPI) -> None:
    """Run post-initialization hooks for media module."""


async def teardown(_app: FastAPI) -> None:
    """Run teardown hooks for media module."""
