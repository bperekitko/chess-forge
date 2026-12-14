from pathlib import Path
from uuid import uuid4

import chess
import pytest
from httpx import ASGITransport, AsyncClient
from test_analysis_data import move, position, spec
from test_analysis_queue import ORIGIN, request, setup_database

from backend.api.analysis_evidence import principal_variation
from backend.app import create_app
from backend.modules.analysis.models import EvidenceBatch, MoveVerification, PositionEvidence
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


@pytest.mark.anyio
async def test_viewer_derives_san_and_comparability_from_persisted_evidence(tmp_path: Path) -> None:
    db = tmp_path / "evidence.db"
    engine, queue, sample = setup_database(db)
    runs = []
    for depth in (22, 24):
        run = queue.store.create_run(spec(sample))
        before, after = position(0, "e2e4"), position(1, "e7e5")
        reference = position(0, "d2d4", depth=22)
        reference = reference.model_copy(
            update={"lines": [reference.lines[0].model_copy(update={"pv": ["d2d4", "g8f6"]})]}
        )
        forced = position(0, "e2e4", root_move="e2e4", depth=depth)
        queue.store.append(
            run.id,
            EvidenceBatch(
                positions=[before, after, reference, forced],
                moves=[move(1, before, after, black=False)],
                verifications=[
                    MoveVerification(
                        ply=1,
                        verification_id=forced.id,
                        verification_reference_id=reference.id,
                        verification_status="unresolved",
                        unresolved_reason="depth_disagreement",
                    )
                ],
            ),
        )
        runs.append((run.id, reference.id, forced.id))
    engine.dispose()

    app = create_app(db, analysis_executor=None)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as client,
    ):
        for index, (run_id, reference_id, forced_id) in enumerate(runs):
            response = await client.get(f"/api/analysis/runs/{run_id}")
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["principal_variations"][str(reference_id)] == ["d4", "Nf6"]
            assert result["principal_variations"][str(forced_id)] == ["e4"]
            assert result["comparable_plies"] == ([1] if index == 0 else [])
            assert result["moves"][0]["unresolved_reason"] == "depth_disagreement"


@pytest.mark.parametrize(
    ("fen", "pv", "expected"),
    [
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", ["e1g1", "e8c8"], ["O-O", "O-O-O"]),
        ("4k3/P7/8/8/8/8/8/4K3 w - - 0 1", ["a7a8q"], ["a8=Q+"]),
        (chess.STARTING_FEN, ["e2e4", "e7e3"], []),
        (chess.STARTING_FEN, ["0000"], []),
    ],
)
def test_principal_variation_requires_a_fully_legal_line(
    fen: str, pv: list[str], expected: list[str]
) -> None:
    draft = position(0, pv[0])
    line = draft.lines[0].model_copy(update={"pv": pv})
    observation = PositionEvidence(
        **(draft.model_dump(exclude={"lines"}) | {"lines": [line]}),
        run_id=uuid4(),
        fen=fen,
        history_identity="a" * 64,
        search_identity="b" * 64,
    )
    assert principal_variation(observation) == expected
