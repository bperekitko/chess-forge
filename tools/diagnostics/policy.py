"""Measure experimental analysis policies against independent same-root searches."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from time import monotonic
from typing import Any, Literal, TextIO
from uuid import uuid4

import chess
import chess.engine
import chess.pgn

from backend.modules.analysis.critical import CriticalExecutor, candidate_record
from backend.modules.analysis.critical_policy import (
    Candidate,
    Comparison,
    compare_pair,
    screen,
    select,
)
from backend.modules.analysis.critical_state import (
    GAME_MS,
    SEARCH_MS,
    CriticalCheckpoint,
    SearchKind,
)
from backend.modules.analysis.models import EngineConfiguration, MoveEvidence, PositionDraft
from backend.modules.analysis.standard import compare, scored_line
from backend.modules.engines.analysis import SearchProtocol, line_from_info, scored_messages
from backend.modules.games.models import Color, Game, GameSource, Move
from tools.diagnostics.resources import CORPUS, TrialThermal, baseline, boards_for

TURBO = Path("/sys/devices/system/cpu/intel_pstate/no_turbo")
OPTIONS: dict[str, str | int | bool | None] = {"Threads": 3, "Hash": 128, "UCI_ShowWDL": True}
CONFIGURATION = EngineConfiguration(threads=3, hash_mib=128, options=OPTIONS)
GAMES = {
    "development": ("rCVPNf48", "S2oKaByq", "83C3NBAR"),
    "holdout": ("PyrstHVP", "fFtQuNNs", "yqGGPxoj"),
}
REFERENCE_DEPTH = 26
REFERENCE_MS = 12_000
JsonRow = dict[str, Any]
FLAGS = ("significant_mistake", "missed_opportunity", "mate_transition")


@dataclass(frozen=True)
class Policy:
    name: str
    standard_depth: int = 18
    critical_depth: int = 22
    flexible: bool = False
    value_order: bool = False
    selective: bool = False


BASELINE = Policy("v1")
POLICIES = (
    BASELINE,
    Policy("standard-16", standard_depth=16),
    Policy("critical-20", critical_depth=20),
    Policy("flexible", flexible=True),
    Policy("diagnostic-order", value_order=True),
    Policy("selective-multipv", selective=True),
)


def game_id(row: JsonRow) -> str:
    return str(row["headers"]["Site"]).rsplit("/", 1)[-1]


def cohort_games(corpus: list[JsonRow]) -> dict[str, list[JsonRow]]:
    by_id = {game_id(row): row for row in corpus}
    groups = {name: [by_id[key] for key in ids] for name, ids in GAMES.items()}
    players = {}
    for cohort, rows in groups.items():
        if any(row["cohort"] != cohort for row in rows):
            raise ValueError("Selected game is outside its assigned cohort.")
        players[cohort] = {
            row["headers"][color].casefold() for row in rows for color in ("White", "Black")
        }
    if players["development"] & players["holdout"]:
        raise ValueError("Development and holdout players overlap.")
    return groups


def reference_indices(row: JsonRow) -> list[int]:
    last = len(row["moves"]) - 1
    return sorted({row["ply"], *(last * step // 6 for step in range(7))})


def make_game(row: JsonRow, boards: list[chess.Board], user_color: Color) -> Game:
    return Game(
        profile_id=uuid4(),
        user_color=user_color,
        initial_fen=boards[0].fen(),
        result=row["headers"]["Result"],
        primary_source=GameSource(
            provider="pgn", original_pgn=str(chess.pgn.Game.from_board(boards[-1]))
        ),
        moves=tuple(
            Move(ply=index + 1, uci=uci, san=boards[index].san(chess.Move.from_uci(uci)))
            for index, uci in enumerate(row["moves"])
        ),
    )


def emit(output: TextIO, row: JsonRow) -> None:
    print(json.dumps(row, separators=(",", ":")), file=output, flush=True)


class Search:
    def __init__(self, path: Path, thermal: TrialThermal, output: TextIO) -> None:
        self.path = path
        self.thermal = thermal
        self.output = output

    async def __aenter__(self) -> Search:
        await self.open()
        return self

    async def open(self) -> None:
        self.transport, self.engine = await SearchProtocol.popen(str(self.path.resolve()))
        try:
            await self.engine.initialize()
            if self.engine.id.get("name") != "Stockfish 19":
                raise ValueError("The experiment requires Stockfish 19.")
            await self.engine.configure(OPTIONS)
        except BaseException:
            self.transport.close()
            raise

    async def __aexit__(self, *_error: object) -> None:
        self.transport.close()

    async def find(
        self,
        game: str,
        board: chess.Board,
        index: int,
        depth: int,
        time_ms: int,
        multipv: int,
        forced: str | None,
        purpose: str,
    ) -> PositionDraft:
        self.engine.output_bytes = 0
        if TURBO.read_text().strip() != "1":
            raise RuntimeError("Turbo must remain disabled for every search.")
        fields: JsonRow = dict(
            position_index=index,
            configuration=CONFIGURATION,
            requested_depth=depth,
            time_ms=time_ms,
            multipv=multipv,
            root_move=forced,
            purpose=purpose,
        )
        outcome = board.outcome(claim_draw=False)
        if outcome is not None:
            winner: Literal["draw", "white", "black"] = (
                "draw" if outcome.winner is None else "white" if outcome.winner else "black"
            )
            record = PositionDraft(
                **fields,
                eligibility="eligible",
                terminal_outcome=winner,
                terminal_reason=outcome.termination.name.lower(),
            )
            elapsed_ms = 0
        else:
            if (await self.thermal.sample()).level == "warning":
                await self.thermal.cooldown()
            limit = chess.engine.Limit(depth=depth, time=time_ms / 1000)
            roots = [chess.Move.from_uci(forced)] if forced else None
            critical = purpose.startswith("critical_")

            async def analyse() -> tuple[list[chess.engine.InfoDict], int, str]:
                started = monotonic()
                # Bound submission and stop acknowledgement separately from the UCI movetime.
                try:
                    async with asyncio.timeout(time_ms / 1000 + (0 if critical else 2)):
                        scores = await scored_messages(self.engine, board, limit, multipv, roots)
                except TimeoutError:
                    return [], ceil((monotonic() - started) * 1000), "search_timeout"
                return scores, ceil((monotonic() - started) * 1000), "missing_score"

            scores, elapsed_ms, empty_reason = await self.thermal.guard(analyse)
            if empty_reason == "search_timeout":
                self.transport.close()
                await self.open()
            raw = [line_from_info(rank, info) for rank, info in enumerate(scores, 1)]
            lines = [scored_line(board, item, depth, rank=item.multipv) for item in raw]
            issue = next((reason for _, reason in lines if reason), None)
            pvs = [line.pv[0] for line, _ in lines if line.pv]
            if not raw:
                issue = empty_reason
            elif critical and elapsed_ms > time_ms:
                issue = "elapsed_limit"
            elif forced and pvs != [forced]:
                issue = "wrong_forced_root"
            elif [item.multipv for item in raw] != list(range(1, multipv + 1)) or (
                len(set(pvs)) != multipv
            ):
                issue = "incomplete_alternative_coverage"
            elif len({item.depth for item in raw}) != 1:
                issue = "mixed_alternative_depths"
            first = raw[0] if raw else None
            record = PositionDraft(
                **fields,
                duration_ms=min(time_ms, elapsed_ms) if critical else elapsed_ms,
                attained_depth=first.depth if first else None,
                nodes=first.nodes if first else None,
                nps=first.nps if first else None,
                lines=[line for line, _ in lines],
                eligibility="incomplete" if issue else "eligible",
                incomplete_reason=issue,
            )
        emit(
            self.output,
            dict(
                type="search",
                game=game,
                fen=board.fen(en_passant="fen"),
                elapsed_ms=elapsed_ms,
                evidence=record.model_dump(mode="json"),
            ),
        )
        return record


def prioritized(
    game: Game,
    moves: list[MoveEvidence],
    positions: dict[int, PositionDraft],
    policy: Policy,
) -> tuple[list[Candidate], dict[int, tuple[Candidate, str]]]:
    selected, excluded = select(game, moves, positions)
    if not (policy.flexible or policy.value_order):
        return selected, excluded
    pool = {item.move.ply: item for item in selected}
    pool.update({ply: item for ply, (item, _) in excluded.items()})
    phase_rank: Counter[tuple[Any, ...]] = Counter()

    def rank(candidate: Candidate) -> tuple[int, ...]:
        move = candidate.move
        user = move.mover != game.user_color
        signals = sum(flag in candidate.flags for flag in FLAGS)
        value = (
            (-signals, -candidate.severity, user)
            if policy.value_order
            else (
                user,
                -candidate.severity,
            )
        )
        key = (candidate.priority, *value)
        tie = (*key, move.phase)
        offset = phase_rank[tie]
        phase_rank[tie] += 1
        return (*key, offset, move.ply)

    selected = []
    excluded = {}
    blocks: Counter[int] = Counter()
    uncertainty: Counter[int] = Counter()
    for item in sorted((pool[ply] for ply in sorted(pool)), key=rank):
        ply = item.move.ply
        block = (ply - 1) // 80
        previous = pool.get(ply - 1)
        if (
            item.uncertain
            and previous in selected
            and previous is not None
            and {"mate_transition", "successful_mate"}.intersection(previous.flags)
            and positions[ply - 2].lines
            and positions[ply - 2].lines[0].pv[:2] == [m.uci for m in game.moves[ply - 2 : ply]]
        ):
            excluded[ply] = item, "grouped_with_preceding_forcing_line"
        elif (
            len(selected) >= 24
            or blocks[block] >= (18 if policy.flexible else 12)
            or (item.uncertain and uncertainty[block] >= 4)
        ):
            excluded[ply] = item, "candidate_budget"
        else:
            selected.append(item)
            blocks[block] += 1
            uncertainty[block] += item.uncertain
    return selected, excluded


def alternative_worthwhile(item: Candidate) -> bool:
    # Keep defense-specific checks and unstable positions carrying a primary diagnostic signal.
    return "defensive_candidate" in item.flags or any(flag in item.flags for flag in FLAGS)


def reference_flags(pair: Comparison, mover: Color) -> list[str]:
    first, last = pair.mate_transition
    return [
        name
        for name, present in zip(
            FLAGS,
            (
                pair.loss >= 200 or (last not in (None, mover) and last != first),
                (pair.best >= 1300 and pair.loss >= 200) or (first == mover and last != first),
                first != last,
            ),
            strict=True,
        )
        if present
    ]


async def run_game(
    row: JsonRow,
    cohort: str,
    color: Color,
    policies: tuple[Policy, ...],
    binary: Path,
    thermal: TrialThermal,
    output: TextIO,
) -> list[JsonRow]:
    identifier = game_id(row)
    boards = list(boards_for(row))
    game = make_game(row, boards, color)
    references = {}
    # Independent process, new game per search, fixed sample chosen before policy decisions.
    async with Search(binary, thermal, output) as reference:
        for index in reference_indices(row):
            played = game.moves[index].uci
            ref, forced = [
                await reference.find(
                    identifier,
                    boards[index],
                    index,
                    REFERENCE_DEPTH,
                    REFERENCE_MS,
                    1,
                    root,
                    purpose,
                )
                for root, purpose in ((None, "audit_reference"), (played, "audit_played"))
            ]
            references[index + 1] = ref, forced

    async with Search(binary, thermal, output) as engine:
        measurements = {}

        async def measured(
            index: int,
            depth: int,
            kind: str,
            multipv: int = 1,
            forced: str | None = None,
        ) -> PositionDraft:
            # Paired experimental arms share identical measured inputs and their recorded costs.
            key = index, depth, kind, multipv, forced
            if key not in measurements:
                measurements[key] = await engine.find(
                    identifier,
                    boards[index],
                    index,
                    depth,
                    SEARCH_MS,
                    multipv,
                    forced,
                    kind,
                )
            return measurements[key]

        results = []
        for policy in policies:
            positions = {
                index: await measured(index, policy.standard_depth, "standard")
                for index in range(len(boards))
            }
            moves = [
                compare(game, board, index + 1, positions[index], positions[index + 1])
                for index, board in enumerate(boards[:-1])
            ]
            selected, excluded = prioritized(game, moves, positions, policy)
            selected_records = [candidate_record(item) for item in selected]
            checkpoint = CriticalCheckpoint(
                standard_position=positions[len(boards) - 1].id,
                candidates=[item.move.ply for item in selected],
                preliminary_ids=[item.id for item in selected_records],
                consumed_ms=0,
            )
            decisions: dict[int, JsonRow] = {
                ply: dict(status="excluded", flags=list(item.flags), reason=reason)
                for ply, (item, reason) in excluded.items()
            }
            search_ids = []
            for item, candidate in zip(selected, selected_records, strict=True):
                move = item.move
                index = move.ply - 1
                board = boards[index]
                played = game.moves[index].uci
                records: dict[SearchKind, PositionDraft] = {}
                while checkpoint.reserved_ms + SEARCH_MS <= GAME_MS:
                    kind = checkpoint.search
                    depth = 24 if kind.startswith("deeper_") else policy.critical_depth
                    count = {"alternatives": 3, "deeper_alternatives": 5}.get(kind, 1)
                    found = await measured(
                        index,
                        depth,
                        f"critical_{kind}",
                        min(count, board.legal_moves.count()),
                        played if kind.endswith("played") else None,
                    )
                    search_ids.append(str(found.id))
                    records[kind] = found
                    checkpoint = checkpoint.for_claim(uuid4()).settle(
                        found.duration_ms or 0, position_id=found.id
                    )
                    decision_checkpoint = checkpoint
                    if policy.selective and not alternative_worthwhile(item):
                        decision_checkpoint = checkpoint.model_copy(
                            update={
                                "multipv3": 4 * ((len(game.moves) + 79) // 80),
                            }
                        )
                    step = CriticalExecutor._decide(
                        decision_checkpoint,
                        candidate,
                        move,
                        board,
                        played,
                        records,
                        found,
                        len(game.moves),
                    )
                    next_checkpoint = CriticalCheckpoint.model_validate(
                        step.checkpoint, strict=False
                    )
                    checkpoint = next_checkpoint.model_copy(
                        update={"multipv3": checkpoint.multipv3}
                    )
                    if step.evidence.critical:
                        decision = step.evidence.critical[0]
                        decisions[move.ply] = dict(
                            status=decision.verification_status,
                            flags=decision.provenance.split(","),
                            reason=decision.reason,
                        )
                        break
                else:
                    decisions[move.ply] = dict(
                        status="unresolved", flags=[], reason="active_search_budget"
                    )
                    checkpoint = checkpoint.model_copy(
                        update={
                            "cursor": checkpoint.cursor + 1,
                            "search": "reference",
                            "evidence": {},
                        }
                    )

            audit: list[JsonRow] = []
            for ply, (ref, forced) in references.items():
                move = moves[ply - 1]
                board = boards[ply - 1]
                played = game.moves[ply - 1].uci
                pair = compare_pair(move, played, ref, forced)
                screened = screen(move, positions[ply - 1], positions[ply], played)
                audit.append(
                    dict(
                        ply=ply,
                        reference=None if pair is None else reference_flags(pair, move.mover),
                        reference_ids=[str(ref.id), str(forced.id)],
                        standard_eligible=move.expected_loss is not None,
                        standard=list(screened.flags) if screened else [],
                        final=decisions.get(
                            ply, dict(status="not_screened", flags=[], reason=None)
                        ),
                    )
                )
            result = dict(
                type="arm",
                cohort=cohort,
                game=identifier,
                policy=policy.name,
                plies=len(game.moves),
                standard_ids=[str(item.id) for item in positions.values()],
                critical_ids=search_ids,
                standard_eligible=sum(
                    item.eligibility == "eligible" for item in positions.values()
                ),
                standard_ms=sum(item.duration_ms or 0 for item in positions.values()),
                critical_ms=checkpoint.consumed_ms,
                decisions=decisions,
                audit=audit,
            )
            emit(output, result)
            results.append(result)
        return results


def confirmed_flags(decision: JsonRow) -> set[str]:
    return set(decision["flags"]) if decision["status"] == "verified" else set()


def nominate(results: list[JsonRow]) -> Policy | None:
    groups = {
        policy.name: [row for row in results if row["policy"] == policy.name] for policy in POLICIES
    }

    def metrics(arms: list[JsonRow]) -> tuple[int, int, int]:
        correct = errors = 0
        for arm in arms:
            for audit in arm["audit"]:
                if audit["reference"] is None:
                    continue
                actual = set(audit["reference"])
                predicted = confirmed_flags(audit["final"]) & set(FLAGS)
                correct += len(actual & predicted)
                errors += len(actual ^ predicted)
        return correct, errors, sum(row["standard_ms"] + row["critical_ms"] for row in arms)

    _, _, baseline_time = metrics(groups[BASELINE.name])
    # Nominate one tested faster arm, preferring reference hits and fewer disagreements.
    faster = [policy for policy in POLICIES[1:] if metrics(groups[policy.name])[2] < baseline_time]
    return min(
        faster,
        key=lambda p: (-metrics(groups[p.name])[0], *metrics(groups[p.name])[1:]),
        default=None,
    )


async def run(args: argparse.Namespace) -> None:
    groups = cohort_games(json.loads(CORPUS.read_text())["games"])
    thermal = TrialThermal()
    with args.output.open("x") as output:
        emit(
            output,
            dict(
                type="manifest",
                executable_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(),
                corpus_sha256=hashlib.sha256(CORPUS.read_bytes()).hexdigest(),
                options=OPTIONS,
                no_turbo=TURBO.read_text().strip(),
                cohorts=GAMES,
                reference_depth=REFERENCE_DEPTH,
                reference_ms=REFERENCE_MS,
                policies=[vars(policy) for policy in POLICIES],
            ),
        )
        development: list[JsonRow] = []
        colors: tuple[Color, ...] = ("white", "black", "white")
        holdout_policies: tuple[Policy, ...] = (BASELINE,)
        for cohort, rows in groups.items():
            arms = POLICIES if cohort == "development" else holdout_policies
            for index, row in enumerate(rows):
                await baseline(TrialThermal())
                results = await run_game(
                    row,
                    cohort,
                    colors[index],
                    arms,
                    args.binary,
                    thermal,
                    output,
                )
                if cohort == "development":
                    development.extend(results)
            if cohort == "development":
                nominated = nominate(development)
                holdout_policies = (BASELINE, nominated) if nominated else (BASELINE,)
                emit(output, dict(type="nomination", policy=nominated.name if nominated else None))
        emit(output, dict(type="completed", peak_c=thermal.peak_c, thermal_samples=thermal.samples))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    asyncio.run(run(parser.parse_args()))
