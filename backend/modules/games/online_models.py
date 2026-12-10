from datetime import date
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from backend.modules.games.models import Color, Provider

ReviewReason = Literal["ambiguous", "metadata_conflict", "identity_conflict", "provider_conflict"]
ReviewAction = Literal["link", "keep_separate", "skip"]
RestoreOutcome = Literal["imported", "linked", "review"]
SyncOutcome = Literal[RestoreOutcome, "duplicate", "suppressed"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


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
    can_link: bool
    white: str | None
    black: str | None
    played_on: date | None
    started_at_ms: int | None
    result: str | None
    user_color: Color
    primary_provider: Provider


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
    can_keep_separate: bool | None = None
