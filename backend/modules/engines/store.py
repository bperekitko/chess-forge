from typing import Literal
from uuid import UUID, uuid4

import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.dialects.sqlite import insert


class Installation(BaseModel):
    id: UUID
    origin: Literal["managed", "external"]
    path: str
    name: str
    reported_version: str | None = None
    author: str | None = None
    release_tag: str | None = None
    release_version: str | None = None
    variant: str | None = None
    source_url: str | None = None
    asset_sha256: str | None = None
    sha256: str
    installed_at: int | None = None
    validated_at: int
    needs_validation: bool = False


class EngineStore:
    def __init__(self, engine: sa.Engine) -> None:
        self.engine = engine
        metadata = sa.MetaData()
        self.installations = sa.Table(
            "engine_installation",
            metadata,
            sa.Column("id", sa.Uuid(), primary_key=True),
            autoload_with=engine,
        )
        self.selection = sa.Table(
            "engine_selection",
            metadata,
            sa.Column("installation_id", sa.Uuid(), nullable=False),
            autoload_with=engine,
            resolve_fks=False,
        )

    def selected(self, connection: sa.Connection) -> Installation | None:
        row = (
            connection.execute(
                self.installations.select().join(
                    self.selection, self.installations.c.id == self.selection.c.installation_id
                )
            )
            .mappings()
            .one_or_none()
        )
        return Installation.model_validate(dict(row)) if row else None

    def all(self, connection: sa.Connection) -> list[Installation]:
        rows = connection.execute(
            self.installations.select().order_by(
                self.installations.c.validated_at.desc(), self.installations.c.id
            )
        ).mappings()
        return [Installation.model_validate(dict(row)) for row in rows]

    def by_id(self, connection: sa.Connection, identity: UUID) -> Installation | None:
        row = (
            connection.execute(
                self.installations.select().where(self.installations.c.id == identity)
            )
            .mappings()
            .one_or_none()
        )
        return Installation.model_validate(dict(row)) if row else None

    def activate(self, connection: sa.Connection, installation: Installation) -> UUID:
        table = self.installations
        existing = (
            connection.execute(
                table.select().where(
                    table.c.origin == installation.origin,
                    table.c.path == installation.path,
                    table.c.sha256 == installation.sha256,
                )
            )
            .mappings()
            .one_or_none()
        )
        if existing:
            identity = existing["id"]
            connection.execute(
                table.update()
                .where(table.c.id == identity)
                .values(
                    validated_at=installation.validated_at,
                    needs_validation=False,
                )
            )
        else:
            identity = uuid4()
            connection.execute(
                table.insert().values(**installation.model_dump() | {"id": identity})
            )
        connection.execute(
            insert(self.selection)
            .values(singleton=1, installation_id=identity)
            .on_conflict_do_update(index_elements=["singleton"], set_={"installation_id": identity})
        )
        return UUID(str(identity))
