"""Load unmodified PGN text from published archives or local files."""

import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

import chess.pgn


def published(username):
    def get(url):
        request = Request(url, headers={"User-Agent": "ChessForge diagnostics/1.0"})
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    archives = get(f"https://api.chess.com/pub/player/{username}/games/archives")
    for archive in reversed(archives["archives"]):
        games = get(archive)["games"]
        for game in sorted(games, key=lambda row: row["end_time"], reverse=True):
            if game.get("rated") and game.get("time_class") == "rapid":
                yield game.get("pgn", ""), game.get("url")


def local(paths):
    for path in paths:
        stream = io.StringIO(path.read_bytes().decode("utf-8-sig"))
        while True:
            start = stream.tell()
            game = chess.pgn.read_game(stream)
            if game is None:
                break
            yield stream.getvalue()[start : stream.tell()], None


def select(records, username, limit, missing):
    seen = set()
    for raw, url in records:
        game = chess.pgn.read_game(io.StringIO(raw)) if raw.strip() else None
        if not game or game.errors or not game.end().ply():
            missing["invalid_or_missing_pgn"] += 1
            continue
        headers = game.headers
        if username.casefold() not in (headers["White"].casefold(), headers["Black"].casefold()):
            missing["different_player"] += 1
            continue
        moves = " ".join(move.uci() for move in game.mainline_moves())
        identity = [
            headers["White"].casefold(),
            headers["Black"].casefold(),
            headers.get("UTCDate", headers["Date"]),
            headers.get("UTCTime"),
            game.board().fen(),
            moves,
        ]
        key = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        if key in seen:
            missing["duplicates"] += 1
            continue
        seen.add(key)
        yield key, raw, url
        if len(seen) == limit:
            break


def save_original(path: Path, raw: str):
    if not path.exists():
        path.write_bytes(raw.encode("utf-8"))
