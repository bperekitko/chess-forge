"""Paginated metadata and evidence coverage for the local game library."""

import json
from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

import sqlalchemy as sa
from pydantic import ConfigDict, Field, model_validator

from backend.modules.analysis.overview import (
    COVERAGE_LABELS,
    GAME_COVERAGE,
    Coverage,
    GameIdentity,
)
from backend.modules.analysis.queue import ACTIVE, Status
from backend.modules.analysis.store import AnalysisStore
from backend.modules.games.models import GameRecord, Provider

Sort = Literal["newest", "oldest", "rating"]
Rating = Annotated[int, Field(ge=0, le=2**63 - 1)]
USER_RATING = "CASE g.user_color WHEN 'white' THEN g.white_rating ELSE g.black_rating END"
ACTIVE_SQL = ", ".join(f"'{status}'" for status in ACTIVE)
SORTS = {
    "newest": "played_on DESC, started_at_ms DESC, id",
    "oldest": "played_on ASC NULLS LAST, started_at_ms ASC NULLS LAST, id",
    "rating": "user_rating DESC, played_on DESC, started_at_ms DESC, id",
}


class LibraryFilters(GameRecord):
    model_config = ConfigDict(strict=False)

    q: Annotated[str, Field(max_length=100)] = ""
    time_control: Annotated[str, Field(max_length=100)] | None = None
    min_rating: Rating | None = None
    max_rating: Rating | None = None
    color: Literal["white", "black"] | None = None
    since: date | None = None
    until: date | None = None
    result: Literal["1-0", "0-1", "1/2-1/2", "unknown"] | None = None
    source: Provider | None = None
    coverage: Coverage | None = None
    included: bool | None = None
    sort: Sort = "newest"
    page: Annotated[int, Field(ge=1, le=2**31 - 1)] = 1
    limit: Annotated[int, Field(ge=1, le=100)] = 25

    @model_validator(mode="after")
    def check_ranges(self) -> Self:
        if self.since is not None and self.until is not None and self.since > self.until:
            raise ValueError("The start date must be on or before the end date.")
        if (
            self.min_rating is not None
            and self.max_rating is not None
            and self.min_rating > self.max_rating
        ):
            raise ValueError("The minimum rating must be at most the maximum rating.")
        return self


class LibraryGame(GameIdentity):
    id: UUID
    user_color: Literal["white", "black"]
    white_rating: int | None
    black_rating: int | None
    result: str | None
    time_control: str | None
    provider: Provider
    providers: list[Provider]
    coverage: Coverage
    active_job: Status | None
    has_completed_run: bool
    included_in_diagnostics: bool


class LibraryPage(GameRecord):
    games: list[LibraryGame]
    total: int


def read_library(store: AnalysisStore, filters: LibraryFilters) -> LibraryPage:
    params = filters.model_dump(mode="json", exclude_none=True)
    params["q"] = filters.q.strip().lower()
    params["offset"] = (filters.page - 1) * filters.limit
    conditions = {
        "q": "(instr(lower(g.white_name), :q) > 0 OR instr(lower(g.black_name), :q) > 0)",
        "time_control": "g.time_control = :time_control",
        "min_rating": f"({USER_RATING}) >= :min_rating",
        "max_rating": f"({USER_RATING}) <= :max_rating",
        "color": "g.user_color = :color",
        "since": "g.played_on >= :since",
        "until": "g.played_on <= :until",
        "result": "g.result IS NULL" if filters.result == "unknown" else "g.result = :result",
        "source": (
            "EXISTS (SELECT 1 FROM game_source s WHERE s.game_id = g.id AND s.provider = :source)"
        ),
        "included": "g.included_in_diagnostics = :included",
    }
    where = " AND ".join(
        clause for name, clause in conditions.items() if name in params and params[name] != ""
    )
    order = SORTS[filters.sort]
    candidates = f"""
        candidates AS (
            SELECT g.id, g.played_on, g.started_at_ms, ({USER_RATING}) AS user_rating
            FROM game g WHERE {where or "1"}
        )
    """
    page = f"page AS (SELECT * FROM matching ORDER BY {order} LIMIT :limit OFFSET :offset)"
    if filters.coverage is None:
        matching = "matching AS (SELECT * FROM candidates)"
        scope = "coverage_scope AS (SELECT id FROM page)"
        common = f"{matching}, {page}, {scope}, {GAME_COVERAGE}"
    else:
        params["level"] = COVERAGE_LABELS.index(filters.coverage)
        scope = "coverage_scope AS (SELECT id FROM candidates)"
        matching = """
            matching AS MATERIALIZED (
                SELECT c.* FROM candidates c LEFT JOIN game_evidence e ON e.game_id = c.id
                WHERE coalesce(e.level, 0) = :level
            )
        """
        common = f"{scope}, {GAME_COVERAGE}, {matching}, {page}"
    query = sa.text(
        f"""
        WITH {candidates}, {common}, totals AS (SELECT count(*) AS total FROM matching)
        SELECT totals.total, page.id, g.white_name, g.black_name, page.played_on, g.user_color,
               g.white_rating, g.black_rating, g.result, g.time_control, primary_source.provider,
               g.included_in_diagnostics, coalesce(e.level, 0) AS level,
               (SELECT json_group_array(provider) FROM (
                   SELECT DISTINCT provider FROM game_source WHERE game_id = page.id
                   ORDER BY provider
               )) AS providers,
               (SELECT j.status FROM analysis_job j
                WHERE j.game_id = page.id AND j.status IN ({ACTIVE_SQL})
                ORDER BY CASE j.status WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,
                         j.sequence LIMIT 1) AS active_job,
               EXISTS (SELECT 1 FROM analysis_run WHERE game_id = page.id
                       AND status = 'completed') AS has_completed_run
        FROM totals LEFT JOIN page ON 1
        LEFT JOIN game g ON g.id = page.id
        LEFT JOIN game_source primary_source ON primary_source.id = g.primary_source_id
        LEFT JOIN game_evidence e ON e.game_id = page.id
        ORDER BY {", ".join("page." + term for term in order.split(", "))}
        """
    )
    with store.engine.connect() as db:
        rows = db.execute(query, params).mappings().all()
    skip = {"id", "coverage", "providers", "included_in_diagnostics", "has_completed_run"}
    return LibraryPage(
        total=rows[0].total,
        games=[
            LibraryGame(
                **{key: row[key] for key in LibraryGame.model_fields if key not in skip},
                id=UUID(row.id),
                coverage=COVERAGE_LABELS[row.level],
                providers=json.loads(row.providers),
                included_in_diagnostics=bool(row.included_in_diagnostics),
                has_completed_run=bool(row.has_completed_run),
            )
            for row in rows
            if row.id is not None
        ],
    )
