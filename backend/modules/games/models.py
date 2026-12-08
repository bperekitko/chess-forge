import re
from datetime import date
from time import time_ns
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

Color = Literal["white", "black"]
Provider = Literal["chess_com", "lichess", "pgn"]
NonNegativeInt = Annotated[int, Field(ge=0)]
PositiveInt = Annotated[int, Field(gt=0)]


class GameRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)


class Move(GameRecord):
    ply: PositiveInt
    san: str
    uci: str
    fen_after: str | None = None
    clock_remaining_ms: NonNegativeInt | None = None
    elapsed_ms: NonNegativeInt | None = None

    @model_validator(mode="after")
    def check_notation(self) -> Self:
        if not self.san.strip() or (self.fen_after is not None and not self.fen_after.strip()):
            raise ValueError("SAN and any supplied FEN must be nonempty.")
        if (
            not re.fullmatch(r"[a-h][1-8][a-h][1-8]|[a-h][27][a-h][18][qrbn]", self.uci)
            or self.uci[:2] == self.uci[2:4]
        ):
            raise ValueError("Expected standard chess UCI move notation.")
        return self


class GameSource(GameRecord):
    id: UUID = Field(default_factory=uuid4)
    provider: Provider
    external_id: str | None = None
    source_url: str | None = None
    source_account: str | None = None
    pgn_filename: str | None = None
    pgn_game_number: PositiveInt | None = None
    original_pgn: str
    source_metadata: dict[str, JsonValue] | None = None
    recorded_at_ms: NonNegativeInt = Field(default_factory=lambda: time_ns() // 1_000_000)

    @model_validator(mode="after")
    def check_provenance(self) -> Self:
        if not self.original_pgn.strip():
            raise ValueError("Original PGN is required.")
        if self.external_id is not None and (
            not self.external_id or self.external_id != self.external_id.strip()
        ):
            raise ValueError("Source identifiers must be nonempty and trimmed.")
        if self.provider == "pgn":
            if self.source_account is not None:
                raise ValueError("A local PGN has no provider account.")
        elif self.external_id is None or (
            self.pgn_filename is not None or self.pgn_game_number is not None
        ):
            raise ValueError("An online source requires an identifier and has no local file.")
        return self


class GameMetadata(GameRecord):
    white_name: str | None = None
    black_name: str | None = None
    white_rating: NonNegativeInt | None = None
    black_rating: NonNegativeInt | None = None
    played_on: date | None = None
    started_at_ms: int | None = None
    ended_at_ms: int | None = None
    rated: bool | None = None
    time_class: str | None = None
    time_control: str | None = None
    initial_clock_ms: NonNegativeInt | None = None
    increment_ms: NonNegativeInt | None = None
    result: Literal["1-0", "0-1", "1/2-1/2"] | None = None
    termination: str | None = None
    opening: str | None = None
    eco: Annotated[str, Field(pattern=r"^[A-E][0-9]{2}$")] | None = None
    initial_fen: str | None = None

    @model_validator(mode="after")
    def check_metadata(self) -> Self:
        if self.initial_fen is not None and not self.initial_fen.strip():
            raise ValueError("Any supplied initial FEN must be nonempty.")
        if (
            self.started_at_ms is not None
            and self.ended_at_ms is not None
            and self.started_at_ms > self.ended_at_ms
        ):
            raise ValueError("A game cannot end before it starts.")
        return self


class Game(GameMetadata):
    id: UUID = Field(default_factory=uuid4)
    profile_id: UUID
    variant: Literal["standard"] = "standard"
    user_color: Color
    notes: str | None = None
    included_in_diagnostics: bool = True
    primary_source: GameSource
    additional_sources: tuple[GameSource, ...] = ()
    moves: tuple[Move, ...] = ()

    @model_validator(mode="after")
    def check_moves(self) -> Self:
        if any(move.ply != ply for ply, move in enumerate(self.moves, 1)):
            raise ValueError("Moves must form a continuous main line starting at ply 1.")
        return self
