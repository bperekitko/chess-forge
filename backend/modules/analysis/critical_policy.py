"""Experimental v1 screening and finite-depth verification decisions."""

from collections import Counter
from dataclasses import dataclass

import chess

from backend.modules.analysis.compatibility import comparable
from backend.modules.analysis.models import Classification, MoveEvidence, PositionDraft, SearchLine
from backend.modules.analysis.standard import expected_units, loss_band
from backend.modules.games.models import Game


@dataclass(frozen=True)
class Candidate:
    move: MoveEvidence
    flags: tuple[str, ...]
    severity: int
    priority: int

    @property
    def uncertain(self) -> bool:
        return self.priority == 3


def mate(record: PositionDraft) -> str | None:
    if record.terminal_reason == "checkmate":
        return record.terminal_outcome
    return record.lines[0].mate_winner if record.lines else None


def mate_signal(before: str | None, after: str | None) -> str:
    return f"mate_{before or 'none'}_to_{after or 'none'}"


def expectation(record: PositionDraft, mover: str) -> int:
    score = expected_units(record)
    return score if mover == "white" else 2000 - score


def screen(
    move: MoveEvidence, before: PositionDraft, after: PositionDraft, played: str
) -> Candidate | None:
    if before.terminal_outcome is not None:
        return None
    line = before.lines[0] if before.lines else None
    best_played = bool(line and line.pv and line.pv[0] == played)
    if before.eligibility != "eligible" or after.eligibility != "eligible":
        if after.terminal_reason == "checkmate":
            return Candidate(move, ("mate_transition", "ineligible_screening"), 0, 0)
        lines = [record.lines[0] for record in (before, after) if record.lines]
        if len(lines) == 2 and all(item.bound is None for item in lines):
            a, b = lines
            if a.mate_winner != b.mate_winner or (
                a.cp is not None
                and b.cp is not None
                and (a.cp - b.cp) * (1 if move.mover == "white" else -1) >= 100
            ):
                return Candidate(move, ("unstable", "ineligible_screening"), 0, 3)
        return None

    start, end = (expectation(record, move.mover) for record in (before, after))
    loss = max(0, start - end)
    first, last = mate(before), mate(after)
    flags: list[str] = []
    if first != last:
        flags.extend(("mate_transition", mate_signal(first, last)))
    elif first == move.mover and best_played:
        flags.append("successful_mate")
    if loss >= 200 or (last is not None and last != move.mover and last != first):
        flags.append("significant_mistake")
    if (start >= 1300 and loss >= 200) or (first == move.mover and last != first):
        flags.append("missed_opportunity")
    if start >= 1600 and end < 1400:
        flags.append("lost_advantage")
    if start <= 1000 and (loss >= 200 or (start > 100 and best_played and loss < 40)):
        flags.append("defensive_candidate")
    if flags:
        priority = 0 if "mate_transition" in flags else 1 if loss >= 200 else 2
        return Candidate(move, tuple(flags), loss, priority)
    if (best_played and abs(start - end) >= 100) or (
        not best_played and (abs(start - end) >= 100 or (move.cp_loss or 0) >= 100)
    ):
        return Candidate(move, ("unstable",), abs(start - end), 3)
    return None


def forcing_line(board: chess.Board, line: SearchLine) -> bool:
    if len(line.pv) < 2:
        return False
    replay = board.copy(stack=False)
    for uci in line.pv[:2]:
        move = replay.parse_uci(uci)
        if not (move.promotion or replay.is_capture(move) or replay.gives_check(move)):
            return False
        replay.push(move)
    return True


def select(
    game: Game, moves: list[MoveEvidence], positions: dict[int, PositionDraft]
) -> tuple[list[Candidate], dict[int, tuple[Candidate, str]]]:
    candidates = []
    for move in moves:
        ply = move.ply
        candidate = screen(move, positions[ply - 1], positions[ply], game.moves[ply - 1].uci)
        if candidate is not None:
            candidates.append(candidate)
    excluded: dict[int, tuple[Candidate, str]] = {}
    by_ply = {candidate.move.ply: candidate for candidate in candidates}
    selected: list[Candidate] = []
    per_block: dict[int, int] = {}
    uncertain: dict[int, int] = {}
    phase_rank: Counter[tuple[int, bool, int, str | None]] = Counter()
    ranked = []
    for candidate in sorted(by_ply.values(), key=lambda item: item.move.ply):
        rank = (
            candidate.priority,
            candidate.move.mover != game.user_color,
            -candidate.severity,
        )
        key = (*rank, candidate.move.phase)
        ranked.append(((*rank, phase_rank[key], candidate.move.ply), candidate))
        phase_rank[key] += 1
    for _, candidate in sorted(
        ranked,
        key=lambda pair: pair[0],
    ):
        ply = candidate.move.ply
        block = (ply - 1) // 80
        previous = by_ply.get(ply - 1)
        if (
            candidate.uncertain
            and previous is not None
            and previous in selected
            and any(flag in previous.flags for flag in ("mate_transition", "successful_mate"))
        ):
            lines = positions[ply - 2].lines
            if lines and lines[0].pv[:2] == [m.uci for m in game.moves[ply - 2 : ply]]:
                excluded[ply] = (candidate, "grouped_with_preceding_forcing_line")
                continue
        if (
            len(selected) >= 24
            or per_block.get(block, 0) >= 12
            or (candidate.uncertain and uncertain.get(block, 0) >= 4)
        ):
            excluded[ply] = (candidate, "candidate_budget")
            continue
        selected.append(candidate)
        per_block[block] = per_block.get(block, 0) + 1
        uncertain[block] = uncertain.get(block, 0) + candidate.uncertain
    return selected, excluded


@dataclass(frozen=True)
class Comparison:
    loss: int
    best: int
    mate_transition: tuple[str | None, str | None]
    label: Classification
    unstable: bool


def compare_pair(
    move: MoveEvidence, played: str, reference: PositionDraft, forced: PositionDraft
) -> Comparison | None:
    if (
        reference.position_index != move.ply - 1
        or forced.position_index != reference.position_index
        or reference.root_move is not None
        or forced.root_move != played
        or not comparable(reference.model_dump(), forced.model_dump())
    ):
        return None
    best, actual = (expectation(record, move.mover) for record in (reference, forced))
    first, last = mate(reference), mate(forced)
    delta = best - actual
    transition = first, last
    loss = max(0, delta)
    best_played = reference.lines[0].pv[0] == played
    rank = loss_band(loss)
    label: Classification = rank or ("best" if best_played else "equivalent")
    if (first == move.mover and first != last) or (
        last not in (None, move.mover) and last != first
    ):
        label = "blunder"
    return Comparison(
        loss,
        best,
        transition,
        label,
        delta <= -100 or (best_played and (loss >= 100 or first != last)),
    )


def materially_differs(first: Comparison, second: Comparison) -> bool:
    return (
        first.label != second.label
        or abs(first.loss - second.loss) >= 100
        or (first.mate_transition != second.mate_transition)
        or second.unstable
    )


def line_units(line: SearchLine, mover: str) -> int:
    assert line.wins is not None and line.draws is not None
    score = 2 * line.wins + line.draws
    return score if mover == "white" else 2000 - score


def alternative_flags(record: PositionDraft, board: chess.Board, mover: str) -> tuple[str, ...]:
    if record.eligibility != "eligible" or len(record.lines) < 2:
        return ()
    values = [line_units(line, mover) for line in record.lines]
    best = values[0]
    if any(value > best for value in values[1:]):
        return ()
    flags = []
    gap = best - max(values[1:])
    if gap <= 60:
        flags.append("competitive_alternatives")
    if gap >= 200 and forcing_line(board, record.lines[0]):
        flags.append("forcing_line_with_gap")
    if gap > 100:
        flags.append("one_defense_among_searched_moves")
        if len(values) == board.legal_moves.count():
            flags.append("full_legal_root_coverage")
    return tuple(flags)
