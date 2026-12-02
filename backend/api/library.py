import logging
from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from backend.modules.library.models import Resource, ResourceFilters, ResourceInput
from backend.modules.library.store import ResourceStore

logger = logging.getLogger(__name__)


def local_store(request: Request, response: Response) -> Iterator[ResourceStore]:
    response.headers["Cache-Control"] = "no-store"
    try:
        yield request.app.state.resource_store
    except SQLAlchemyError:
        logger.exception("Could not access the local resource library")
        raise HTTPException(503, "Unable to access the local resource library.") from None


LibraryStore = Annotated[ResourceStore, Depends(local_store)]


def library_router() -> APIRouter:
    router = APIRouter(prefix="/api/resources")

    @router.get("")
    def list_resources(
        filters: Annotated[ResourceFilters, Query()], store: LibraryStore
    ) -> list[Resource]:
        return store.list(filters)

    @router.get("/{resource_id}")
    def get_resource(resource_id: UUID, store: LibraryStore) -> Resource:
        resource = store.get(resource_id)
        if resource is None:
            raise HTTPException(404, "Resource not found.")
        return resource

    @router.post("", status_code=201)
    def create_resource(data: ResourceInput, store: LibraryStore) -> Resource:
        return store.create(data)

    @router.put("/{resource_id}")
    def update_resource(resource_id: UUID, data: ResourceInput, store: LibraryStore) -> Resource:
        resource = store.update(resource_id, data)
        if resource is None:
            raise HTTPException(404, "Active resource not found.")
        return resource

    @router.post("/{resource_id}/archive", status_code=204)
    def archive_resource(resource_id: UUID, store: LibraryStore) -> None:
        if not store.archive(resource_id):
            raise HTTPException(404, "Resource not found.")

    return router
