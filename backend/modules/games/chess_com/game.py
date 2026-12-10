import hashlib
import json
from datetime import UTC, date, datetime
from uuid import UUID

import chess
from pydantic import JsonValue

from backend.modules.games.chess_com.client import game_identifier, pgn_link_matches, username
from backend.modules.games.chess_com.models import TIME_CLASSES, Filters
from backend.modules.games.models import Color, Game, GameSource
from backend.modules.games.pgn import MAX_FILE_BYTES, game_sections, parse_game

DRAW_CODES = {
    "agreed",
    "repetition",
    "stalemate",
    "insufficient",
    "50move",
    "timevsinsufficient",
    "75move",
    "fivefold",
}
LOSS_CODES = {"checkmated", "timeout", "resigned", "lose", "abandoned", "bughousepartnerlose"}


class InvalidGame(ValueError):
    pass


class UnsupportedGame(InvalidGame):
    pass


def external_id(record: JsonValue) -> str:
    url = record.get("url") if isinstance(record, dict) else None
    if not isinstance(url, str):
        raise InvalidGame("Missing Chess.com game URL.")
    try:
        return game_identifier(url)
    except ValueError as error:
        raise InvalidGame(str(error)) from None


def timestamp(value: JsonValue) -> int | None:
    if type(value) is int and 0 <= value <= 253402300799:
        return value
    return None


def end_time(record: JsonValue) -> int:
    stamp = timestamp(record.get("end_time")) if isinstance(record, dict) else None
    if stamp is None:
        raise InvalidGame("Missing or invalid archive end_time.")
    return stamp


def eligible(record: dict[str, JsonValue], filters: Filters, day: date) -> bool:
    time_class, rated = record.get("time_class"), record.get("rated")
    if time_class is not None and (
        not isinstance(time_class, str) or time_class not in TIME_CLASSES
    ):
        raise InvalidGame("Invalid Chess.com time class.")
    if rated is not None and type(rated) is not bool:
        raise InvalidGame("Invalid Chess.com rated flag.")
    return (
        (filters.since is None or day >= filters.since)
        and (filters.until is None or day <= filters.until)
        and (filters.time_class is None or time_class == filters.time_class)
        and (
            filters.rating == "any"
            or (rated is True if filters.rating == "rated" else rated is False)
        )
    )


def fingerprint(record: dict[str, JsonValue]) -> str:
    fields = (
        "pgn",
        "end_time",
        "start_time",
        "fen",
        "initial_setup",
        "time_class",
        "time_control",
        "rated",
        "rules",
        "eco",
        "uuid",
    )
    evidence = {key: record.get(key) for key in fields}
    for side in ("white", "black"):
        values = record.get(side)
        evidence[side] = (
            {field: values.get(field) for field in ("username", "rating", "result", "uuid")}
            if isinstance(values, dict)
            else values
        )
    return hashlib.sha256(
        json.dumps(evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


def _verify_fen(value: JsonValue, expected: str, label: str) -> bool:
    if value is None:
        return True
    if not isinstance(value, str) or len(value) > 160 or len(value.split()) not in {4, 6}:
        raise InvalidGame(f"Invalid provider {label} FEN.")
    fields = len(value.split())
    try:
        provided = chess.Board(value)
        actual = chess.Board(expected)
    except ValueError:
        raise InvalidGame(f"Invalid provider {label} FEN.") from None
    if not provided.is_valid():
        raise InvalidGame(f"Invalid provider {label} FEN.")
    observed, replayed = provided.fen().split(), actual.fen().split()
    if observed[:4] != replayed[:4] or (
        label == "initial" and observed[:fields] != replayed[:fields]
    ):
        raise InvalidGame(f"Provider {label} FEN disagrees with the PGN.")
    return observed[:fields] == replayed[:fields]


def _player(record: dict[str, JsonValue], side: str) -> tuple[str, str | None]:
    player = record.get(side)
    if not isinstance(player, dict) or not isinstance(name := player.get("username"), str):
        raise InvalidGame(f"Missing Chess.com {side} player.")
    try:
        username(name)
    except ValueError:
        raise InvalidGame(f"Invalid Chess.com {side} username.") from None
    result = player.get("result")
    if result is not None and not isinstance(result, str):
        raise InvalidGame(f"Invalid Chess.com {side} result.")
    return name, result


def _result(white: str | None, black: str | None, pgn: str | None) -> str | None:
    if pgn is None:
        raise InvalidGame("PGN does not report a completed game.")
    for code, win, loss in ((white, "1-0", "0-1"), (black, "0-1", "1-0")):
        if code is None:
            continue
        implied = "1/2-1/2" if code in DRAW_CODES else win if code == "win" else loss
        if code not in DRAW_CODES | LOSS_CODES | {"win"} or implied != pgn:
            raise InvalidGame("Chess.com result codes disagree with the PGN or are unsupported.")
    if pgn == "1/2-1/2":
        return white or black
    return black if pgn == "1-0" else white


def normalize(
    record: dict[str, JsonValue],
    *,
    name: str,
    profile_id: UUID,
    month: str,
    identity: str,
    digest: str,
) -> Game:
    if record.get("rules") != "chess":
        if isinstance(record.get("rules"), str):
            raise UnsupportedGame("Only standard chess is supported.")
        raise InvalidGame("Missing or invalid Chess.com rules.")
    if (time_class := record.get("time_class")) is not None and (
        (time_class == "daily") != identity.startswith("daily:")
    ):
        raise InvalidGame("Chess.com time class disagrees with the game URL.")
    white, white_code = _player(record, "white")
    black, black_code = _player(record, "black")
    if (white.lower() == name) == (black.lower() == name):
        raise InvalidGame("The confirmed account must identify exactly one player.")
    color: Color = "white" if white.lower() == name else "black"
    text = record.get("pgn")
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_FILE_BYTES:
        raise InvalidGame("Missing or oversized Chess.com PGN.")
    if "\x00" in text or not text.strip():
        raise InvalidGame("Invalid Chess.com PGN.")
    sections = game_sections(text.removeprefix("\ufeff"))
    section = next(sections, None)
    if section is None or next(sections, None) is not None:
        raise InvalidGame("Each Chess.com record must contain exactly one PGN game.")
    url = record.get("url")
    assert isinstance(url, str)
    parsed = parse_game(
        section[1],
        section[2],
        source=GameSource(
            provider="chess_com",
            external_id=identity,
            source_url=url,
            source_account=name,
            original_pgn=text,
            source_metadata={"provider": record, "fingerprint": digest, "archive_month": month},
        ),
    )
    metadata = parsed.metadata
    assert metadata.initial_fen is not None
    source_data = parsed.source.source_metadata or {}
    tags = source_data.get("tags")
    if isinstance(tags, dict) and isinstance(link := tags.get("Link"), str):
        try:
            if not pgn_link_matches(link, identity, record.get("uuid")):
                raise InvalidGame("Chess.com URL disagrees with the PGN Link tag.")
        except ValueError:
            raise InvalidGame("Invalid or contradictory Chess.com PGN Link tag.") from None
    for provider_name, pgn_name in ((white, metadata.white_name), (black, metadata.black_name)):
        if pgn_name is not None and provider_name.casefold() != pgn_name.casefold():
            raise InvalidGame("Chess.com players disagree with the PGN.")
    _verify_fen(record.get("initial_setup"), metadata.initial_fen, "initial")
    final = parsed.moves[-1].fen_after if parsed.moves else metadata.initial_fen
    assert final is not None
    final_counters_agree = _verify_fen(record.get("fen"), final, "final")
    termination = _result(white_code, black_code, metadata.result)
    ended = end_time(record) * 1000
    provider_start = timestamp(record.get("start_time"))
    start = provider_start * 1000 if provider_start is not None else metadata.started_at_ms
    if record.get("start_time") is not None and provider_start is None:
        raise InvalidGame("Invalid Chess.com start_time.")
    if start is not None and start > ended:
        raise InvalidGame("Chess.com start time comes after game end.")
    warnings = list(parsed.warnings)
    if not final_counters_agree:
        warnings.append("Chess.com final FEN move counters differ from the PGN replay.")
    if provider_start is not None and metadata.started_at_ms not in {None, start}:
        warnings.append("Chess.com provider start time differs from the PGN UTC tags.")
    provider_control = record.get("time_control")
    if provider_control is not None and (
        not isinstance(provider_control, str) or not provider_control.strip()
    ):
        raise InvalidGame("Invalid Chess.com time_control.")
    time_control = provider_control if isinstance(provider_control, str) else metadata.time_control
    base, increment = metadata.initial_clock_ms, metadata.increment_ms
    if isinstance(provider_control, str) and metadata.time_control != provider_control:
        if metadata.time_control is not None:
            warnings.append("Chess.com provider time control differs from the PGN.")
        base = increment = None
        parts = provider_control.split("+")
        if len(parts) in {1, 2} and all(
            part.isascii() and part.isdecimal() and len(part) <= 8 for part in parts
        ):
            base = int(parts[0]) * 1000
            increment = int(parts[1]) * 1000 if len(parts) == 2 else None
    values = metadata.model_dump() | {
        "white_name": white,
        "black_name": black,
        "rated": record.get("rated"),
        "time_class": record.get("time_class"),
        "started_at_ms": start,
        "ended_at_ms": ended,
        "time_control": time_control,
        "initial_clock_ms": base,
        "increment_ms": increment,
        "termination": metadata.termination or termination,
        "played_on": metadata.played_on
        or (datetime.fromtimestamp(start / 1000, UTC).date() if start is not None else None),
    }
    source = parsed.source.model_copy(
        update={"source_metadata": {**source_data, "warnings": warnings}}
    )
    return Game(
        profile_id=profile_id, user_color=color, primary_source=source, moves=parsed.moves, **values
    )
