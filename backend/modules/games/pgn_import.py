import base64
import binascii
import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from threading import Lock
from time import monotonic
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import Connection, select

from backend.modules.games.models import Color, Game, GameSource
from backend.modules.games.pgn import (
    MAX_BATCH_BYTES,
    MAX_BATCH_PLIES,
    MAX_BATCH_TOKENS,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_GAMES,
    Encoding,
    ParsedGame,
    PGNError,
    decode_pgn,
    game_sections,
    parse_game,
)
from backend.modules.games.store import GameMatch, GameStore, content_key
from backend.modules.profile.store import ProfileStore

MAX_ENCODED_FILE = ((MAX_FILE_BYTES + 2) // 3) * 4
MAX_PREVIEWS = 4
PREVIEW_SECONDS = 900
MAX_CANDIDATES = 25
IDENTITY_FIELDS = ("white_name", "black_name", "played_on", "started_at_ms", "result")
METADATA_FIELDS = (
    "white_rating",
    "black_rating",
    "rated",
    "time_control",
    "initial_clock_ms",
    "increment_ms",
    "termination",
    "opening",
    "eco",
)
Status = Literal[
    "new", "duplicate", "ambiguous", "conflict", "error", "created", "merged", "skipped"
]
Action = Literal["create", "merge", "skip"]


class InputError(ValueError):
    pass


class ImportConflict(ValueError):
    pass


class ImportModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=65536)


class Upload(ImportModel):
    name: Annotated[str, Field(min_length=1, max_length=255, strict=True)]
    encoding: Encoding = "utf-8"
    content_base64: Annotated[str, Field(max_length=MAX_ENCODED_FILE, strict=True)]


class PreviewRequest(ImportModel):
    files: Annotated[list[Upload], Field(min_length=1, max_length=MAX_FILES)]


class Choice(ImportModel):
    action: Action
    color: Color | None = None
    target_game_id: UUID | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if (self.color is not None) != (self.action != "skip"):
            raise ValueError("Create and merge require an explicit playing color.")
        if (self.target_game_id is not None) != (self.action == "merge"):
            raise ValueError("Only merge requires a target game ID.")
        return self


class Confirmation(ImportModel):
    decisions: Annotated[dict[UUID, Choice], Field(max_length=MAX_GAMES)]


class Candidate(ImportModel):
    game_id: UUID
    pending: bool
    user_color: Color | None
    white: str | None
    black: str | None
    played_on: date | None
    started_at_ms: int | None
    result: str | None
    conflicts: tuple[str, ...]
    identity_conflicts: tuple[str, ...]


class GameResult(ImportModel):
    entry_id: UUID
    ordinal: int
    status: Status
    white: str | None = None
    black: str | None = None
    played_on: date | None = None
    result: str | None = None
    ply_count: int | None = None
    suggested_color: Color | None = None
    game_id: UUID | None = None
    candidates: tuple[Candidate, ...] = ()
    candidates_limited: bool = False
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class FileResult(ImportModel):
    file_number: int
    name: str
    encoding: Encoding
    file_error: str | None = None
    games: list[GameResult] = Field(default_factory=list)


class ImportResult(ImportModel):
    token: UUID
    files: list[FileResult]
    counts: dict[Status, int]
    file_errors: int


class Preview(ImportResult):
    expires_in_seconds: int = PREVIEW_SECONDS


@dataclass(frozen=True)
class ProfileIdentity:
    id: UUID
    names: frozenset[str]


@dataclass(frozen=True)
class PreparedGame:
    game: ParsedGame
    source_id: str
    key: str


@dataclass
class Pending:
    profile: ProfileIdentity
    games: dict[UUID, PreparedGame]
    preview: Preview
    expires: float
    confirmation: Confirmation | None = None
    result: ImportResult | None = None


def _name(value: str | None) -> str:
    return " ".join(unicodedata.normalize("NFC", value or "").casefold().split())


def _filename(value: str) -> str:
    # Preserve the basename only. Uploaded names are labels and are never opened as paths.
    name = value.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if name in {"", ".", ".."} or re.search(r"[\x00-\x1f\x7f-\x9f]", name):
        raise InputError("Each PGN file needs a usable filename.")
    return name


def _conflicts(game: GameMatch, match: GameMatch, fields: tuple[str, ...]) -> tuple[str, ...]:
    conflicts = []
    for key in fields:
        left, right = getattr(game, key), getattr(match, key)
        if left is not None and right is not None:
            if key.endswith("_name"):
                left, right = _name(left), _name(right)
            if left != right:
                conflicts.append(key)
    return tuple(conflicts)


def _distinct(game: GameMatch, match: GameMatch) -> bool:
    return any(
        _name(left) and _name(right) and _name(left) != _name(right)
        for left, right in (
            (game.white_name, match.white_name),
            (game.black_name, match.black_name),
        )
    ) or (
        game.played_on is not None
        and match.played_on is not None
        and game.played_on != match.played_on
    )


def _candidate(game: GameMatch, match: GameMatch) -> Candidate:
    identity_conflicts = _conflicts(game, match, IDENTITY_FIELDS)
    return Candidate(
        game_id=match.id,
        pending=match.pending,
        user_color=match.user_color,
        white=match.white_name,
        black=match.black_name,
        played_on=match.played_on,
        started_at_ms=match.started_at_ms,
        result=match.result,
        conflicts=identity_conflicts + _conflicts(game, match, METADATA_FIELDS),
        identity_conflicts=identity_conflicts,
    )


def _summary(token: UUID, files: list[FileResult]) -> ImportResult:
    counts: dict[Status, int] = dict.fromkeys(
        ("new", "duplicate", "ambiguous", "conflict", "error", "created", "merged", "skipped"), 0
    )
    for file in files:
        for game in file.games:
            counts[game.status] += 1
    return ImportResult(
        token=token,
        files=files,
        counts=counts,
        file_errors=sum(file.file_error is not None for file in files),
    )


def _prepare(uploads: list[Upload]) -> tuple[list[FileResult], dict[UUID, PreparedGame]]:
    files: list[FileResult] = []
    prepared: dict[UUID, PreparedGame] = {}
    total_bytes = total_games = total_plies = total_tokens = 0
    for index, upload in enumerate(uploads, 1):
        try:
            name = _filename(upload.name)
        except InputError as error:
            files.append(
                FileResult(
                    file_number=index, name="", encoding=upload.encoding, file_error=str(error)
                )
            )
            continue
        file = FileResult(file_number=index, name=name, encoding=upload.encoding)
        files.append(file)
        try:
            data = base64.b64decode(upload.content_base64, validate=True)
        except (binascii.Error, ValueError):
            file.file_error = "File content is not valid base64."
            continue
        total_bytes += len(data)
        if total_bytes > MAX_BATCH_BYTES:
            raise InputError("Decoded batch exceeds 2 MiB.")
        if len(data) > MAX_FILE_BYTES:
            file.file_error = "File exceeds 1 MiB."
            continue
        digest = hashlib.sha256(data).hexdigest()
        try:
            source = decode_pgn(data, upload.encoding)
        except PGNError as error:
            file.file_error = str(error)
            continue
        for ordinal, section in enumerate(game_sections(source), 1):
            total_games += 1
            if total_games > MAX_GAMES:
                raise InputError(f"Batch exceeds {MAX_GAMES} game records.")
            total_tokens += len(section[1])
            if total_tokens > MAX_BATCH_TOKENS:
                raise InputError(f"Batch exceeds {MAX_BATCH_TOKENS} game tokens.")
            try:
                original, tokens, oversized = section
                parsed = parse_game(
                    tokens,
                    oversized,
                    source=GameSource(
                        provider="pgn",
                        external_id=f"sha256:{digest}:{ordinal}",
                        pgn_filename=name,
                        pgn_game_number=ordinal,
                        original_pgn=original,
                    ),
                )
            except PGNError as error:
                file.games.append(
                    GameResult(
                        entry_id=uuid4(), ordinal=ordinal, status="error", errors=(str(error),)
                    )
                )
                continue
            total_plies += len(parsed.moves)
            if total_plies > MAX_BATCH_PLIES:
                raise InputError(f"Batch exceeds {MAX_BATCH_PLIES} main-line plies.")
            fen = parsed.metadata.initial_fen
            source_id = parsed.source.external_id
            assert fen is not None and source_id is not None
            prepared[parsed.id] = PreparedGame(parsed, source_id, content_key(fen, parsed.moves))
            file.games.append(
                GameResult(
                    entry_id=parsed.id,
                    ordinal=ordinal,
                    status="new",
                    ply_count=len(parsed.moves),
                    white=parsed.metadata.white_name,
                    black=parsed.metadata.black_name,
                    played_on=parsed.metadata.played_on,
                    result=parsed.metadata.result,
                    warnings=parsed.warnings,
                )
            )
        if not file.games:
            file.file_error = "File contains no PGN games."
    return files, prepared


def _classify(
    entry: GameResult,
    game: GameMatch,
    exact: GameMatch | None,
    matches: list[GameMatch],
    names: frozenset[str],
) -> GameResult:
    white = _name(game.white_name) in names
    black = _name(game.black_name) in names
    suggested = None if white == black else ("white" if white else "black")
    if exact is not None:
        # A linked source can legitimately disagree with the canonical non-identity fields.
        conflicts = _conflicts(game, exact, IDENTITY_FIELDS)
        if game.content_key != exact.content_key:
            conflicts += ("moves",)
        if game.source_pgn != exact.source_pgn:
            conflicts += ("original_pgn",)
        if conflicts:
            return entry.model_copy(
                update={
                    "status": "conflict",
                    "game_id": exact.id,
                    "suggested_color": suggested,
                    "errors": (
                        "This file occurrence disagrees with stored data: " + ", ".join(conflicts),
                    ),
                }
            )
        return entry.model_copy(
            update={"status": "duplicate", "game_id": exact.id, "suggested_color": suggested}
        )

    # The repository supplies one extra row to establish that the database list was limited.
    limited = len(matches) > MAX_CANDIDATES
    candidates = tuple(
        _candidate(game, match) for match in matches[:MAX_CANDIDATES] if not _distinct(game, match)
    )
    status: Status = "new"
    if candidates or limited:
        status = "conflict" if candidates and all(c.conflicts for c in candidates) else "ambiguous"
    return entry.model_copy(
        update={
            "status": status,
            "candidates": candidates,
            "suggested_color": suggested,
            "candidates_limited": limited,
        }
    )


class PGNImport:
    def __init__(self, store: GameStore, profiles: ProfileStore) -> None:
        self.store = store
        self.profiles = profiles
        self._lock = Lock()
        self._pending: dict[UUID, Pending] = {}

    def _profile(self, connection: Connection) -> ProfileIdentity:
        configuration = self.profiles.read(connection)
        identity = connection.scalar(select(self.profiles.profiles.c.id))
        if configuration is None or identity is None:
            raise ImportConflict("Complete profile setup before importing PGN games.")
        profile = configuration.profile
        names = {_name(profile.display_name), _name(profile.chess_com_username)} - {""}
        return ProfileIdentity(identity, frozenset(names))

    def _classify_batch(
        self,
        connection: Connection,
        profile: ProfileIdentity,
        files: list[FileResult],
        games: dict[UUID, PreparedGame],
    ) -> list[FileResult]:
        matches, seen = self.store.import_matches(
            connection,
            profile.id,
            {game.key for game in games.values()},
            {game.source_id for game in games.values()},
            limit=MAX_CANDIDATES + 1,
        )
        results = []
        for file in files:
            entries = []
            for entry in file.games:
                prepared = games.get(entry.entry_id)
                if prepared is None:
                    entries.append(entry)
                    continue
                metadata = prepared.game.metadata.model_dump(
                    exclude={"initial_fen", "ended_at_ms", "time_class"}
                )
                match = GameMatch(
                    entry.entry_id,
                    prepared.key,
                    None,
                    pending=True,
                    source_pgn=prepared.game.source.original_pgn,
                    **metadata,
                )
                known = seen.get(prepared.source_id)
                content_matches = matches.setdefault(prepared.key, [])
                refreshed = _classify(entry, match, known, content_matches, profile.names)
                entries.append(refreshed)
                if known is None:
                    seen[prepared.source_id] = match
                    if len(content_matches) <= MAX_CANDIDATES:
                        content_matches.append(match)
            results.append(file.model_copy(update={"games": entries}))
        return results

    def _prune(self) -> None:
        now = monotonic()
        for token in list(self._pending):
            if self._pending[token].expires <= now:
                del self._pending[token]

    def preview(self, data: PreviewRequest) -> Preview:
        with self._lock:
            self._prune()
            files, games = _prepare(data.files)
            with self.store.engine.begin() as connection:
                profile = self._profile(connection)
                results = self._classify_batch(connection, profile, files, games)
            preview = Preview(**_summary(uuid4(), results).model_dump())
            if len(self._pending) >= MAX_PREVIEWS:
                del self._pending[next(iter(self._pending))]
            self._pending[preview.token] = Pending(
                profile, games, preview, monotonic() + PREVIEW_SECONDS
            )
            return preview

    def cancel(self, token: UUID) -> None:
        with self._lock:
            current = self._pending.get(token)
            if current is not None and current.result is None:
                del self._pending[token]

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()

    def confirm(self, token: UUID, choices: Confirmation) -> ImportResult:
        with self._lock:
            self._prune()
            pending = self._pending.get(token)
            if pending is None:
                raise ImportConflict("Preview expired or was cancelled. Preview the files again.")
            if pending.result is not None:
                if choices == pending.confirmation:
                    return pending.result
                raise ImportConflict("Preview was already confirmed.")
            with self.store.engine.begin() as connection:
                self.store.lock_for_import(connection)
                identity = self._profile(connection)
                refreshed = self._classify_batch(
                    connection, identity, pending.preview.files, pending.games
                )
                if identity != pending.profile or refreshed != pending.preview.files:
                    raise ImportConflict(
                        "Profile or matching games changed. Preview the files again."
                    )
                result = self._apply(connection, pending, choices)
            pending.result = result
            pending.confirmation = choices
            pending.games.clear()
            return result

    def _apply(
        self, connection: Connection, pending: Pending, choices: Confirmation
    ) -> ImportResult:
        if choices.decisions.keys() - pending.games.keys():
            raise InputError("A decision refers to an unknown or invalid game.")
        created: dict[UUID, Color] = {}
        saved: dict[UUID, UUID] = {}
        files = []
        for file in pending.preview.files:
            entries = []
            for entry in file.games:
                choice = choices.decisions.get(entry.entry_id)
                if entry.status in {"duplicate", "error"} or entry.game_id is not None:
                    if choice is not None and choice.action != "skip":
                        raise InputError(
                            "An exact duplicate or source identity conflict cannot be imported."
                        )
                    if entry.game_id in pending.games:
                        persisted = saved.get(entry.game_id)
                        warnings = entry.warnings
                        if persisted is None:
                            warnings += ("The matching file occurrence was skipped in this batch.",)
                        entry = entry.model_copy(
                            update={"game_id": persisted, "warnings": warnings}
                        )
                    entries.append(entry)
                    continue
                if choice is None or choice.action == "skip":
                    entries.append(entry.model_copy(update={"status": "skipped"}))
                    continue
                assert choice.color is not None
                game = pending.games[entry.entry_id].game
                if choice.action == "create":
                    self.store.insert_game(
                        connection,
                        Game(
                            id=entry.entry_id,
                            profile_id=pending.profile.id,
                            user_color=choice.color,
                            **game.metadata.model_dump(),
                            primary_source=game.source,
                            moves=game.moves,
                        ),
                    )
                    created[entry.entry_id] = choice.color
                    status, identity = "created", entry.entry_id
                else:
                    target = next(
                        (
                            item
                            for item in entry.candidates
                            if item.game_id == choice.target_game_id
                        ),
                        None,
                    )
                    if target is None or target.identity_conflicts:
                        raise InputError("The chosen game is not a compatible merge target.")
                    target_color = (
                        created.get(target.game_id) if target.pending else target.user_color
                    )
                    if target_color != choice.color:
                        raise InputError(
                            "Confirm the target was created with the same playing color."
                        )
                    self.store.insert_source(connection, target.game_id, game.source)
                    status, identity = "merged", target.game_id
                saved[entry.entry_id] = identity
                entries.append(entry.model_copy(update={"status": status, "game_id": identity}))
            files.append(file.model_copy(update={"games": entries}))
        return _summary(pending.preview.token, files)
