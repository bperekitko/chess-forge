"""The bounded critical phase of the standard analysis job."""

from math import ceil
from uuid import UUID, uuid4

import chess

from backend.modules.analysis.compatibility import expected_lines
from backend.modules.analysis.critical_policy import (
    Candidate,
    alternative_flags,
    compare_pair,
    expectation,
    mate,
    mate_signal,
    materially_differs,
    select,
)
from backend.modules.analysis.critical_state import (
    GAME_MS,
    METHODOLOGY,
    SEARCH_MS,
    CriticalCheckpoint,
    SearchKind,
)
from backend.modules.analysis.models import (
    CriticalEvidence,
    EvidenceBatch,
    MoveEvidence,
    MoveVerification,
    PositionDraft,
    SearchLine,
    SearchProtocolVersion,
)
from backend.modules.analysis.queue import Step, Work
from backend.modules.analysis.standard import StandardExecutor, scored_line
from backend.modules.analysis.store import AnalysisError
from backend.modules.engines.analysis import Limits, Position, Result
from backend.modules.engines.releases import EngineError
from backend.modules.engines.service import Engines
from backend.modules.games.models import Game
from backend.modules.games.store import content_key


def observation(
    job: Work,
    position: Position,
    kind: SearchKind,
    forced: str | None,
    result: Result | None,
    reason: str,
) -> PositionDraft:
    board = position.board()
    depth = position.limits.depth
    assert depth is not None
    lines: list[SearchLine] = []
    issues = []
    roots = set()
    for raw in result.lines if result is not None else ():
        if raw.multipv != len(lines) + 1 or raw.multipv > position.multipv:
            issues.append("invalid_multipv_ranks")
            break
        line, issue = scored_line(board, raw, depth, rank=raw.multipv)
        if forced is not None and line.pv and line.pv[0] != forced:
            issues.append("wrong_forced_root")
            break
        lines.append(line)
        if line.pv:
            roots.add(line.pv[0])
        if issue:
            issues.append(issue)
    if not lines:
        issues.append(reason)
    elif len(roots) != len(lines) or len(roots) != expected_lines(board, position.multipv, forced):
        issues.append("incomplete_alternative_coverage")
    elif len({line.attained_depth for line in lines}) > 1:
        issues.append("mixed_alternative_depths")
    first = result.lines[0] if result and result.lines else None
    return PositionDraft(
        position_index=len(position.moves),
        configuration=job.run.configuration,
        requested_depth=depth,
        time_ms=position.limits.time_ms,
        multipv=position.multipv,
        root_move=forced,
        attained_depth=first.depth if first else None,
        duration_ms=round(result.duration_seconds * 1000) if result else None,
        nodes=first.nodes if first else None,
        nps=first.nps if first else None,
        purpose=f"critical_{kind}",
        eligibility="incomplete" if issues else "eligible",
        incomplete_reason=issues[0] if issues else None,
        lines=lines,
    )


def candidate_record(candidate: Candidate, reason: str | None = None) -> CriticalEvidence:
    move = candidate.move
    return CriticalEvidence(
        position_index=move.ply - 1,
        position_id=move.before_id,
        move_ply=move.ply,
        flag="critical_position",
        flag_version="critical-v1",
        provenance=",".join(candidate.flags),
        severity=move.preliminary_classification,
        verification_status="unresolved" if reason else "pending",
        reason=reason,
    )


def finish(
    checkpoint: CriticalCheckpoint,
    candidate: CriticalEvidence,
    move: MoveEvidence,
    *,
    reference: PositionDraft | None = None,
    forced: PositionDraft | None = None,
    label: str | None = None,
    status: str = "unresolved",
    reason: str | None = None,
    flags: tuple[str, ...] = (),
    position: PositionDraft | None = None,
) -> Step:
    links = {
        "verification_reference_id": reference.id if reference else None,
        "verification_id": forced.id if forced else None,
    }
    decision = CriticalEvidence.model_validate(
        candidate.model_dump()
        | links
        | {
            "id": uuid4(),
            "supersedes_id": candidate.id,
            "verification_status": status,
            "reason": reason,
            "severity": label,
            "provenance": ",".join(flags) if flags else "same-root-v1",
        }
    )
    revisions = []
    if move.verification_status == "pending":
        revisions.append(
            MoveVerification.model_validate(
                links
                | {
                    "ply": move.ply,
                    "verification_status": "unresolved" if status == "unresolved" else "verified",
                    "verified_classification": label,
                    "unresolved_reason": reason if status == "unresolved" else None,
                }
            )
        )
    next_checkpoint = checkpoint.model_copy(
        update={
            "cursor": checkpoint.cursor + 1,
            "in_flight": False,
            "retry": False,
            "search": "reference",
            "evidence": {},
        }
    )
    return Step(
        checkpoint=next_checkpoint.payload(),
        evidence=EvidenceBatch(
            positions=[position] if position else [],
            verifications=revisions,
            critical=[decision],
        ),
        completed=next_checkpoint.cursor == len(checkpoint.candidates),
    )


class CriticalExecutor(StandardExecutor):
    def _game(self, job: Work) -> Game:
        game = self.store.games.get(job.run.game_id)
        if (
            game is None
            or game.initial_fen is None
            or content_key(game.initial_fen, game.moves) != job.run.game_fingerprint
        ):
            raise AnalysisError("The source game differs from the frozen run history.")
        return game

    def _start(self, job: Work, game: Game) -> Step:
        evidence = self.store.read(job.run.id)
        if evidence is None or not isinstance(job.checkpoint, str):
            raise AnalysisError("Critical analysis requires a standard checkpoint.")
        positions: dict[int, PositionDraft] = {
            pos.position_index: pos for pos in evidence.positions if pos.purpose == "standard"
        }
        if (
            len(positions) != len(game.moves) + 1
            or len(evidence.moves) != len(game.moves)
            or str(positions[len(game.moves)].id) != job.checkpoint
        ):
            raise AnalysisError("Critical analysis requires a complete standard phase.")
        selected, excluded = select(game, evidence.moves, positions)
        pending = [candidate_record(item) for item in selected]
        skipped = [candidate_record(item, reason) for item, reason in excluded.values()]
        return Step(
            checkpoint=CriticalCheckpoint(
                standard_position=UUID(job.checkpoint),
                candidates=[item.move.ply for item in selected],
                preliminary_ids=[item.id for item in pending],
                consumed_ms=0,
            ).payload(),
            evidence=EvidenceBatch(
                critical=pending + skipped,
                verifications=[
                    MoveVerification(
                        ply=item.move.ply,
                        verification_status="unresolved",
                        unresolved_reason=reason,
                    )
                    for item, reason in excluded.values()
                    if item.move.verification_status == "pending"
                ],
            ),
            completed=not pending,
        )

    def _load(
        self, job: Work, checkpoint: CriticalCheckpoint
    ) -> tuple[MoveEvidence, CriticalEvidence, dict[SearchKind, PositionDraft]]:
        ply = checkpoint.candidates[checkpoint.cursor]
        move, candidate = self.store.critical_input(
            job.run.id, ply, checkpoint.preliminary_ids[checkpoint.cursor]
        )
        records: dict[SearchKind, PositionDraft] = {
            kind: self.store.position(job.run.id, identity)
            for kind, identity in checkpoint.evidence.items()
        }
        if any(
            record.position_index != ply - 1
            or record.purpose != f"critical_{kind}"
            or record.configuration != job.run.configuration
            for kind, record in records.items()
        ):
            raise AnalysisError("Critical checkpoint evidence refers to a different root.")
        return move, candidate, records

    async def step(self, job: Work, engines: Engines, owner: object) -> Step:
        if job.run.methodology_version != METHODOLOGY:
            return await super().step(job, engines, owner)
        if isinstance(job.checkpoint, dict):
            return await self._verify(job, engines, owner)
        game = await job.read_database(lambda: self._game(job))
        if job.committed_steps == len(game.moves) + 1:
            return await job.read_database(lambda: self._start(job, game))
        standard = await super().step(job, engines, owner)
        return standard.model_copy(update={"completed": False})

    async def _verify(self, job: Work, engines: Engines, owner: object) -> Step:
        checkpoint = CriticalCheckpoint.model_validate(job.checkpoint, strict=False)
        game = await job.read_database(lambda: self._game(job))
        move, candidate, records = await job.read_database(lambda: self._load(job, checkpoint))
        kind = checkpoint.search
        depth = 24 if kind.startswith("deeper_") else 22
        if not job.search_reserved and checkpoint.reserved_ms + SEARCH_MS > GAME_MS:
            deeper = bool("deeper_reference" in records)
            return finish(
                checkpoint,
                candidate,
                move,
                reason="active_search_budget",
                reference=records.get("deeper_reference" if deeper else "reference"),
                forced=records.get("deeper_played" if deeper else "played"),
            )
        if not job.search_reserved:
            raise AnalysisError("Critical search requires a durable reservation.")

        assert game.initial_fen is not None
        index = move.ply - 1
        board = chess.Board(game.initial_fen)
        history = [item.uci for item in game.moves[:index]]
        for uci in history:
            board.push_uci(uci)
        played = game.moves[index].uci
        forced = played if kind in {"played", "deeper_played"} else None
        multipv = min(
            board.legal_moves.count(),
            5 if kind == "deeper_alternatives" else 3 if kind == "alternatives" else 1,
        )
        position = Position(
            fen=board.fen(en_passant="fen"),
            root_fen=game.initial_fen,
            moves=history,
            limits=Limits(depth=depth, time_ms=SEARCH_MS),
            multipv=multipv,
        )
        protocol: SearchProtocolVersion = "uci-newgame-critical-v1"
        request = observation(job, position, kind, forced, None, "missing_score")
        found, lookup_us = await self.lookup(job, board, request, protocol)
        if found is not None:
            # Retain the original charge so reuse cannot expand policy v1's search budget.
            active_ms = found.duration_ms
            assert active_ms is not None
        else:
            result, reason = None, "missing_score"
            try:
                result = await engines.analysis.run(
                    position,
                    lambda: self._selected(job.run, engines),
                    engines.analysis_resources,
                    owner=owner,
                    expected=job.run.configuration,
                    root_move=forced,
                    hard_deadline=True,
                    record_active_ms=job.record_search_time,
                    record_wall_ms=job.record_search_wall_time,
                )
            except EngineError as error:
                if error.code not in {"search_timeout", "unsupported"}:
                    raise
                reason = error.code
            found = observation(job, position, kind, forced, result, reason)
            active_ms = job.active_search_ms
            if active_ms is None:
                active_ms = (
                    min(SEARCH_MS, ceil(result.duration_seconds * 1000))
                    if result is not None
                    else SEARCH_MS
                    if reason == "search_timeout"
                    else 0
                )
            found = found.model_copy(
                update={
                    "duration_ms": active_ms,
                    "search_protocol": protocol,
                    "reuse_lookup_us": lookup_us,
                }
            )
        checkpoint = checkpoint.settle(active_ms, position_id=found.id)
        records[kind] = found
        return self._decide(
            checkpoint, candidate, move, board, played, records, found, len(game.moves)
        )

    @staticmethod
    def _decide(
        checkpoint: CriticalCheckpoint,
        candidate: CriticalEvidence,
        move: MoveEvidence,
        board: chess.Board,
        played: str,
        records: dict[SearchKind, PositionDraft],
        found: PositionDraft,
        plies: int,
    ) -> Step:
        kind = checkpoint.search
        pair = records.get("reference"), records.get("played")
        deeper = records.get("deeper_reference"), records.get("deeper_played")
        reference, forced = deeper if deeper[0] is not None else pair
        primary = compare_pair(move, played, pair[0], pair[1]) if pair[0] and pair[1] else None
        verified = compare_pair(move, played, reference, forced) if reference and forced else None
        blocks = (plies + 79) // 80
        needs_alternatives = (
            "defensive_candidate" in candidate.provenance or "unstable" in candidate.provenance
        ) and board.legal_moves.count() >= 2
        alternatives = records.get("deeper_alternatives") or records.get("alternatives")
        flags = alternative_flags(alternatives, board, move.mover) if alternatives else ()
        alternative_disagreement = (
            alternatives is not None
            and alternatives.eligibility == "eligible"
            and verified is not None
            and (
                abs(expectation(alternatives, move.mover) - verified.best) >= 100
                or mate(alternatives) != verified.mate_transition[0]
            )
        )
        reason = None
        next_search: SearchKind | None = None
        if kind == "reference":
            next_search = "played"
        elif kind == "deeper_reference":
            next_search = "deeper_played"
        elif verified is None:
            reason = "incomplete_same_root_evidence"
        elif deeper[0] is not None and primary and materially_differs(primary, verified):
            reason = "depth_disagreement"
        elif kind == "played" and (
            verified.unstable
            or (
                move.expected_loss is not None
                and abs(round(move.expected_loss * 2000) - verified.loss) >= 100
            )
            or (
                move.preliminary_classification is not None
                and move.preliminary_classification != verified.label
            )
            or (
                "mate_transition" in candidate.provenance
                and mate_signal(*verified.mate_transition) not in candidate.provenance.split(",")
            )
        ):
            next_search = "deeper_reference"
        elif needs_alternatives and alternatives is None and checkpoint.multipv3 < 4 * blocks:
            next_search = "alternatives"
        elif alternative_disagreement and kind in {"alternatives", "deeper_played"}:
            if deeper[0] is None:
                next_search = "deeper_reference"
            elif checkpoint.multipv5 < 2 * blocks and board.legal_moves.count() > 3:
                next_search = "deeper_alternatives"
            else:
                reason = "alternative_disagreement"
        elif kind == "deeper_alternatives" and (
            alternatives is None
            or alternatives.eligibility != "eligible"
            or alternative_disagreement
        ):
            reason = "alternative_disagreement"
        if next_search is not None and checkpoint.reserved_ms + SEARCH_MS <= GAME_MS:
            resume = checkpoint.model_copy(
                update={"search": next_search, "evidence": {k: v.id for k, v in records.items()}}
            )
            return Step(checkpoint=resume.payload(), evidence=EvidenceBatch(positions=[found]))
        if next_search is not None:
            reason = "active_search_budget"
        if reason is not None or verified is None:
            return finish(
                checkpoint,
                candidate,
                move,
                reference=reference,
                forced=forced,
                reason=reason or "incomplete_same_root_evidence",
                position=found,
            )
        confirmed = []
        first, last = verified.mate_transition
        if first != last:
            confirmed.append("mate_transition")
        if verified.loss >= 200 or (last not in (None, move.mover) and last != first):
            confirmed.append("significant_mistake")
        if (verified.best >= 1300 and verified.loss >= 200) or (
            first == move.mover and last != first
        ):
            confirmed.append("missed_opportunity")
        if verified.best >= 1600 and verified.best - verified.loss < 1400:
            confirmed.append("lost_advantage")
        if first == last == move.mover and verified.label in {"best", "equivalent"}:
            confirmed.append("successful_mate")
        if (
            verified.best <= 1000
            and verified.loss >= 200
            and "one_defense_among_searched_moves" in flags
        ):
            confirmed.append("defensive_opportunity")
        if (
            100 < verified.best <= 1000
            and verified.label in {"best", "equivalent"}
            and "one_defense_among_searched_moves" in flags
        ):
            confirmed.append("successful_defense")
        confirmed.extend(
            name for name in ("competitive_alternatives", "forcing_line_with_gap") if name in flags
        )
        if (
            "unstable" in candidate.provenance
            and move.expected_loss is not None
            and (abs(round(move.expected_loss * 2000) - verified.loss) >= 100)
        ):
            confirmed.append("standard_to_critical_shift")
        alternative_outcome = None
        if needs_alternatives and (alternatives is None or alternatives.eligibility != "eligible"):
            alternative_outcome = (
                "alternative_budget" if alternatives is None else "incomplete_alternatives"
            )
        if alternative_outcome and not confirmed:
            return finish(
                checkpoint,
                candidate,
                move,
                reference=reference,
                forced=forced,
                position=found,
                reason=alternative_outcome,
            )
        if alternative_outcome:
            flags += (alternative_outcome,)
        return finish(
            checkpoint,
            candidate,
            move,
            reference=reference,
            forced=forced,
            label=verified.label,
            position=found,
            flags=tuple(dict.fromkeys((*confirmed, *flags))),
            status="verified" if confirmed else "rejected",
            reason=None if confirmed else "no_confirmed_critical_signal",
        )
