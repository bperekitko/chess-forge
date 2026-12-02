from collections.abc import Sequence
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.engine import RowMapping

from backend.modules.library.catalogue import CATALOGUE
from backend.modules.library.models import Resource, ResourceFilters, ResourceInput

ACCESS_FIELDS = {"availability", "access_status"}


class ResourceStore:
    def __init__(self, engine: sa.Engine) -> None:
        self.engine = engine
        metadata = sa.MetaData()
        self.resource = sa.Table(
            "resource",
            metadata,
            sa.Column("id", sa.Uuid(), primary_key=True),
            autoload_with=engine,
        )
        self.access = sa.Table(
            "resource_access",
            metadata,
            sa.Column("resource_id", sa.Uuid(), primary_key=True),
            autoload_with=engine,
        )
        self.selection = sa.select(
            self.resource, self.access.c.availability, self.access.c.access_status
        ).join(self.access, self.resource.c.id == self.access.c.resource_id)

    def seed(self) -> None:
        with self.engine.begin() as connection:
            for resource in CATALOGUE:
                connection.execute(
                    insert(self.resource)
                    .values(**resource.model_dump(exclude=ACCESS_FIELDS))
                    .on_conflict_do_nothing(index_elements=["id"])
                )
                connection.execute(
                    insert(self.access)
                    .values(resource_id=resource.id, **resource.model_dump(include=ACCESS_FIELDS))
                    .on_conflict_do_nothing(index_elements=["resource_id"])
                )

    def list(self, filters: ResourceFilters) -> list[Resource]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                self.selection.where(self.resource.c.archived == filters.archived)
            ).mappings()
            resources = [Resource.model_validate(row) for row in rows]
        return sorted(
            (resource for resource in resources if filters.includes(resource)),
            key=lambda resource: (resource.name.casefold(), resource.id),
        )

    def _find(self, connection: sa.Connection, resource_id: UUID) -> RowMapping | None:
        return (
            connection.execute(self.selection.where(self.resource.c.id == resource_id))
            .mappings()
            .one_or_none()
        )

    def get(self, resource_id: UUID) -> Resource | None:
        with self.engine.connect() as connection:
            row = self._find(connection, resource_id)
        return Resource.model_validate(row) if row is not None else None

    def read_many(self, connection: sa.Connection, ids: set[UUID]) -> dict[UUID, Resource]:
        if not ids:
            return {}
        rows = connection.execute(self.selection.where(self.resource.c.id.in_(ids))).mappings()
        return {row.id: Resource.model_validate(row) for row in rows}

    def read_active(self, connection: sa.Connection) -> Sequence[Resource]:
        rows = connection.execute(
            self.selection.where(self.resource.c.archived.is_(False))
        ).mappings()
        return [Resource.model_validate(row) for row in rows]

    def create(self, data: ResourceInput) -> Resource:
        resource = Resource(**data.model_dump(), id=uuid4(), origin="user_defined", archived=False)
        with self.engine.begin() as connection:
            connection.execute(
                self.resource.insert().values(**resource.model_dump(exclude=ACCESS_FIELDS))
            )
            connection.execute(
                self.access.insert().values(
                    resource_id=resource.id, **resource.model_dump(include=ACCESS_FIELDS)
                )
            )
        return resource

    def update(self, resource_id: UUID, data: ResourceInput) -> Resource | None:
        with self.engine.begin() as connection:
            updated = connection.execute(
                self.resource.update()
                .where(self.resource.c.id == resource_id, self.resource.c.archived.is_(False))
                .values(**data.model_dump(exclude=ACCESS_FIELDS))
                .returning(self.resource.c.id)
            ).scalar_one_or_none()
            if updated is None:
                return None
            connection.execute(
                self.access.update()
                .where(self.access.c.resource_id == resource_id)
                .values(**data.model_dump(include=ACCESS_FIELDS))
            )
            return Resource.model_validate(self._find(connection, resource_id))

    def archive(self, resource_id: UUID) -> bool:
        with self.engine.begin() as connection:
            return (
                connection.execute(
                    self.resource.update()
                    .where(self.resource.c.id == resource_id)
                    .values(archived=True)
                    .returning(self.resource.c.id)
                ).scalar_one_or_none()
                is not None
            )
