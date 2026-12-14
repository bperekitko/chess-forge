from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from backend.modules.analysis.models import RunEvidence, RunSummary
from backend.modules.analysis.overview import Corpus, read_corpus
from backend.modules.analysis.store import AnalysisStore
from backend.modules.games.models import Game


def analysis_evidence_router() -> APIRouter:
    router = APIRouter()

    @router.get("/api/analysis/overview")
    def overview(request: Request, response: Response) -> Corpus:
        response.headers["Cache-Control"] = "no-store"
        return read_corpus(request.app.state.analysis_store)

    @router.get("/api/games/{game_id}")
    def game(game_id: UUID, request: Request, response: Response) -> Game:
        response.headers["Cache-Control"] = "no-store"
        store: AnalysisStore = request.app.state.analysis_store
        record = store.games.get(game_id)
        if record is None:
            raise HTTPException(404, "Game does not exist.")
        return record

    @router.get("/api/games/{game_id}/analysis")
    def history(game_id: UUID, request: Request, response: Response) -> list[RunSummary]:
        response.headers["Cache-Control"] = "no-store"
        store: AnalysisStore = request.app.state.analysis_store
        return store.history(game_id)

    @router.get("/api/analysis/runs/{run_id}")
    def evidence(run_id: UUID, request: Request, response: Response) -> RunEvidence:
        response.headers["Cache-Control"] = "no-store"
        store: AnalysisStore = request.app.state.analysis_store
        result = store.read(run_id)
        if result is None:
            raise HTTPException(404, "Analysis run does not exist.")
        return result

    return router
