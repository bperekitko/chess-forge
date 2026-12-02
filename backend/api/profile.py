import logging

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.profile.schema import Configuration, SavedConfiguration, SetupState
from backend.modules.profile.store import ConfigurationConflict, ProfileStore

logger = logging.getLogger(__name__)


def configuration_router() -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/configuration")
    def get_configuration(request: Request, response: Response) -> SetupState:
        store: ProfileStore = request.app.state.profile_store
        response.headers["Cache-Control"] = "no-store"
        try:
            return SetupState(configuration=store.get())
        except SQLAlchemyError:
            logger.exception("Could not read local configuration")
            raise HTTPException(503, "Unable to load configuration.") from None

    @router.post("/configuration")
    def complete_onboarding(
        data: Configuration,
        request: Request,
        response: Response,
    ) -> SavedConfiguration:
        store: ProfileStore = request.app.state.profile_store
        response.headers["Cache-Control"] = "no-store"
        try:
            return store.create(data)
        except ConfigurationConflict:
            raise HTTPException(409, "Setup is already complete.") from None
        except SQLAlchemyError:
            logger.exception("Could not complete local setup")
            raise HTTPException(503, "Unable to save configuration.") from None

    @router.put("/configuration")
    def update_configuration(
        data: SavedConfiguration,
        request: Request,
        response: Response,
    ) -> SavedConfiguration:
        store: ProfileStore = request.app.state.profile_store
        response.headers["Cache-Control"] = "no-store"
        try:
            return store.save(data)
        except ConfigurationConflict:
            raise HTTPException(
                409, "Configuration has changed. Reload the saved settings."
            ) from None
        except SQLAlchemyError:
            logger.exception("Could not save local settings")
            raise HTTPException(503, "Unable to save configuration.") from None

    return router
