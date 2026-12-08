from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

TimeClass = Literal["bullet", "blitz", "rapid", "daily"]
TIME_CLASSES = {"bullet", "blitz", "rapid", "daily"}
RatingFilter = Literal["rated", "unrated", "any"]
ReviewReason = Literal["ambiguous", "metadata_conflict", "identity_conflict", "provider_conflict"]
ReviewAction = Literal["link", "keep_separate", "skip"]
RestoreOutcome = Literal["imported", "linked", "review"]
SyncOutcome = Literal[RestoreOutcome, "duplicate", "suppressed"]
SOURCE_ID = r"^(?:live|daily):[1-9][0-9]{0,19}$"


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filters(Model):
    count: Annotated[int, Field(strict=True, ge=1, le=5000)] = 100
    time_class: TimeClass | None = "rapid"
    rating: RatingFilter = "rated"
    since: date | None = None
    until: date | None = None
    startup: Annotated[bool, Field(strict=True)] = True

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.since and self.until and self.since > self.until:
            raise ValueError("The start date must be on or before the end date.")
        return self


class Confirmation(Model):
    username: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
    confirmed: Literal[True]
    filters: Filters = Field(default_factory=Filters)


class IndexState(Model):
    months: list[str] = Field(default_factory=list)
    etag: str | None = None
    modified: str | None = None
    fresh_until: int = 0


class RecordError(Model):
    month: str
    record: int
    external_id: str | None = None
    reason: str


class Progress(Model):
    archives_checked: int = 0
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


class State(Model):
    status: Literal[
        "idle", "running", "completed", "retry", "failed", "interrupted", "reconfirmation_required"
    ] = "idle"
    started_at: int | None = None
    finished_at: int | None = None
    succeeded_at: int | None = None
    retry_at: int | None = None
    failure_count: int = 0
    error: str | None = None
    current_month: str | None = None
    initial_complete: bool = False
    initial_selected: int = 0
    cutoff: tuple[int, str] | None = None
    index: IndexState = Field(default_factory=IndexState)
    known_months: list[str] = Field(default_factory=list)
    progress: Progress = Field(default_factory=Progress)


class Account(Model):
    profile_id: UUID
    generation: UUID
    player_id: int
    username: str
    confirmed_at: int
    filters: Filters
    state: State


class Status(Model):
    suggested_username: str | None
    account: Account | None
    pending_reviews: int
    suppressed_games: int


class ReviewDecision(Model):
    action: ReviewAction
    target_game_id: UUID | None = None

    @model_validator(mode="after")
    def check_target(self) -> Self:
        if (self.action == "link") != (self.target_game_id is not None):
            raise ValueError("Link requires a target game ID.")
        return self


class Candidate(Model):
    game_id: UUID
    verified_url: bool
    blockers: list[str]
    metadata_conflicts: list[str]


class Review(Model):
    id: UUID
    external_id: str
    reason: ReviewReason
    created_at: int
    white: str | None = None
    black: str | None = None
    played_on: date | None = None
    result: str | None = None
    candidates: list[Candidate] = Field(default_factory=list)
    note: str | None = None
    original_pgn: str | None = None
    provider_metadata: dict[str, JsonValue] | None = None


class Suppression(Model):
    external_id: str
    username: str | None
    month: str | None
    deleted_at: int
