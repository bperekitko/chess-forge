import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import HTTPException, Response
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.games.online_repository import Conflict, Interrupted
from backend.modules.games.online_runtime import ProviderError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def source_errors(response: Response, provider: str) -> AsyncIterator[None]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield
    except Conflict as error:
        raise HTTPException(409, str(error)) from None
    except ProviderError as error:
        status = {"rate_limit": 429, "unavailable": 404, "network": 503}.get(error.kind, 502)
        detail = {"message": str(error), "retry_at": error.retry_after}
        raise HTTPException(status, detail) from None
    except Interrupted:
        raise HTTPException(503, "The database changed. Retry the request.") from None
    except SQLAlchemyError:
        logger.exception("%s database operation failed.", provider)
        raise HTTPException(503, "Unable to access the local game source.") from None
