"""Summarize paired and repeat searches from the calibration JSONL."""

import argparse
import json
from pathlib import Path
from statistics import median

import chess


def score_loss(before, after):
    white = chess.Board(before["fen"]).turn
    a, b = before["lines"][0], after["lines"][0]
    if a["bound"] or b["bound"] or a["expected"] is None or b["expected"] is None:
        return None
    return max(0, (a["expected"] - b["expected"]) * (1 if white else -1))


def critical(before, after, loss):
    a, b = before["lines"][0], after["lines"][0]
    white = chess.Board(before["fen"]).turn
    start, end = (a["expected"], b["expected"])
    first, second = (a["mate"] or 0, b["mate"] or 0)
    if not white:
        start, end = 1 - start, 1 - end
        first, second = -first, -second
    return (
        loss >= 0.10 - 1e-9
        or (start >= 0.80 and end < 0.70)
        or (first > 0 and second <= 0)
        or (first >= 0 and second < 0)
    )


def band(loss):
    return sum(loss + 1e-9 >= threshold for threshold in (0.02, 0.05, 0.10, 0.20))


def completed(row, depth):
    return row and row["lines"][0]["depth"] >= depth


def summary(rows, reference_depth):
    standard = {
        (r["game"], r["ply"], r["depth"]): r
        for r in rows
        if r.get("multipv") == 1 and not r["forced"] and not r["repeat"]
    }
    positions = [(r["game"], p) for r in rows for p in r.get("sample", [])]
    for depth in (14, 16, 18, 20, 22, 24):
        current = [r for key, r in standard.items() if key[2] == depth]
        costs = [r["seconds"] for r in current]
        comparisons = []
        for game, ply in positions:
            a, b, ref_a, ref_b = (
                standard.get((game, p, d))
                for p, d in (
                    (ply, depth),
                    (ply + 1, depth),
                    (ply, reference_depth),
                    (ply + 1, reference_depth),
                )
            )
            if not all(
                completed(r, d)
                for r, d in (
                    (a, depth),
                    (b, depth),
                    (ref_a, reference_depth),
                    (ref_b, reference_depth),
                )
            ):
                continue
            loss, ref_loss = score_loss(a, b), score_loss(ref_a, ref_b)
            if loss is not None and ref_loss is not None:
                comparisons.append(
                    (
                        a,
                        ref_a,
                        loss,
                        ref_loss,
                        critical(a, b, loss),
                        critical(ref_a, ref_b, ref_loss),
                    )
                )
        print(
            depth,
            dict(
                searches=len(current),
                reached=sum(bool(completed(r, depth)) for r in current),
                seconds=median(costs) if costs else None,
                mean_seconds=sum(costs) / len(costs) if costs else None,
                nodes=median(r["lines"][0]["nodes"] for r in current) if costs else None,
                nps=median(r["lines"][0]["nps"] for r in current) if costs else None,
                paired=len(comparisons),
                move_agree=sum(
                    r["lines"][0]["pv"][:1] == t["lines"][0]["pv"][:1] for r, t, *_ in comparisons
                ),
                loss_delta=median(abs(x - y) for _, _, x, y, *_ in comparisons)
                if comparisons
                else None,
                band_agree=sum(band(x) == band(y) for _, _, x, y, *_ in comparisons),
                significant_tp=sum(band(x) >= 3 and band(y) >= 3 for _, _, x, y, *_ in comparisons),
                significant_fp=sum(band(x) >= 3 and band(y) < 3 for _, _, x, y, *_ in comparisons),
                significant_fn=sum(band(x) < 3 and band(y) >= 3 for _, _, x, y, *_ in comparisons),
                critical_agree=sum(r == t for *_, r, t in comparisons),
                critical_fp=sum(r and not t for *_, r, t in comparisons),
                critical_fn=sum(not r and t for *_, r, t in comparisons),
            ),
        )
    repeats, forced = [], []
    multipv = {1: [], 3: [], 5: []}
    for row in rows:
        if not (row.get("repeat") or row.get("forced") or row.get("multipv", 1) > 1):
            continue
        game, ply, depth = (row[key] for key in ("game", "ply", "depth"))
        base = standard.get((game, ply, depth))
        after = standard.get((game, ply + 1, depth))
        if not base:
            continue
        first, alternative = base["lines"][0], row["lines"][0]
        same_move = first["pv"][:1] == alternative["pv"][:1]
        if row["repeat"]:
            if first["expected"] is not None and alternative["expected"] is not None:
                repeats.append((same_move, abs(first["expected"] - alternative["expected"])))
            multipv[1].append(row)
        elif row["forced"] and after:
            adjacent = score_loss(base, after)
            constrained = score_loss(base, row)
            if adjacent is not None and constrained is not None:
                forced.append((game, ply, adjacent, constrained))
        elif row["multipv"] > 1:
            multipv[row["multipv"]].append(row)
    for count, values in multipv.items():
        if values:
            print(
                "MultiPV",
                count,
                "n",
                len(values),
                "median seconds",
                median(row["seconds"] for row in values),
                "requested lines at depth",
                sum(
                    len(row["lines"]) == count and all(line["depth"] >= 18 for line in row["lines"])
                    for row in values
                ),
            )
    if repeats:
        print(
            "Independent depth-18 repeats",
            len(repeats),
            "best agrees",
            sum(matches for matches, _ in repeats),
            "median WDL expectation shift",
            median(delta for _, delta in repeats),
        )
    print("Root-constrained pairs", forced)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--reference", type=int, choices=(24, 26), default=26)
    args = parser.parse_args()
    summary([json.loads(line) for line in args.evidence.read_text().splitlines()], args.reference)
