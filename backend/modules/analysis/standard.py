"""Experimental policy v1 for one unrestricted observation per legal game position."""

from pathlib import Path
from time import monotonic_ns
from typing import Literal
from uuid import UUID

import chess

from backend.modules.analysis.critical_state import METHODOLOGY
from backend.modules.analysis.models import (
    AnalysisRun,
    Classification,
    EngineConfiguration,
    EvidenceBatch,
    MoveEvidence,
    PositionDraft,
    RunSpec,
    SearchLimits,
    SearchLine,
    SearchProtocolVersion,
)
from backend.modules.analysis.queue import Priority, RequestSpec, Step, Work
from backend.modules.analysis.store import AnalysisError, AnalysisStore
from backend.modules.engines.analysis import Limits, Line, Position, Result
from backend.modules.engines.io import disk
from backend.modules.engines.releases import EngineError
from backend.modules.engines.service import Engines
from backend.modules.engines.store import Installation
from backend.modules.games.models import Game
from backend.modules.games.store import content_key

STANDARD_DEPTH = 18
STANDARD_TIME_MS = 5000
LIMITS = SearchLimits(requested_depth=STANDARD_DEPTH, time_ms=STANDARD_TIME_MS)
POLICIES = {
    "methodology_version": "standard-v1",
    "evaluation_version": "native-wdl-v1",
    "classification_version": "experimental-v1",
}
Phase = Literal["opening", "middlegame", "endgame"]


def version(item: Installation) -> str:
    return item.reported_version or item.release_version or item.name


def phase(board: chess.Board, *, has_promotion: bool | None = None) -> Phase:
    weights = ((chess.QUEEN, 4), (chess.ROOK, 2), (chess.BISHOP, 1), (chess.KNIGHT, 1))
    material = sum(
        weight * len(board.pieces(kind, color))
        for kind, weight in weights
        for color in chess.COLORS
    )
    if material <= 8 or (not board.queens and material <= 12):
        return "endgame"
    white_home = chess.BB_B1 | chess.BB_C1 | chess.BB_F1 | chess.BB_G1
    black_home = chess.BB_B8 | chess.BB_C8 | chess.BB_F8 | chess.BB_G8
    minors = board.knights | board.bishops
    if (
        all(board.pieces(chess.QUEEN, color) for color in chess.COLORS)
        and (minors & white_home & board.occupied_co[chess.WHITE]).bit_count() >= 3
        and (minors & black_home & board.occupied_co[chess.BLACK]).bit_count() >= 3
        and (minors | board.rooks | board.queens).bit_count() >= 12
        and not (
            has_promotion
            if has_promotion is not None
            else any(m.promotion for m in board.move_stack)
        )
    ):
        return "opening"
    return "middlegame"


def scored_line(
    board: chess.Board, line: Line, requested_depth: int = STANDARD_DEPTH, *, rank: int = 1
) -> tuple[SearchLine, str | None]:
    variation = board.copy(stack=False)
    pv: list[str] = []
    for uci in line.pv or []:
        try:
            move = variation.parse_uci(uci)
        except ValueError:
            break
        if not move:
            break
        variation.push(move)
        pv.append(uci)
    wdl = line.native_wdl
    wins, draws, losses = (
        wdl if wdl is not None and min(wdl) >= 0 and sum(wdl) == 1000 else (None, None, None)
    )
    cp, mate, winner = line.centipawns, line.mate, line.mate_winner
    if mate == 0:
        mate, winner = None, None
    bound = line.score_bound if cp is not None or mate is not None else None
    reason = None
    if not pv or pv != line.pv:
        reason = "missing_or_invalid_pv"
    elif cp is None and mate is None:
        reason = "missing_score"
    elif bound is not None:
        reason = "score_bound"
    elif wins is None:
        reason = "missing_or_invalid_native_wdl"
    elif line.depth is None or line.depth < requested_depth:
        reason = "depth_shortfall"
    return SearchLine(
        rank=rank,
        pv=pv,
        cp=cp,
        mate=mate,
        mate_winner=winner,
        bound=bound,
        wins=wins,
        draws=draws,
        losses=losses,
        attained_depth=line.depth,
    ), reason


def observation(
    board: chess.Board,
    run: AnalysisRun,
    index: int,
    result: Result | None,
    *,
    reason: str = "missing_score",
) -> PositionDraft:
    fields = dict(
        position_index=index,
        purpose="standard",
        configuration=run.configuration,
        **run.search.model_dump(),
    )
    outcome = board.outcome(claim_draw=False)
    if outcome is not None:
        winner: Literal["white", "black", "draw"] = (
            "draw" if outcome.winner is None else ("white" if outcome.winner else "black")
        )
        return PositionDraft(
            **fields,
            terminal_outcome=winner,
            terminal_reason=outcome.termination.name.lower(),
            eligibility="eligible",
        )
    duration = round(result.duration_seconds * 1000) if result is not None else None
    if result is None or not result.lines:
        return PositionDraft(
            **fields,
            duration_ms=duration,
            eligibility="incomplete",
            incomplete_reason=reason,
        )
    line = result.lines[0]
    score, reason_or_none = scored_line(board, line)
    return PositionDraft(
        **fields,
        lines=[score],
        attained_depth=line.depth,
        duration_ms=duration,
        nodes=line.nodes,
        nps=line.nps,
        eligibility="incomplete" if reason_or_none else "eligible",
        incomplete_reason=reason_or_none,
    )


def expected_units(record: PositionDraft) -> int:
    if record.terminal_outcome is not None:
        return {"white": 2000, "black": 0, "draw": 1000}[record.terminal_outcome]
    line = record.lines[0]
    assert line.wins is not None and line.draws is not None
    return 2 * line.wins + line.draws


def loss_band(loss: int) -> Classification | None:
    # Units of 1/2000 avoid round-off at the policy boundaries.
    bands: tuple[tuple[int, Classification], ...] = (
        (400, "blunder"),
        (200, "mistake"),
        (100, "inaccuracy"),
        (40, "good"),
    )
    for boundary, label in bands:
        if loss >= boundary:
            return label
    return None


def clock_fields(game: Game, ply: int) -> dict[str, object]:
    index = ply - 1
    current = game.moves[index].clock_remaining_ms
    previous = game.moves[index - 2].clock_remaining_ms if index >= 2 else game.initial_clock_ms
    fields: dict[str, object] = {"clock_after_ms": current, "clock_before_ms": previous}
    source = game.primary_source
    provenance = f"{source.provider}:{source.id}:canonical-clock-ms"
    if current is None or previous is None:
        return fields | {"clock_provenance": f"{provenance}:missing_sample"}
    raw = (source.source_metadata or {}).get("provider")
    raw = raw if isinstance(raw, dict) else {}
    clocks, control, swiss = raw.get("clocks"), raw.get("clock"), raw.get("swissTour")
    increment = game.increment_ms

    def matches(index: int, value: int) -> bool:
        raw = clocks[index] if isinstance(clocks, list) and index < len(clocks) else None
        return isinstance(raw, int) and not isinstance(raw, bool) and raw * 10 == value

    # Lichess Swiss disallows adding time, takebacks and Arena berserk. Its
    # first moves can precede the running clock, and a final move may earn no increment.
    if (
        source.provider != "lichess"
        or not isinstance(swiss, dict)
        or not swiss.get("id")
        or not isinstance(control, dict)
        or increment is None
        or game.initial_clock_ms is None
        or increment % 1000 != 0
        or game.initial_clock_ms % 1000 != 0
        or control.get("increment") != increment // 1000
        or control.get("initial") != game.initial_clock_ms // 1000
        or game.time_control != f"{game.initial_clock_ms // 1000}+{increment // 1000}"
        or raw.get("status") in ("aborted", "noStart")
        or index < 4
        or ply == len(game.moves)
        or not matches(index, current)
        or not matches(index - 2, previous)
    ):
        return fields | {"clock_provenance": f"{provenance}:unvalidated_convention"}
    thinking = previous + increment - current
    provenance = f"lichess:{source.id}:ndjson-clock-10ms:swiss:lag-compensated"
    if thinking < 0:
        tolerance = 10
        reason = (
            f"rounding_interval_ms_0_{thinking + tolerance}"
            if thinking >= -tolerance
            else "negative_clock_debit"
        )
        return fields | {
            "clock_validity": "unreliable",
            "clock_provenance": f"{provenance}:{reason}",
        }
    return fields | {
        "thinking_ms": thinking,
        "clock_validity": "valid",
        "clock_provenance": provenance,
    }


def compare(
    game: Game, board: chess.Board, ply: int, before: PositionDraft, after: PositionDraft
) -> MoveEvidence:
    fields = dict(
        ply=ply,
        mover="white" if board.turn else "black",
        before_id=before.id,
        after_id=after.id,
        phase=phase(board),
        classification_version=POLICIES["classification_version"],
        **clock_fields(game, ply),
    )
    if before.terminal_outcome is not None:
        return MoveEvidence.model_validate(
            fields
            | {
                "verification_status": "unresolved",
                "unresolved_reason": "move_after_terminal_position",
            }
        )
    if before.eligibility != "eligible" or after.eligibility != "eligible":
        return MoveEvidence.model_validate(
            fields
            | {
                "verification_status": "unresolved",
                "unresolved_reason": "ineligible_adjacent_evidence",
            }
        )
    start, end = expected_units(before), expected_units(after)
    if not board.turn:
        start, end = 2000 - start, 2000 - end
    change = end - start
    before_line, after_line = (
        record.lines[0] if record.lines else None for record in (before, after)
    )
    cp_change = None
    if before_line and after_line and before_line.cp is not None and after_line.cp is not None:
        cp_change = (after_line.cp - before_line.cp) * (1 if board.turn else -1)
    first_mate = before_line.mate_winner if before_line else None
    last_mate = (
        after_line.mate_winner
        if after_line
        else (after.terminal_outcome if after.terminal_reason == "checkmate" else None)
    )
    loss = max(0, -change)
    label: Classification | None = None
    if first_mate == last_mate:
        if before_line and before_line.pv[0] == game.moves[ply - 1].uci and loss < 40:
            label = "best"
        else:
            label = loss_band(loss)
    state = "winning" if start >= 1600 else "losing" if start <= 400 else "in_contention"
    return MoveEvidence.model_validate(
        fields
        | {
            "cp_change": cp_change,
            "cp_loss": max(0, -cp_change) if cp_change is not None else None,
            "expected_change": change / 2000,
            "expected_loss": loss / 2000,
            "position_state": state,
            "preliminary_classification": label,
        }
    )


async def prepare_request(
    game_id: UUID, priority: Priority, engines: Engines, owner: object
) -> RequestSpec:
    item, path = await disk(engines.analysis_selection)
    configuration = await engines.analysis.standard_configuration(
        item, path, engines.analysis_resources, owner=owner
    )
    if await disk(engines.analysis_selection) != (item, path):
        raise AnalysisError("The selected engine changed during standard analysis preparation.")
    return RequestSpec(
        game_id=game_id,
        priority=priority,
        engine_name=item.name,
        engine_version=version(item),
        engine_sha256=item.sha256,
        configuration=configuration,
        search=LIMITS,
        **(POLICIES | {"methodology_version": METHODOLOGY}),
    )


class StandardExecutor:
    def __init__(self, store: AnalysisStore) -> None:
        self.store = store

    @staticmethod
    def _verify_selection(
        spec: RunSpec, selection: tuple[Installation, Path]
    ) -> tuple[Installation, Path]:
        item, path = selection
        if (item.name, version(item), item.sha256) != (
            spec.engine_name,
            spec.engine_version,
            spec.engine_sha256,
        ):
            raise AnalysisError("The selected engine differs from the frozen run identity.")
        return item, path

    def _selected(self, spec: RunSpec, engines: Engines) -> tuple[Installation, Path]:
        return self._verify_selection(spec, engines.analysis_selection())

    async def configuration(
        self, spec: RunSpec, engines: Engines, owner: object, selection: tuple[Installation, Path]
    ) -> EngineConfiguration:
        if (
            spec.search != LIMITS
            or spec.methodology_version not in (POLICIES["methodology_version"], METHODOLOGY)
            or any(
                getattr(spec, key) != POLICIES[key]
                for key in ("evaluation_version", "classification_version")
            )
        ):
            raise AnalysisError("The run does not use experimental standard policy v1.")
        item, path = self._verify_selection(spec, selection)
        return await engines.analysis.standard_configuration(
            item, path, engines.analysis_resources, owner=owner
        )

    def _input(self, job: Work) -> tuple[Game, chess.Board, PositionDraft | None]:
        game = self.store.games.get(job.run.game_id)
        if (
            game is None
            or game.initial_fen is None
            or (content_key(game.initial_fen, game.moves) != job.run.game_fingerprint)
        ):
            raise AnalysisError("The source game differs from the frozen run history.")
        index = job.committed_steps
        if index > len(game.moves):
            raise AnalysisError("The checkpoint is outside the game.")
        before = None
        if index:
            if not isinstance(job.checkpoint, str):
                raise AnalysisError("The standard analysis checkpoint is invalid.")
            try:
                position_id = UUID(job.checkpoint)
            except ValueError:
                raise AnalysisError("The standard analysis checkpoint is invalid.") from None
            before = self.store.position(job.run.id, position_id)
            if (
                before.position_index != index - 1
                or before.purpose != "standard"
                or before.root_move is not None
                or before.configuration != job.run.configuration
                or any(getattr(before, k) != v for k, v in job.run.search.model_dump().items())
            ):
                raise AnalysisError("The checkpoint does not match the previous standard position.")
        board = chess.Board(game.initial_fen)
        for move in game.moves[:index]:
            board.push_uci(move.uci)
        return game, board, before

    async def lookup(
        self, job: Work, board: chess.Board, draft: PositionDraft, protocol: SearchProtocolVersion
    ) -> tuple[PositionDraft | None, int | None]:
        if job.fresh:
            return None, None
        start = monotonic_ns()
        request = draft.model_copy(update={"search_protocol": protocol})
        try:
            hit = await disk(lambda: self.store.reusable_search(job.run, board, request))
        finally:
            lookup_us = (monotonic_ns() - start) // 1000
            job.timing.reuse_ms += lookup_us / 1000
        if hit is not None:
            hit = hit.model_copy(update={"reuse_lookup_us": lookup_us})
        return hit, lookup_us

    async def step(self, job: Work, engines: Engines, owner: object) -> Step:
        game, board, before = await job.read_database(lambda: self._input(job))
        index, run = job.committed_steps, job.run
        after = observation(board, run, index, None)
        if after.terminal_outcome is None:
            protocol: SearchProtocolVersion = "uci-newgame-standard-v1"
            hit, lookup_us = await self.lookup(job, board, after, protocol)
            if hit is not None:
                after = hit
            else:
                position = Position(
                    fen=board.fen(en_passant="fen"),
                    root_fen=game.initial_fen,
                    moves=[move.uci for move in game.moves[:index]],
                    limits=Limits(depth=STANDARD_DEPTH, time_ms=STANDARD_TIME_MS),
                )
                result, reason = None, "missing_score"
                try:
                    result = await engines.analysis.run(
                        position,
                        lambda: self._selected(run, engines),
                        engines.analysis_resources,
                        owner=owner,
                        expected=run.configuration,
                        record_wall_ms=job.record_search_wall_time,
                    )
                except EngineError as error:
                    if error.code != "search_timeout":
                        raise
                    reason = "search_timeout"
                after = observation(board, run, index, result, reason=reason).model_copy(
                    update={"search_protocol": protocol, "reuse_lookup_us": lookup_us}
                )
        moves = []
        if before is not None:
            board.pop()
            moves.append(compare(game, board, index, before, after))
        return Step(
            checkpoint=str(after.id),
            evidence=EvidenceBatch(positions=[after], moves=moves),
            completed=index == len(game.moves),
        )
