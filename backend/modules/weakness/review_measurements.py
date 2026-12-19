"""Explicit measurement contracts shared by diagnostic and intervention reviews."""

from collections import Counter
from math import isfinite
from statistics import mean
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import Field, FiniteFloat, model_validator

from backend.modules.weakness.hypotheses import NonBlank, Record

Arm = Literal["test", "comparison", "baseline", "follow_up", "transfer_baseline", "transfer"]
Positive = Annotated[int, Field(gt=0)]


class Criterion(Record):
    behavior: NonBlank
    opportunity: NonBlank
    unit: NonBlank
    evidence_required: NonBlank
    direction: Literal["higher", "lower"]
    support_boundary: FiniteFloat
    rejection_boundary: FiniteFloat
    min_known: Positive
    min_known_fraction: float = Field(gt=0, le=1)
    min_games: Positive | None = None

    @model_validator(mode="after")
    def check_boundaries(self) -> Self:
        ordered = self.support_boundary > self.rejection_boundary
        if self.support_boundary == self.rejection_boundary or ordered != (
            self.direction == "higher"
        ):
            raise ValueError(
                "Support and rejection boundaries must leave an ordered uncertainty band."
            )
        return self


class Cohort(Record):
    population: NonBlank
    opportunity: NonBlank
    unit: NonBlank
    analysis_settings: NonBlank
    matching_rules: NonBlank


class Sample(Record):
    id: UUID
    arm: Arm
    cohort: Cohort
    provenance: NonBlank
    fen: NonBlank | None = None
    game_id: UUID | None = None
    game_revision: int | None = Field(default=None, ge=0)
    ply: Positive | None = None

    @model_validator(mode="after")
    def check_source(self) -> Self:
        if self.game_id is None:
            if self.fen is None or self.game_revision is not None or self.ply is not None:
                raise ValueError("Standalone samples require a FEN and source provenance.")
        elif self.fen is not None or self.game_revision is None or self.ply is None:
            raise ValueError("Game samples require a version and decision ply.")
        if self.arm in ("transfer_baseline", "transfer") and self.game_id is None:
            raise ValueError("Real-game transfer requires local game evidence.")
        return self


class Measurement(Record):
    sample_id: UUID
    value: FiniteFloat | None
    evidence: NonBlank


def assess(
    criterion: Criterion,
    samples: list[dict[str, Any]],
    measurements: dict[str, Measurement],
    target: Arm,
    reference: Arm | None = None,
) -> dict[str, Any]:
    cohorts = {}
    issues = []
    for arm in (target, reference):
        if arm is None:
            continue
        selected = [item for item in samples if item["arm"] == arm]
        known = [
            (item["fingerprint"] or item["game_id"], measurement.value)
            for item in selected
            if (measurement := measurements.get(item["id"])) is not None
            and measurement.value is not None
        ]
        games = len({game for game, _ in known if game is not None})
        cohorts[arm] = {
            "eligible": len(selected),
            "known": len(known),
            "games": games,
            "mean": mean(value for _, value in known) if known else None,
        }
        if (
            len(known) < criterion.min_known
            or len(known) / max(len(selected), 1) < criterion.min_known_fraction
            or (criterion.min_games is not None and games < criterion.min_games)
        ):
            issues.append(f"insufficient_coverage:{arm}")
    value = None
    finding = "inconclusive"
    if not issues:
        value = cohorts[target]["mean"]
        assert value is not None
        if reference is not None:
            baseline = cohorts[reference]["mean"]
            assert baseline is not None
            value -= baseline
        if not isfinite(value):
            return {
                "cohorts": cohorts,
                "issues": ["nonfinite_difference"],
                "value": None,
                "finding": "inconclusive",
            }
        direction = 1 if criterion.direction == "higher" else -1
        if direction * value >= direction * criterion.support_boundary:
            finding = "meets"
        elif direction * value <= direction * criterion.rejection_boundary:
            finding = "fails"
    return {"cohorts": cohorts, "issues": issues, "value": value, "finding": finding}


def sample_issues(
    samples: list[dict[str, Any]],
    formation: dict[str, list[Any]],
    initial_exposure: dict[str, list[str]],
    reviewed_exposure: dict[str, list[str]],
) -> list[str]:
    positions = Counter(item["position"] for item in samples if item["position"] is not None)
    arms: dict[str, set[str]] = {}
    for item in samples:
        game = item["fingerprint"] or item["game_id"]
        if game is not None:
            arms.setdefault(game, set()).add(item["arm"])
    formative_games = set(formation["games"]) | set(formation["fingerprints"])
    formative_positions = set(formation["positions"])
    practice_games = {
        game
        for exposure in (initial_exposure, reviewed_exposure)
        for key in ("games", "fingerprints")
        for game in exposure[key]
    }
    practice_positions = set(initial_exposure["positions"]) | set(reviewed_exposure["positions"])
    issues = []
    for item in samples:
        game, board = item["game_id"], item["position"]
        if board is None:
            issues.append(f"unverifiable_position:{item['id']}")
        if positions[board] > 1 or len(arms.get(item["fingerprint"] or game, ())) > 1:
            issues.append(f"sample_overlap:{item['id']}")
        fingerprint = item["fingerprint"]
        if (
            game in formative_games
            or fingerprint in formative_games
            or board in formative_positions
        ):
            issues.append(f"formation_leakage:{item['id']}")
        if game in practice_games or fingerprint in practice_games or board in practice_positions:
            issues.append(f"practice_leakage:{item['id']}")
    return issues
