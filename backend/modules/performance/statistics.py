"""Estimators shared by Performance and the empirical validation."""

import math
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any

from backend.modules.games.chess_com.game import DRAW_CODES

MAJOR = frozenset({"mistake", "blunder"})
OPPORTUNITY = 1300
SIGNIFICANT = 200
ADVANTAGE = 1600
DISADVANTAGE = 400
SESSION_MINUTES = 60


def ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def interval_bounds(events: int, known: int, unknown: int) -> list[float | None]:
    return [ratio(events, known + unknown), ratio(events + unknown, known + unknown)]


def concentration(loss_counts: Mapping[int, int], cutoff: int) -> float | None:
    total = sum(value * count for value, count in loss_counts.items())
    if not total:
        return None
    remaining = math.ceil(sum(loss_counts.values()) * cutoff / 100)
    top = 0
    for value, count in sorted(loss_counts.items(), reverse=True):
        included = min(remaining, count)
        top += value * included
        remaining -= included
        if not remaining:
            break
    return top / total


def trigger(
    moves: list[dict[str, Any]], predicate: Callable[[int], bool]
) -> tuple[str, int | None]:
    for move in moves:
        if move["before"] is None:
            return "unknown", None
        if predicate(move["before"][0]):
            return "triggered", move["ply"]
    return ("no", None) if moves else ("unknown", None)


def recovery(
    trace: dict[int, list[Any]], anchor: int, final_ply: int, player_plies: Collection[int]
) -> tuple[str, int | None, str | None, bool, int | None]:
    gap = False
    for index in range(anchor, final_ply + 1):
        after = trace.get(index)
        if after is None:
            gap = True
        elif after[0] >= 1000:
            previous = trace.get(index - 1)
            change = None if previous is None else after[0] - previous[0]
            return (
                "recovered",
                index,
                "player" if index in player_plies else "opponent",
                gap,
                change,
            )
    return ("unknown" if gap else "no"), None, None, gap, None


def source_score(game: Mapping[str, Any]) -> float | None:
    if game["provider_status"] in ("aborted", "noStart") or not game["color"]:
        return None
    result = game["result"]
    if result == "1/2-1/2":
        return 0.5
    if result in ("1-0", "0-1"):
        return float((result == "1-0") == (game["color"] == "white"))
    return None


def termination(game: Mapping[str, Any]) -> str:
    description = (game["termination"] or "").lower()
    status = game["provider_status"]
    provider_results = set((game.get("provider_results") or {}).values())
    if (
        bool({"timeout", "timevsinsufficient"} & provider_results)
        or "time forfeit" in description
        or "on time" in description
        or status in ("outoftime", "timeout")
    ):
        return "time"
    if "abandoned" in provider_results or "abandoned" in description or status == "cheat":
        return "administrative"
    if any(word in description for word in ("checkmate", "resignation", "drawn", "poddanie")):
        return "other"
    if status in ("resign", "mate", "draw", "stalemate", "insufficientMaterialClaim"):
        return "other"
    return "unknown"


def time_forfeit(game: Mapping[str, Any], ending: str) -> tuple[bool | None, str | None]:
    """Return whether the player forfeited and the corroborated forfeiting side."""
    if ending == "unknown":
        return None, None
    if ending != "time":
        return False, None
    result = game["result"]
    provider = game.get("provider")
    codes = game.get("provider_results") or {}
    winner = game.get("provider_winner")
    status = game.get("provider_status")
    if result == "1/2-1/2":
        if provider == "chess_com" and (
            "timevsinsufficient" in codes.values()
            and all(code is None or code in DRAW_CODES for code in codes.values())
        ):
            return False, None
        if provider == "lichess" and status == "outoftime" and winner is None:
            return False, None
        return None, None
    if result not in ("1-0", "0-1"):
        return None, None
    expected_winner = "white" if result == "1-0" else "black"
    loser = "black" if expected_winner == "white" else "white"
    confirmed = (
        provider == "chess_com"
        and codes.get(loser) == "timeout"
        and codes.get(expected_winner) == "win"
    ) or (
        provider == "lichess" and status in ("outoftime", "timeout") and winner == expected_winner
    )
    return (game["color"] == loser, loser) if confirmed else (None, None)


def percentile(values: Sequence[float], p: float) -> float:
    index = (len(values) - 1) * p
    lo = math.floor(index)
    return values[lo] + (values[math.ceil(index)] - values[lo]) * (index - lo)


def missed_opportunity(
    before: int | None,
    loss: int | None,
    *,
    before_threshold: int = OPPORTUNITY,
    loss_threshold: int = SIGNIFICANT,
) -> tuple[bool, bool | None]:
    qualifies = before is not None and before >= before_threshold
    return qualifies, loss >= loss_threshold if qualifies and loss is not None else None


def verified_opportunity(same_root: Sequence[Any], color: str) -> tuple[bool, bool]:
    reference, played, _, _, mate_before, mate_after = same_root
    forced_win = mate_before == color
    return (
        reference >= OPPORTUNITY or forced_win,
        reference - played >= SIGNIFICANT or (forced_win and mate_after != mate_before),
    )


def session_blocks[T](
    values: Sequence[T], metadata: Callable[[T], Mapping[str, Any]], minutes: int | None
) -> list[list[T]]:
    blocks: list[list[T]] = []
    previous_end = None
    for value in sorted(
        values, key=lambda x: ((game := metadata(x))["date"] or "", game["start"] or 0, game["id"])
    ):
        game = metadata(value)
        start = game["start"]
        if (
            minutes is None
            or previous_end is None
            or start is None
            or not (0 <= start - previous_end <= minutes * 60_000)
        ):
            blocks.append([])
        blocks[-1].append(value)
        previous_end = game["end"]
    return blocks


def bootstrap_interval(values: list[float], replicates: int) -> dict[str, Any]:
    values.sort()
    bounds = (
        [percentile(values, p) for p in (0.025, 0.975)]
        if len(values) >= math.ceil(replicates * 0.95)
        else None
    )
    return {
        "defined": len(values),
        "interval": bounds,
        "degenerate": bounds is not None and bounds[0] == bounds[1],
    }


def group_material(
    exact: Sequence[Sequence[int]],
) -> tuple[tuple[int, int, int, bool], ...]:
    return tuple((q, r, b + n, p > 0) for q, r, b, n, p in exact)
