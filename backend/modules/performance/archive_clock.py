"""Validated Chess.com archive clock parsing and arithmetic."""

import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field

import chess
import chess.pgn

CLOCK_TAG = re.compile(r"\[%clk\b")
CLOCK_VALUE = re.compile(r"\[%clk\s+(\d{1,6}):([0-5]\d):([0-5]\d)(?:\.(\d{1,3}))?\s*\]")
CONTROL = re.compile(r"([0-9]{1,8})(?:\+([0-9]{1,8}))?")
ENDINGS = {
    "agreed": "agreement",
    "checkmated": "checkmate",
    "insufficient": "insufficient",
    "repetition": "repetition",
    "resigned": "resignation",
    "stalemate": "stalemate",
    "timeout": "timeout",
    "abandoned": "abandonment",
    "timevsinsufficient": "timeout_draw",
    "50move": "fifty_move",
}
NORMAL_DRAW = {"agreed", "insufficient", "repetition", "stalemate", "50move"}
REVIEW = {"timeout", "timeout_draw"}


@dataclass(frozen=True)
class Clock:
    ms: int | None
    digits: int | None
    issue: str | None = None
    raw_tags: tuple[str, ...] = field(default=(), compare=False, repr=False)

    @property
    def lexical_step(self) -> int:
        return 10 ** (3 - self.digits) if self.digits is not None else 0


def parse_clock(comment: str) -> Clock:
    tags = list(CLOCK_TAG.finditer(comment))
    if not tags:
        return Clock(None, None, "missing")
    matches = [CLOCK_VALUE.match(comment, tag.start()) for tag in tags]
    raw_tags = tuple(
        match[0] if match else "".join(comment[tag.start() :].partition("]")[:2])
        for tag, match in zip(tags, matches, strict=True)
    )
    if any(match is None for match in matches):
        return Clock(None, None, "malformed", raw_tags)
    if len(matches) != 1:
        return Clock(None, None, "multiple", raw_tags)
    match = matches[0]
    assert match is not None
    hours, minutes, seconds, fraction = match.groups()
    fraction = fraction or ""
    ms = 1000 * (3600 * int(hours) + 60 * int(minutes) + int(seconds))
    return Clock(ms + int(fraction.ljust(3, "0")), len(fraction), raw_tags=raw_tags)


def control_pair(value: object) -> tuple[int, int] | None:
    match = CONTROL.fullmatch(value) if isinstance(value, str) else None
    if match is None or int(match[1]) <= 0:
        return None
    return int(match[1]) * 1000, int(match[2] or 0) * 1000


def ending(raw: dict[str, str | None], result: str | None) -> str:
    states = (raw.get("white"), raw.get("black"))
    if result in {"1-0", "0-1"}:
        winner = int(result == "0-1")
        loser = states[1 - winner]
        if states[winner] == "win" and loser in {"checkmated", "resigned", "timeout", "abandoned"}:
            return ENDINGS[loser]
    if result == "1/2-1/2":
        if states[0] == states[1] and states[0] in NORMAL_DRAW:
            return ENDINGS[states[0]]
        if "timevsinsufficient" in states and set(states) <= {"timeout", "timevsinsufficient"}:
            return "timeout_draw"
    return "unknown"


def debit(previous: Clock, current: Clock, increment: int) -> tuple[int, int, int] | None:
    if previous.ms is None or current.ms is None:
        return None
    nominal = previous.ms + increment - current.ms
    grid = max(previous.lexical_step, current.lexical_step)
    return nominal, nominal - grid, nominal + grid


def eligibility(previous: Clock, current: Clock, increment: int) -> str:
    for name, clock in (("current", current), ("previous", previous)):
        if clock.issue:
            return f"{name}_{clock.issue}"
    bounds = debit(previous, current, increment)
    assert bounds is not None and current.ms is not None and previous.ms is not None
    nominal, lower, upper = bounds
    if previous.ms <= 0 or current.ms <= 0:
        return "zero_clock_endpoint"
    if upper < 0:
        return "negative_beyond_lexical_step"
    if nominal < 0:
        return "negative_near_lexical_step"
    if current.ms < increment:
        return "below_earned_increment"
    if lower <= 0:
        return "near_zero"
    return "eligible"


def read_pgn(
    text: str, *, visit_before: Callable[[chess.Board, bool], None] | None = None
) -> tuple[dict[str, str], str, list[tuple[bool, int, str, Clock]]]:
    stream = io.StringIO(text)
    parsed = chess.pgn.read_game(stream)
    if parsed is None or parsed.errors or stream.read().strip():
        raise ValueError("Invalid or multiple PGN records")
    board = parsed.board()
    moves = []
    promoted = False
    for node in parsed.mainline():
        if node.move not in board.legal_moves:
            raise ValueError("Illegal PGN main-line move")
        moves.append(
            (
                board.turn,
                board.fullmove_number,
                node.move.uci(),
                parse_clock(" ".join(node.comments)),
            )
        )
        if visit_before is not None:
            visit_before(board, promoted)
        promoted |= node.move.promotion is not None
        board.push(node.move)
    return dict(parsed.headers), parsed.board().fen(en_passant="fen"), moves
