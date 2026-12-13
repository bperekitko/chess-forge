"""Summarize paired policy arms and retain reference exclusions and disagreements."""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from backend.modules.analysis.critical_policy import Comparison, compare_pair
from backend.modules.analysis.models import MoveEvidence, PositionDraft
from backend.modules.games.models import Color
from tools.diagnostics.policy import FLAGS, JsonRow, confirmed_flags, reference_flags


def flag_counts(audits: list[tuple[str, JsonRow]], source: str) -> tuple[JsonRow, list[JsonRow]]:
    totals: dict[str, Counter[str]] = {flag: Counter() for flag in FLAGS}
    disagreements = []
    for game, audit in audits:
        if audit["reference"] is None:
            continue
        actual = set(audit["reference"])
        predicted = (
            set(audit["standard"])
            if source == "standard" and audit["standard_eligible"]
            else confirmed_flags(audit["final"])
            if source == "final"
            else set()
        )
        for flag, counts in totals.items():
            reference = flag in actual
            found = flag in predicted
            outcome = (
                "tp" if reference and found else "fp" if found else "fn" if reference else "tn"
            )
            counts[outcome] += 1
            if outcome in {"fp", "fn"}:
                disagreements.append(
                    dict(
                        game=game,
                        ply=audit["ply"],
                        flag=flag,
                        outcome=outcome,
                        status=("eligible" if audit["standard_eligible"] else "incomplete")
                        if source == "standard"
                        else audit["final"]["status"],
                    )
                )
    return {flag: dict(totals[flag]) for flag in FLAGS}, disagreements


def summarize(arms: list[JsonRow], evidence: dict[str, JsonRow]) -> JsonRow:
    audits = [(arm["game"], audit) for arm in arms for audit in arm["audit"]]
    decisions = [decision for arm in arms for decision in arm["decisions"].values()]
    standard_ids = [identity for arm in arms for identity in arm["standard_ids"]]
    critical_ids = [identity for arm in arms for identity in arm["critical_ids"]]
    standard, standard_disagreements = flag_counts(audits, "standard")
    final, final_disagreements = flag_counts(audits, "final")
    alternatives = {}
    for kind in ("critical_alternatives", "critical_deeper_alternatives"):
        rows = [
            evidence[key] for key in critical_ids if evidence[key]["evidence"]["purpose"] == kind
        ]
        alternatives[kind] = dict(
            attempts=len(rows),
            eligible=sum(row["evidence"]["eligibility"] == "eligible" for row in rows),
            elapsed_ms=sum(row["elapsed_ms"] for row in rows),
        )
    reference_ids = [key for _, item in audits for key in item["reference_ids"]]
    return dict(
        games=len(arms),
        plies=sum(arm["plies"] for arm in arms),
        standard_eligible=sum(arm["standard_eligible"] for arm in arms),
        standard_requested=len(standard_ids),
        critical_eligible=sum(
            evidence[key]["evidence"]["eligibility"] == "eligible" for key in critical_ids
        ),
        critical_requested=len(critical_ids),
        standard_ms=sum(arm["standard_ms"] for arm in arms),
        critical_ms=sum(arm["critical_ms"] for arm in arms),
        search_elapsed_ms=sum(evidence[key]["elapsed_ms"] for key in standard_ids + critical_ids),
        status=Counter(d["status"] for d in decisions),
        decision_reasons=Counter(d["reason"] for d in decisions if d["reason"]),
        confirmed_flags=Counter(flag for d in decisions for flag in confirmed_flags(d)),
        audit_attempted=len(audits),
        audit_eligible=sum(item["reference"] is not None for _, item in audits),
        audit_standard_incomplete=sum(
            item["reference"] is not None and not item["standard_eligible"] for _, item in audits
        ),
        reference_shortfalls=Counter(
            evidence[key]["evidence"]["incomplete_reason"]
            for key in reference_ids
            if evidence[key]["evidence"]["eligibility"] != "eligible"
        ),
        audit_final_status=Counter(
            item["final"]["status"] for _, item in audits if item["reference"] is not None
        ),
        standard=standard,
        final=final,
        disagreements={"standard": standard_disagreements, "final": final_disagreements},
        alternatives=alternatives,
    )


def compare_arms(base: list[JsonRow], variant: list[JsonRow]) -> JsonRow:
    transitions: Counter[str] = Counter()
    marginal = []
    for old, new in zip(base, variant, strict=True):
        if old["game"] != new["game"]:
            raise ValueError("Arms do not share the same games and order.")
        for ply in sorted(old["decisions"].keys() | new["decisions"].keys(), key=int):
            first = old["decisions"].get(ply, dict(status="not_screened", flags=[], reason=None))
            second = new["decisions"].get(ply, dict(status="not_screened", flags=[], reason=None))
            if first != second:
                transitions[f"{first['status']} → {second['status']}"] += 1
                marginal.append(
                    dict(game=old["game"], ply=int(ply), baseline=first, variant=second)
                )
    return dict(transitions=transitions, changed=marginal)


def paired_depths(
    base: list[JsonRow], variant: list[JsonRow], evidence: dict[str, JsonRow]
) -> JsonRow:
    def pairs(arms: list[JsonRow]) -> dict[tuple[str, int], dict[str, JsonRow]]:
        roots: dict[tuple[str, int], dict[str, JsonRow]] = {}
        for arm in arms:
            for identity in arm["critical_ids"]:
                row = evidence[identity]
                found = row["evidence"]
                if found["purpose"] in {"critical_reference", "critical_played"}:
                    key = (arm["game"], found["position_index"] + 1)
                    roots.setdefault(key, {})[found["purpose"]] = row
        return {key: pair for key, pair in roots.items() if len(pair) == 2}

    def assess(pair: dict[str, JsonRow]) -> tuple[Comparison, list[str]] | None:
        root = pair["critical_reference"]
        played = pair["critical_played"]
        if root["fen"] != played["fen"]:
            raise ValueError("Critical pair has different roots.")
        initial = PositionDraft.model_validate(root["evidence"], strict=False)
        constrained = PositionDraft.model_validate(played["evidence"], strict=False)
        mover: Color = "white" if root["fen"].split()[1] == "w" else "black"
        move = MoveEvidence(
            ply=initial.position_index + 1,
            mover=mover,
            before_id=initial.id,
            after_id=constrained.id,
            classification_version="experimental-v1",
        )
        assert constrained.root_move is not None
        comparison = compare_pair(move, constrained.root_move, initial, constrained)
        return (comparison, reference_flags(comparison, mover)) if comparison else None

    first, second = pairs(base), pairs(variant)
    common = first.keys() & second.keys()
    counts: Counter[str] = Counter()
    disagreements = []
    for game, ply in sorted(common):
        baseline = assess(first[game, ply])
        changed = assess(second[game, ply])
        counts["eligible_22"] += baseline is not None
        counts["eligible_20"] += changed is not None
        if baseline is None or changed is None:
            continue
        counts["jointly_eligible"] += 1
        first_comparison, first_flags = baseline
        second_comparison, second_flags = changed
        if first_comparison.label != second_comparison.label or first_flags != second_flags:
            disagreements.append(
                dict(
                    game=game,
                    ply=ply,
                    depth_22=dict(label=first_comparison.label, flags=first_flags),
                    depth_20=dict(label=second_comparison.label, flags=second_flags),
                )
            )
    return dict(common=len(common), eligible=dict(counts), disagreements=disagreements)


def summarize_file(input_path: Path) -> JsonRow:
    opener = gzip.open if input_path.suffix == ".gz" else open
    with opener(input_path, "rt") as source:
        rows = [json.loads(line) for line in source]
    if rows[-1]["type"] != "completed":
        raise ValueError("Experiment did not complete.")
    evidence = {row["evidence"]["id"]: row for row in rows if row["type"] == "search"}
    grouped: dict[str, dict[str, list[JsonRow]]] = {}
    for arm in (row for row in rows if row["type"] == "arm"):
        grouped.setdefault(arm["cohort"], {}).setdefault(arm["policy"], []).append(arm)
    result = {
        cohort: {
            name: summarize(arms, evidence)
            | ({"changes_from_v1": compare_arms(group["v1"], arms)} if name != "v1" else {})
            for name, arms in group.items()
        }
        for cohort, group in grouped.items()
    }
    for cohort, group in grouped.items():
        if "critical-20" in group:
            result[cohort]["critical-20"]["paired_depths"] = paired_depths(
                group["v1"], group["critical-20"], evidence
            )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    print(json.dumps(summarize_file(parser.parse_args().input), indent=2))
