"""Transactional analysis storage and chess evidence validation."""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Callable
from uuid import UUID

import chess
import sqlalchemy as sa
from anyio import to_thread

from backend.core.restore_gate import RestoreGate
from backend.database.connection import write_transaction
from backend.modules.analysis.models import (
    AnalysisRun,
    CriticalEvidence,
    EvidenceBatch,
    Lifecycle,
    MoveEvidence,
    MoveVerification,
    PositionDraft,
    PositionEvidence,
    RunEvidence,
    RunSpec,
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


def position_record(
    run: AnalysisRun, game: Game, boards: list[chess.Board], draft: PositionDraft
) -> PositionEvidence:
    index = draft.position_index
    if index >= len(boards):
        raise AnalysisError("Position index is outside the source main line.")
    board = boards[index]
    fen = board.fen(en_passant="fen")
    history = canonical_digest(
        [
            "standard-history-v1",
            boards[0].fen(en_passant="fen"),
            [m.uci for m in game.moves[:index]],
        ]
    )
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
            if line.pv[0] in first_moves:
                raise AnalysisError("MultiPV lines must have distinct root moves.")
            first_moves.add(line.pv[0])
        for uci in line.pv:
            if uci == "0000":
                raise AnalysisError("A PV cannot contain a null move.")
            variation.push_uci(uci)
    identity = canonical_digest(
        {
            "identity": "analysis-search-v1",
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
            "purpose": draft.purpose,
            "root_move": draft.root_move,
            "policies": [
                run.methodology_version,
                run.evaluation_version,
                run.classification_version,
            ],
            "terminal": [draft.terminal_outcome, draft.terminal_reason],
        }
    )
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
                autoload_with=self.engine,
                resolve_fks=False,
            )

        self.runs = table("analysis_run", "id", "game_id")
        self.positions = table("analysis_position", "id", "run_id")
        self.lines = table("analysis_line", "position_id")
        self.moves = table(
            "analysis_move", "run_id", "game_id", "before_id", "after_id", "verification_id"
        )
        self.critical = table(
            "analysis_critical", "id", "run_id", "position_id", "verification_id", "supersedes_id"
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

    def create_run(self, spec: RunSpec) -> AnalysisRun:
        spec = RunSpec.model_validate(spec.model_dump())
        with write_transaction(self.engine) as connection:
            game = self._game(connection, spec.game_id)
            source_boards(game)
            assert game.initial_fen is not None
            run = AnalysisRun(
                **spec.model_dump(), game_fingerprint=content_key(game.initial_fen, game.moves)
            )
            connection.execute(self.runs.insert().values(**run.model_dump()))
            return run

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
        connection.execute(self.positions.insert().values(**position.model_dump(exclude={"lines"})))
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
        if all(
            v is None
            for v in (move.cp_change, move.cp_loss, move.expected_change, move.expected_loss)
        ):
            return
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
        if move.verification_id is not None:
            verification = self._reference(connection, run.id, move.verification_id, move.ply - 1)
            if verification["root_move"] != game.moves[move.ply - 1].uci:
                raise AnalysisError("Same-root verification must force the source move.")
            if move.verification_status == "verified" and verification["eligibility"] != "eligible":
                raise AnalysisError("Verified moves require eligible verification evidence.")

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
        self, connection: sa.Connection, run_id: UUID, candidate: CriticalEvidence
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

        if candidate.verification_id is not None:
            verification = self._reference(
                connection, run_id, candidate.verification_id, candidate.position_index
            )
            if (
                candidate.verification_status in {"verified", "rejected"}
                and verification["eligibility"] != "eligible"
            ):
                raise AnalysisError("A resolved candidate requires eligible verification evidence.")

    def _check_completion(self, connection: sa.Connection, run: AnalysisRun, game: Game) -> None:
        if run.status != "completed":
            return
        count = connection.scalar(
            sa.select(sa.func.count()).select_from(self.moves).where(self.moves.c.run_id == run.id)
        )
        initial = connection.scalar(
            sa.select(self.positions.c.id)
            .where(self.positions.c.run_id == run.id, self.positions.c.position_index == 0)
            .limit(1)
        )
        if count != len(game.moves) or initial is None:
            raise AnalysisError("Completed runs require evidence covering the source main line.")

    def append(self, run_id: UUID, batch: EvidenceBatch) -> AnalysisRun:
        """Append related records atomically. Finalized runs are immutable."""
        batch = EvidenceBatch.model_validate(batch.model_dump())
        with write_transaction(self.engine) as connection:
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
                        self.moves.insert().values(
                            run_id=run.id, game_id=game.id, **move.model_dump()
                        )
                    )
                for verification in batch.verifications:
                    self._verify_move(connection, run, game, boards, verification)
            for candidate in batch.critical:
                self._check_critical(connection, run.id, candidate)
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
                self._check_completion(connection, run, game)
                connection.execute(
                    self.runs.update().where(self.runs.c.id == run.id).values(**values)
                )
            return run

    def update_lifecycle(self, run_id: UUID, lifecycle: Lifecycle) -> AnalysisRun:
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
            PositionEvidence.model_validate(dict(row) | {"lines": lines[row["id"]]}) for row in rows
        ]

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
            run=run,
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

    def history(self, game_id: UUID) -> list[AnalysisRun]:
        with self.engine.begin() as connection:
            rows = connection.execute(
                sa.select(self.runs)
                .where(self.runs.c.game_id == game_id)
                .order_by(self.runs.c.created_at_ms.desc(), self.runs.c.id.desc())
            ).mappings()
            return [AnalysisRun.model_validate(dict(row)) for row in rows]

    def find_search(self, identity: str) -> list[PositionEvidence]:
        with self.engine.begin() as connection:
            return self._read_positions(connection, self.positions.c.search_identity == identity)

    def delete_game(self, game_id: UUID) -> bool:
        with write_transaction(self.engine) as connection:
            return self.games.remove_game(connection, game_id)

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
                self._check_completion(connection, run, game)
                for position in evidence.positions:
                    if position_record(run, game, boards, position) != position:
                        raise AnalysisError(
                            "Stored position identity disagrees with legal evidence."
                        )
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
                    self._check_critical(connection, run.id, candidate)
