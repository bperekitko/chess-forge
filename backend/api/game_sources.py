from typing import get_args
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import distinct, func, select

from backend.modules.games.models import Provider
from backend.modules.games.pgn import (
    MAX_BATCH_BYTES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_GAMES,
    Encoding,
)
from backend.modules.games.store import GameStore


class PGNLimits(BaseModel):
    max_files: int
    max_file_bytes: int
    max_batch_bytes: int
    max_games: int
    encodings: list[Encoding]


class GameSummary(BaseModel):
    total: int
    providers: dict[Provider, int]
    revision: UUID
    pgn_limits: PGNLimits


def game_sources_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/games/summary")
    def summary(request: Request, response: Response) -> GameSummary:
        response.headers["Cache-Control"] = "no-store"
        store: GameStore = request.app.state.pgn_import.store
        sources = store.sources.c
        providers: dict[Provider, int] = dict.fromkeys(get_args(Provider), 0)
        with store.engine.begin() as connection:
            total = connection.scalar(select(func.count()).select_from(store.games))
            counts = connection.execute(
                select(sources.provider, func.count(distinct(sources.game_id))).group_by(
                    sources.provider
                )
            )
            for provider, count in counts:
                providers[provider] = count
        return GameSummary(
            total=total or 0,
            providers=providers,
            revision=request.app.state.game_sources_revision,
            pgn_limits=PGNLimits(
                max_files=MAX_FILES,
                max_file_bytes=MAX_FILE_BYTES,
                max_batch_bytes=MAX_BATCH_BYTES,
                max_games=MAX_GAMES,
                encodings=list(get_args(Encoding)),
            ),
        )

    return router
