from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert

from backend.database.connection import write_transaction
from backend.modules.engines.benchmark import BenchmarkResult
from backend.modules.engines.resources import ResourceValues, Settings


class ResourceStore:
    def __init__(self, engine: sa.Engine) -> None:
        self.engine = engine
        metadata = sa.MetaData()
        self.preferences = sa.Table("engine_resource_settings", metadata, autoload_with=engine)
        self.benchmarks = sa.Table(
            "engine_benchmark",
            metadata,
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("result", sa.JSON(), nullable=False),
            autoload_with=engine,
        )

    def _settings(self, connection: sa.Connection) -> tuple[Settings, ResourceValues | None]:
        table = self.preferences
        row = (
            connection.execute(sa.select(table.c.profile, table.c.threads, table.c.hash_mib))
            .mappings()
            .one_or_none()
        )
        if row is None:
            return Settings(), None
        values = {"threads": row["threads"], "hash_mib": row["hash_mib"]}
        custom = ResourceValues.model_validate(values) if row["threads"] is not None else None
        active_values = values if row["profile"] == "custom" else {}
        return Settings.model_validate({"profile": row["profile"], **active_values}), custom

    def settings(self) -> tuple[Settings, ResourceValues | None]:
        with self.engine.connect() as connection:
            return self._settings(connection)

    def save_settings(self, settings: Settings) -> ResourceValues | None:
        values = settings.model_dump(exclude_none=True)
        with write_transaction(self.engine) as connection:
            connection.execute(
                insert(self.preferences)
                .values(singleton=1, **values)
                .on_conflict_do_update(index_elements=["singleton"], set_=values)
            )
            return self._settings(connection)[1]

    def save_benchmark(self, result: BenchmarkResult) -> None:
        with write_transaction(self.engine) as connection:
            connection.execute(
                self.benchmarks.insert().values(
                    id=result.id,
                    measured_at=result.measured_at,
                    result=result.model_dump(mode="json"),
                )
            )

    def history(self, limit: int, offset: int) -> list[BenchmarkResult]:
        table = self.benchmarks
        with self.engine.connect() as connection:
            records = connection.execute(
                sa.select(table.c.result)
                .order_by(table.c.measured_at.desc(), table.c.id.desc())
                .limit(limit)
                .offset(offset)
            ).scalars()
            return [BenchmarkResult.model_validate(record) for record in records]

    def benchmark(self, identity: UUID) -> BenchmarkResult | None:
        table = self.benchmarks
        with self.engine.connect() as connection:
            record = connection.execute(
                sa.select(table.c.result).where(table.c.id == identity)
            ).scalar_one_or_none()
            return BenchmarkResult.model_validate(record) if record is not None else None
