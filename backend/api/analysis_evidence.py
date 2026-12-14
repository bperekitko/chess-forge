from typing import Annotated
from uuid import UUID

import chess
from fastapi import APIRouter, HTTPException, Query, Request, Response

from backend.modules.analysis.library import LibraryFilters, LibraryPage, read_library
from backend.modules.analysis.models import RunEvidence, RunSummary
from backend.modules.analysis.overview import Corpus, read_corpus
from backend.modules.analysis.queue import Status
from backend.modules.analysis.store import AnalysisError, AnalysisStore, source_boards
from backend.modules.games.models import Color, Game, GameRecord


class DiagnosticInclusion(GameRecord):
    included: bool


class ExplorerRun(RunSummary):
    job_status: Status | None


class ReplayPosition(GameRecord):
    placement: str
    turn: Color
    fullmove: int
    check_square: str | None
    mate: bool


def analysis_evidence_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/analysis/overview")
    def overview(request: Request, response: Response) -> Corpus:
        response.headers["Cache-Control"] = "no-store"
        return read_corpus(request.app.state.analysis_store)

    @router.get("/api/games")
    def library(
        filters: Annotated[LibraryFilters, Query()], request: Request, response: Response
    ) -> LibraryPage:
        response.headers["Cache-Control"] = "no-store"
        return read_library(request.app.state.analysis_store, filters)

    @router.patch("/api/games/{game_id}/diagnostics", status_code=204)
    async def diagnostics(game_id: UUID, data: DiagnosticInclusion, request: Request) -> Response:
        store: AnalysisStore = request.app.state.analysis_store
        try:
            updated = await store.admitted(
                lambda: store.games.set_diagnostic_inclusion(game_id, included=data.included)
            )
        except AnalysisError as error:
            raise HTTPException(503, str(error)) from None
        if not updated:
            raise HTTPException(404, "Game does not exist.")
        return Response(status_code=204, headers={"Cache-Control": "no-store"})

    @router.get("/api/games/{game_id}")
    def game(game_id: UUID, request: Request, response: Response) -> Game:
        response.headers["Cache-Control"] = "no-store"
        store: AnalysisStore = request.app.state.analysis_store
        record = store.games.get(game_id)
        if record is None:
            raise HTTPException(404, "Game does not exist.")
        return record

    @router.get("/api/games/{game_id}/replay")
    def replay(game_id: UUID, request: Request, response: Response) -> list[ReplayPosition]:
        record = game(game_id, request, response)
        try:
            boards = source_boards(record)
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        return [
            ReplayPosition(
                placement=board.board_fen(),
                turn="white" if board.turn else "black",
                fullmove=board.fullmove_number,
                check_square=chess.square_name(king)
                if board.is_check() and (king := board.king(board.turn)) is not None
                else None,
                mate=board.is_checkmate(),
            )
            for board in boards
        ]

    @router.get("/api/games/{game_id}/analysis")
    def history(game_id: UUID, request: Request, response: Response) -> list[ExplorerRun]:
        response.headers["Cache-Control"] = "no-store"
        store: AnalysisStore = request.app.state.analysis_store
        active = request.app.state.analysis_worker.queue.active_game_jobs(game_id)
        return [
            ExplorerRun(**run.model_dump(), job_status=active.get(run.id))
            for run in store.history(game_id)
        ]

    @router.get("/api/analysis/runs/{run_id}")
    def evidence(run_id: UUID, request: Request, response: Response) -> RunEvidence:
        response.headers["Cache-Control"] = "no-store"
        store: AnalysisStore = request.app.state.analysis_store
        result = store.read(run_id)
        if result is None:
            raise HTTPException(404, "Analysis run does not exist.")
        return result

    return router
