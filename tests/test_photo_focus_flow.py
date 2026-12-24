"""Focus areas from upload and backfill, through to the slide HTML."""

import asyncio
from io import BytesIO
from unittest.mock import AsyncMock

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from PIL import Image
from typer.testing import CliRunner

from app.db.models import AppSettings, Photo, Preset
from app.main import app as fastapi_app
from app.modules.media.api.contracts import FocusArea
from app.modules.media.internal.application.service import create_media_service
from app.modules.media.internal.infrastructure.image_ops import GalleryManager
from app.modules.media.internal.infrastructure.repository import MediaRepository
from espima import cli

FOCUS = FocusArea(0.2, 0.3, 0.1, 0.1, 0.4, 0.6)


class _Analyzer:
    """Fake detector returning `result`, or raising when `result` is an exception."""

    def __init__(self) -> None:
        self.results: list = []
        self.result: FocusArea | Exception | None = FOCUS

    def __call__(self, _content: bytes) -> FocusArea | None:
        result = self.results.pop(0) if self.results else self.result
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def analyzer() -> _Analyzer:
    return _Analyzer()


@pytest.fixture
def media(session, session_factory, tmp_path, analyzer):
    """A media service storing files in a temporary folder, and one preset."""
    service = create_media_service(
        session_factory, MediaRepository(), GalleryManager(str(tmp_path)), analyzer
    )
    service._upload_dir = tmp_path
    preset = Preset(name="Focus")
    session.add(preset)
    session.commit()
    return service, preset, tmp_path


def _add_photo(session, preset, folder, name, **values) -> Photo:
    (folder / preset.name).mkdir(exist_ok=True)
    (folder / preset.name / name).write_bytes(b"x")
    photo = Photo(filename=name, preset_id=preset.id, **values)
    session.add(photo)
    session.commit()
    return photo


def test_upload_stores_focus(media, session):
    service, preset, _ = media
    buffer = BytesIO()
    Image.new("RGB", (40, 30)).save(buffer, format="JPEG")
    buffer.seek(0)

    [dto] = asyncio.run(service.upload_photos(preset.id, [UploadFile(buffer, filename="a.jpg")]))

    photo = session.get(Photo, dto.id)
    assert (photo.focus_x, photo.keep_right) == (0.2, 0.4)


def test_backfill_skips_analyzed_and_missing_files(media, session):
    service, preset, folder = media
    todo = _add_photo(session, preset, folder, "todo.jpg")
    done = _add_photo(session, preset, folder, "done.jpg", focus_x=0.9)
    missing = _add_photo(session, preset, folder, "missing.jpg")
    (folder / preset.name / "missing.jpg").unlink()

    assert asyncio.run(service.analyze_missing_focus()) == 1

    for photo in (todo, done, missing):
        session.refresh(photo)
    assert (todo.focus_x, done.focus_x, missing.focus_x) == (0.2, 0.9, None)

    assert asyncio.run(service.analyze_missing_focus(force=True)) == 2


def test_failed_analysis_leaves_columns_untouched(media, session, analyzer):
    service, preset, folder = media
    analyzer.result = None
    buffer = BytesIO()
    Image.new("RGB", (40, 30)).save(buffer, format="JPEG")
    buffer.seek(0)
    [dto] = asyncio.run(service.upload_photos(preset.id, [UploadFile(buffer, filename="a.jpg")]))
    assert session.get(Photo, dto.id).focus_x is None

    done = _add_photo(session, preset, folder, "done.jpg", focus_x=0.9)

    assert asyncio.run(service.analyze_missing_focus(force=True)) == 0
    session.refresh(done)
    assert done.focus_x == 0.9


def test_backfill_continues_after_an_error_on_one_photo(media, session, analyzer):
    service, preset, folder = media
    photos = [_add_photo(session, preset, folder, name) for name in ("a.jpg", "b.jpg")]
    analyzer.results = [RuntimeError("boom")]

    assert asyncio.run(service.analyze_missing_focus()) == 1

    for photo in photos:
        session.refresh(photo)
    assert sorted(photo.focus_x is None for photo in photos) == [False, True]


def test_slide_carries_focus_and_display_mode(client, session):
    preset = Preset(name="Slide")
    session.add(preset)
    session.commit()
    session.add(
        Photo(
            filename="a.jpg",
            preset_id=preset.id,
            focus_x=0.2,
            focus_y=0.3,
            keep_left=0.1,
            keep_top=0.1,
            keep_right=0.4,
            keep_bottom=0.6,
        )
    )
    session.add(AppSettings(active_preset_id=preset.id, display_mode="borders"))
    session.commit()

    html = client.get("/components/slide").text

    assert 'data-focus-x="0.2"' in html
    assert 'data-keep-bottom="0.6"' in html
    assert 'data-display-mode="borders"' in html


def test_startup_does_not_wait_for_backfill():
    async def _never_ends() -> None:
        await asyncio.Event().wait()

    fastapi_app.state.backfill_focus = _never_ends
    try:
        with TestClient(fastapi_app) as client:
            assert client.get("/health").status_code == 200
    finally:
        del fastapi_app.state.backfill_focus


@pytest.mark.parametrize(("args", "force"), [([], False), (["--force"], True)])
def test_cli_media_analyze(monkeypatch, args, force):
    service = AsyncMock()
    service.analyze_missing_focus.return_value = 3
    monkeypatch.setattr(cli, "_build_media_service", lambda: service)

    result = CliRunner().invoke(cli.app, ["media", "analyze", *args])

    assert result.exit_code == 0
    assert "3" in result.output
    service.analyze_missing_focus.assert_awaited_once_with(force=force)
