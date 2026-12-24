from datetime import UTC, datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID, uuid4

from sqlalchemy import Column, String, UniqueConstraint
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, Relationship, SQLModel


class CalendarSyncStatus(StrEnum):
    """Status of calendar synchronization."""

    PENDING = "pending"
    SYNCING = "syncing"
    SUCCESS = "success"
    FAILED = "failed"


class AlarmEntryType(StrEnum):
    """Type discriminator for rows stored in the alarm table."""

    EVENT = "event"
    ALARM = "alarm"
    SIMULATED = "simulated"


class AlarmEntryTypeType(TypeDecorator[str]):
    """Store AlarmEntryType as lowercase strings."""

    impl = String(16)
    cache_ok = True

    def process_bind_param(
        self,
        value: AlarmEntryType | str | None,
        dialect: object,
    ) -> str:
        del dialect
        if value is None:
            return AlarmEntryType.ALARM.value
        if isinstance(value, AlarmEntryType):
            return value.value
        return str(value).lower()

    def process_result_value(
        self,
        value: str | None,
        dialect: object,
    ) -> AlarmEntryType:
        del dialect
        if value is None:
            return AlarmEntryType.ALARM
        try:
            return AlarmEntryType(value)
        except ValueError:
            return AlarmEntryType.ALARM


class DisplayMode(StrEnum):
    """How the slideshow fits a photo to the screen."""

    AUTO = "auto"  # crop when the important content fits, otherwise borders
    CROP = "crop"
    BORDERS = "borders"


class Preset(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    photos: list["Photo"] = Relationship(back_populates="preset")


class Photo(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    filename: str
    preset_id: int = Field(foreign_key="preset.id")
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    # Important content, as fractions of the image; None until analyzed.
    focus_x: float | None = Field(default=None)
    focus_y: float | None = Field(default=None)
    keep_left: float | None = Field(default=None)
    keep_top: float | None = Field(default=None)
    keep_right: float | None = Field(default=None)
    keep_bottom: float | None = Field(default=None)

    preset: Preset = Relationship(back_populates="photos")


class CalendarSource(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    label: str
    url: str  # WebCal or ICS URL
    color: str | None = Field(default="#3182ce")  # Default blue


class AppSettings(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    active_preset_id: int | None = Field(default=None, foreign_key="preset.id")
    weather_latitude: float | None = Field(default=None)
    weather_longitude: float | None = Field(default=None)
    weather_timezone: str = Field(default="auto")
    slideshow_duration: int = Field(default=30)  # in seconds
    display_mode: str = Field(
        default=DisplayMode.AUTO,
        sa_column=Column(String(16), nullable=False, server_default=DisplayMode.AUTO.value),
    )


class AlarmEvent(SQLModel, table=True):
    __mapper_args__ = {"confirm_deleted_rows": False}

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    trigger_time: datetime
    dismissed_at: datetime | None = Field(default=None)

    # Optional: Link to calendar event (null for test/simulated alarms)
    calendar_source_id: int | None = Field(default=None, index=True)
    calendar_event_uid: str | None = Field(default=None, index=True)
    entry_type: AlarmEntryType = Field(
        default=AlarmEntryType.ALARM,
        sa_column=Column(
            AlarmEntryTypeType(),
            nullable=False,
            server_default=AlarmEntryType.ALARM.value,
        ),
    )


class CalendarElement(SQLModel, table=True):
    """Raw calendar items fetched from calendar sources without event processing."""

    __tablename__: ClassVar[str] = "calendar_elements"  # pyright: ignore[reportIncompatibleVariableOverride]
    __table_args__ = (UniqueConstraint("calendar_source_id", "uid"),)

    id: int | None = Field(default=None, primary_key=True)
    calendar_source_id: int = Field(foreign_key="calendarsource.id", index=True)
    uid: str = Field(index=True)
    event_start: datetime | None = Field(default=None, index=True)
    event_end: datetime | None = Field(default=None, index=True)
    event_tz: str | None = Field(default=None, index=True)
    summary: str = Field(default="")
    description: str = Field(default="")
    location: str = Field(default="")
    all_day: bool = Field(default=False, index=True)
    trigger_time: datetime | None = Field(default=None, index=True)
    optional_trigger: bool = Field(default=False, index=True)
    href: str = Field(default="")
    etag: str | None = Field(default=None)
    raw_ics: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


# Compatibility alias during transition from parsed event cache to raw elements.
CalendarEvent = CalendarElement


class CalendarSyncStatusEntry(SQLModel, table=True):
    """Tracks synchronization status per calendar source."""

    __tablename__: ClassVar[str] = "calendar_sync_status"  # pyright: ignore[reportIncompatibleVariableOverride]

    id: int | None = Field(default=None, primary_key=True)
    calendar_source_id: int = Field(foreign_key="calendarsource.id", index=True, unique=True)
    last_synced_at: datetime | None = Field(default=None)
    next_sync_at: datetime | None = Field(default=None)
    sync_status: CalendarSyncStatus = Field(default=CalendarSyncStatus.PENDING)
    error_message: str = Field(default="")
    error_count: int = Field(default=0)
    last_error_at: datetime | None = Field(default=None)
    sync_token: str | None = Field(default=None)
    last_general_sync_at: datetime | None = Field(default=None)
