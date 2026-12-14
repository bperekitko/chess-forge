from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from test_analysis_queue import ORIGIN, request, setup_database

from backend.app import create_app
from backend.modules.games.models import Move


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_replay_special_moves_without_engine(tmp_path: Path) -> None:
    db = tmp_path / "replay.db"
    engine, queue, sample = setup_database(db)
    fixtures = [
        # Black moves first on move 23. White captures en passant, then promotes.
        (
            "4k3/P2p4/8/4P3/8/8/8/4K3 b - - 0 23",
            [("d5", "d7d5"), ("exd6", "e5d6"), ("Kf7", "e8f7"), ("a8=Q", "a7a8q")],
            [
                "4k3/P7/8/3pP3/8/8/8/4K3",
                "4k3/P7/3P4/8/8/8/8/4K3",
                "8/P4k2/3P4/8/8/8/8/4K3",
                "Q7/5k2/3P4/8/8/8/8/4K3",
            ],
        ),
        (
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            [("O-O", "e1g1"), ("O-O-O", "e8c8")],
            ["r3k2r/8/8/8/8/8/8/R4RK1", "2kr3r/8/8/8/8/8/8/R4RK1"],
        ),
        (
            sample.initial_fen,
            [("f3", "f2f3"), ("e5", "e7e5"), ("g4", "g2g4"), ("Qh4#", "d8h4")],
            [
                "rnbqkbnr/pppppppp/8/8/8/5P2/PPPPP1PP/RNBQKBNR",
                "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR",
                "rnbqkbnr/pppp1ppp/8/4p3/6P1/5P2/PPPPP2P/RNBQKBNR",
                "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR",
            ],
        ),
    ]
    games = []
    for fen, moves, _ in fixtures:
        game = sample.model_copy(
            update={
                "id": uuid4(),
                "initial_fen": fen,
                "primary_source": sample.primary_source.model_copy(
                    update={"id": uuid4(), "external_id": str(uuid4())}
                ),
                "moves": tuple(
                    Move(ply=ply, san=san, uci=uci) for ply, (san, uci) in enumerate(moves, 1)
                ),
            }
        )
        queue.store.games.create(game)
        games.append(game)
    job = queue.enqueue([request(sample)])[0]
    engine.dispose()

    app = create_app(db, analysis_executor=None)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        for index, (game, (_, _, expected)) in enumerate(zip(games, fixtures, strict=True)):
            response = await client.get(f"/api/games/{game.id}/replay")
            assert response.status_code == 200, response.text
            assert response.headers["cache-control"] == "no-store"
            initial, *positions = response.json()
            assert [position["placement"] for position in positions] == expected
            if index == 0:
                assert (initial["turn"], initial["fullmove"]) == ("black", 23)
                assert (positions[0]["turn"], positions[0]["fullmove"]) == ("white", 24)
            if index == 2:
                assert positions[-1]["check_square"] == "e1"
                assert positions[-1]["mate"] is True

        assert (await client.get(f"/api/games/{uuid4()}/replay")).status_code == 404
        history = (await client.get(f"/api/games/{sample.id}/analysis")).json()
        assert [(run["id"], run["job_status"]) for run in history] == [(str(job.run.id), "queued")]
