import hashlib
import json
import re
from datetime import UTC, datetime
from uuid import UUID

import chess
from pydantic import JsonValue, ValidationError

from backend.modules.games.lichess.client import Line, Player, game_urls, timestamp
from backend.modules.games.lichess.models import SOURCE_ID, SPEEDS, Filters
from backend.modules.games.models import Color, Game, GameSource, Move
from backend.modules.games.online_reconcile import Observation
from backend.modules.games.pgn import PGNError, game_sections, parse_game

INCOMPLETE = {"created", "started", "aborted", "noStart"}
DRAWS = {"draw", "stalemate", "insufficientMaterialClaim"}
DECISIVE = {"mate", "resign", "timeout", "cheat"}
FINISHED = DRAWS | DECISIVE | {"outoftime", "unknownFinish"}
PGN_TERMINATION = {
    "mate": "Normal",
    "resign": "Normal",
    "stalemate": "Normal",
    "draw": "Normal",
    "timeout": "Time forfeit",
    "outoftime": "Time forfeit",
    "cheat": "Rules infraction",
    "insufficientMaterialClaim": "Insufficient material",
    "unknownFinish": "Unknown",
}
FINGERPRINT_FIELDS = (
    "createdAt",
    "lastMoveAt",
    "variant",
    "speed",
    "rated",
    "status",
    "winner",
    "initialFen",
    "lastFen",
    "lastMove",
    "clock",
    "clocks",
    "daysPerTurn",
    "moves",
    "opening",
    "pgn",
)


class InvalidGame(ValueError):
    pass


class UnsupportedGame(InvalidGame):
    pass


def _object(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


def _text(value: JsonValue) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    value.encode("utf-8")  # JSON escapes can contain lone surrogates that SQLite cannot store.
    return value


def _integer(value: JsonValue, maximum: int) -> int | None:
    return value if type(value) is int and 0 <= value <= maximum else None


def _digest(raw: dict[str, JsonValue], player: Player) -> str:
    fields = {key: raw.get(key) for key in FINGERPRINT_FIELDS}
    fields["confirmed_player"] = [player.id, player.created_at_ms]
    for side in ("white", "black"):
        values = _object(_object(raw.get("players")).get(side))
        user = _object(values.get("user"))
        fields[side] = {"id": user.get("id"), "rating": values.get("rating")}
    data = json.dumps(fields, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def _merge[T](provider: T | None, pgn: T | None, field: str) -> T | None:
    if provider is not None and pgn is not None and provider != pgn:
        raise InvalidGame(f"Lichess {field} disagrees with PGN.")
    return provider if provider is not None else pgn


def _check_fen(value: JsonValue, expected: str, *, initial: bool = False) -> None:
    if value is None:
        return
    if not isinstance(value, str) or len(value) > 160 or len(value.split()) not in {4, 6}:
        raise InvalidGame("Invalid Lichess FEN.")
    try:
        board, replay = chess.Board(value), chess.Board(expected)
    except ValueError:
        raise InvalidGame("Invalid Lichess FEN.") from None
    size = len(value.split()) if initial else 4
    if not board.is_valid() or board.fen().split()[:size] != replay.fen().split()[:size]:
        raise InvalidGame("Lichess FEN disagrees with the legal PGN replay.")


def _with_clocks(
    moves: tuple[Move, ...], value: JsonValue, *, black_start: bool, warnings: list[str]
) -> tuple[Move, ...]:
    if not moves:
        return moves
    pgn_clocks = [move.clock_remaining_ms for move in moves]
    precise: list[int | None] = [None] * len(moves)
    if value is not None:
        if isinstance(value, list) and len(value) <= len(moves) + 1:
            for index, raw in enumerate(value[: len(moves)]):
                clock = _integer(raw, 2**31 - 1)
                if clock is not None:
                    precise[index] = clock * 10
                elif raw is not None:
                    warnings.append(f"Invalid NDJSON clock observation at ply {index + 1}.")
        else:
            warnings.append("Lichess clock array could not be aligned.")

    def agrees(ndjson: int, pgn: int) -> bool:
        return pgn in {ndjson, (ndjson + 500) // 1000 * 1000}

    layouts = [pgn_clocks]
    if black_start and pgn_clocks[0] is None:
        # Lichess PGN can render Black-start clock tags one ply later. Matching
        # observations can identify the layout even if other readings conflict.
        layouts.append([*pgn_clocks[1:], None])
        supported = [
            layout
            for layout in layouts
            if any(
                ndjson is not None and pgn is not None and agrees(ndjson, pgn)
                for ndjson, pgn in zip(precise, layout, strict=True)
            )
        ]
        if len(supported) == 1:
            layouts = supported

    result = []
    for index, (move, ndjson) in enumerate(zip(moves, precise, strict=True)):
        pgn_values = {layout[index] for layout in layouts}
        if ndjson is not None:
            conflicts = [pgn for pgn in pgn_values if pgn is not None and not agrees(ndjson, pgn)]
            clock = None if conflicts else ndjson
            if conflicts:
                reason = (
                    "disagree"
                    if len(pgn_values) == 1
                    else "could disagree under uncertain alignment"
                )
                warnings.append(f"Lichess NDJSON and PGN clocks {reason} at ply {move.ply}.")
        elif len(pgn_values) == 1:
            clock = layouts[0][index]
        else:
            clock = None
            warnings.append(f"Black-start PGN clock alignment is uncertain at ply {move.ply}.")
        result.append(move.model_copy(update={"clock_remaining_ms": clock}))
    return tuple(result)


def _result(raw: dict[str, JsonValue], status: str, board: chess.Board) -> str | None:
    winner = raw.get("winner")
    if winner is not None and (not isinstance(winner, str) or winner not in {"white", "black"}):
        raise InvalidGame("Invalid Lichess winner.")
    if status in DRAWS and winner is not None:
        raise InvalidGame("A drawn Lichess game cannot have a winner.")
    if status in DECISIVE and winner is None:
        raise InvalidGame("A decisive Lichess game is missing its winner.")
    if (status == "mate" and not board.is_checkmate()) or (
        status == "stalemate" and not board.is_stalemate()
    ):
        raise InvalidGame("Lichess termination status disagrees with the final position.")
    if winner == "white":
        return "1-0"
    if winner == "black":
        return "0-1"
    return None if status == "unknownFinish" else "1/2-1/2"


def _player_fields(
    raw: dict[str, JsonValue], side: str
) -> tuple[str | None, str | None, int | None]:
    fields = _object(_object(raw.get("players")).get(side))
    user = _object(fields.get("user"))
    rating = _integer(fields.get("rating"), 999_999)
    if rating is None and fields.get("rating") is not None:
        raise InvalidGame("Invalid Lichess player rating.")
    return _text(user.get("id")), _text(user.get("name")), rating


def normalize(
    raw: dict[str, JsonValue],
    *,
    profile: UUID,
    player: Player,
    identity: str,
    stamp: int,
    digest: str,
) -> Game:
    status = _text(raw.get("status"))
    if status in INCOMPLETE:
        raise UnsupportedGame("Lichess game did not finish.")
    if status is None or status not in FINISHED:
        raise InvalidGame("Unknown or invalid Lichess game status.")
    last_time = timestamp(raw.get("lastMoveAt"))
    if (last_time is None and raw.get("lastMoveAt") is not None) or (
        last_time is not None and last_time < stamp
    ):
        raise InvalidGame("Invalid Lichess lastMoveAt.")
    white_id, white_name, white_rating = _player_fields(raw, "white")
    black_id, black_name, black_rating = _player_fields(raw, "black")
    if (white_id == player.id) == (black_id == player.id):
        raise InvalidGame("The confirmed Lichess ID must identify exactly one player.")
    color: Color = "white" if white_id == player.id else "black"

    pgn = _text(raw.get("pgn"))
    if pgn is None:
        raise InvalidGame("Lichess did not include a PGN.")
    sections = iter(game_sections(pgn))
    section = next(sections, None)
    if section is None or next(sections, None) is not None:
        raise InvalidGame("Expected exactly one Lichess PGN game.")
    _, tokens, oversized = section
    source = GameSource(
        provider="lichess",
        external_id=identity,
        source_url=f"https://lichess.org/game/{identity}",
        source_account=player.username,
        original_pgn=pgn,
        source_metadata={
            "provider": {key: value for key, value in raw.items() if key != "pgn"},
            "fingerprint": digest,
            "player_id": player.id,
            "account_created_at_ms": player.created_at_ms,
        },
    )
    parsed = parse_game(tokens, oversized, source=source)
    meta, moves = parsed.metadata, parsed.moves
    warnings = list(parsed.warnings)
    tags = _object((parsed.source.source_metadata or {}).get("tags"))
    if tags.get("GameId") not in (None, identity):
        raise InvalidGame("Lichess PGN GameId disagrees with the exported game ID.")
    for key in ("Site", "Link"):
        url = _text(tags.get(key))
        if url and re.fullmatch(
            r"https://lichess\.org/(?:game/)?[A-Za-z0-9]{8}(?:/(?:white|black))?", url
        ):
            if url not in game_urls(identity):
                raise InvalidGame("Lichess PGN game URL disagrees with the exported game ID.")
    if not moves or meta.initial_fen is None or meta.result is None:
        raise InvalidGame("Expected a complete game with moves and a known PGN result.")
    if (
        raw.get("variant") == "fromPosition"
        and raw.get("initialFen") is None
        and not tags.get("FEN")
    ):
        raise InvalidGame("The custom position is missing its initial FEN.")

    _check_fen(raw.get("initialFen"), meta.initial_fen, initial=True)
    final_fen = moves[-1].fen_after
    assert final_fen is not None
    _check_fen(raw.get("lastFen"), final_fen)
    _merge(_result(raw, status, chess.Board(final_fen)), meta.result, "result")
    termination = PGN_TERMINATION[status]
    _merge(
        termination.casefold(),
        meta.termination.casefold() if meta.termination else None,
        "termination",
    )
    sans = raw.get("moves")
    if sans is not None and (
        not isinstance(sans, str) or sans.split() != [move.san for move in moves]
    ):
        raise InvalidGame("Lichess SAN disagrees with the legal PGN replay.")
    last = raw.get("lastMove")
    if last is not None:
        before = meta.initial_fen if len(moves) == 1 else moves[-2].fen_after
        try:
            actual = chess.Board(before).parse_uci(last if isinstance(last, str) else "")
        except ValueError:
            raise InvalidGame("Invalid Lichess final UCI move.") from None
        if actual.uci() != moves[-1].uci:
            raise InvalidGame("Lichess final UCI move disagrees with PGN.")

    day = datetime.fromtimestamp(stamp // 1000, UTC).date()
    _merge(day, meta.played_on, "creation date")
    _merge(stamp // 1000 * 1000, meta.started_at_ms, "creation time")
    for name, pgn_name in ((white_name, meta.white_name), (black_name, meta.black_name)):
        _merge(
            name.casefold() if name else None, pgn_name.casefold() if pgn_name else None, "player"
        )
    clock = _object(raw.get("clock"))
    base = _integer(clock.get("initial"), 99_999_999)
    inc = _integer(clock.get("increment"), 99_999_999)
    if (base is None and clock.get("initial") is not None) or (
        inc is None and clock.get("increment") is not None
    ):
        raise InvalidGame("Invalid Lichess time control.")
    opening = _object(raw.get("opening"))
    time_control = f"{base}+{inc}" if base is not None and inc is not None else meta.time_control
    days = _integer(raw.get("daysPerTurn"), 3650)
    if days is None and raw.get("daysPerTurn") is not None:
        raise InvalidGame("Invalid Lichess correspondence time control.")
    if days:
        label = f"{days} day{'s' if days != 1 else ''} per move"
        time_control = _merge(label, time_control, "correspondence time control")
    moves = _with_clocks(
        moves,
        raw.get("clocks"),
        black_start=chess.Board(meta.initial_fen).turn == chess.BLACK,
        warnings=warnings,
    )
    return Game(
        **{
            **meta.model_dump(),
            "white_name": white_name or meta.white_name,
            "black_name": black_name or meta.black_name,
            "white_rating": _merge(white_rating, meta.white_rating, "white rating"),
            "black_rating": _merge(black_rating, meta.black_rating, "black rating"),
            "played_on": day,
            "started_at_ms": stamp,
            "rated": _merge(raw["rated"], meta.rated, "rated flag"),
            "time_class": raw["speed"],
            "time_control": time_control,
            "termination": meta.termination or termination,
            "initial_clock_ms": _merge(
                base * 1000 if base is not None else None, meta.initial_clock_ms, "initial clock"
            ),
            "increment_ms": _merge(
                inc * 1000 if inc is not None else None, meta.increment_ms, "increment"
            ),
            "opening": _merge(_text(opening.get("name")), meta.opening, "opening"),
            "eco": _merge(_text(opening.get("eco")), meta.eco, "ECO"),
        },
        profile_id=profile,
        user_color=color,
        primary_source=parsed.source.model_copy(
            update={
                "source_metadata": {**(parsed.source.source_metadata or {}), "warnings": warnings}
            }
        ),
        moves=moves,
    )


def observe(line: Line, profile: UUID, player: Player, filters: Filters) -> Observation:
    raw = line.data
    if raw is None:
        return Observation(line.ordinal, error=line.error)
    identity = raw.get("id")
    stamp = timestamp(raw.get("createdAt"))
    if not isinstance(identity, str) or re.fullmatch(SOURCE_ID, identity) is None:
        return Observation(line.ordinal, end=stamp, error="Invalid Lichess game ID.")
    digest = _digest(raw, player)
    args = (line.ordinal, identity, stamp, digest)
    try:
        if stamp is None:
            raise InvalidGame("Invalid Lichess game creation timestamp.")
        variant, speed, rated = raw.get("variant"), raw.get("speed"), raw.get("rated")
        if not isinstance(variant, str):
            raise InvalidGame("Missing or invalid Lichess variant.")
        if variant not in {"standard", "fromPosition"}:
            raise UnsupportedGame("Unsupported Lichess chess variant.")
        if not isinstance(speed, str) or speed not in SPEEDS or type(rated) is not bool:
            raise InvalidGame("Invalid Lichess speed or rated flag.")
        if (filters.time_class and filters.time_class != speed) or (
            filters.rating != "any" and rated != (filters.rating == "rated")
        ):
            return Observation(*args, raw=raw)
        game = normalize(
            raw, profile=profile, player=player, identity=identity, stamp=stamp, digest=digest
        )
    except UnsupportedGame as error:
        return Observation(*args, error=str(error), unsupported=True, raw=raw)
    except (InvalidGame, PGNError) as error:
        return Observation(*args, error=str(error), raw=raw)
    except (ValidationError, UnicodeError, OverflowError):
        return Observation(*args, error="Invalid Lichess game metadata.", raw=raw)
    return Observation(*args, game=game, raw=raw)
