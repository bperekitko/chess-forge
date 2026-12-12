"""Durable critical-phase search reservations and settled charges."""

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
SearchMs = Annotated[int, Field(ge=0, le=SEARCH_MS)]


class SearchCharge(GameRecord):
    ply: PositiveInt
    kind: SearchKind
    active_ms: SearchMs
    position_id: UUID | None = None
    estimated: bool = False


class CriticalCheckpoint(GameRecord):
    phase: Literal["critical"] = "critical"
    standard_position: UUID
    candidates: Annotated[list[PositiveInt], Field(max_length=24)]
    preliminary_ids: list[UUID]
    cursor: NonNegativeInt = 0
    reserved_ms: Annotated[int, Field(ge=0, le=GAME_MS)] = 0
    consumed_ms: Annotated[int, Field(ge=0, le=GAME_MS)] | None = None
    charges: list[SearchCharge] = Field(default_factory=list)
    reservation_id: UUID | None = None
    retry: bool = False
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
            or (
                self.cursor == len(self.candidates)
                and (self.in_flight or self.retry or self.evidence)
            )
        ):
            raise ValueError("Invalid critical checkpoint progress.")
        if self.consumed_ms is None:
            if self.reserved_ms % SEARCH_MS or self.charges or self.reservation_id or self.retry:
                raise ValueError("Invalid legacy critical budget.")
        elif (
            self.in_flight != (self.reservation_id is not None)
            or self.reserved_ms != self.consumed_ms + self.in_flight * SEARCH_MS
        ):
            raise ValueError("Invalid critical search reservation.")
        return self

    def payload(self) -> dict[str, JsonValue]:
        return self.model_dump(mode="json")

    def for_claim(self, lease: UUID) -> Self:
        checkpoint = self
        if checkpoint.consumed_ms is None:
            checkpoint = checkpoint.model_copy(
                update={"consumed_ms": checkpoint.reserved_ms - checkpoint.in_flight * SEARCH_MS}
            )
        if checkpoint.in_flight:
            checkpoint = checkpoint.settle(SEARCH_MS, estimated=True)
        if (
            checkpoint.cursor == len(checkpoint.candidates)
            or checkpoint.reserved_ms + SEARCH_MS > GAME_MS
        ):
            return checkpoint
        return checkpoint.model_copy(
            update={
                "reserved_ms": checkpoint.reserved_ms + SEARCH_MS,
                "reservation_id": lease,
                "in_flight": True,
                "multipv3": checkpoint.multipv3
                + (checkpoint.search == "alternatives" and not checkpoint.retry),
                "multipv5": checkpoint.multipv5
                + (checkpoint.search == "deeper_alternatives" and not checkpoint.retry),
            }
        )

    def settle(
        self, active_ms: int, *, position_id: UUID | None = None, estimated: bool = False
    ) -> Self:
        assert self.consumed_ms is not None and self.in_flight
        charge = SearchCharge(
            ply=self.candidates[self.cursor],
            kind=self.search,
            active_ms=active_ms,
            position_id=position_id,
            estimated=estimated,
        )
        total = self.consumed_ms + active_ms
        return self.model_copy(
            update={
                "consumed_ms": total,
                "reserved_ms": total,
                "charges": [*self.charges, charge] if active_ms or position_id else self.charges,
                "in_flight": False,
                "retry": position_id is None,
                "reservation_id": None,
            }
        )
