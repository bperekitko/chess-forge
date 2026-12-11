"""Summarize only eligible matches from the rated calibration JSONL."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

from tools.diagnostics.calibrate import DEPTHS
from tools.diagnostics.calibrate_holdout import boards_for, expectation, loss
from tools.diagnostics.calibration_summary import band


def mate_sign(record, mover):
    terminal = record["terminal"]
    if terminal:
        if terminal["kind"] == "CHECKMATE":
            return 1 if terminal["winner"] == mover else -1
        return 0
    mate = record["lines"][0]["mate"]
    if not mate:
        return 0
    return 1 if (mate > 0) == (mover == "white") else -1


def flags(before, after, value):
    mover = before["turn"]
    start, end = (expectation(row, mover) for row in (before, after))
    first, second = (mate_sign(row, mover) for row in (before, after))
    return {
        label
        for label, active in (
            ("significant", value + 1e-9 >= 0.10),
            ("missed", start >= 0.65 and value + 1e-9 >= 0.10 or first > 0 and second <= 0),
            ("conversion", start >= 0.80 and end < 0.70),
            ("mate", first >= 0 and second < 0 or first > 0 and second <= 0),
        )
        if active
    }


def best(row):
    return tuple(row["lines"][0]["pv"][:1]) if row["lines"] else ()


def timing_agreement(rows, game):
    standard = {r["ply"]: r for r in rows if r.get("mode") == "full" and r["game"] == game}
    checks = {
        (r["ply"], bool(r["forced"])): r
        for r in rows
        if r.get("mode") == "full_verify" and r["game"] == game
    }
    compared = []
    for ply, forced in checks:
        if not forced:
            continue
        a, b = standard[ply], standard[ply + 1]
        before, played = checks[ply, False], checks[ply, True]
        shallow, deep = loss(a, b), loss(before, played)
        if shallow is not None and deep is not None:
            compared.append((shallow, deep))
    conversion = sum(
        "conversion" in flags(a, standard[p + 1], value)
        for p, a in standard.items()
        if p + 1 in standard and (value := loss(a, standard[p + 1])) is not None
    )
    return dict(
        conversion=conversion,
        comparable=len(compared),
        changed_bands=sum(band(a) != band(b) for a, b in compared),
        significant_removed=sum(a >= 0.10 > b for a, b in compared),
        significant_added=sum(b >= 0.10 > a for a, b in compared),
    )


def alternative_summary(rows):
    forced = {(r["game"], r["ply"]): r for r in rows if r.get("mode") == "forced"}
    for count in (3, 5):
        offered = [r for r in rows if r.get("mode") == "alternatives" and r["multipv"] == count]
        valid = [
            r
            for r in offered
            if len(r["lines"]) == count and all(line["eligible"] for line in r["lines"])
        ]
        defensive = comparable = competitive = 0
        for row in valid:
            mover = row["turn"]
            values = [
                line["expected"] if mover == "white" else 1 - line["expected"]
                for line in row["lines"]
            ]
            competitive += sum(values[0] - x <= 0.03 + 1e-9 for x in values) >= 2
            played = forced.get((row["game"], row["ply"]))
            played_value = expectation(played, mover) if played else None
            if played_value is not None:
                comparable += 1
                defensive += (
                    values[0] <= 0.50
                    and values[0] - played_value >= 0.10 - 1e-9
                    and sum(values[0] - x <= 0.05 + 1e-9 for x in values) == 1
                )

        print(
            "alternatives",
            count,
            "eligible",
            len(valid),
            "offered",
            len(offered),
            "competitive",
            competitive,
            "defensive flags with eligible forced counterpart",
            defensive,
            "/",
            comparable,
        )


def verify_evidence(corpus, rows):
    boards = {
        game["headers"]["Site"].rsplit("/", 1)[-1]: list(boards_for(game))
        for game in corpus["games"]
    }
    for row in rows:
        if "mode" not in row:
            continue
        board = boards[row["game"]][row["ply"]]
        turn = "white" if board.turn else "black"
        if row["fen"] != board.fen() or row["turn"] != turn:
            raise ValueError(f"Evidence root mismatch: {row['game']} ply {row['ply']}")
        outcome = board.outcome(claim_draw=False)
        terminal = row["terminal"]
        if (outcome is None) != (terminal is None):
            raise ValueError("Terminal outcome missing or spurious")
        if outcome is not None:
            winner = None if outcome.winner is None else ("white" if outcome.winner else "black")
            if terminal["kind"] != outcome.termination.name or terminal["winner"] != winner:
                raise ValueError("Terminal outcome mismatch")
        for line in row["lines"]:
            copy = board.copy(stack=False)
            try:
                for move in line["pv"]:
                    copy.push_uci(move)
                legal = bool(line["pv"]) and (not row["forced"] or line["pv"][0] == row["forced"])
            except ValueError:
                legal = False
            wdl = line["wdl"]
            eligible = (
                legal
                and (line["depth"] or 0) >= row["depth"]
                and not line["bounds_white"]
                and wdl is not None
                and len(wdl) == 3
                and min(wdl) >= 0
                and sum(wdl) == 1000
                and (line["cp"] is None) != (line["mate"] is None)
            )
            if legal != line["pv_legal"] or eligible != line["eligible"]:
                raise ValueError("Search eligibility mismatch")


def describe(corpus, rows):
    extended = any(r.get("mode") == "reference_extended" for r in rows)
    index = {
        (r["game"], r["ply"], r["depth"], r["repeat"], r["mode"]): r
        for r in rows
        if "mode" in r and r["multipv"] == 1
    }
    groups = {"development": [], "holdout": []}
    for game in corpus["games"]:
        groups[game["cohort"]].append((game["headers"]["Site"].rsplit("/", 1)[-1], game["ply"]))

    def pair(game, ply, depth, rep=0, mode="matched"):
        a = index.get((game, ply, depth, rep, mode))
        b = index.get((game, ply + 1, depth, rep, mode))
        if a is not None and b is not None and (value := loss(a, b)) is not None:
            return a, b, value
        return None

    for cohort, games in groups.items():
        print(cohort, len(games))
        for depth in DEPTHS:
            repeats = []
            reference = []
            eligible = 0
            for game, ply in games:
                base = pair(game, ply, depth)
                repeated = pair(game, ply, depth, 1)
                mode = "reference_extended" if extended and cohort == "holdout" else "reference"
                ref = pair(game, ply, 26, mode=mode)
                eligible += base is not None
                if base and repeated:
                    repeats.append((base, repeated))
                if base and ref:
                    reference.append((base, ref))
            print(
                dict(
                    depth=depth,
                    eligible=eligible,
                    repeat_n=len(repeats),
                    repeat_move=sum(best(a[0]) == best(b[0]) for a, b in repeats),
                    repeat_band=sum(band(a[2]) == band(b[2]) for a, b in repeats),
                    repeat_shift=median(abs(a[2] - b[2]) for a, b in repeats) if repeats else None,
                    ref_n=len(reference),
                    ref_band=sum(band(a[2]) == band(b[2]) for a, b in reference),
                    ref_move=sum(best(a[0]) == best(b[0]) for a, b in reference),
                    ref_shift=median(abs(a[2] - b[2]) for a, b in reference) if reference else None,
                    ref_critical=sum(bool(flags(*a)) == bool(flags(*b)) for a, b in reference),
                    fp=sum(bool(flags(*a)) and not flags(*b) for a, b in reference),
                    fn=sum(not flags(*a) and bool(flags(*b)) for a, b in reference),
                    ref_flags=Counter(label for _, ref in reference for label in flags(*ref)),
                )
            )
        cross_check = []
        for game, ply in games:
            a = pair(game, ply, 18)
            b = pair(game, ply, 22)
            if a and b:
                cross_check.append((a, b))
        print(
            "18 vs 22",
            len(cross_check),
            "band agreement",
            sum(band(a[2]) == band(b[2]) for a, b in cross_check),
            "critical agreement",
            sum(bool(flags(*a)) == bool(flags(*b)) for a, b in cross_check),
            "FP/FN",
            sum(bool(flags(*a)) and not flags(*b) for a, b in cross_check),
            sum(not flags(*a) and bool(flags(*b)) for a, b in cross_check),
        )
        forced = []
        for game, ply in games:
            base = pair(game, ply, 18)
            played = index.get((game, ply, 18, 0, "forced"))
            if base and played and (value := loss(base[0], played)) is not None:
                forced.append((base[2], value))
        if forced:
            print(
                "forced",
                len(forced),
                "band agreement",
                sum(band(a) == band(b) for a, b in forced),
                "median/max delta",
                median(abs(a - b) for a, b in forced),
                max(abs(a - b) for a, b in forced),
            )
        at_18 = [p for game, ply in games if (p := pair(game, ply, 18))]
        print(
            "within 1pp of threshold",
            {t: sum(abs(t - p[2]) <= 0.01 + 1e-9 for p in at_18) for t in (0.02, 0.05, 0.10, 0.20)},
        )
        print(
            "depth 18 flags",
            Counter(label for p in at_18 for label in flags(*p)),
            "balanced pairs",
            sum(
                all(abs(expectation(row, a["turn"]) - 0.5) <= 0.05 + 1e-9 for row in (a, b))
                for a, b, _ in at_18
            ),
        )
    for row in rows:
        if "full_game" in row or "completed" in row or "stopped" in row:
            print(row)
        if "full_game" in row:
            print("full verification", timing_agreement(rows, row["full_game"].rsplit("/", 1)[-1]))
    alternative_summary(rows)
    for depth in DEPTHS:
        matched = [r for r in rows if r.get("mode") == "matched" and r["depth"] == depth]
        measured = [r for r in matched if r["lines"]]
        if measured:
            print(
                "matched depth",
                depth,
                "median seconds",
                median(r["seconds"] for r in measured),
                "eligible roots",
                sum(r["lines"][0]["eligible"] for r in measured),
                "measured roots",
                len(measured),
            )
    searches = [r for r in rows if "mode" in r and r["terminal"] is None]
    if searches:
        print(
            "all search rows",
            len(searches),
            "temperature",
            max(r["peak_c"] for r in searches),
            "CPU median",
            median(r["cpu"] for r in searches if r["cpu"] is not None),
            "RSS peak",
            max(r["peak_rss"] for r in searches),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("additional", nargs="*", type=Path)
    args = parser.parse_args()
    rows = []
    for path in (args.evidence, *args.additional):
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8") as evidence:
            rows.extend(json.loads(line) for line in evidence)
    corpus = json.loads(args.corpus.read_text())
    verify_evidence(corpus, rows)
    describe(corpus, rows)
