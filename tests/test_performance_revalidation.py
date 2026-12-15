import pytest

from tools.diagnostics.performance_revalidation import (
    band_groups,
    bootstrap_timing,
    clocks_for_game,
    contrast,
    measurements,
    restore_split,
    tally,
)


def test_refresh_preserves_frozen_membership_and_profile() -> None:
    base = {
        "included": True,
        "setting": "online",
        "provider": "chess_com",
        "category": "rapid",
        "control": "600",
        "rated": True,
        "standard": True,
        "variant": "standard",
    }
    source = {
        "development": ["a", "missing"],
        "holdout": ["b"],
        "protocol": {},
        "cutoff": "2026-09-10",
        "profiles": ["original"],
    }
    games = [
        dict(base, id="a", date="2026-09-09"),
        dict(base, id="b", date="2026-09-10"),
        dict(base, id="new", date="2026-09-11"),
    ]
    current = {"games": games, "profiles": ["new_profile"]}
    refreshed = restore_split(source, current)
    assert refreshed["development"] == ["a"]
    assert refreshed["holdout"] == ["b"]
    assert refreshed["excluded"]["development"] == {"missing_game": 1}
    assert refreshed["profiles"] == ["original"]
    assert refreshed["new_frame_games"] == 1
    games[0]["date"] = "2026-09-10"
    with pytest.raises(ValueError, match="crossed"):
        restore_split(source, current)


def test_clock_gate_preserves_first_anchor_and_lexical_uncertainty() -> None:
    clock_game = {
        "control": "600",
        "is_primary": True,
        "records": [
            {
                "ply": 1,
                "raw": {"ms": 30000, "digits": 0},
                "user": True,
                "coverage": "excluded",
                "flags": ["first_for_side"],
            },
            {"ply": 3, "user": True, "coverage": "eligible", "debit_ms": [2000, 1000, 3000]},
        ],
    }
    rows, exclusions = clocks_for_game({"clocks": [1, 3]}, clock_game)
    assert rows == [(3, (29000, 31000), (1000, 3000), 2000)]
    assert exclusions == {"first_for_side": 1}
    move = {"phase": "opening", "before": [1000, "obs"], "loss": 100, "label": "good"}
    groups = band_groups([("a", rows[0][1], rows[0][2], move)], (0.05, 3), (0.02, 0.2))
    assert len(groups["ambiguous_0"]) == 1
    assert len(groups["intermediate"]) == 1


def test_standardized_timing_bootstrap_reweights_common_support() -> None:
    first = {"phase": "opening", "before": [1000, "pos"], "loss": 100, "label": "good"}
    second = dict(first, loss=300, label="mistake")
    endgame = dict(second, phase="endgame", loss=700)
    groups = {"rapid": [("a", first), ("b", endgame)], "intermediate": [("a", second)]}
    result = measurements(groups, "rapid", "intermediate", "loss")
    totals = tally(groups, "rapid", "intermediate", "loss")
    assert result["unadjusted"] == pytest.approx(0.05)
    assert result["adjusted"] == pytest.approx(-0.1)
    assert result["common_counts"] == [1, 1]
    assert contrast(totals["a"] + totals["b"]) == pytest.approx([0.05, -0.1])
    sampled = bootstrap_timing(
        groups, [{"id": "a"}], {"bootstrap_seed": 9512, "bootstrap_replicates": 20}
    )
    assert sampled["rapid/intermediate/loss"][1]["interval"] == pytest.approx([-0.1, -0.1])
    assert sampled["pressure/normal/loss"][1]["interval"] is None
