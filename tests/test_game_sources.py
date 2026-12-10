from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from test_configuration import HEADERS, ORIGIN, payload
from test_games import local_source, profile_id, sample_game

from backend.app import create_app
from backend.modules.games.pgn import MAX_BATCH_BYTES, MAX_FILE_BYTES, MAX_FILES, MAX_GAMES


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_game_summary_counts_games_once_per_provider_and_invalidates_after_restore(
    tmp_path: Path,
) -> None:
    app = create_app(tmp_path / "chessforge.sqlite3")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS) as client,
    ):
        (await client.post("/api/configuration", json=payload())).raise_for_status()
        original = (await client.get("/api/games/summary")).raise_for_status()
        assert original.headers["cache-control"] == "no-store"
        data = original.json()
        assert data["total"] == 0
        assert data["pgn_limits"] == {
            "max_files": MAX_FILES,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_batch_bytes": MAX_BATCH_BYTES,
            "max_games": MAX_GAMES,
            "encodings": ["utf-8", "windows-1252", "iso-8859-1"],
        }
        backup = (await client.post("/api/backups")).raise_for_status().json()
        store = app.state.pgn_import.store
        game = sample_game(profile_id(store.engine))
        store.create(game)
        store.add_source(game.id, local_source())
        store.add_source(game.id, local_source().model_copy(update={"id": uuid4()}))
        populated = (await client.get("/api/games/summary")).raise_for_status().json()
        assert populated["total"] == 1
        assert populated["providers"] == {"chess_com": 1, "lichess": 0, "pgn": 1}
        assert populated["revision"] == data["revision"]
        preview = (
            (await client.post(f"/api/backups/{backup['id']}/preview")).raise_for_status().json()
        )
        (
            await client.post("/api/backups/restore", json={"token": preview["token"]})
        ).raise_for_status()
        restored = (await client.get("/api/games/summary")).raise_for_status().json()
        assert restored["total"] == 0 and restored["revision"] != data["revision"]
