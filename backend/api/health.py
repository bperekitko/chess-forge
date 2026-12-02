import logging

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


def health_router(engine: Engine) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    def health(response: Response) -> dict[str, str]:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1")).scalar_one()
        except SQLAlchemyError:
            logger.exception("Database health check failed")
            raise HTTPException(
                status_code=503,
                detail="Database unavailable",
                headers={"Cache-Control": "no-store"},
            ) from None
        response.headers["Cache-Control"] = "no-store"
        return {"status": "ok"}

    return router
