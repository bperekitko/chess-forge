from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from backend.modules.games.online_models import Candidate as Candidate
from backend.modules.games.online_models import Model as Model
from backend.modules.games.online_models import RestoreOutcome as RestoreOutcome
from backend.modules.games.online_models import Review as Review
from backend.modules.games.online_models import ReviewAction as ReviewAction
from backend.modules.games.online_models import ReviewDecision as ReviewDecision
from backend.modules.games.online_models import ReviewReason as ReviewReason
from backend.modules.games.online_models import SyncOutcome as SyncOutcome
from backend.modules.games.online_runtime import JobState

TimeClass = Literal["bullet", "blitz", "rapid", "daily"]
TIME_CLASSES = {"bullet", "blitz", "rapid", "daily"}
RatingFilter = Literal["rated", "unrated", "any"]
SOURCE_ID = r"^(?:live|daily):[1-9][0-9]{0,19}$"
ARCHIVE_PARSER_REVISION = 2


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


class State(JobState):
    archive_parser_revision: int = 1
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


class Suppression(Model):
    external_id: str
    username: str | None
    month: str | None
    deleted_at: int
