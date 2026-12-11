"""Select rated Rapid games and annotated sampling strata from Lichess PGN prefixes."""

import argparse
import hashlib
import json
from pathlib import Path

import chess.pgn

STRATA = ("balanced", "near_02", "near_05", "near_10", "significant", "defensive")
TARGETS = dict(balanced=0, near_02=25, near_05=50, near_10=100, significant=250, defensive=90)


def score(node, mover):
    value = node.eval()
    return value.pov(mover).score() if value is not None else None


def candidates(game, colour, stratum):
    for node in game.mainline():
        before = node.parent
        if before.board().turn != colour or before.ply() < 8:
            continue
        a, b = score(before, colour), score(node, colour)
        if a is None or b is None:
            continue
        if stratum == "balanced" and max(abs(a), abs(b)) > 40:
            continue
        if stratum == "significant" and a - b < 180:
            continue
        if stratum == "defensive" and not (-160 <= a <= 0 and b < a - 40):
            continue
        yield abs(a - b - TARGETS[stratum]), before.ply(), a, b


def select(paths, output):
    players = set()
    rows = []
    for path in paths:
        games = []
        with path.open() as stream:
            while game := chess.pgn.read_game(stream):
                h = game.headers
                if (
                    not game.errors
                    and h.get("Event") == "Rated Rapid game"
                    and h.get("Result") in {"1-0", "0-1", "1/2-1/2"}
                    and all(
                        1800 <= int(h.get(k, "0").replace("?", "0")) <= 2200
                        for k in ("WhiteElo", "BlackElo")
                    )
                    and 28 <= game.end().ply() <= 150
                ):
                    games.append(game)
        for stratum in STRATA:
            for colour in (chess.WHITE, chess.BLACK):
                pool = []
                for game in games:
                    h = game.headers
                    if {h["White"], h["Black"]} & players:
                        continue
                    options = list(candidates(game, colour, stratum))
                    if options:
                        pool.append((min(options), h["Site"], game))
                picked, _, game = min(pool, key=lambda x: (x[0], x[1]))
                _, ply, a, b = picked
                players.update((game.headers["White"], game.headers["Black"]))
                rows.append(
                    dict(
                        source=path.stem,
                        cohort="development" if path == paths[0] else "holdout",
                        stratum=stratum,
                        ply=ply,
                        proxy_cp=[a, b],
                        headers=dict(game.headers),
                        moves=[move.uci() for move in game.mainline_moves()],
                    )
                )
    manifest = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
    with output.open("x") as stream:
        json.dump(dict(inputs=manifest, games=rows), stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("inputs", nargs=3, type=Path)
    args = parser.parse_args()
    select(args.inputs, args.output)
