import json
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from pydantic import ValidationError
from test_analysis_data import move, position, spec
from test_analysis_queue import setup_database
from test_games import local_source

from backend.api.performance import performance_router
from backend.modules.analysis.models import EvidenceBatch, Lifecycle, SearchLimits, SearchLine
from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.performance.report import GameSample, difference_report, window_report

ROUTE = "/api/analysis/performance"


def test_api_keeps_one_latest_profile_and_links_exact_move_evidence(tmp_path: Path) -> None:
    db = tmp_path / "performance.sqlite3"
    engine, queue, game = setup_database(db)
    store = queue.store
    # The archived game has one player decision. Add a linked import without adding a game.
    store.games.add_source(
        game.id, local_source().model_copy(update={"id": uuid4(), "pgn_game_number": 12})
    )
    for completion in (150, 200):
        run = store.create_run(spec(game).model_copy(update={"created_at_ms": completion - 20}))
        a, b = position(0, "e2e4", cp=80), position(1, "e7e5", cp=40)
        a = a.model_copy(
            update={
                "search_protocol": "uci-newgame-standard-v1",
                "lines": [
                    SearchLine(
                        rank=1, pv=["e2e4"], cp=80, wins=700, draws=0, losses=300, attained_depth=16
                    )
                ],
            }
        )
        b = b.model_copy(
            update={
                "search_protocol": "uci-newgame-standard-v1",
                "lines": [
                    SearchLine(
                        rank=1, pv=["e7e5"], cp=40, wins=500, draws=0, losses=500, attained_depth=16
                    )
                ],
            }
        )
        stored_move = move(1, a, b, black=False).model_copy(
            update={"preliminary_classification": "mistake"}
        )
        store.append(
            run.id,
            EvidenceBatch(
                positions=[a, b],
                moves=[stored_move],
                lifecycle=Lifecycle(status="completed", completed_at_ms=completion),
            ),
        )
    failed = store.create_run(spec(game).model_copy(update={"created_at_ms": 201}))
    store.append(
        failed.id,
        EvidenceBatch(
            lifecycle=Lifecycle(status="failed", failure="Interrupted", completed_at_ms=202)
        ),
    )
    router = performance_router(db)
    (route,) = (r for r in router.routes if isinstance(r, APIRoute) and r.path == ROUTE)
    (details,) = (r for r in router.routes if isinstance(r, APIRoute) and "/evidence/" in r.path)
    assert route.path == ROUTE and route.methods == {"GET"}
    response = route.endpoint(PerformanceFilters(player_id=game.profile_id, provider="chess_com"))
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    summary = json.loads(response.body)
    assert summary["status"] == "ready"
    assert summary["current"]["population"] == 1
    stats = summary["current"]["metrics"]
    assert stats["loss"]["value"] == pytest.approx(20)
    assert stats["loss"]["denominator"] == 1
    assert stats["acpl"]["value"] == 40
    assert stats["preliminary_major"]["numerator"] == 1
    assert stats["missed"]["observable_bounds"] == [100, 100]
    assert stats["loss"]["uncertainty"] is None
    assert not stats["loss"]["supported"]
    assert summary["current"]["games"][0]["run_id"] == run.id.hex
    phase = summary["current"]["phase_analytics"]
    assert phase["phases"]["opening"]["loss"]["numerator"] == 400
    assert phase["phases"]["opening"]["preliminary_major"]["numerator"] == 1
    assert phase["first_opening_error"]["rate"]["numerator"] == 1
    phase_opening = summary["current"]["games"][0]["phase_opening"]
    assert phase_opening["first_error"]["before"] == [1400, a.id.hex]
    assert phase_opening["checkpoints"]["10"]["status"] == "ended_early"
    detail_response = route.endpoint(
        PerformanceFilters(player_id=game.profile_id, provider="chess_com", evidence_game=game.id)
    )
    detail = json.loads(detail_response.body)
    assert detail["manifest_id"] == summary["manifest_id"]
    evidence = detail["current"]["games"][0]["evidence"]["moves"][0]
    assert evidence["before"] == [1400, a.id.hex]
    assert evidence["after"] == [1000, b.id.hex]
    assert evidence["concentration_top"] is True
    assert evidence["viewer_url"] == f"/analysis/games/{game.id}?run={run.id}&ply=1"
    assert evidence["phase"] == "opening"
    assert evidence["phase_strata"] == ["opening", "opening/interior"]
    assert response.headers["x-performance-cache"] == "miss"
    assert (
        route.endpoint(PerformanceFilters(player_id=game.profile_id, provider="chess_com")).headers[
            "x-performance-cache"
        ]
        == "hit"
    )
    evidence_only = json.loads(details.endpoint(summary["manifest_id"], game.id).body)
    assert evidence_only["evidence"]["moves"][0] == evidence

    # The dashboard keeps source outcomes from a second group without pooling the engine evidence.
    other = game.model_copy(
        update={
            "id": uuid4(),
            "primary_source": local_source(),
            "moves": (
                game.moves[0].model_copy(update={"san": "d4", "uci": "d2d4", "fen_after": None}),
            ),
            "result": "1/2-1/2",
        }
    )
    store.games.create(other)
    dashboard = json.loads(route.endpoint(PerformanceFilters(dashboard=True)).body)
    assert dashboard["status"] == "ready"
    assert len(dashboard["cohorts"]) == 2
    assert dashboard["current"]["population"] == 1
    assert dashboard["current"]["metrics"]["loss"]["denominator"] == 1
    assert dashboard["current"]["games"][0]["top_loss_rank"] == 1
    assert dashboard["current"]["games"][0]["contributions"]["first_error_rate"] == [1, 1]
    source_results = dashboard["source_results"]["current"]
    assert source_results["population"] == 2
    assert source_results["metrics"]["score"]["value"] == 50
    assert source_results["metrics"]["time_forfeit"]["value"] is None
    source_detail = json.loads(details.endpoint(dashboard["manifest_id"], other.id).body)
    assert source_detail["evidence"]["viewer_url"] == f"/analysis/games/{other.id}"
    engine_detail = json.loads(details.endpoint(dashboard["manifest_id"], game.id).body)
    assert engine_detail["evidence"]["moves"][0]["notation"] == "1.e4"

    replacement = store.create_run(spec(game).model_copy(update={"created_at_ms": 203}))
    store.append(
        replacement.id,
        EvidenceBatch(
            positions=[position(0, "e2e4"), position(1, "e7e5")],
            lifecycle=Lifecycle(status="completed", completed_at_ms=204),
        ),
    )
    with pytest.raises(HTTPException) as stale:
        details.endpoint(summary["manifest_id"], game.id)
    assert stale.value.status_code == 409
    updated = route.endpoint(PerformanceFilters(player_id=game.profile_id, provider="chess_com"))
    assert updated.headers["x-performance-cache"] == "miss"
    assert json.loads(updated.body)["current"]["games"][0]["run_id"] == replacement.id.hex
    with pytest.raises(ValidationError, match="requires both"):
        PerformanceFilters(compare=True)
    with pytest.raises(ValidationError, match="outside"):
        PerformanceFilters(compare=True, since=date(1, 1, 1), until=date(1, 1, 3))
    engine.dispose()


def test_metric_floors_and_session_resampling_preserve_entire_games() -> None:
    def samples(loss: int) -> list[GameSample]:
        result = []
        for n in range(20):
            game = {
                "id": str(n),
                "fingerprint": str(n),
                "date": date(2026, 12, 1).isoformat(),
                "color": "white",
                "start": n * 1000,
                "end": n * 1000 + 500,
                "run": {"id": str(n)},
                "source": str(n),
                "analysis_exclusion": None,
                "result": None,
                "termination": None,
            }
            sample = GameSample(game, band="even", gap=0)
            for _ in range(5):
                sample.add("loss", loss + n)
                sample.losses[loss + n] += 1
            sample.add("acpl", 30)
            result.append(sample)
        return result

    current = samples(100)
    previous = samples(10)
    a, b = window_report(current, None, {}), window_report(previous, None, {})
    assert a["metrics"]["loss"]["supported"] is True
    assert a["metrics"]["loss"]["denominator"] == 100
    assert a["metrics"]["loss"]["uncertainty"]["defined"] == 2000
    assert a["metrics"]["acpl"]["supported"] is False
    difference_report(current, previous, a, b, True)
    comparison = a["metrics"]["loss"]["comparison"]
    assert comparison["delta"] == pytest.approx(4.5)
    assert comparison["game_uncertainty"]["interval"][0] > 0
    assert comparison["session_uncertainty"]["degenerate"] is True
    assert comparison["direction"] is None


def test_time_limited_profile_requires_a_single_attained_depth(tmp_path: Path) -> None:
    db = tmp_path / "time-limited.sqlite3"
    engine, queue, game = setup_database(db)
    store = queue.store
    run = store.create_run(spec(game).model_copy(update={"search": SearchLimits(time_ms=500)}))
    positions = [
        position(index, pv).model_copy(
            update={
                "requested_depth": None,
                "attained_depth": depth,
                "time_ms": 500,
                "search_protocol": "uci-newgame-standard-v1",
                "lines": [
                    SearchLine(
                        rank=1, pv=[pv], cp=30, wins=700, draws=0, losses=300, attained_depth=depth
                    )
                ],
            }
        )
        for index, pv, depth in ((0, "e2e4", 14), (1, "e7e5", 15))
    ]
    store.append(
        run.id,
        EvidenceBatch(
            positions=positions, lifecycle=Lifecycle(status="completed", completed_at_ms=200)
        ),
    )
    (route,) = (
        r for r in performance_router(db).routes if isinstance(r, APIRoute) and r.path == ROUTE
    )
    discovery = json.loads(route.endpoint(PerformanceFilters()).body)
    assert discovery["status"] == "select_depth"
    (cohort,) = discovery["cohorts"].values()
    (profile,) = cohort["profiles"].values()
    assert profile["attained_depths"] == [14, 15]
    selected = json.loads(route.endpoint(PerformanceFilters(attained_depth=14)).body)
    assert selected["status"] == "ready"
    assert selected["current"]["metrics"]["loss"]["denominator"] == 0
    assert selected["current"]["games"][0]["run_id"] == run.id.hex
    automatic = json.loads(route.endpoint(PerformanceFilters(dashboard=True)).body)
    assert automatic["status"] == "ready"
    assert automatic["selected_depth"] == 15
    unsupported = json.loads(route.endpoint(PerformanceFilters(attained_depth=16)).body)
    assert unsupported["status"] == "unavailable_depth"
    engine.dispose()
