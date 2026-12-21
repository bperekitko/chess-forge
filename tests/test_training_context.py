from datetime import date
from pathlib import Path
from typing import Any

import pytest
from test_analysis_data import move, position, spec
from test_calendar import ROOT, detail, outcome
from test_configuration import HEADERS
from test_games import profile_id, sample_game
from test_planner import DAY, REST
from test_session import Clock, running_app, seed

from backend.modules.analysis.models import EvidenceBatch, Lifecycle, SearchLine
from backend.modules.analysis.store import AnalysisStore
from backend.modules.games.models import Move
from backend.modules.games.store import GameStore
from backend.modules.planner.interchange import TrainingContextV2


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def recorded_context(database: Path) -> dict[str, Any]:
    async with running_app(database, Clock()) as (client, sessions):
        await seed(client)
        sessions.today = lambda: date.fromisoformat(REST)
        day = await detail(client)
        exercise_id = day["mission"]["exercises"][0]["id"]
        request = {
            "revision": 0,
            "mission_id": day["mission"]["id"],
            "version_id": day["version_id"],
            "exercises": [outcome(exercise_id)],
        }
        created = await client.post(f"{ROOT}/{DAY}/manual", json=request, headers=HEADERS)
        assert created.status_code == 201, created.text
        event = created.json()
        corrected = await client.post(
            f"{ROOT}/sessions/{event['after']['id']}/corrections",
            json={
                "revision": event["id"],
                "exercises": [
                    outcome(exercise_id, active_ms=0)
                    | {"notes": "Check for forks. token=hidden /home/demo/private"}
                ],
            },
            headers=HEADERS,
        )
        assert corrected.is_success, corrected.text

        games = GameStore(sessions.engine)
        store = AnalysisStore(games)
        original = sample_game(profile_id(sessions.engine))
        pgn = (
            '[TimeControl "600"]\n[Result "1-0"]\n\n'
            "1. e4 {[%clk 0:09:57]} e5 2. Nf3 {[%clk 0:09:54]} Nc6 1-0"
        )
        source = original.primary_source.model_copy(
            update={
                "original_pgn": pgn,
                "source_metadata": {
                    "provider": {
                        "pgn": pgn,
                        "rules": "chess",
                        "time_class": "rapid",
                        "time_control": "600",
                        "rated": True,
                        "white": {"result": "win"},
                        "black": {"result": "resigned"},
                    }
                },
            }
        )
        game = original.model_copy(
            update={
                "result": "1-0",
                "termination": "resignation",
                "white_name": "Private player",
                "black_name": "Private rival",
                "time_control": "600",
                "time_class": "rapid",
                "rated": True,
                "initial_clock_ms": 600_000,
                "moves": (
                    original.moves[0].model_copy(update={"clock_remaining_ms": 597_000}),
                    original.moves[1],
                    Move(ply=3, san="Nf3", uci="g1f3", clock_remaining_ms=594_000),
                    Move(ply=4, san="Nc6", uci="b8c6"),
                ),
                "primary_source": source,
            }
        )
        games.create(game)
        run_spec = spec(game)
        config = run_spec.configuration.model_copy(update={"options": {"Custom": "/opt/private"}})
        run = store.create_run(run_spec.model_copy(update={"configuration": config}))
        before, after = [
            position(index, uci, cp=cp).model_copy(
                update={
                    "configuration": config,
                    "search_protocol": "uci-newgame-standard-v1",
                    "lines": [
                        SearchLine(
                            rank=1,
                            pv=[uci],
                            cp=cp,
                            wins=wins,
                            draws=0,
                            losses=1000 - wins,
                            attained_depth=16,
                        )
                    ],
                }
            )
            for index, uci, cp, wins in ((0, "e2e4", 80, 700), (1, "e7e5", 40, 500))
        ]
        store.append(
            run.id,
            EvidenceBatch(
                positions=[before, after],
                moves=[move(1, before, after, black=False)],
                lifecycle=Lifecycle(status="completed", completed_at_ms=200),
            ),
        )

        response = await client.get("/api/planner/training-context")
        assert response.is_success, response.text
        assert response.headers["cache-control"] == "no-store"
        export = TrainingContextV2.model_validate_json(response.content)
        assert len(export.training_history) == 1
        training = export.training_history[0]
        assert training.manual and training.corrected
        latest = corrected.json()["after"]
        assert training.planned_minutes == latest["planned_minutes"]
        assert training.active_ms == latest["active_ms"] == 0
        assert training.completion_percentage == latest["completion_percentage"]
        execution = training.exercises[0]
        assert execution.active_ms == 0
        assert execution.status == "completed"
        assert execution.result == "5 correct"
        assert execution.difficulty == 3
        assert execution.notes == "Check for forks. … …"
        for private in (
            "Private player",
            "Private rival",
            "test-player",
            "live:123",
            "/home/demo",
            "/opt/private",
            "token=hidden",
            "original_pgn",
        ):
            assert private not in response.text

        data: dict[str, Any] = response.json()
        performance = data["game_performance"]
        analytical = data["analytical_provenance"]
        report = (await client.get("/api/analysis/performance?dashboard=true")).json()
        assert (
            performance["source_results"]["metrics"]
            == report["source_results"]["current"]["metrics"]
        )
        selected = performance["selected_cohort_results"]
        for key in ("metrics", "coverage"):
            assert selected[key] == report["current"][key]
        for key in ("means", "frequencies", "coverage"):
            assert selected["time_analytics"][key] == report["current"]["time_analytics"][key]
        opening = selected["phase_analytics"]["phases"]["opening"]
        expected = report["current"]["phase_analytics"]["phases"]["opening"]
        for key in ("numerator", "denominator", "value", "supported"):
            assert opening["loss"][key] == expected["loss"][key]
        assert selected["phase_analytics"]["endgame_material"] == {"grouped": []}
        assert selected["rating"]["observation_count"] == 0
        assert "observations" not in selected["rating"]
        assert "rapid_vs_intermediate" not in selected["time_analytics"]
        metrics = selected["metrics"]
        assert metrics["loss"]["value"] == pytest.approx(20)
        assert metrics["loss"]["denominator"] == 1
        debit = selected["time_analytics"]["means"]["debit_seconds"]
        assert debit["numerator"] == 3
        assert debit["denominator"] == 1
        assert debit["value"] is None
        assert metrics["loss_result"]["value"] == 0
        assert metrics["time_forfeit"]["value"] == 0
        assert metrics["recovered"]["value"] is None
        assert metrics["recovered"]["denominator"] == 0
        assert analytical["selected_cohort"] == report["selected_cohort"]
        assert analytical["selected_profile"] == report["selected_profile"]
        assert "evidence" not in performance
        for private_id in (game.id, run.id, before.id, after.id):
            assert private_id.hex not in response.text and str(private_id) not in response.text
        weakness = performance["weakness_observations"]
        assert weakness["coverage"]["selected_decisions"] == 2
        assert weakness["metrics"]["opening"]["known"] == 1
        assert weakness["metrics"]["opening"]["rate"] is None
        assert "observations" not in weakness
        assert "allowed_mate_in_one" not in weakness["metrics"]
        assert analytical["performance_method"]["resampling"] == "not_computed"
        return data


@pytest.mark.anyio
async def test_context_exports_corrected_training_and_aggregate_metrics(
    tmp_path: Path,
) -> None:
    await recorded_context(tmp_path / "context.db")
