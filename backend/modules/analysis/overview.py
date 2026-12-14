"""Bounded corpus preview and distinct-game aggregation for Analysis Overview."""

from typing import Literal, get_args
from uuid import UUID

import sqlalchemy as sa

from backend.modules.analysis.store import AnalysisStore
from backend.modules.games.models import Color, GameRecord, Provider

Coverage = Literal["without_analysis", "partial", "eligible"]

# Match AnalysisStore._summary: compatible standard observations (or exact terminal
# positions), distinct indexes, and eligible adjacent pairs covering the entire game.
# Compare JSON options by key and atom so object key order is immaterial.
# Materialize compatible observations once for both the position count and adjacent
# pairs. Start with the requested game IDs so paginated reads use the run indexes.
COVERAGE_LABELS: tuple[Coverage, ...] = ("without_analysis", "partial", "eligible")

GAME_COVERAGE = """
scoped_runs AS MATERIALIZED (
    SELECT r.id, r.game_id, r.status, r.search, r.configuration,
           (SELECT count(*) FROM game_move WHERE game_id = r.game_id) AS plies
    FROM coverage_scope s CROSS JOIN analysis_run r ON r.game_id = s.id
), eligible_positions AS MATERIALIZED (
    SELECT p.id, p.run_id, p.position_index, p.terminal_outcome,
           p.requested_depth, p.attained_depth
    FROM scoped_runs r CROSS JOIN analysis_position p ON p.run_id = r.id
    WHERE r.status = 'completed' AND p.eligibility = 'eligible'
      AND p.root_move IS NULL
      AND (p.terminal_outcome IS NOT NULL OR (
          p.purpose = 'standard'
          AND p.requested_depth IS json_extract(r.search, '$.requested_depth')
          AND p.time_ms IS json_extract(r.search, '$.time_ms')
          AND p.node_limit IS json_extract(r.search, '$.node_limit')
          AND p.multipv = json_extract(r.search, '$.multipv')
          AND json_extract(p.configuration, '$.threads') =
              json_extract(r.configuration, '$.threads')
          AND json_extract(p.configuration, '$.hash_mib') =
              json_extract(r.configuration, '$.hash_mib')
          AND NOT EXISTS (
              SELECT key, atom FROM json_each(p.configuration, '$.options')
              EXCEPT SELECT key, atom FROM json_each(r.configuration, '$.options')
          )
          AND NOT EXISTS (
              SELECT key, atom FROM json_each(r.configuration, '$.options')
              EXCEPT SELECT key, atom FROM json_each(p.configuration, '$.options')
          )
      ))
), positions AS (
    SELECT run_id, count(DISTINCT position_index) AS n
    FROM eligible_positions GROUP BY run_id
), pairs AS (
    SELECT m.run_id, count(*) AS n
    FROM scoped_runs r CROSS JOIN analysis_move m ON m.run_id = r.id
    CROSS JOIN eligible_positions b ON b.run_id = m.run_id AND b.id = m.before_id
    CROSS JOIN eligible_positions a ON a.run_id = m.run_id AND a.id = m.after_id
    WHERE r.status = 'completed' AND (
        b.terminal_outcome IS NOT NULL OR a.terminal_outcome IS NOT NULL
        OR b.requested_depth IS NOT NULL OR b.attained_depth IS a.attained_depth
    )
    GROUP BY m.run_id
), game_evidence AS MATERIALIZED (
    SELECT r.game_id,
           max(CASE
               WHEN r.status = 'completed' AND p.n = r.plies + 1
                   AND coalesce(m.n, 0) = r.plies THEN 2
               WHEN EXISTS (SELECT 1 FROM analysis_position WHERE run_id = r.id)
                   OR EXISTS (SELECT 1 FROM analysis_move WHERE run_id = r.id) THEN 1
               ELSE 0 END) AS level
    FROM scoped_runs r
    LEFT JOIN positions p ON p.run_id = r.id
    LEFT JOIN pairs m ON m.run_id = r.id
    GROUP BY r.game_id
)
"""


class GameIdentity(GameRecord):
    white_name: str | None
    black_name: str | None
    played_on: str | None


class RecentGame(GameIdentity):
    id: UUID
    user_color: Color
    white_rating: int | None
    black_rating: int | None
    result: str | None
    time_control: str | None
    provider: Provider
    coverage: Coverage
    has_job: bool


class Corpus(GameRecord):
    total: int
    excluded: int
    providers: dict[Provider, int]
    without_analysis: int
    partial: int
    eligible: int
    recent: list[RecentGame]


def read_corpus(store: AnalysisStore) -> Corpus:
    source = store.games.sources.c
    providers: dict[Provider, int] = dict.fromkeys(get_args(Provider), 0)
    # Keep provider totals and the corpus snapshot on the same SQLite read transaction.
    with store.engine.begin() as db:
        for provider, count in db.execute(
            sa.select(source.provider, sa.func.count(sa.distinct(source.game_id))).group_by(
                source.provider
            )
        ):
            providers[provider] = count
        rows = (
            db.execute(
                sa.text(
                    "WITH coverage_scope AS (SELECT id FROM game), "
                    + GAME_COVERAGE
                    + """
            , totals AS (
                SELECT count(*) AS total,
                       count(*) FILTER (WHERE NOT g.included_in_diagnostics) AS excluded,
                       count(*) FILTER (WHERE e.level = 1) AS partial,
                       count(*) FILTER (WHERE e.level = 2) AS eligible
                FROM game g LEFT JOIN game_evidence e ON e.game_id = g.id
            ), recent AS (
                SELECT g.id, g.white_name, g.black_name, g.played_on, g.started_at_ms,
                       g.user_color, g.white_rating, g.black_rating, g.result, g.time_control,
                       s.provider, coalesce(e.level, 0) AS level,
                       EXISTS (
                           SELECT 1 FROM analysis_run r JOIN analysis_job j ON j.run_id = r.id
                           WHERE r.game_id = g.id
                       ) AS has_job
                FROM game g JOIN game_source s ON s.id = g.primary_source_id
                LEFT JOIN game_evidence e ON e.game_id = g.id
                ORDER BY g.played_on DESC, g.started_at_ms DESC, g.id
                LIMIT 5
            )
            SELECT totals.*, recent.* FROM totals LEFT JOIN recent ON 1
            ORDER BY recent.played_on DESC, recent.started_at_ms DESC, recent.id
        """
                )
            )
            .mappings()
            .all()
        )
    totals = rows[0]
    return Corpus(
        total=totals.total,
        excluded=totals.excluded,
        providers=providers,
        without_analysis=totals.total - totals.partial - totals.eligible,
        partial=totals.partial,
        eligible=totals.eligible,
        recent=[
            RecentGame(
                **{
                    key: row[key]
                    for key in RecentGame.model_fields
                    if key not in {"id", "coverage", "has_job"}
                },
                id=UUID(row.id),
                coverage=COVERAGE_LABELS[row.level],
                has_job=bool(row.has_job),
            )
            for row in rows
            if row.id is not None
        ],
    )
