from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from test_analysis_data import spec
from test_analysis_queue import ORIGIN, request, setup_database
from test_games import local_source

from backend.app import create_app
from backend.modules.analysis.library import LibraryFilters, read_library
from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.analysis.queue import RequestSpec


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_game_library_filters_sort_and_provenance(tmp_path: Path) -> None:
    path = tmp_path / "library.db"
    engine, queue, game = setup_database(path)
    games = queue.store.games
    games.add_source(game.id, local_source())
    matching = []
    for day, rating in [(2, 1700), (3, 1800), (3, 1800)]:
        item = game.model_copy(
            update={
                "id": uuid4(),
                "played_on": date(2026, 12, day),
                "primary_source": local_source(),
                "user_color": "black",
                "white_name": "Percent%sample",
                "black_rating": rating,
                "time_control": "600+5",
                "result": "0-1",
            }
        )
        games.create(item)
        matching.append(item.id)
    missing = game.model_copy(
        update={
            "id": uuid4(),
            "played_on": None,
            "white_name": None,
            "primary_source": local_source(),
        }
    )
    games.create(missing)
    engine.dispose()

    app = create_app(path, analysis_executor=None)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        query: dict[str, str | int] = {
            "q": "%sample",
            "source": "pgn",
            "color": "black",
            "min_rating": 1700,
            "max_rating": 1800,
            "since": "2026-12-02",
            "until": "2026-12-03",
            "time_control": "600+5",
            "result": "0-1",
            "included": "true",
            "coverage": "without_analysis",
            "sort": "rating",
            "limit": 1,
        }
        seen: list[str] = []
        for page in range(1, 5):
            response = await client.get("/api/games", params=query | {"page": page})
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["total"] == 3
            seen.extend(row["id"] for row in result["games"])
        assert seen == [str(item) for item in [*sorted(matching[1:]), matching[0]]]

        response = await client.get("/api/games", params={"source": "pgn", "sort": "oldest"})
        first, *_, last = response.json()["games"]
        assert first["id"] == str(game.id)
        assert first["provider"] == "chess_com"
        assert first["providers"] == ["chess_com", "pgn"]
        assert last["id"] == str(missing.id)
        assert last["white_name"] is last["played_on"] is last["result"] is None
        assert last["time_control"] is last["white_rating"] is last["active_job"] is None
        assert (await client.get("/api/games?limit=101")).status_code == 422
        assert (await client.get("/api/games?min_rating=2000&max_rating=1000")).status_code == 422


@pytest.mark.anyio
async def test_standard_batch_and_diagnostics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "batch.db"
    engine, queue, game = setup_database(path)
    store = queue.store
    other = game.model_copy(update={"id": uuid4(), "primary_source": local_source()})
    store.games.create(other)
    run = store.create_run(spec(other))
    store.append(
        run.id,
        EvidenceBatch(lifecycle=Lifecycle(status="completed", completed_at_ms=200)),
    )
    engine.dispose()
    app = create_app(path, analysis_executor=None)

    async def prepare(*args: object) -> RequestSpec:
        return request(game)

    url = "/api/analysis/jobs/standard/batch"
    inclusion = f"/api/games/{other.id}/diagnostics"
    headers = {"origin": ORIGIN}
    first = {"game_id": str(game.id)}
    second = {"game_id": str(other.id)}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        unavailable = await client.post(url, json=[first], headers=headers)
        assert unavailable.status_code == 409 and "Select a validated Stockfish" in unavailable.text
        monkeypatch.setattr("backend.api.analysis_queue.prepare_request", prepare)
        conflict = await client.post(url, json=[first, second], headers=headers)
        assert conflict.status_code == 409 and "Confirm fresh reanalysis" in conflict.text
        active_queue = app.state.analysis_worker.queue
        assert active_queue.list_jobs(0, 100) == []
        assert (await client.post(url, json=[first] * 101, headers=headers)).status_code == 422
        assert (await client.post(url, json=[first, first], headers=headers)).status_code == 422
        result = await client.post(url, json=[first, second | {"fresh": True}], headers=headers)
        assert result.status_code == 201, result.text
        assert [row["run"]["game_id"] for row in result.json()] == [str(game.id), str(other.id)]
        jobs = active_queue.list_jobs(0, 100)
        assert len(jobs) == 2 and not jobs[0].fresh and jobs[1].fresh
        conflict = await client.post(url, json=[second | {"fresh": True}], headers=headers)
        assert conflict.status_code == 409 and "active job already exists" in conflict.text
        assert len(active_queue.list_jobs(0, 100)) == 2

        assert (
            await client.patch(inclusion, json={"included": False}, headers=headers)
        ).status_code == 204
        page = read_library(active_queue.store, LibraryFilters(included=False))
        [row] = page.games
        assert row.id == other.id and row.active_job == "queued" and row.has_completed_run
        recorded = active_queue.store.games.get(other.id)
        assert recorded == other.model_copy(update={"included_in_diagnostics": False})
        assert run.id in {entry.id for entry in active_queue.store.history(other.id)}

        async with app.state.engines.gate.enter(exclusive=True) as granted:
            assert granted
            assert (await client.get("/api/games")).status_code == 503
            assert (await client.post(url, json=[first], headers=headers)).status_code == 503
            assert (
                await client.patch(inclusion, json={"included": True}, headers=headers)
            ).status_code == 503
        assert (
            await client.patch(inclusion, json={"included": True}, headers=headers)
        ).status_code == 204
        assert not read_library(active_queue.store, LibraryFilters(included=False)).games
