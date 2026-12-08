"""Parse bounded, local PGN text without the upstream reader's token recovery."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID, uuid4

import chess

from backend.modules.games.models import GameMetadata, GameSource, Move

MAX_FILE_BYTES = 1024**2
MAX_BATCH_BYTES = 2 * MAX_FILE_BYTES
MAX_FILES = 8
MAX_GAMES = 500
MAX_BATCH_PLIES = 12_000
MAX_BATCH_TOKENS = 120_000
MAX_PLIES = 1_000
MAX_VARIATION_DEPTH = 32
MAX_GAME_TOKENS = 20_000
Encoding = Literal["utf-8", "windows-1252", "iso-8859-1"]

TOKEN = re.compile(
    r"(?P<space>\s+)|(?P<escape>(?:^|(?<=\r))%[^\r\n]*)"
    r"|(?P<comment>\{[^}]*\}|;[^\r\n]*)"
    r'|(?P<tag>\[[ \t]*(?P<name>[A-Za-z0-9_]+)[ \t]+"'
    r'(?P<value>(?:[^"\\\r\n]|\\["\\])*)"[ \t]*\])'
    r"|(?P<result>(?:1/2-1/2|1-0|0-1|\*)(?=$|\s|[{}();\[\]]))"
    r"|(?P<number>[0-9]+\.(?:\.\.)?)|(?P<nag>\$[0-9]+|[!?]{1,2})"
    r"|(?P<open>\()|(?P<close>\))|(?P<move>[^\s{}();\[\]$!?]+)|(?P<invalid>.)",
    re.MULTILINE,
)
BLANK_LINE = re.compile(r"(?:\r\n|\n|\r(?!\n))[ \t]*(?:\r\n|\n|\r(?!\n))")
CLOCK_TAG = re.compile(r"\[%(clk|emt)\b([^\[\]]*)(\]|(?=\[|$))")
CLOCK_VALUE = re.compile(r"(?:(\d{1,6}):)?(\d{1,6}):([0-5]\d)(?:\.(\d{1,3}))?")
RESULTS: dict[str, Literal["1-0", "0-1", "1/2-1/2"] | None] = {
    "1-0": "1-0",
    "0-1": "0-1",
    "1/2-1/2": "1/2-1/2",
    "*": None,
}
SAN = re.compile(
    r"(?:[O0]-[O0](?:-[O0])?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]"
    r"|(?:[a-h]x)?[a-h][1-8](?:=?[QRBN])?)[+#]?"
)


class PGNError(ValueError):
    """The input cannot be represented as a complete standard chess game."""


@dataclass(frozen=True)
class ParsedGame:
    id: UUID
    metadata: GameMetadata
    source: GameSource
    moves: tuple[Move, ...]
    warnings: tuple[str, ...]


def decode_pgn(data: bytes, encoding: Encoding) -> str:
    if data.startswith(b"\xef\xbb\xbf") and encoding != "utf-8":
        raise PGNError("A UTF-8 BOM requires UTF-8 encoding.")
    try:
        text = data.decode("utf-8-sig" if encoding == "utf-8" else encoding, errors="strict")
    except UnicodeError:
        raise PGNError(f"File is invalid in the selected {encoding} encoding.") from None
    if re.search(r"[\x00-\x08\x0c\x0e-\x1f\x7f-\x9f\ufeff]", text):
        raise PGNError("File contains binary data, a misplaced BOM or unsupported control codes.")
    return text


def game_sections(text: str) -> Iterator[tuple[str, list[re.Match[str]], bool]]:
    """Locate tagged games and blank-separated tagless games, retaining source slices."""
    start = end = 0
    tokens: list[re.Match[str]] = []
    tag_names: set[str] = set()
    in_movetext = started_play = terminated = oversized = False
    depth = 0
    for match in TOKEN.finditer(text):
        kind = match.lastgroup
        if kind == "space":
            continue
        separated = BLANK_LINE.search(text, end, match.start()) is not None
        tagged_boundary = kind == "tag" and (
            terminated
            or (in_movetext and (separated or match["name"] == "Event"))
            or (separated and match["name"] in tag_names)
        )
        if tagged_boundary or (
            separated
            and kind in {"number", "move", "result"}
            and (terminated or oversized or (started_play and depth == 0 and match[0] == "1."))
        ):
            yield text[start : match.start()], tokens, oversized
            start = match.start()
            tokens = []
            tag_names.clear()
            in_movetext = started_play = terminated = oversized = False
            depth = 0
        if kind == "tag":
            tag_names.add(match["name"])
        if kind not in {"tag", "comment", "escape"}:
            in_movetext = True
        if kind == "number" or (kind == "move" and len(match[0]) <= 10 and SAN.fullmatch(match[0])):
            started_play = True
        if kind == "open":
            depth += 1
        elif kind == "close":
            depth -= 1
        elif kind == "result" and depth == 0:
            terminated = True
        if len(tokens) < MAX_GAME_TOKENS:
            tokens.append(match)
        else:
            oversized = True
        end = match.end()
    if any(token.lastgroup != "escape" for token in tokens) or oversized:
        yield text[start:], tokens, oversized


def _initial_board(tags: dict[str, str]) -> chess.Board:
    variant = tags.get("Variant", "Standard").strip().casefold()
    if variant not in {"standard", "chess", "normal", "from position"}:
        raise PGNError("Unsupported variant. Only standard chess is supported.")
    fen = tags.get("FEN")
    setup = tags.get("SetUp")
    if setup not in {None, "0", "1"} or (setup == "1" and not fen) or (setup == "0" and fen):
        raise PGNError("SetUp and FEN tags are inconsistent.")
    if variant == "from position" and not fen:
        raise PGNError("A custom starting position requires a FEN tag.")
    if fen is None:
        return chess.Board()
    fields = fen.split()
    if len(fields) != 6 or not all(re.fullmatch(r"[0-9]{1,6}", field) for field in fields[4:]):
        raise PGNError("Expected a complete six-field FEN with valid move counters.")
    if (
        not re.fullmatch(r"[prnbqkPRNBQK1-8/]+", fields[0])
        or not re.fullmatch(r"K?Q?k?q?|-", fields[2])
        or int(fields[5]) == 0
    ):
        raise PGNError("FEN has invalid standard-chess pieces, castling rights or move number.")
    try:
        board = chess.Board(fen)
    except ValueError as error:
        raise PGNError(f"Invalid starting FEN: {error}") from None
    if not board.is_valid():
        raise PGNError("Starting FEN is not a valid standard chess position.")
    return board


def _play(board: chess.Board, token: str) -> tuple[str, str, str]:
    if len(token) > 10 or not SAN.fullmatch(token):
        raise PGNError(f"Invalid SAN token: {token[:60]}.")
    normalized = token.replace("0", "O")
    # Import format tolerates promotion without the equals sign.
    normalized = re.sub(r"(?<=[18])(?=[QRBN][+#]?$)", "=", normalized)
    try:
        move = board.parse_san(normalized)
        san, uci = board.san(move), board.uci(move)
        if board.parse_uci(uci) != move or move not in board.legal_moves:
            raise ValueError
        if normalized not in {san, san.rstrip("+#")}:
            raise ValueError
    except ValueError:
        message = f"Illegal or inconsistent move {token} at move {board.fullmove_number}."
        raise PGNError(message) from None
    board.push(move)
    return san, uci, board.fen(en_passant="fen")


@dataclass
class Clock:
    values: dict[str, int | None] = field(default_factory=dict)

    def read(self, comment: str) -> None:
        for annotation in CLOCK_TAG.finditer(comment):
            tag, raw, closing = annotation.groups()
            match = CLOCK_VALUE.fullmatch(raw.strip()) if closing else None
            value = None
            if match:
                hours, minutes, seconds, fraction = match.groups()
                if hours is None or int(minutes) < 60:
                    value = (
                        int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
                    ) * 1000 + int((fraction or "").ljust(3, "0"))
            self.values[tag] = value if self.values.get(tag, value) == value else None

    def value(self, tag: str, ply: int, warnings: list[str]) -> int | None:
        value = self.values.get(tag)
        if tag in self.values and value is None:
            warnings.append(f"Invalid or conflicting %{tag} annotation at ply {ply}.")
        return value


def _known(value: str | None) -> str | None:
    if value is not None:
        value = value.strip()
        if value and set(value) != {"?"} and value != "-":
            return value
    return None


def _date(value: str | None) -> date | None:
    if value and re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}", value):
        try:
            return date.fromisoformat(value.replace(".", "-"))
        except ValueError:
            pass
    return None


def _metadata(tags: dict[str, str], fen: str, result: str, warnings: list[str]) -> GameMetadata:
    tags = {key: value for key, raw in tags.items() if (value := _known(raw)) is not None}
    utc_day = _date(tags.get("UTCDate"))
    local_day = _date(tags.get("Date"))
    for key, day in (("Date", local_day), ("UTCDate", utc_day)):
        if key in tags and day is None and "?" not in tags[key]:
            warnings.append(f"Invalid {key} tag.")
    start = None
    if utc_day and (utc_time := tags.get("UTCTime")):
        try:
            if not re.fullmatch(r"[0-9]{2}:[0-9]{2}:[0-9]{2}", utc_time):
                raise ValueError
            instant = datetime.strptime(utc_time, "%H:%M:%S").time()
            start = int(datetime.combine(utc_day, instant, UTC).timestamp()) * 1000
        except ValueError:
            warnings.append("Invalid UTCTime tag.")
    ratings = []
    for key in ("WhiteElo", "BlackElo"):
        raw = tags.get(key)
        rating = int(raw) if raw and re.fullmatch(r"[0-9]{1,6}", raw) else None
        if raw and rating is None:
            warnings.append(f"Invalid {key} tag.")
        ratings.append(rating or None)
    time_control = tags.get("TimeControl")
    base = increment = None
    if time_control and (match := re.fullmatch(r"([0-9]{1,8})(?:\+([0-9]{1,8}))?", time_control)):
        base = int(match[1]) * 1000
        if match[2] is not None:
            increment = int(match[2]) * 1000
    eco = tags.get("ECO")
    if eco and not re.fullmatch(r"[A-E][0-9]{2}", eco.upper()):
        warnings.append("Invalid ECO tag.")
        eco = None
    rated = tags.get("Rated", "").casefold()
    return GameMetadata(
        white_name=tags.get("White"),
        black_name=tags.get("Black"),
        white_rating=ratings[0],
        black_rating=ratings[1],
        played_on=local_day or utc_day,
        started_at_ms=start,
        rated={"true": True, "false": False, "1": True, "0": False}.get(rated),
        time_control=time_control,
        initial_clock_ms=base,
        increment_ms=increment,
        result=RESULTS[result],
        termination=tags.get("Termination"),
        opening=tags.get("Opening"),
        eco=eco.upper() if eco else None,
        initial_fen=fen,
    )


def parse_game(
    original: str,
    tokens: list[re.Match[str]],
    oversized: bool,
    *,
    filename: str,
    digest: str,
    ordinal: int,
) -> ParsedGame:
    if oversized:
        raise PGNError(f"Game exceeds the {MAX_GAME_TOKENS} token limit.")
    tags: dict[str, str] = {}
    board: chess.Board | None = None
    stack: list[tuple[chess.Board, bool]] = []
    main: list[tuple[tuple[str, str, str], Clock]] = []
    warnings: list[str] = []
    result: str | None = None
    initial_fen = chess.STARTING_FEN
    has_move = False
    pending_number = False
    for token in tokens:
        kind = token.lastgroup
        if kind == "escape":
            continue
        if kind == "comment":
            if not stack and has_move and not pending_number and result is None:
                main[-1][1].read(token[0])
            continue
        if kind == "tag" and board is None:
            name, value = token["name"], token["value"]
            if len(name) > 64 or len(value) > 4096:
                raise PGNError("PGN tag name or value exceeds the supported size.")
            if name in tags:
                raise PGNError(f"Duplicate PGN tag: {name}.")
            tags[name] = re.sub(r'\\(["\\])', r"\1", value)
            continue
        if result is not None:
            raise PGNError("Unexpected token after the game termination marker.")
        if board is None:
            board = _initial_board(tags)
            initial_fen = board.fen(en_passant="fen")
        if kind == "number":
            number, dots = token[0].split(".", 1)
            if pending_number or len(number) > 7 or int(number) != board.fullmove_number:
                raise PGNError("Move number does not match the current position.")
            if bool(dots) == board.turn:
                raise PGNError("Move number punctuation does not match the side to move.")
            pending_number = True
        elif kind == "move":
            notation = _play(board, token[0])
            if not stack:
                if len(main) >= MAX_PLIES:
                    raise PGNError(f"Game exceeds the {MAX_PLIES} main-line ply limit.")
                main.append((notation, Clock()))
            has_move = True
            pending_number = False
        elif kind == "open":
            if not has_move or pending_number or len(stack) >= MAX_VARIATION_DEPTH:
                raise PGNError("Invalid or excessively nested variation.")
            stack.append((board, has_move))
            board = board.copy(stack=1)
            board.pop()
            has_move = False
        elif kind == "close":
            if not stack or not has_move or pending_number:
                raise PGNError("Unmatched, empty or incomplete variation.")
            board, has_move = stack.pop()
        elif kind == "nag":
            if not has_move or pending_number:
                raise PGNError("A move annotation must follow a move.")
        elif kind == "result" and not stack and not pending_number:
            result = token[0]
        else:
            raise PGNError(f"Unexpected PGN token: {token[0][:60]}.")
    if board is None or result is None:
        raise PGNError("Game is missing a valid termination marker.")
    if tags.get("Result", result) != result:
        raise PGNError("Result tag disagrees with the game termination marker.")
    outcome = board.outcome(claim_draw=False)
    if outcome is not None and result != outcome.result():
        reason = outcome.termination.name.lower().replace("_", " ")
        raise PGNError(
            f"Result {result} disagrees with {reason} on the board ({outcome.result()})."
        )
    if not main and result == "*":
        raise PGNError("Game has no moves and no known result.")
    count = tags.get("PlyCount")
    if (
        count is not None
        and _known(count) is not None
        and (not re.fullmatch(r"[0-9]{1,7}", count) or int(count) != len(main))
    ):
        raise PGNError("PlyCount tag disagrees with the recorded main line.")
    moves = tuple(
        Move(
            ply=ply,
            san=san,
            uci=uci,
            fen_after=fen,
            clock_remaining_ms=clock.value("clk", ply, warnings),
            elapsed_ms=clock.value("emt", ply, warnings),
        )
        for ply, ((san, uci, fen), clock) in enumerate(main, 1)
    )
    metadata = _metadata(tags, initial_fen, result, warnings)
    return ParsedGame(
        uuid4(),
        metadata,
        GameSource(
            provider="pgn",
            external_id=f"sha256:{digest}:{ordinal}",
            pgn_filename=filename,
            pgn_game_number=ordinal,
            original_pgn=original,
            source_metadata={"tags": dict(tags.items())},
        ),
        moves,
        tuple(warnings),
    )
