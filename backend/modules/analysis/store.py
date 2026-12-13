"""Transactional analysis storage and chess evidence validation."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from uuid import UUID, uuid4

import chess
import sqlalchemy as sa
from anyio import to_thread

from backend.core.restore_gate import RestoreGate
from backend.database.connection import write_transaction
from backend.modules.analysis.compatibility import CHANGES, LIMITS, comparable, expected_lines
from backend.modules.analysis.models import (
    AnalysisRun,
    CriticalEvidence,
    EvidenceBatch,
    EvidenceCoverage,
    Lifecycle,
    MoveEvidence,
    MoveVerification,
    PositionDraft,
    PositionEvidence,
    ReuseOrigin,
    RunEvidence,
    RunSpec,
    RunSummary,
    SearchLine,
    canonical_digest,
)
from backend.modules.games.models import Game
from backend.modules.games.store import GameStore, content_key

logger = logging.getLogger(__name__)


class AnalysisError(ValueError):
    """The operation cannot be applied to the stored analysis or source game."""


def source_boards(game: Game) -> list[chess.Board]:
    if game.initial_fen is None:
        raise AnalysisError("The source game has no known initial position.")
    board = chess.Board(game.initial_fen)
    if not board.is_valid():
        raise AnalysisError("The source game has an invalid initial position.")
    boards = [board.copy(stack=False)]
    for move in game.moves:
        board.push_uci(move.uci)
        if move.fen_after is not None and chess.Board(move.fen_after).fen() != board.fen():
            raise AnalysisError("A stored move FEN disagrees with the source history.")
        boards.append(board.copy(stack=False))
    return boards


def history_identity(root_fen: str, moves: list[str]) -> str:
    return canonical_digest(
        [
            "standard-history-v1",
            root_fen,
            [move for move in moves],
        ]
    )


def search_identity(run: AnalysisRun, history: str, fen: str, draft: PositionDraft) -> str:
    return canonical_digest(
        {
            "identity": "analysis-search-v2" if draft.search_protocol else "analysis-search-v1",
            "history": history,
            "fen": fen,
            "engine": [run.engine_name, run.engine_version, run.engine_sha256],
            "configuration": draft.configuration.model_dump(mode="json"),
            "limits": {
                "depth": draft.requested_depth,
                "time_ms": draft.time_ms,
                "nodes": draft.node_limit,
                "multipv": draft.multipv,
            },
            **(
                {
                    "variant": "standard",
                    "protocol": draft.search_protocol,
                    "networks": "embedded-executable",
                    "tablebases": "disabled",
                }
                if draft.search_protocol
                else {"purpose": draft.purpose}
            ),
            "root_move": draft.root_move,
            "policies": [
                run.methodology_version,
                run.evaluation_version,
                run.classification_version,
            ],
            "terminal": [draft.terminal_outcome, draft.terminal_reason],
        }
    )


def position_record(
    run: AnalysisRun, game: Game, boards: list[chess.Board], draft: PositionDraft
) -> PositionEvidence:
    index = draft.position_index
    if index >= len(boards):
        raise AnalysisError("Position index is outside the source main line.")
    board = boards[index]
    fen = board.fen(en_passant="fen")
    if draft.terminal_outcome is not None:
        replay = boards[0].copy()
        for move in game.moves[:index]:
            replay.push_uci(move.uci)
        outcome = replay.outcome(claim_draw=False)
        if outcome is None:
            raise AnalysisError("The position does not have an automatic terminal outcome.")
        winner = "draw" if outcome.winner is None else ("white" if outcome.winner else "black")
        if (
            draft.terminal_outcome != winner
            or draft.terminal_reason != outcome.termination.name.lower()
        ):
            raise AnalysisError("Terminal evidence disagrees with the legal board outcome.")
    if draft.root_move is not None:
        board.parse_uci(draft.root_move)
        if draft.root_move == "0000":
            raise AnalysisError("A constrained move must be legal.")
    first_moves = set()
    for line in draft.lines:
        variation = board.copy(stack=False)
        if line.pv and draft.root_move is not None and line.pv[0] != draft.root_move:
            raise AnalysisError("The PV does not begin with the constrained move.")
        if line.pv:
            first_moves.add(board.parse_uci(line.pv[0]))
        for uci in line.pv:
            if uci == "0000":
                raise AnalysisError("A PV cannot contain a null move.")
            variation.push_uci(uci)
    if draft.eligibility == "eligible" and draft.terminal_outcome is None:
        expected = expected_lines(board, draft.multipv, draft.root_move)
        if not expected or len(first_moves) != len(draft.lines) or len(first_moves) != expected:
            raise AnalysisError("Eligible MultiPV requires every expected distinct legal line.")
    history = history_identity(boards[0].fen(en_passant="fen"), [m.uci for m in game.moves[:index]])
    identity = search_identity(run, history, fen, draft)
    if draft.reuse_origin is not None and draft.reuse_origin.run_id == run.id:
        raise AnalysisError("Reused evidence must originate in another run.")
    return PositionEvidence(
        **draft.model_dump(exclude={"run_id", "fen", "history_identity", "search_identity"}),
        run_id=run.id,
        fen=fen,
        history_identity=history,
        search_identity=identity,
    )


class AnalysisStore:
    def __init__(self, games: GameStore, gate: RestoreGate | None = None) -> None:
        self.games = games
        self.engine = games.engine
        self.gate = gate
        metadata = sa.MetaData()

        def table(name: str, *uuid_columns: str) -> sa.Table:
            primary = {"analysis_move": "run_id", "analysis_line": "position_id"}.get(name, "id")
            return sa.Table(
                name,
                metadata,
                *(sa.Column(key, sa.Uuid(), primary_key=key == primary) for key in uuid_columns),
                *(
                    [sa.Column("legacy_claims", sa.JSON(none_as_null=True))]
                    if name in {"analysis_move", "analysis_critical"}
                    else []
                ),
                autoload_with=self.engine,
                resolve_fks=False,
            )

        self.runs = table("analysis_run", "id", "game_id")
        self.positions = table("analysis_position", "id", "run_id")
        if "reuse_origin" in self.positions.c:
            self.positions.c.reuse_origin.type = sa.JSON(none_as_null=True)
        self.lines = table("analysis_line", "position_id")
        self.moves = table(
            "analysis_move",
            "run_id",
            "game_id",
            "before_id",
            "after_id",
            "verification_id",
            "verification_reference_id",
        )
        self.critical = table(
            "analysis_critical",
            "id",
            "run_id",
            "position_id",
            "verification_id",
            "supersedes_id",
            "verification_reference_id",
        )

    async def admitted[T](self, operation: Callable[[], T]) -> T:
        """Run one synchronous repository operation under the application's restore gate."""
        if self.gate is None:
            raise AnalysisError("Restore admission is unavailable on an offline store.")
        async with self.gate.enter() as granted:
            if not granted:
                raise AnalysisError("A backup restoration is in progress.")
            work = asyncio.create_task(to_thread.run_sync(operation))
            try:
                return await asyncio.shield(work)
            except asyncio.CancelledError:
                # Restore must wait for the worker even if its caller disconnects.
                while not work.done():
                    try:
                        await asyncio.shield(work)
                    except asyncio.CancelledError:
                        continue
                    except Exception:
                        break
                if not work.cancelled() and work.exception() is not None:
                    logger.error(
                        "Cancelled analysis storage operation failed.", exc_info=work.exception()
                    )
                raise

    def create_run(self, spec: RunSpec) -> RunSummary:
        with write_transaction(self.engine) as connection:
            return self.create_in(connection, spec)

    def source_fingerprint(self, game_id: UUID) -> str:
        with self.engine.connect() as connection:
            game = self._game(connection, game_id)
            if game.initial_fen is None:
                raise AnalysisError("The source game has no known initial position.")
            return content_key(game.initial_fen, game.moves)

    def create_in(
        self, connection: sa.Connection, spec: RunSpec, *, expected_source: str | None = None
    ) -> RunSummary:
        spec = RunSpec.model_validate(spec.model_dump())
        game = self._game(connection, spec.game_id)
        source_boards(game)
        assert game.initial_fen is not None
        fingerprint = content_key(game.initial_fen, game.moves)
        if expected_source is not None and fingerprint != expected_source:
            raise AnalysisError("The source game changed during standard analysis preparation.")
        run = AnalysisRun(**spec.model_dump(), game_fingerprint=fingerprint)
        connection.execute(self.runs.insert().values(**run.model_dump()))
        return self._summary(connection, run)

    def _game(self, connection: sa.Connection, game_id: UUID) -> Game:
        game = self.games.read_game(connection, game_id)
        if game is None:
            raise AnalysisError("The source game does not exist.")
        return game

    def _run(self, connection: sa.Connection, run_id: UUID) -> AnalysisRun | None:
        row = (
            connection.execute(sa.select(self.runs).where(self.runs.c.id == run_id))
            .mappings()
            .one_or_none()
        )
        return AnalysisRun.model_validate(dict(row)) if row is not None else None

    def _reference(
        self, connection: sa.Connection, run_id: UUID, identity: UUID, index: int
    ) -> sa.RowMapping:
        row = (
            connection.execute(
                sa.select(self.positions).where(
                    self.positions.c.id == identity,
                    self.positions.c.run_id == run_id,
                    self.positions.c.position_index == index,
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise AnalysisError("Evidence must belong to this run and the expected position.")
        return row

    def _insert_position(self, connection: sa.Connection, position: PositionEvidence) -> None:
        values = position.model_dump(exclude={"lines"})
        if position.reuse_origin is not None:
            values["reuse_origin"] = position.reuse_origin.model_dump(mode="json")
        for name in ("search_protocol", "reuse_lookup_us", "reuse_origin"):
            if name not in self.positions.c and values[name] is None:
                del values[name]
        connection.execute(self.positions.insert().values(**values))
        if position.lines:
            connection.execute(
                self.lines.insert(),
                [{"position_id": position.id, **line.model_dump()} for line in position.lines],
            )

    def _check_changes(
        self,
        connection: sa.Connection,
        move: MoveEvidence,
        before: sa.RowMapping,
        after: sa.RowMapping,
    ) -> None:
        if all(getattr(move, key) is None for key in CHANGES):
            return
        if not comparable(before, after, allow_terminal=True):
            raise AnalysisError("Reported changes require compatible eligible adjacent searches.")
        scores: list[tuple[int | None, float | None]] = []
        for position in (before, after):
            if position["eligibility"] != "eligible":
                raise AnalysisError("Reported changes require eligible adjacent evidence.")
            terminal = position["terminal_outcome"]
            if terminal is not None:
                scores.append((None, 0.5 if terminal == "draw" else float(terminal == "white")))
                continue
            line = (
                connection.execute(
                    sa.select(self.lines).where(
                        self.lines.c.position_id == position["id"], self.lines.c.rank == 1
                    )
                )
                .mappings()
                .one()
            )
            scores.append((line["cp"], (line["wins"] + line["draws"] / 2) / 1000))
        direction = 1 if move.mover == "white" else -1
        for offset, reported, reported_loss in (
            (0, move.cp_change, move.cp_loss),
            (1, move.expected_change, move.expected_loss),
        ):
            if reported is None and reported_loss is None:
                continue
            start, end = scores[0][offset], scores[1][offset]
            if start is None or end is None:
                raise AnalysisError("Reported changes require comparable scores.")
            change = (end - start) * direction
            if (reported is not None and abs(reported - change) > 1e-9) or (
                reported_loss is not None and abs(reported_loss - max(0, -change)) > 1e-9
            ):
                raise AnalysisError("Reported changes disagree with the adjacent evidence.")

    def _check_move(
        self,
        connection: sa.Connection,
        run: AnalysisRun,
        game: Game,
        boards: list[chess.Board],
        move: MoveEvidence,
    ) -> None:
        if move.ply > len(game.moves):
            raise AnalysisError("The source move does not exist.")
        if move.mover != ("white" if boards[move.ply - 1].turn else "black"):
            raise AnalysisError("Mover color must match the legal board.")
        if move.classification_version != run.classification_version:
            raise AnalysisError("The move classification policy differs from the run policy.")
        before = self._reference(connection, run.id, move.before_id, move.ply - 1)
        after = self._reference(connection, run.id, move.after_id, move.ply)
        if before["root_move"] is not None or after["root_move"] is not None:
            raise AnalysisError("Adjacent evidence must be unrestricted.")
        self._check_changes(connection, move, before, after)
        self._check_verification(
            connection,
            run.id,
            move.ply - 1,
            move.verification_reference_id,
            move.verification_id,
            move.verification_status == "verified",
            game.moves[move.ply - 1].uci,
        )

    def _check_verification(
        self,
        connection: sa.Connection,
        run_id: UUID,
        index: int,
        reference_id: UUID | None,
        result_id: UUID | None,
        resolved: bool,
        played: str | None,
    ) -> None:
        reference = (
            self._reference(connection, run_id, reference_id, index)
            if reference_id is not None
            else None
        )
        result = (
            self._reference(connection, run_id, result_id, index) if result_id is not None else None
        )
        if reference is not None and reference["root_move"] is not None:
            raise AnalysisError("The verification reference must be unrestricted.")
        if result is not None and result["root_move"] != played:
            raise AnalysisError("Verification must use the expected root constraint.")
        if not resolved:
            return
        if result is None or result["eligibility"] != "eligible":
            raise AnalysisError("Verification requires eligible result evidence.")
        if played is not None and reference is None:
            raise AnalysisError("Same-root verification requires an unrestricted reference.")
        if reference is not None and (
            reference_id == result_id or not comparable(reference, result)
        ):
            raise AnalysisError("Verification requires independent, compatible eligible searches.")

    def _verify_move(
        self,
        connection: sa.Connection,
        run: AnalysisRun,
        game: Game,
        boards: list[chess.Board],
        verification: MoveVerification,
    ) -> None:
        match = (self.moves.c.run_id == run.id) & (self.moves.c.ply == verification.ply)
        existing = connection.execute(sa.select(self.moves).where(match)).mappings().one_or_none()
        if existing is None or existing["verification_status"] != "pending":
            raise AnalysisError("Only a pending move can receive a verification decision.")
        values = {
            k: v for k, v in existing.items() if k not in {"run_id", "game_id", "before_index"}
        }
        updates = verification.model_dump(exclude={"ply"})
        checked = MoveEvidence.model_validate(values | updates)
        self._check_move(connection, run, game, boards, checked)
        connection.execute(self.moves.update().where(match).values(**updates))

    def _check_critical(
        self, connection: sa.Connection, run_id: UUID, game: Game, candidate: CriticalEvidence
    ) -> None:
        self._reference(connection, run_id, candidate.position_id, candidate.position_index)
        if candidate.supersedes_id is not None:
            previous_flag = connection.scalar(
                sa.select(self.critical.c.flag).where(
                    self.critical.c.id == candidate.supersedes_id,
                    self.critical.c.run_id == run_id,
                    self.critical.c.position_index == candidate.position_index,
                )
            )
            if previous_flag != candidate.flag:
                raise AnalysisError(
                    "A revision must supersede the same candidate flag and position."
                )

        played = None
        if candidate.move_ply is not None:
            if candidate.move_ply > len(game.moves):
                raise AnalysisError("The candidate source move does not exist.")
            played = game.moves[candidate.move_ply - 1].uci
        self._check_verification(
            connection,
            run_id,
            candidate.position_index,
            candidate.verification_reference_id,
            candidate.verification_id,
            candidate.verification_status in {"verified", "rejected"},
            played,
        )

    def _summary(self, connection: sa.Connection, run: AnalysisRun) -> RunSummary:
        moves_total = connection.scalar(
            sa.select(sa.func.count())
            .select_from(self.games.moves)
            .where(self.games.moves.c.game_id == run.game_id)
        )
        assert moves_total is not None
        recorded: set[int] = set()
        eligible: set[int] = set()
        by_id: dict[UUID, sa.RowMapping] = {}
        for row in connection.execute(
            sa.select(self.positions).where(self.positions.c.run_id == run.id)
        ).mappings():
            terminal = row["terminal_outcome"] is not None
            if row["root_move"] is not None or (row["purpose"] != "standard" and not terminal):
                continue
            index = row["position_index"]
            recorded.add(index)
            if row["eligibility"] == "eligible" and (
                terminal
                or (
                    row["configuration"] == run.configuration.model_dump()
                    and all(row[key] == getattr(run.search, key) for key in LIMITS)
                )
            ):
                eligible.add(index)
                by_id[row["id"]] = row

        moves_recorded = moves_eligible = 0
        for row in connection.execute(
            sa.select(self.moves.c.before_id, self.moves.c.after_id).where(
                self.moves.c.run_id == run.id
            )
        ).mappings():
            moves_recorded += 1
            before, after = by_id.get(row["before_id"]), by_id.get(row["after_id"])
            if (
                before is not None
                and after is not None
                and comparable(before, after, allow_terminal=True)
            ):
                moves_eligible += 1
        full = len(eligible) == moves_total + 1 and moves_eligible == moves_total
        coverage = EvidenceCoverage(
            positions_total=moves_total + 1,
            positions_recorded=len(recorded),
            positions_eligible=len(eligible),
            moves_total=moves_total,
            moves_recorded=moves_recorded,
            moves_eligible=moves_eligible,
            eligibility="eligible" if full else "partial" if eligible else "unusable",
            comparable=full and run.status == "completed",
        )
        return RunSummary(**run.model_dump(), coverage=coverage)

    def append(self, run_id: UUID, batch: EvidenceBatch) -> RunSummary:
        """Append related records atomically. Finalized runs are immutable."""
        with write_transaction(self.engine) as connection:
            return self.append_in(connection, run_id, batch)

    def append_in(
        self, connection: sa.Connection, run_id: UUID, batch: EvidenceBatch
    ) -> RunSummary:
        return self._summary(connection, self.apply_in(connection, run_id, batch))

    def apply_in(
        self, connection: sa.Connection, run_id: UUID, batch: EvidenceBatch
    ) -> AnalysisRun:
        batch = EvidenceBatch.model_validate(batch.model_dump())
        if any(record.legacy_claims is not None for record in batch.moves) or any(
            record.legacy_claims is not None for record in batch.critical
        ):
            raise AnalysisError("Legacy claims are reserved for migrated evidence.")
        run = self._run(connection, run_id)
        if run is None or run.status != "incomplete":
            raise AnalysisError("Evidence can only be appended to an incomplete run.")
        game = self._game(connection, run.game_id)
        if game.initial_fen is None or (
            content_key(game.initial_fen, game.moves) != run.game_fingerprint
        ):
            raise AnalysisError("The source game has changed since this run was created.")
        if batch.positions or batch.moves or batch.verifications:
            boards = source_boards(game)
            for draft in batch.positions:
                self._insert_position(connection, position_record(run, game, boards, draft))
            for move in batch.moves:
                self._check_move(connection, run, game, boards, move)
                connection.execute(
                    self.moves.insert().values(run_id=run.id, game_id=game.id, **move.model_dump())
                )
            for verification in batch.verifications:
                self._verify_move(connection, run, game, boards, verification)
        for candidate in batch.critical:
            self._check_critical(connection, run.id, game, candidate)
            connection.execute(
                self.critical.insert().values(run_id=run.id, **candidate.model_dump())
            )
        if batch.lifecycle is not None:
            values = batch.lifecycle.model_dump()
            if run.started_at_ms is not None:
                if batch.lifecycle.started_at_ms not in (None, run.started_at_ms):
                    raise AnalysisError("A recorded start time cannot be changed.")
                values["started_at_ms"] = run.started_at_ms
            run = AnalysisRun.model_validate(run.model_dump() | values)
            connection.execute(self.runs.update().where(self.runs.c.id == run.id).values(**values))
        return run

    def update_lifecycle(self, run_id: UUID, lifecycle: Lifecycle) -> RunSummary:
        return self.append(run_id, EvidenceBatch(lifecycle=lifecycle))

    def _read_positions(
        self, connection: sa.Connection, where: sa.ColumnElement[bool]
    ) -> list[PositionEvidence]:
        selected = sa.select(self.positions).where(where)
        rows = (
            connection.execute(
                selected.order_by(self.positions.c.position_index, self.positions.c.id)
            )
            .mappings()
            .all()
        )
        lookup = selected.with_only_columns(self.positions.c.id)
        lines: dict[UUID, list[SearchLine]] = defaultdict(list)
        for row in connection.execute(
            sa.select(self.lines)
            .where(self.lines.c.position_id.in_(lookup))
            .order_by(self.lines.c.rank)
        ).mappings():
            values = dict(row)
            lines[values.pop("position_id")].append(SearchLine.model_validate(values))
        return [
            PositionEvidence.model_validate(
                dict(row)
                | {
                    "lines": lines[row["id"]],
                    "reuse_origin": (
                        ReuseOrigin.model_validate(row["reuse_origin"], strict=False)
                        if row.get("reuse_origin") is not None
                        else None
                    ),
                }
            )
            for row in rows
        ]

    def position(self, run_id: UUID, position_id: UUID) -> PositionEvidence:
        with self.engine.connect() as connection:
            rows = self._read_positions(
                connection,
                (self.positions.c.run_id == run_id) & (self.positions.c.id == position_id),
            )
            if not rows:
                raise AnalysisError("The checkpoint position does not exist.")
            return rows[0]

    def critical_input(
        self, run_id: UUID, ply: int, candidate_id: UUID
    ) -> tuple[MoveEvidence, CriticalEvidence]:
        with self.engine.connect() as connection:
            move = (
                connection.execute(
                    sa.select(
                        *(
                            c
                            for c in self.moves.c
                            if c.name not in {"run_id", "game_id", "before_index"}
                        )
                    ).where(self.moves.c.run_id == run_id, self.moves.c.ply == ply)
                )
                .mappings()
                .one_or_none()
            )
            candidate = (
                connection.execute(
                    sa.select(*(c for c in self.critical.c if c.name != "run_id")).where(
                        self.critical.c.run_id == run_id,
                        self.critical.c.id == candidate_id,
                        self.critical.c.move_ply == ply,
                        self.critical.c.verification_status == "pending",
                    )
                )
                .mappings()
                .one_or_none()
            )
            if move is None or candidate is None:
                raise AnalysisError(
                    "The critical checkpoint does not identify a pending candidate."
                )
            return MoveEvidence.model_validate(dict(move)), CriticalEvidence.model_validate(
                dict(candidate)
            )

    def _read_run(self, connection: sa.Connection, run: AnalysisRun) -> RunEvidence:
        movements = (
            sa.select(
                *(c for c in self.moves.c if c.name not in {"run_id", "game_id", "before_index"})
            )
            .where(self.moves.c.run_id == run.id)
            .order_by(self.moves.c.ply)
        )
        candidates = (
            sa.select(*(c for c in self.critical.c if c.name != "run_id"))
            .where(self.critical.c.run_id == run.id)
            .order_by(self.critical.c.position_index, self.critical.c.id)
        )
        return RunEvidence(
            run=self._summary(connection, run),
            positions=self._read_positions(connection, self.positions.c.run_id == run.id),
            moves=[
                MoveEvidence.model_validate(dict(row))
                for row in connection.execute(movements).mappings()
            ],
            critical=[
                CriticalEvidence.model_validate(dict(row))
                for row in connection.execute(candidates).mappings()
            ],
        )

    def read(self, run_id: UUID) -> RunEvidence | None:
        with self.engine.begin() as connection:
            run = self._run(connection, run_id)
            return self._read_run(connection, run) if run is not None else None

    def history(self, game_id: UUID) -> list[RunSummary]:
        with self.engine.begin() as connection:
            rows = connection.execute(
                sa.select(self.runs)
                .where(self.runs.c.game_id == game_id)
                .order_by(self.runs.c.created_at_ms.desc(), self.runs.c.id.desc())
            ).mappings()
            return [
                self._summary(connection, AnalysisRun.model_validate(dict(row))) for row in rows
            ]

    def reusable_search(
        self, run: AnalysisRun, board: chess.Board, draft: PositionDraft
    ) -> PositionDraft | None:
        if draft.search_protocol is None:
            raise AnalysisError("Reuse requires an explicit search protocol.")
        identity = search_identity(
            run,
            history_identity(
                board.root().fen(en_passant="fen"), [move.uci() for move in board.move_stack]
            ),
            board.fen(en_passant="fen"),
            draft,
        )
        with self.engine.begin() as connection:
            positions, runs = self.positions.c, self.runs.c
            selected = (
                sa.select(positions.id, runs.game_id)
                .join(self.runs, positions.run_id == runs.id)
                .where(
                    positions.search_identity == identity,
                    positions.eligibility == "eligible",
                    positions.duration_ms.is_not(None),
                    runs.status == "completed",
                    runs.id != run.id,
                )
                .order_by(runs.created_at_ms, positions.id)
                .limit(1)
            )
            source = connection.execute(selected).one_or_none()
            if source is None:
                return None
            (record,) = self._read_positions(connection, positions.id == source.id)
        origin = record.reuse_origin or ReuseOrigin(
            game_id=source.game_id,
            run_id=record.run_id,
            position_id=record.id,
            purpose=record.purpose,
        )
        return PositionDraft.model_validate(
            record.model_dump(include=set(PositionDraft.model_fields))
            | {
                "id": uuid4(),
                "purpose": draft.purpose,
                "reuse_origin": origin,
                "reuse_lookup_us": 0,
            }
        )

    def find_search(self, identity: str) -> list[PositionEvidence]:
        with self.engine.begin() as connection:
            return self._read_positions(connection, self.positions.c.search_identity == identity)

    def delete_game(self, game_id: UUID) -> bool:
        with write_transaction(self.engine) as connection:
            return self.games.remove_game(connection, game_id)

    def _validate_reuse_origin(self, connection: sa.Connection, position: PositionEvidence) -> None:
        origin = position.reuse_origin
        if origin is None:
            return
        run = self._run(connection, origin.run_id)
        if run is None:
            return  # The receiving run owns a complete copy after source deletion.
        cols = self.positions.c
        records = self._read_positions(
            connection, (cols.run_id == run.id) & (cols.id == origin.position_id)
        )
        local_fields = {"id", "run_id", "purpose", "reuse_origin", "reuse_lookup_us"}
        if (
            run.status != "completed"
            or run.game_id != origin.game_id
            or len(records) != 1
            or records[0].purpose != origin.purpose
            or records[0].reuse_origin is not None
            or records[0].model_dump(exclude=local_fields)
            != position.model_dump(exclude=local_fields)
        ):
            raise AnalysisError("Reused evidence disagrees with its recorded origin.")

    def validate_snapshot(self) -> None:
        """Validate chess semantics on a disposable, structurally checked restore candidate."""
        with self.engine.begin() as connection:
            for row in connection.execute(sa.select(self.runs)).mappings():
                run = AnalysisRun.model_validate(dict(row))
                game = self._game(connection, run.game_id)
                if game.initial_fen is None or (
                    content_key(game.initial_fen, game.moves) != run.game_fingerprint
                ):
                    raise AnalysisError("Stored analysis fingerprint disagrees with the source.")
                boards = source_boards(game)
                evidence = self._read_run(connection, run)
                for position in evidence.positions:
                    if position_record(run, game, boards, position) != position:
                        raise AnalysisError(
                            "Stored position identity disagrees with legal evidence."
                        )
                    self._validate_reuse_origin(connection, position)
                for move in evidence.moves:
                    self._check_move(connection, run, game, boards, move)
                parents = {item.id: item.supersedes_id for item in evidence.critical}
                seen: set[UUID] = set()
                for identity in parents:
                    chain: set[UUID] = set()
                    current: UUID | None = identity
                    while current is not None and current not in seen:
                        if current in chain:
                            raise AnalysisError(
                                "Critical candidate revision chain contains a cycle."
                            )
                        chain.add(current)
                        current = parents.get(current)
                    seen.update(chain)
                for candidate in evidence.critical:
                    self._check_critical(connection, run.id, game, candidate)
