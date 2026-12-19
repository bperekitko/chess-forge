"""Reconcile versioned observation scopes into append-only review candidates."""

import json
from pathlib import Path
from sqlite3 import Connection as Reader
from typing import Any

from sqlalchemy import Connection, Engine

from backend.database.connection import write_transaction
from backend.modules.analysis.revisions import committed_revision
from backend.modules.performance.corpus import (
    PerformanceFilters,
    candidate_games,
    classify_game,
    identifier,
    performance_scope,
    read_snapshot,
)
from backend.modules.weakness.diagnostic_review import cohort_sources, revision_evidence
from backend.modules.weakness.engine import VERSION, observation_report
from backend.modules.weakness.hypotheses import (
    Evidence,
    HypothesisStore,
    Proposal,
    canonical,
    source_status,
    validation_current,
)

RULES = {
    "missed_mate_in_one": (
        "Missed immediately available mate in one",
        "Practice finding a legal mating move before selecting a reply.",
    ),
    "allowed_mate_in_one": (
        "Allowed avoidable mate in one",
        "Practice checking the opponent's immediate mating replies before moving.",
    ),
}
RULE_VERSION = "exact-mate-review-v1"


class RefreshConflict(ValueError):
    """The committed inputs changed while a snapshot was being evaluated."""


def ledger(db: Connection) -> int:
    return int(
        db.exec_driver_sql("SELECT revision FROM analytics_revision WHERE game_id=''").scalar_one()
    )


def input_signature(db: Reader, filters: PerformanceFilters) -> str:
    inputs: list[tuple[str, int]] | str
    if filters == PerformanceFilters(cohort=filters.cohort):
        inputs = [
            (game["id"], game["analytics_revision"])
            for game in candidate_games(db, PerformanceFilters(), revision_only=True)
            if classify_game(game, filters)[2] is not None
        ]
    else:
        inputs = performance_scope(db, filters)
    return identifier((VERSION, RULE_VERSION, inputs))


def scope_key(filters: PerformanceFilters) -> str:
    return "observation scope " + identifier(filters.model_dump(mode="json"))


def hypothesis_key(filters: PerformanceFilters, rule: str) -> tuple[str, str, str]:
    if rule not in RULES:
        raise ValueError("Unsupported objective hypothesis rule.")
    return "tactical awareness", scope_key(filters), rule


def trend(current: dict[str, Any], prior: dict[str, Any] | None) -> dict[str, Any]:
    direction = None
    if (
        prior
        and current["supported"]
        and prior["supported"]
        and (current["unit"], current["severity_unit"]) == (prior["unit"], prior["severity_unit"])
    ):
        low, high = current["rate_bounds"]
        prior_low, prior_high = prior["rate_bounds"]
        if low > prior_high:
            direction = "higher"
        elif high < prior_low:
            direction = "lower"
    return {
        "direction": direction,
        "prior": prior,
        "limitation": "Descriptive rate direction only. Bounds reflect missing outcomes, "
        "and do not estimate sampling uncertainty or adjust for cohort composition.",
    }


def observations_by_game(window: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = {}
    for metric, rows in window["observations"].items():
        for row in rows:
            game = row["game"]
            index.setdefault(game, []).append(
                {
                    "metric": metric,
                    "ply": row.get("ply", 0)
                    if window["metrics"][metric]["unit"] == "decision"
                    else 0,
                    "error": row["error"],
                    "severity": row["severity"],
                }
            )
    return index


def snapshot(report: dict[str, Any], filters: PerformanceFilters) -> dict[str, Any]:
    current = report["windows"]["current"]
    prior = report["windows"].get("prior")
    context = {
        key: report[key]
        for key in (
            "version",
            "methodology",
            "cohort",
            "dimensions",
            "analysis_profile",
            "profile_identity",
            "attained_depth",
            "selection_exclusions",
            "floors",
        )
    }
    sources = {key: data["analytics_revision"] for key, data in current["evidence"].items()}
    prior_sources = (
        {key: data["analytics_revision"] for key, data in prior["evidence"].items()}
        if prior
        else {}
    )
    candidates = {}
    for rule, (statement, action) in RULES.items():
        metric = current["metrics"][rule]
        items = []
        for row in current["observations"][rule]:
            if row["error"] is None:
                continue
            game, ply = row["game"], row["ply"]
            evidence = current["evidence"][game]
            move = evidence["moves"][ply]
            items.append(
                {
                    "game_id": game,
                    "game_revision": sources[game],
                    "ply": ply,
                    "fingerprint": evidence["fingerprint"],
                    "run": evidence["run"],
                    "error": row["error"],
                    "severity": row["severity"],
                    "position": move["position"],
                    "viewer": move["viewer"],
                    "played": move["uci"],
                    "witness": move["tactical_evidence"][rule][1],
                }
            )
        candidate_trend = trend(
            metric,
            prior["metrics"][rule]
            if prior
            and not sources.keys() & prior_sources.keys()
            and report["cohort"] == filters.cohort
            else None,
        )
        candidates[rule] = {
            "identity": hypothesis_key(filters, rule),
            "statement": statement,
            "training_action": action,
            "metric": metric,
            "trend": candidate_trend,
            "suggested_confidence": "suspected"
            if metric["errors"] and metric["supported"]
            else "insufficient_evidence",
            "review_needed": bool(metric["errors"]),
            "findings": sorted(items, key=lambda item: (item["game_id"], item["ply"])),
            "limitations": [
                "Exact board outcomes only. The player's reasoning requires separate evidence.",
                "Missing frequency, severity or trend carries no ranking weight.",
            ],
        }
    return {
        "rule_version": RULE_VERSION,
        "context": context,
        "sources": sources,
        "prior_sources": prior_sources,
        "coverage": current["coverage"],
        "metrics": current["metrics"],
        "prior_metrics": prior["metrics"] if prior else None,
        "observations": observations_by_game(current),
        "prior_observations": observations_by_game(prior) if prior else {},
        "candidates": candidates,
    }


def changes(
    db: Connection, previous: dict[str, Any] | None, current: dict[str, Any]
) -> dict[str, Any]:
    result = {}
    for rule, candidate in current["candidates"].items():
        old = (
            {(row["game_id"], row["ply"]): row for row in previous["candidates"][rule]["findings"]}
            if previous and rule in previous["candidates"]
            else {}
        )
        new = {(row["game_id"], row["ply"]): row for row in candidate["findings"]}
        updates = []
        for slot in sorted(old.keys() | new.keys()):
            before, after = old.get(slot), new.get(slot)
            if before == after:
                continue
            if before is None:
                status = "added"
            elif after is None:
                status = source_status(db, before["game_id"], before["game_revision"])
                if status == "current":
                    status = "no_longer_observed"
            else:
                reversed_outcome = (
                    before["position"] == after["position"] and before["error"] != after["error"]
                )
                status = "contradictory" if reversed_outcome else "changed"
            updates.append({"status": status, "before": before, "after": after})
        result[rule] = updates
    return result


class EvidenceRefresh:
    """One deterministic pass over changed scopes; callers use the restore admission gate."""

    def __init__(self, engine: Engine, database: Path) -> None:
        self.engine = engine
        self.database = database
        self.last_revision: int | None = None

    def refresh(self, extra: PerformanceFilters | None = None) -> int:
        if extra is not None and extra.cohort is None:
            raise ValueError("Tracked observation filters require an explicit compatible cohort.")
        with read_snapshot(self.database) as db:
            revision = committed_revision(db)
            if extra is None and revision == self.last_revision:
                return 0
            scopes: dict[str, PerformanceFilters] = {}
            manifests: dict[str, list[tuple[str, int]]] = {}
            for game in candidate_games(db, PerformanceFilters(), revision_only=True):
                _, cohort, window, _ = classify_game(game, PerformanceFilters())
                if window is not None:
                    manifests.setdefault(cohort, []).append(
                        (game["id"], game["analytics_revision"])
                    )
            for cohort in manifests:
                filters = PerformanceFilters(cohort=cohort)
                scopes[canonical(filters.model_dump(mode="json"))] = filters
            latest = {
                row["scope"]: row["signature"]
                for row in db.execute(
                    """SELECT scope, signature FROM weakness_refresh WHERE id IN
                       (SELECT max(id) FROM weakness_refresh GROUP BY scope)"""
                )
            }
            scopes.update(
                {
                    key: PerformanceFilters.model_validate_json(key)
                    for key in latest
                    if key not in scopes
                }
            )
            if extra is not None:
                scopes[canonical(extra.model_dump(mode="json"))] = extra
            signatures = {}
            for key, filters in scopes.items():
                signatures[key] = (
                    identifier((VERSION, RULE_VERSION, manifests.get(filters.cohort or "", [])))
                    if filters == PerformanceFilters(cohort=filters.cohort)
                    else input_signature(db, filters)
                )

        inserted = 0
        for key, filters in sorted(scopes.items()):
            previous = latest.get(key)
            if previous == signatures[key]:
                continue
            computed = snapshot(observation_report(self.database, filters), filters)
            with write_transaction(self.engine) as db:
                if ledger(db) != revision:
                    raise RefreshConflict("Analytics inputs changed during weakness refresh.")
                current = db.exec_driver_sql(
                    """SELECT signature, content FROM weakness_refresh
                       WHERE scope=? ORDER BY id DESC LIMIT 1""",
                    (key,),
                ).first()
                if current is not None and current.signature == signatures[key]:
                    continue
                computed["changes"] = changes(
                    db, json.loads(current.content) if current is not None else None, computed
                )
                db.exec_driver_sql(
                    "INSERT INTO weakness_refresh(scope, signature, content) VALUES (?, ?, ?)",
                    (key, signatures[key], canonical(computed)),
                )
                inserted += 1
        self.last_revision = revision
        return inserted

    def history(self, filters: PerformanceFilters) -> list[dict[str, Any]]:
        scope = canonical(filters.model_dump(mode="json"))
        with self.engine.connect() as db:
            return [
                {"id": row.id, "created_at": row.created_at, **json.loads(row.content)}
                for row in db.exec_driver_sql(
                    "SELECT id, created_at, content FROM weakness_refresh"
                    " WHERE scope=? ORDER BY id",
                    (scope,),
                )
            ]

    def reconcile_hypothesis(self, identity: int) -> list[dict[str, Any]]:
        """Show factual observations alongside authored evidence, preserving every authored role."""
        with self.engine.connect() as db:
            number = db.exec_driver_sql(
                "SELECT max(number) FROM hypothesis_revision WHERE hypothesis_id=?", (identity,)
            ).scalar_one()
            if number is None:
                raise ValueError("Unknown hypothesis.")
            linked = (
                db.exec_driver_sql(
                    """SELECT e.id, e.game_id, e.ply, e.game_revision, e.snapshot, rel.role
                   FROM hypothesis_revision_evidence rel
                   JOIN hypothesis_evidence e ON e.id=rel.evidence_id
                   WHERE rel.hypothesis_id=? AND rel.number=? ORDER BY e.game_id, e.ply""",
                    (identity, number),
                )
                .mappings()
                .all()
            )
            latest = [
                (row.id, PerformanceFilters.model_validate_json(row.scope), json.loads(row.content))
                for row in db.exec_driver_sql(
                    """SELECT id, scope, content FROM weakness_refresh WHERE id IN
                       (SELECT max(id) FROM weakness_refresh GROUP BY scope) ORDER BY id"""
                )
            ]
            result = []
            for item in linked:
                game, ply = item["game_id"], item["ply"]
                original = json.loads(item["snapshot"])
                contract = original.get("contract", {})
                contexts = []
                for snapshot_id, filters, saved in latest:
                    if contract.get("cohort") and contract["cohort"] != filters.cohort:
                        continue
                    for part, index in (
                        ("sources", "observations"),
                        ("prior_sources", "prior_observations"),
                    ):
                        if game not in saved[part]:
                            continue
                        version = saved[part][game]
                        contexts.append(
                            {
                                "refresh_id": snapshot_id,
                                "game_revision": version,
                                "source_status": source_status(db, game, version),
                                "profile": saved["context"]["analysis_profile"],
                                "observations": [
                                    row for row in saved[index].get(game, []) if row["ply"] == ply
                                ],
                            }
                        )
                result.append(
                    {
                        "evidence_id": item["id"],
                        "role": item["role"],
                        "game_id": game,
                        "ply": ply,
                        "game_revision": item["game_revision"],
                        "source_status": source_status(db, game, item["game_revision"]),
                        "current_observations": contexts,
                    }
                )
            return result

    def candidates(self, snapshot_id: int) -> list[dict[str, Any]]:
        """Resolve stable identities and expose actionable candidates for review."""
        with self.engine.connect() as db:
            row = db.exec_driver_sql(
                "SELECT scope, content FROM weakness_refresh WHERE id=?", (snapshot_id,)
            ).first()
            if row is None:
                raise ValueError("Unknown observation snapshot.")
            filters = PerformanceFilters.model_validate_json(row.scope)
            with read_snapshot(self.database) as source:
                current_signature = input_signature(source, filters)
            latest = db.exec_driver_sql(
                "SELECT id, signature FROM weakness_refresh WHERE scope=? ORDER BY id DESC LIMIT 1",
                (row.scope,),
            ).one()
            fresh = latest.id == snapshot_id and latest.signature == current_signature
            result = []
            for rule, item in json.loads(row.content)["candidates"].items():
                revision = db.exec_driver_sql(
                    """SELECT h.id, r.number, r.content, a.level
                       FROM training_hypothesis h JOIN hypothesis_revision r ON h.id=r.hypothesis_id
                       LEFT JOIN active_training_priority a ON a.hypothesis_id=h.id
                       WHERE (h.category, h.scope_key, h.explanation_key)=(?, ?, ?)
                       ORDER BY r.number DESC LIMIT 1""",
                    tuple(item["identity"]),
                ).first()
                proposal = None
                priority_review = None
                confidence = None
                if revision is not None:
                    authored = Proposal.model_validate_json(revision.content)
                    confidence = authored.confidence
                if fresh and item["review_needed"] and revision is None:
                    proposal = "create"
                elif fresh and revision is not None and not authored.archived:
                    linked = db.exec_driver_sql(
                        """SELECT 1 FROM hypothesis_revision_evidence r
                           JOIN hypothesis_evidence e ON e.id=r.evidence_id
                           WHERE r.hypothesis_id=? AND r.number=?
                           AND json_extract(e.snapshot, '$.refresh_id')=? LIMIT 1""",
                        (revision.id, revision.number, snapshot_id),
                    ).first()
                    if linked is None:
                        proposal = "revise" if item["review_needed"] else "review_coverage"
                    if proposal is not None or item["review_needed"]:
                        priority_review = {
                            "action": None,
                            "rationale": "Review the observed pattern, coverage and priority.",
                        }
                    if (
                        priority_review is not None
                        and revision.level is None
                        and item["metric"]["supported"]
                        and item["review_needed"]
                        and linked is not None
                        and self._eligible_for_activation_review(
                            db, revision.id, revision.number, authored
                        )
                    ):
                        priority_review = {
                            "action": "activate",
                            "rationale": "The reviewed hypothesis has current objective support "
                            "and a specific practice action. Select a level in review.",
                        }
                result.append(
                    {
                        **item,
                        "rule": rule,
                        "hypothesis_id": revision.id if revision is not None else None,
                        "hypothesis_revision": revision.number if revision is not None else None,
                        "hypothesis_proposal": proposal,
                        "fresh": fresh,
                        "priority_review": priority_review,
                        "diagnostic_confidence": confidence,
                        "approved_priority": revision.level if revision is not None else None,
                        "proposed_priority": None,
                    }
                )
            return result

    @staticmethod
    def _eligible_for_activation_review(
        db: Connection, identity: int, number: int, proposal: Proposal
    ) -> bool:
        if not (
            proposal.confidence == "probable"
            or HypothesisStore._confirmation_current(db, identity, number, proposal)
        ):
            return False
        sources = revision_evidence(db, (identity, number))
        return any(row["role"] == "support" for row in sources) and validation_current(
            db, {"samples": sources, "cohort_sources": cohort_sources(sources)}
        )

    def candidate_evidence(self, snapshot_id: int, rule: str) -> tuple[Evidence, ...]:
        """Recover exact candidate evidence for an explicitly authored hypothesis revision."""
        with self.engine.connect() as db:
            row = db.exec_driver_sql(
                "SELECT content FROM weakness_refresh WHERE id=?", (snapshot_id,)
            ).first()
            if row is None or rule not in RULES:
                raise ValueError("Unknown observation snapshot or rule.")
            saved = json.loads(row.content)
            return tuple(
                Evidence(
                    game_id=item["game_id"],
                    ply=item["ply"],
                    game_revision=item["game_revision"],
                    role="support" if item["error"] else "counter",
                    snapshot={
                        "refresh_id": snapshot_id,
                        "rule": rule,
                        "finding": item,
                        "cohort_revisions": saved["sources"] | saved["prior_sources"],
                    },
                )
                for item in saved["candidates"][rule]["findings"]
            )
