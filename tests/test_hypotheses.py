from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from test_analysis_data import spec
from test_analysis_queue import setup_database
from test_games import local_source

from backend.database.migration import migrate_database
from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.backup.service import BackupService
from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.weakness.engine import observation_report
from backend.modules.weakness.hypotheses import (
    HypothesisStore,
    Proposal,
    Review,
    observation_reference,
)

KEY = ("tactics", "standard rapid", "missed threat")
PROPOSAL = Proposal(
    statement="The player overlooks immediate threats.",
    methodology="09.6.3a",
    rationale="Review recurring mistakes.",
    confidence="suspected",
    priority="low",
)


def test_hypothesis_history_and_observation_invalidation(tmp_path: Path) -> None:
    db = tmp_path / "live.db"
    engine, queue, game = setup_database(db)
    queue.store.games.add_source(game.id, local_source())
    hypotheses = HypothesisStore(engine)

    def report() -> dict[str, Any]:
        return observation_report(db, PerformanceFilters())

    supporting = observation_reference(report(), "current", game.id.hex, 1, "support")
    counter = observation_reference(report(), "current", game.id.hex, 0, "counter")
    identity, rev = hypotheses.save(KEY, PROPOSAL, evidence=(supporting, counter, supporting))
    assert hypotheses.save(
        (" TACTICS ", "standard  rapid", "missed threat"),
        PROPOSAL,
        evidence=(counter, supporting),
    ) == (identity, rev)
    other, _ = hypotheses.save(
        (*KEY[:2], "time pressure"), PROPOSAL, evidence=(supporting,), competing=(identity,)
    )
    assert other != identity
    assert hypotheses.history(other)[0]["alternatives"] == [identity]
    assert (
        hypotheses.history(other)[0]["evidence"][0]["id"]
        == (hypotheses.history(identity)[0]["evidence"][1]["id"])
    )

    confirmed = PROPOSAL.model_copy(
        update={
            "confidence": "confirmed",
            "review": Review(
                id=uuid4(), reviewer="local user", decision="agree", rationale="Reviewed."
            ),
        }
    )
    with pytest.raises(ValueError, match="independent validation"):
        hypotheses.save(KEY, confirmed, expected_revision=rev, evidence=(supporting, counter))
    reviewed = confirmed.model_copy(update={"confidence": "probable"})
    hypotheses.save(KEY, reviewed, expected_revision=rev, evidence=(supporting, counter))
    assert not hypotheses.history(identity)[-1]["confirmation_current"]
    run = queue.store.create_run(spec(game))
    queue.store.append(
        run.id, EvidenceBatch(lifecycle=Lifecycle(status="completed", completed_at_ms=200))
    )
    historical = hypotheses.history(identity)[-1]
    assert not historical["confirmation_current"]
    assert historical["evidence"][1]["source_status"] == "stale"

    refreshed = observation_reference(report(), "current", game.id.hex, 1, "support")
    with pytest.raises(ValueError, match="earlier revision"):
        hypotheses.save(KEY, reviewed, expected_revision=2, evidence=(refreshed,))
    with pytest.raises(ValueError, match="revision has changed"):
        hypotheses.save(KEY, PROPOSAL, expected_revision=1, evidence=(refreshed,))
    hypotheses.save(KEY, PROPOSAL, expected_revision=2, evidence=(refreshed,))
    queue.store.games.delete(game.id)
    history = hypotheses.history(identity)
    assert history[1]["proposal"].review == confirmed.review
    assert history[1]["proposal"].confidence == "probable"
    assert history[1]["evidence"][1]["superseded"]
    assert history[2]["evidence"][0]["source_status"] == "unavailable"
    assert history[2]["proposal"].priority == "low"
    engine.dispose()


def test_interrupted_write_migration_and_backup_restore(tmp_path: Path) -> None:
    db = tmp_path / "live.db"
    engine, queue, game = setup_database(db, revision="0023_clock_revisions")
    service = BackupService(db)
    with pytest.raises(RuntimeError, match="pre-update backup"):
        migrate_database(engine, db)
    old = service.create("manual")
    migrate_database(engine, db, before_upgrade=lambda: service.create("pre-update"))
    assert queue.store.games.get(game.id) is not None
    store = HypothesisStore(engine)
    evidence = observation_reference(
        observation_report(db, PerformanceFilters()), "current", game.id.hex, 0, "support"
    )
    with pytest.raises(IntegrityError):
        store.save(KEY, PROPOSAL, competing=(999,), evidence=(evidence,))
    with engine.connect() as connection:
        for table in ("training_hypothesis", "hypothesis_revision", "hypothesis_evidence"):
            assert connection.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one() == 0

    identity, _ = store.save(KEY, PROPOSAL, evidence=(evidence,))
    populated = service.create("manual")
    original = store.history(identity)
    assert service.export(engine)["schema_revision"] == "0025_diagnostic_review"
    preview = service.prepare(service.location / old.filename, lambda _: None)
    service.restore(preview.token, engine)
    assert store.history(identity) == []
    preview = service.prepare(service.location / populated.filename, lambda _: None)
    service.restore(preview.token, engine)
    assert store.history(identity) == original
    engine.dispose()
