"""Persisted critical-phase progress and conservative search reservations."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, JsonValue, model_validator

from backend.modules.games.models import GameRecord, NonNegativeInt, PositiveInt

METHODOLOGY = "standard-critical-v1"
SEARCH_MS = 5000
GAME_MS = 180_000
SearchKind = Literal[
    "reference",
    "played",
    "alternatives",
    "deeper_reference",
    "deeper_played",
    "deeper_alternatives",
]


class CriticalCheckpoint(GameRecord):
    phase: Literal["critical"] = "critical"
    standard_position: UUID
    candidates: Annotated[list[PositiveInt], Field(max_length=24)]
    preliminary_ids: list[UUID]
    cursor: NonNegativeInt = 0
    reserved_ms: Annotated[int, Field(ge=0, le=GAME_MS, multiple_of=SEARCH_MS)] = 0
    multipv3: NonNegativeInt = 0
    multipv5: NonNegativeInt = 0
    search: SearchKind = "reference"
    in_flight: bool = False
    evidence: dict[SearchKind, UUID] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_progress(self) -> Self:
        if (
            len(self.candidates) != len(self.preliminary_ids)
            or len(set(self.candidates)) != len(self.candidates)
            or len(set(self.preliminary_ids)) != len(self.preliminary_ids)
            or self.cursor > len(self.candidates)
            or self.multipv3 + self.multipv5 > self.reserved_ms // SEARCH_MS
            or (self.cursor == len(self.candidates) and (self.in_flight or self.evidence))
        ):
            raise ValueError("Invalid critical checkpoint progress.")
        return self

    def payload(self) -> dict[str, JsonValue]:
        return self.model_dump(mode="json")

    def reserve(self) -> dict[str, JsonValue] | None:
        if self.in_flight or self.cursor >= len(self.candidates):
            return None
        if self.reserved_ms + SEARCH_MS > GAME_MS:
            return None
        reserved = self.model_copy(
            update={
                "reserved_ms": self.reserved_ms + SEARCH_MS,
                "in_flight": True,
                "multipv3": self.multipv3 + (self.search == "alternatives"),
                "multipv5": self.multipv5 + (self.search == "deeper_alternatives"),
            }
        )
        return reserved.payload()
