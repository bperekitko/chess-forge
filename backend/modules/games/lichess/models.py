from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from backend.modules.games.online_models import Model
from backend.modules.games.online_runtime import JobState

USERNAME = r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
SOURCE_ID = r"^[A-Za-z0-9]{8}$"
Speed = Literal["ultraBullet", "bullet", "blitz", "rapid", "classical", "correspondence"]
SPEEDS = {"ultraBullet", "bullet", "blitz", "rapid", "classical", "correspondence"}


class Filters(Model):
    count: Annotated[int, Field(strict=True, ge=1, le=5000)] = 100
    time_class: Speed | None = "rapid"
    rating: Literal["rated", "unrated", "any"] = "rated"
    since: date | None = None
    until: date | None = None
    startup: Annotated[bool, Field(strict=True)] = True

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.since and self.until and self.since > self.until:
            raise ValueError("The start date must be on or before the end date.")
        return self


class Confirmation(Model):
    username: Annotated[str, Field(pattern=USERNAME)]
    confirmed: Literal[True]
    filters: Filters = Field(default_factory=Filters)

    @field_validator("confirmed", mode="before")
    @classmethod
    def require_consent(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Confirm the Lichess account explicitly.")
        return value


class RecordError(Model):
    record: int
    external_id: str | None = None
    reason: str


class Progress(Model):
    scanned: int = 0
    imported: int = 0
    linked: int = 0
    duplicate: int = 0
    review: int = 0
    suppressed: int = 0
    malformed: int = 0
    unsupported: int = 0
    warnings: int = 0
    errors: list[RecordError] = Field(default_factory=list)
    record_warnings: list[RecordError] = Field(default_factory=list)


class State(JobState):
    selected_ids: list[str] = Field(default_factory=list)
    initial_floor_ms: int | None = None
    watermark_ms: int | None = None
    scan_until_ms: int | None = None
    cursor_ms: int | None = None
    history_before_ms: int | None = None
    history_cursor_ms: int | None = None
    progress: Progress = Field(default_factory=Progress)


class Account(Model):
    profile_id: UUID
    generation: UUID
    player_id: str
    username: str
    created_at_ms: int
    confirmed_at: int
    filters: Filters
    state: State


class Status(Model):
    account: Account | None
    pending_reviews: int
    suppressed_games: int


class Suppression(Model):
    external_id: str
    username: str | None
    player_id: str | None
    account_created_at_ms: int | None
    deleted_at: int
