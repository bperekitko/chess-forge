import logging
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.games.chess_com.client import ProviderError
from backend.modules.games.chess_com.models import (
    SOURCE_ID,
    Account,
    Confirmation,
    Filters,
    RestoreOutcome,
    Review,
    ReviewDecision,
    Status,
    Suppression,
)
from backend.modules.games.chess_com.repository import Conflict, Interrupted
from backend.modules.games.chess_com.service import ChessCom

logger = logging.getLogger(__name__)


async def local_source(request: Request, response: Response) -> AsyncIterator[ChessCom]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.chess_com
    except Conflict as error:
        raise HTTPException(409, str(error)) from None
    except ProviderError as error:
        status = {"rate_limit": 429, "unavailable": 404, "network": 503}.get(error.kind, 502)
        detail = {"message": str(error), "retry_at": error.retry_after}
        raise HTTPException(status, detail) from None
    except Interrupted:
        raise HTTPException(503, "The database changed. Retry the request.") from None
    except SQLAlchemyError:
        logger.exception("Chess.com database operation failed.")
        raise HTTPException(503, "Unable to access the local game source.") from None


Source = Annotated[ChessCom, Depends(local_source)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Limit = Annotated[int, Query(ge=1, le=50)]
GameID = Annotated[str, Path(pattern=SOURCE_ID)]


def chess_com_router() -> APIRouter:
    router = APIRouter(prefix="/api/game-sources/chess-com")

    @router.get("")
    async def status(source: Source) -> Status:
        return await source.status()

    @router.put("/account")
    async def account(selection: Confirmation, source: Source) -> Account:
        return await source.configure(selection)

    @router.put("/filters")
    async def filters(selection: Filters, source: Source) -> Account:
        return await source.filters(selection)

    @router.post("/sync", status_code=202)
    async def sync(source: Source) -> dict[str, str]:
        await source.start()
        return {"status": "accepted"}

    @router.get("/reviews")
    async def reviews(source: Source, offset: Offset = 0, limit: Limit = 25) -> list[Review]:
        return await source.reviews(offset, limit)

    @router.get("/reviews/{review_id}")
    async def review(review_id: UUID, source: Source) -> Review:
        rows = await source.reviews(0, 1, review_id)
        if not rows:
            raise HTTPException(404, "Review is unavailable.")
        return rows[0]

    @router.post("/reviews/{review_id}")
    async def decide(
        review_id: UUID, decision: ReviewDecision, source: Source
    ) -> dict[str, UUID | None]:
        return {"game_id": await source.decide(review_id, decision)}

    @router.delete("/games/{game_id}", status_code=204)
    async def delete_game(game_id: UUID, source: Source) -> None:
        await source.delete_game(game_id)

    @router.get("/suppressed")
    async def suppressed(
        source: Source, offset: Offset = 0, limit: Limit = 25
    ) -> list[Suppression]:
        return await source.suppressions(offset, limit)

    @router.post("/suppressed/{external_id}/restore")
    async def reimport(external_id: GameID, source: Source) -> dict[str, RestoreOutcome]:
        return {"outcome": await source.restore_game(external_id)}

    return router
