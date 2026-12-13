import json
from uuid import uuid4

import pytest

from backend.modules.analysis.critical_policy import Candidate
from backend.modules.analysis.models import MoveEvidence
from tools.diagnostics import policy, policy_summary
from tools.diagnostics.resources import CORPUS, boards_for


def move_at(ply: int) -> MoveEvidence:
    return MoveEvidence(
        ply=ply,
        mover="white",
        phase="middlegame",
        before_id=uuid4(),
        after_id=uuid4(),
        classification_version="experimental-v1",
    )


def test_frozen_corpus_keeps_games_and_players_separate() -> None:
    groups = policy.cohort_games(json.loads(CORPUS.read_text())["games"])
    assert len(groups["development"]) == len(groups["holdout"]) == 3
    for row in groups["development"] + groups["holdout"]:
        indices = policy.reference_indices(row)
        assert indices == sorted(set(indices))
        assert indices[0] == 0
        assert indices[-1] == len(row["moves"]) - 1
        assert row["ply"] in indices


@pytest.mark.parametrize(("flexible", "selected_count"), [(False, 24), (True, 24)])
def test_allocator_keeps_game_and_uncertainty_caps(
    monkeypatch: pytest.MonkeyPatch,
    flexible: bool,
    selected_count: int,
) -> None:
    items = [
        Candidate(move_at(ply), (), 0, priority)
        for block in (0, 80)
        for priority, plies in [(3, range(1, 8)), (2, range(8, 24))]
        for ply in (block + inside for inside in plies)
    ]
    monkeypatch.setattr(
        policy,
        "select",
        lambda *args: ([], {item.move.ply: (item, "candidate_budget") for item in items}),
    )
    variant = policy.Policy("test", flexible=flexible, value_order=True)
    row = json.loads(CORPUS.read_text())["games"][0]
    game = policy.make_game(row, list(boards_for(row)), "white")
    selected, excluded = policy.prioritized(game, [], {}, variant)
    assert len(selected) == selected_count
    assert len(excluded) == len(items) - selected_count
    per_block = (12, 12) if not flexible else (16, 8)
    for block, expected in enumerate(per_block):
        in_block = [item for item in selected if (item.move.ply - 1) // 80 == block]
        assert len(in_block) == expected
        assert sum(item.uncertain for item in in_block) <= 4


def test_reference_exclusions_and_unresolved_are_distinct() -> None:
    flag = "significant_mistake"
    audits: list[tuple[str, policy.JsonRow]] = [
        (
            "game",
            dict(
                ply=1,
                reference=None,
                standard_eligible=True,
                standard=[flag],
                final=dict(status="verified", flags=[flag]),
            ),
        ),
        (
            "game",
            dict(
                ply=2,
                reference=[flag],
                standard_eligible=False,
                standard=[flag],
                final=dict(status="unresolved", flags=[flag]),
            ),
        ),
        (
            "game",
            dict(
                ply=3,
                reference=[],
                standard_eligible=True,
                standard=[flag],
                final=dict(status="verified", flags=[flag]),
            ),
        ),
    ]
    for source in ("standard", "final"):
        counts, disagreements = policy_summary.flag_counts(audits, source)
        assert counts[flag] == {"fn": 1, "fp": 1}
        assert [row["ply"] for row in disagreements] == [2, 3]


def test_selective_multipv_keeps_defense_and_skips_uncertainty_only() -> None:
    item = Candidate(move_at(1), ("unstable",), 200, 3)
    defense = Candidate(move_at(1), ("defensive_candidate",), 0, 2)
    assert not policy.alternative_worthwhile(item)
    assert policy.alternative_worthwhile(defense)


def test_nomination_prefers_reference_hits_before_time() -> None:
    significant = "significant_mistake"
    rows = []
    for arm in policy.POLICIES:
        hits = arm.name in {"v1", "selective-multipv"}
        rows.append(
            dict(
                policy=arm.name,
                standard_ms=100,
                critical_ms={"v1": 60, "selective-multipv": 55}.get(arm.name, 1),
                audit=[
                    dict(
                        reference=[significant],
                        final=dict(status="verified", flags=[significant] if hits else []),
                    ),
                ],
            )
        )
    selected = policy.nominate(rows)
    assert selected is not None
    assert selected.name == "selective-multipv"
