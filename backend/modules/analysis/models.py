"""Typed evidence records. Classifications are supplied by callers."""

import hashlib
import json
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, StringConstraints, model_validator

from backend.modules.games.models import Color, GameRecord, NonNegativeInt, PositiveInt

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Digest = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
MultiPV = Annotated[int, Field(ge=1, le=256)]
Classification = Literal["best", "equivalent", "good", "inaccuracy", "mistake", "blunder"]


class EngineConfiguration(GameRecord):
    threads: PositiveInt
    hash_mib: PositiveInt
    options: dict[str, str | int | bool | None] = Field(default_factory=dict)


class SearchLimits(GameRecord):
    requested_depth: PositiveInt | None = None
    time_ms: PositiveInt | None = None
    node_limit: PositiveInt | None = None
    multipv: MultiPV = 1

    def bounded(self) -> bool:
        return any(v is not None for v in (self.requested_depth, self.time_ms, self.node_limit))


class RunRequest(GameRecord):
    game_id: UUID
    engine_name: Label
    engine_version: Label
    engine_sha256: Digest
    configuration: EngineConfiguration
    search: SearchLimits
    methodology_version: Label
    evaluation_version: Label
    classification_version: Label

    @model_validator(mode="after")
    def check_limits(self) -> Self:
        if not self.search.bounded():
            raise ValueError("An analysis run requires bounded search settings.")
        return self


class RunSpec(RunRequest):
    id: UUID = Field(default_factory=uuid4)
    created_at_ms: NonNegativeInt


class Lifecycle(GameRecord):
    status: Literal["incomplete", "completed", "failed", "cancelled"] = "incomplete"
    started_at_ms: NonNegativeInt | None = None
    completed_at_ms: NonNegativeInt | None = None
    failure: Label | None = None
    incomplete_reason: Label | None = None

    @model_validator(mode="after")
    def check_lifecycle(self) -> Self:
        if (self.status == "incomplete") != (self.completed_at_ms is None):
            raise ValueError("Only finalized runs carry a completion timestamp.")
        if (self.status == "failed") != (self.failure is not None):
            raise ValueError("Failed runs require failure information.")
        if self.status == "completed" and self.incomplete_reason is not None:
            raise ValueError("Completed runs cannot carry an incompleteness reason.")
        if (
            self.started_at_ms is not None
            and self.completed_at_ms is not None
            and self.completed_at_ms < self.started_at_ms
        ):
            raise ValueError("Completion cannot precede start.")
        return self


class AnalysisRun(RunSpec, Lifecycle):
    game_fingerprint: Digest

    @model_validator(mode="after")
    def check_creation_time(self) -> Self:
        if any(
            t is not None and t < self.created_at_ms
            for t in (self.started_at_ms, self.completed_at_ms)
        ):
            raise ValueError("Run timestamps cannot precede creation.")
        return self


class EvidenceCoverage(GameRecord):
    positions_total: NonNegativeInt
    positions_recorded: NonNegativeInt
    positions_eligible: NonNegativeInt
    moves_total: NonNegativeInt
    moves_recorded: NonNegativeInt
    moves_eligible: NonNegativeInt
    eligibility: Literal["unusable", "partial", "eligible"]
    comparable: bool


class RunSummary(AnalysisRun):
    coverage: EvidenceCoverage


class SearchLine(GameRecord):
    rank: MultiPV
    pv: list[str] = Field(default_factory=list)
    cp: int | None = None
    mate: int | None = None
    mate_winner: Color | None = None
    wins: NonNegativeInt | None = None
    draws: NonNegativeInt | None = None
    losses: NonNegativeInt | None = None
    bound: Literal["lower", "upper"] | None = None
    attained_depth: NonNegativeInt | None = None

    @model_validator(mode="after")
    def check_score(self) -> Self:
        if self.cp is not None and self.mate is not None:
            raise ValueError("CP and mate scores are mutually exclusive.")
        winner = None if self.mate is None else ("white" if self.mate > 0 else "black")
        if self.mate == 0 or self.mate_winner != winner:
            raise ValueError("A signed mate must identify its winner. Store zero as terminal mate.")
        if self.bound is not None and self.cp is None and self.mate is None:
            raise ValueError("A bound requires an engine score.")
        wdl = (self.wins, self.draws, self.losses)
        if any(v is not None for v in wdl):
            if self.wins is None or self.draws is None or self.losses is None:
                raise ValueError("All WDL components are required together.")
            if self.wins + self.draws + self.losses != 1000:
                raise ValueError("WDL counts must sum to 1000.")
        return self


class ReuseOrigin(GameRecord):
    game_id: UUID
    run_id: UUID
    position_id: UUID
    purpose: Label


SearchProtocolVersion = Literal["uci-newgame-standard-v1", "uci-newgame-critical-v1"]


class PositionDraft(SearchLimits):
    id: UUID = Field(default_factory=uuid4)
    position_index: NonNegativeInt
    configuration: EngineConfiguration
    attained_depth: NonNegativeInt | None = None
    duration_ms: NonNegativeInt | None = None
    nodes: NonNegativeInt | None = None
    nps: NonNegativeInt | None = None
    purpose: Label
    root_move: str | None = None
    terminal_outcome: Literal["white", "black", "draw"] | None = None
    terminal_reason: Label | None = None
    eligibility: Literal["eligible", "ineligible", "incomplete"]
    incomplete_reason: Label | None = None
    lines: list[SearchLine] = Field(default_factory=list)
    search_protocol: SearchProtocolVersion | None = None
    reuse_lookup_us: NonNegativeInt | None = None
    reuse_origin: ReuseOrigin | None = None

    @model_validator(mode="after")
    def check_evidence(self) -> Self:
        if self.search_protocol is None and self.reuse_lookup_us is not None:
            raise ValueError("A reuse lookup requires an explicit search protocol.")
        if self.reuse_origin is not None and (
            self.reuse_lookup_us is None
            or self.eligibility != "eligible"
            or self.duration_ms is None
            or self.reuse_origin.position_id == self.id
        ):
            raise ValueError("Reused evidence requires an eligible measured search and origin.")
        if self.terminal_outcome is not None and self.search_protocol is not None:
            raise ValueError("Terminal evidence has no engine search protocol.")
        if (self.eligibility == "eligible") != (self.incomplete_reason is None):
            raise ValueError("Ineligible or incomplete position evidence requires a reason.")
        if (self.terminal_outcome is None) != (self.terminal_reason is None):
            raise ValueError("Terminal outcome and reason are required together.")
        if self.terminal_outcome is not None:
            if (
                self.lines
                or self.eligibility != "eligible"
                or any(
                    v is not None
                    for v in (
                        self.root_move,
                        self.attained_depth,
                        self.duration_ms,
                        self.nodes,
                        self.nps,
                    )
                )
            ):
                raise ValueError("An exact terminal outcome has no search output or metrics.")
            return self
        if not self.bounded():
            raise ValueError("Position searches require a limit.")
        if [line.rank for line in self.lines] != list(range(1, len(self.lines) + 1)):
            raise ValueError("MultiPV ranks must be continuous from 1.")
        if len(self.lines) > self.multipv:
            raise ValueError("More lines than requested MultiPV.")
        if self.eligibility == "eligible":
            if (
                not self.lines
                or self.attained_depth is None
                or any(
                    line.bound is not None
                    or (line.cp is None and line.mate is None)
                    or line.wins is None
                    or not line.pv
                    or (
                        self.requested_depth is not None
                        and (
                            self.attained_depth < self.requested_depth
                            or (
                                line.attained_depth is not None
                                and line.attained_depth < self.requested_depth
                            )
                        )
                    )
                    for line in self.lines
                )
            ):
                raise ValueError(
                    "Eligible evidence requires an exact, attained scored line and WDL."
                )
        return self


class PositionEvidence(PositionDraft):
    run_id: UUID
    fen: str
    history_identity: Digest
    search_identity: Digest


class MoveEvidence(GameRecord):
    ply: PositiveInt
    mover: Color
    before_id: UUID
    after_id: UUID
    verification_id: UUID | None = None
    verification_reference_id: UUID | None = None
    cp_change: int | None = None
    expected_change: Annotated[float, Field(ge=-1, le=1)] | None = None
    cp_loss: NonNegativeInt | None = None
    expected_loss: Annotated[float, Field(ge=0, le=1)] | None = None
    preliminary_classification: Classification | None = None
    verified_classification: Classification | None = None
    position_state: Literal["winning", "in_contention", "losing"] | None = None
    phase: Literal["opening", "middlegame", "endgame"] | None = None
    clock_before_ms: NonNegativeInt | None = None
    clock_after_ms: NonNegativeInt | None = None
    thinking_ms: NonNegativeInt | None = None
    clock_validity: Literal["valid", "unavailable", "unreliable"] = "unavailable"
    clock_provenance: Label | None = None
    classification_version: Label
    verification_status: Literal["pending", "verified", "unresolved"] = "pending"
    unresolved_reason: Label | None = None
    legacy_claims: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def check_verification(self) -> Self:
        if self.thinking_ms is not None and (
            self.clock_validity != "valid" or self.clock_provenance is None
        ):
            raise ValueError("Derived thinking time requires a valid clock and provenance.")
        if (self.verification_status == "unresolved") != (self.unresolved_reason is not None):
            raise ValueError("Unresolved verification requires a reason.")
        if self.verification_status == "verified":
            if self.verification_id is None or self.verification_reference_id is None:
                raise ValueError("Verified moves require both same-root searches.")
        elif self.verified_classification is not None:
            raise ValueError("A verified classification requires verified status.")
        return self


class MoveVerification(GameRecord):
    ply: PositiveInt
    verification_id: UUID | None = None
    verification_reference_id: UUID | None = None
    verified_classification: Classification | None = None
    verification_status: Literal["verified", "unresolved"]
    unresolved_reason: Label | None = None


class CriticalEvidence(GameRecord):
    id: UUID = Field(default_factory=uuid4)
    position_index: NonNegativeInt
    position_id: UUID
    move_ply: PositiveInt | None = None
    flag: Label
    flag_version: Label
    provenance: Label
    severity: Label | None = None
    verification_id: UUID | None = None
    verification_reference_id: UUID | None = None
    verification_status: Literal["pending", "verified", "rejected", "unresolved"] = "pending"
    supersedes_id: UUID | None = None
    reason: Label | None = None
    legacy_claims: dict[str, JsonValue] | None = None

    @model_validator(mode="after")
    def check_verification(self) -> Self:
        if self.move_ply is not None and self.move_ply != self.position_index + 1:
            raise ValueError("A move flag must refer to the position before that move.")
        if (self.verification_status in {"rejected", "unresolved"}) != (self.reason is not None):
            raise ValueError("Rejected or unresolved flags require an explanation.")
        if self.verification_status in {"verified", "rejected"} and self.verification_id is None:
            raise ValueError("A verification decision requires evidence.")
        if (
            self.move_ply is not None
            and self.verification_status in {"verified", "rejected"}
            and self.verification_reference_id is None
        ):
            raise ValueError("A resolved move flag requires both same-root searches.")
        if self.supersedes_id == self.id:
            raise ValueError("A candidate cannot supersede itself.")
        if self.verification_id == self.position_id:
            raise ValueError("Verification requires independent evidence.")
        return self


class EvidenceBatch(GameRecord):
    positions: list[PositionDraft] = Field(default_factory=list)
    moves: list[MoveEvidence] = Field(default_factory=list)
    critical: list[CriticalEvidence] = Field(default_factory=list)
    verifications: list[MoveVerification] = Field(default_factory=list)
    lifecycle: Lifecycle | None = None


class RunEvidence(GameRecord):
    run: RunSummary
    positions: list[PositionEvidence]
    moves: list[MoveEvidence]
    critical: list[CriticalEvidence]


def canonical_digest(value: JsonValue) -> str:
    """Hash a versioned JSON representation with stable field ordering."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()
