import asyncio
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from sqlite3 import Row
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import chess
import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from test_analysis_data import spec
from test_analysis_queue import setup_database
from test_diagnostic_review import protocol, standalone, submission, user
from test_hypotheses import KEY, PROPOSAL

from backend.app import create_app
from backend.database.migration import migrate_database
from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.analysis.store import AnalysisStore
from backend.modules.backup.service import BackupService
from backend.modules.games.models import Game, GameSource, Move
from backend.modules.games.store import GameStore, content_key
from backend.modules.performance.corpus import (
    PerformanceFilters,
    candidate_games,
    classify_game,
    read_snapshot,
)
from backend.modules.weakness import engine as observations
from backend.modules.weakness import refresh
from backend.modules.weakness.diagnostic_review import DiagnosticReviewStore
from backend.modules.weakness.engine import observation_report
from backend.modules.weakness.hypotheses import HypothesisStore, Review
from backend.modules.weakness.priorities import PriorityConflict, PriorityRequest, PriorityStore
from backend.modules.weakness.refresh import EvidenceRefresh, RefreshConflict, hypothesis_key

RULE = "allowed_mate_in_one"
ACTIVATE = PriorityRequest(
    action="activate",
    level="medium",
    rationale="User-selected actionable review target.",
    training_action="Check opponent mating replies.",
)


def moves(*notation: str) -> tuple[Move, ...]:
    board = chess.Board()
    result = []
    for ply, san in enumerate(notation, 1):
        move = board.push_san(san)
        result.append(Move(ply=ply, san=san, uci=move.uci(), fen_after=board.fen()))
    return tuple(result)


def mate_game(profile_id: UUID, *, corrected: bool = False) -> Game:
    return Game(
        profile_id=profile_id,
        user_color="white",
        played_on=date(2026, 12, 4),
        initial_fen=chess.STARTING_FEN,
        result="0-1" if not corrected else None,
        primary_source=GameSource(provider="pgn", original_pgn="1. f3 e5 2. g4 Qh4# 0-1"),
        moves=moves("f3", "e5", "Nc3") if corrected else moves("f3", "e5", "g4", "Qh4#"),
    )


def filters_for(engine: Engine, game: Game) -> PerformanceFilters:
    database = engine.url.database
    assert database is not None
    with read_snapshot(Path(database)) as db:
        fields: Row = next(
            row for row in candidate_games(db, PerformanceFilters()) if row["id"] == game.id.hex
        )
        return PerformanceFilters(cohort=classify_game(fields, PerformanceFilters())[1])


@pytest.fixture
def database(tmp_path: Path) -> Iterator[tuple[Path, Engine, Game]]:
    path = tmp_path / "live.db"
    engine, _, initial = setup_database(path)
    game = mate_game(initial.profile_id)
    GameStore(engine).create(game)
    try:
        yield path, engine, game
    finally:
        engine.dispose()


def test_refresh_reconciles_analysis_and_eligibility_history(
    database: tuple[Path, Engine, Game],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path, engine, game = database
    evidence = EvidenceRefresh(engine, path)
    priorities = PriorityStore(engine)
    hypotheses = HypothesisStore(engine)
    filters = filters_for(engine, game)
    assert evidence.refresh() == 2  # Different providers are different compatible cohorts.
    first = evidence.history(filters)[0]
    candidate = next(item for item in evidence.candidates(first["id"]) if item["rule"] == RULE)
    assert candidate["hypothesis_proposal"] == "create"
    assert candidate["suggested_confidence"] == "insufficient_evidence"
    assert candidate["findings"][0]["witness"]["g2g4"] == ["d8h4"]
    assert candidate["metric"]["rate"] is None
    assert hypotheses.identities() == {} and priorities.active() == []
    anchor = hypotheses.save(
        hypothesis_key(filters, RULE),
        PROPOSAL,
        evidence=evidence.candidate_evidence(first["id"], RULE),
    )
    linked = next(item for item in evidence.candidates(first["id"]) if item["rule"] == RULE)
    assert linked["hypothesis_id"] == anchor[0] and linked["hypothesis_proposal"] is None

    validation = DiagnosticReviewStore(engine)
    sample = standalone("test", "d4")
    validation_id = uuid4()
    validation.start_validation(validation_id, anchor, protocol(sample))
    checked = submission((sample,))
    assert validation.review_validation(validation_id, checked)["outcome"] == "supported"
    original = hypotheses.history(anchor[0])[0]
    approved_id = uuid4()
    priorities.propose(approved_id, anchor, ACTIVATE, refresh_id=first["id"])
    explanation = priorities.history(anchor[0])[0]["content"]
    assert explanation["observation"]["metric"]["errors"] == 1
    assert "Comparable frequency is unavailable for this proposal." in explanation["limitations"]
    priorities.decide(approved_id, user())
    approved = priorities.active()

    calls = []

    def spy(path: Path, selected: PerformanceFilters) -> dict[str, Any]:
        calls.append(selected.cohort)
        return observation_report(path, selected)

    monkeypatch.setattr(refresh, "observation_report", spy)
    assert EvidenceRefresh(engine, path).refresh() == 0
    assert calls == []
    store = AnalysisStore(GameStore(engine))
    for completed_at in (200, 300):
        run = store.create_run(spec(game))
        assert evidence.refresh() == 0  # Creating a pending run has no analytical effect.
        store.append(
            run.id,
            EvidenceBatch(lifecycle=Lifecycle(status="completed", completed_at_ms=completed_at)),
        )
        assert evidence.refresh() == 1
        assert evidence.refresh() == 0
    assert calls == [filters.cohort, filters.cohort]
    second = evidence.history(filters)[-1]
    assert second["changes"][RULE][0]["status"] == "changed"
    revision_candidate = next(
        item for item in evidence.candidates(second["id"]) if item["rule"] == RULE
    )
    assert revision_candidate["hypothesis_proposal"] == "revise"
    assert revision_candidate["proposed_priority"] is None
    assert revision_candidate["approved_priority"] == "medium"
    assert not hypotheses.history(anchor[0])[0]["confirmation_current"]
    reconciled = evidence.reconcile_hypothesis(anchor[0])[0]
    assert reconciled["role"] == "support" and reconciled["source_status"] == "stale"
    assert reconciled["current_observations"][0]["source_status"] == "current"
    assert any(
        item["metric"] == RULE and item["error"]
        for item in reconciled["current_observations"][0]["observations"]
    )
    decision = validation.history(anchor)["diagnostic_validation"][0]
    assert decision["outcome"] == "supported" and not decision["sources_current"]
    assert (
        hypotheses.history(anchor[0])[0]["evidence"][0]["snapshot"]
        == original["evidence"][0]["snapshot"]
    )
    assert priorities.active() == approved

    assert store.games.set_diagnostic_inclusion(game.id, included=False)
    assert evidence.refresh() == 1
    assert evidence.history(filters)[-1]["changes"][RULE][0]["status"] == "stale"
    assert store.games.set_diagnostic_inclusion(game.id, included=True)
    assert evidence.refresh() == 1
    store.games.delete(game.id)
    assert evidence.refresh() == 1
    assert evidence.history(filters)[-1]["changes"][RULE][0]["status"] == "unavailable"
    assert evidence.history(filters)[0] == first
    assert priorities.active() == approved


def test_contrary_finding_at_same_slot_and_counterexamples(
    database: tuple[Path, Engine, Game],
) -> None:
    path, engine, game = database
    filters = filters_for(engine, game)
    service = EvidenceRefresh(engine, path)
    service.refresh()
    corrected = mate_game(game.profile_id, corrected=True)
    with engine.begin() as db:
        db.exec_driver_sql("DELETE FROM game_move WHERE game_id=? AND ply>=3", (game.id.hex,))
        new = corrected.moves[-1]
        db.exec_driver_sql(
            "INSERT INTO game_move(game_id, ply, san, uci, fen_after) VALUES (?, ?, ?, ?, ?)",
            (game.id.hex, new.ply, new.san, new.uci, new.fen_after),
        )
        db.exec_driver_sql(
            "UPDATE game SET content_key=?, result=NULL WHERE id=?",
            (content_key(chess.STARTING_FEN, corrected.moves), game.id.hex),
        )
    assert service.refresh() == 1
    updated = service.history(filters)[-1]
    change = updated["changes"][RULE][0]
    assert change["status"] == "contradictory"
    assert change["before"]["error"] and not change["after"]["error"]
    (counter,) = service.candidate_evidence(updated["id"], RULE)
    assert counter.role == "counter"
    assert updated["candidates"][RULE]["metric"]["success"] == 1


def test_refresh_recovers_from_concurrent_input_and_interrupted_insert(
    database: tuple[Path, Engine, Game],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path, engine, game = database
    service = EvidenceRefresh(engine, path)
    filters = filters_for(engine, game)
    service.refresh()
    initial = service.history(filters)
    games = GameStore(engine)
    games.set_diagnostic_inclusion(game.id, included=False)

    def change_during_report(path: Path, selected: PerformanceFilters) -> dict[str, Any]:
        result = observation_report(path, selected)
        games.set_diagnostic_inclusion(game.id, included=True)
        return result

    monkeypatch.setattr(refresh, "observation_report", change_during_report)
    with pytest.raises(RefreshConflict):
        service.refresh()
    assert service.history(filters) == initial
    monkeypatch.setattr(refresh, "observation_report", observation_report)
    with engine.begin() as db:
        db.exec_driver_sql(
            """CREATE TRIGGER stop_refresh AFTER INSERT ON weakness_refresh
               BEGIN SELECT RAISE(ABORT, 'interrupted'); END"""
        )
    with pytest.raises(IntegrityError, match="interrupted"):
        service.refresh()
    assert service.history(filters) == initial
    with engine.begin() as db:
        db.exec_driver_sql("DROP TRIGGER stop_refresh")
    assert service.refresh() == 1
    assert EvidenceRefresh(engine, path).refresh() == 0


def test_priority_lifecycle_and_global_limit(database: tuple[Path, Engine, Game]) -> None:
    _, engine, _ = database
    hypotheses, priorities = HypothesisStore(engine), PriorityStore(engine)
    anchors = [hypotheses.save((*KEY[:2], str(index)), PROPOSAL) for index in range(4)]
    assert priorities.active() == []
    for anchor in anchors[:3]:
        proposal_id = uuid4()
        priorities.propose(proposal_id, anchor, ACTIVATE)
        priorities.decide(proposal_id, user())
    assert len(priorities.active()) == 3
    overflow = uuid4()
    priorities.propose(overflow, anchors[-1], ACTIVATE)
    with pytest.raises(PriorityConflict, match="Three priorities"):
        priorities.decide(overflow, user())
    assert priorities.history(anchors[-1][0])[0]["status"] == "pending"
    reject = user("disagree")
    assert priorities.decide(overflow, reject) == "rejected"
    assert priorities.decide(overflow, reject) == "rejected"
    with pytest.raises(PriorityConflict, match="already been reviewed"):
        priorities.decide(overflow, user())
    assert len(priorities.active()) == 3

    change = uuid4()
    modify = PriorityRequest(action="modify", level="low", rationale="Lower training urgency.")
    priorities.propose(change, anchors[0], modify)
    priorities.decide(change, user())
    assert priorities.active()[0]["level"] == "low"
    for anchor in anchors[:3]:
        identifier = uuid4()
        retire = PriorityRequest(action="retire", rationale="User retired this target.")
        priorities.propose(identifier, anchor, retire)
        priorities.decide(identifier, user())
    assert priorities.active() == []
    assert [row["status"] for row in priorities.history(anchors[0][0])] == ["approved"] * 3
    assert hypotheses.history(anchors[0][0])[0]["proposal"] == PROPOSAL
    assert priorities.history(anchors[-1][0])[0]["review"]["decision"] == "disagree"


def test_priority_approval_race_and_transactional_rollback(
    database: tuple[Path, Engine, Game],
) -> None:
    _, engine, _ = database
    hypotheses, priorities = HypothesisStore(engine), PriorityStore(engine)
    anchors = [hypotheses.save((*KEY[:2], str(index)), PROPOSAL) for index in range(2)]
    proposals = [uuid4(), uuid4()]
    for proposal_id, anchor in zip(proposals, anchors, strict=True):
        priorities.propose(proposal_id, anchor, ACTIVATE)
    barrier = Barrier(2)

    def decide(proposal_id: UUID) -> str:
        barrier.wait(timeout=5)
        try:
            return priorities.decide(proposal_id, user())
        except PriorityConflict:
            return "stale"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, proposals)) == ["approved", "stale"]
    assert len(priorities.active()) == 1
    stale_index = next(
        index
        for index, anchor in enumerate(anchors)
        if priorities.history(anchor[0])[0]["status"] == "stale"
    )
    assert priorities.decide(proposals[stale_index], user("disagree")) == "rejected"
    new = uuid4()
    priorities.propose(new, anchors[stale_index], ACTIVATE)
    with engine.begin() as db:
        db.exec_driver_sql(
            """CREATE TRIGGER stop_approval AFTER INSERT ON active_training_priority
               BEGIN SELECT RAISE(ABORT, 'interrupted'); END"""
        )
    with pytest.raises(IntegrityError, match="interrupted"):
        priorities.decide(new, user())
    assert priorities.history(anchors[stale_index][0])[-1]["status"] == "pending"
    assert len(priorities.active()) == 1
    with engine.begin() as db:
        db.exec_driver_sql("DROP TRIGGER stop_approval")
    assert priorities.decide(new, user()) == "approved"


def test_priority_staleness_and_overlap(database: tuple[Path, Engine, Game]) -> None:
    path, engine, game = database
    hypotheses, priorities = HypothesisStore(engine), PriorityStore(engine)
    service = EvidenceRefresh(engine, path)
    service.refresh()
    filters = filters_for(engine, game)
    record = service.history(filters)[-1]
    sources = service.candidate_evidence(record["id"], RULE)
    first = hypotheses.save(hypothesis_key(filters, RULE), PROPOSAL, evidence=sources)
    second = hypotheses.save(KEY, PROPOSAL, evidence=sources)
    proposal_id = uuid4()
    priorities.propose(proposal_id, first, ACTIVATE, refresh_id=record["id"])
    assert (
        priorities.history(first[0])[0]["content"]["shared_support"][0]["hypothesis_id"]
        == second[0]
    )
    with pytest.raises(ValueError, match="does not match"):
        priorities.propose(uuid4(), second, ACTIVATE, refresh_id=record["id"])
    GameStore(engine).set_diagnostic_inclusion(game.id, included=False)
    assert priorities.history(first[0])[0]["status"] == "stale"
    with pytest.raises(PriorityConflict, match="Refresh the scope first"):
        priorities.propose(uuid4(), first, ACTIVATE, refresh_id=record["id"])
    with pytest.raises(PriorityConflict, match="stale"):
        priorities.decide(proposal_id, user())
    revision_proposal = uuid4()
    priorities.propose(revision_proposal, second, ACTIVATE)
    hypotheses.save(
        KEY,
        PROPOSAL.model_copy(update={"rationale": "New reasoning."}),
        expected_revision=second[1],
        evidence=sources,
    )
    with pytest.raises(PriorityConflict, match="stale"):
        priorities.decide(revision_proposal, user())
    assert priorities.active() == []


@pytest.mark.anyio
async def test_live_app_consumes_committed_refresh_inputs(tmp_path: Path) -> None:
    path = tmp_path / "live.db"
    engine, _, game = setup_database(path)
    engine.dispose()
    app = create_app(path, analysis_executor=None)
    async with app.router.lifespan_context(app):
        service: EvidenceRefresh = app.state.weakness_refresh
        async with asyncio.timeout(12):
            while service.last_revision is None:
                await asyncio.sleep(0.02)
        store: AnalysisStore = app.state.analysis_store
        filters = filters_for(store.games.engine, game)
        initial = service.history(filters)
        assert len(initial) == 1
        run = store.create_run(spec(game))
        store.append(
            run.id, EvidenceBatch(lifecycle=Lifecycle(status="completed", completed_at_ms=200))
        )
        async with asyncio.timeout(12):
            while len(service.history(filters)) == 1:
                await asyncio.sleep(0.05)
        assert len(service.history(filters)) == 2


def test_migration_and_backup_restore(tmp_path: Path) -> None:
    path = tmp_path / "live.db"
    engine, _, game = setup_database(path, revision="0025_diagnostic_review")
    backups = BackupService(path)
    original = backups.create("manual")
    migrate_database(engine, path, before_upgrade=lambda: backups.create("pre-update"))
    filters = filters_for(engine, game)
    refresh_store, priorities = EvidenceRefresh(engine, path), PriorityStore(engine)
    refresh_store.refresh()
    anchor = HypothesisStore(engine).save(KEY, PROPOSAL)
    proposal_id = uuid4()
    priorities.propose(proposal_id, anchor, ACTIVATE)
    decision: Review = user()
    priorities.decide(proposal_id, decision)
    saved = backups.create("manual")
    history = refresh_store.history(filters)
    approved = priorities.active()
    preview = backups.prepare(backups.location / original.filename, lambda _: None)
    backups.restore(preview.token, engine)
    assert refresh_store.history(filters) == [] and priorities.active() == []
    preview = backups.prepare(backups.location / saved.filename, lambda _: None)
    backups.restore(preview.token, engine)
    assert refresh_store.history(filters) == history
    assert priorities.active() == approved
    assert priorities.decide(proposal_id, decision) == "approved"
    engine.dispose()


def test_trend_requires_supported_compatible_nonoverlapping_bounds() -> None:
    current = {
        "supported": True,
        "unit": "decision",
        "severity_unit": "expected_score_pp",
        "rate_bounds": [0.4, 0.6],
    }
    prior = {**current, "rate_bounds": [0.1, 0.2]}
    assert refresh.trend(current, prior)["direction"] == "higher"
    assert refresh.trend(prior, current)["direction"] == "lower"
    assert refresh.trend(current, {**prior, "unit": "game"})["direction"] is None
    assert refresh.trend(current, {**prior, "supported": False})["direction"] is None
    assert refresh.trend(current, {**prior, "rate_bounds": [0.2, 0.5]})["direction"] is None


def test_new_validation_stales_unreviewed_priority(database: tuple[Path, Engine, Game]) -> None:
    path, engine, game = database
    evidence = EvidenceRefresh(engine, path)
    evidence.refresh()
    filters = filters_for(engine, game)
    snapshot_id = evidence.history(filters)[-1]["id"]
    anchor = HypothesisStore(engine).save(
        hypothesis_key(filters, RULE),
        PROPOSAL,
        evidence=evidence.candidate_evidence(snapshot_id, RULE),
    )
    validation = DiagnosticReviewStore(engine)
    sample = standalone("test", "d4")
    validation_id = uuid4()
    validation.start_validation(validation_id, anchor, protocol(sample))
    priorities = PriorityStore(engine)
    pending = uuid4()
    priorities.propose(pending, anchor, ACTIVATE, refresh_id=snapshot_id)
    validation.review_validation(validation_id, submission((sample,)))
    assert priorities.history(anchor[0])[-1]["status"] == "stale"
    with pytest.raises(PriorityConflict, match="stale"):
        priorities.decide(pending, user())
    assert priorities.active() == []


def test_supported_objective_priority_review_is_unassigned(
    database: tuple[Path, Engine, Game],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path, engine, game = database
    monkeypatch.setattr(observations, "GAME_FLOOR", 1)
    monkeypatch.setattr(observations, "MOVE_FLOOR", 1)
    refresh_store = EvidenceRefresh(engine, path)
    refresh_store.refresh()
    filters = filters_for(engine, game)
    snapshot_id = refresh_store.history(filters)[-1]["id"]
    manual = PROPOSAL.model_copy(update={"confidence": "probable"})
    hypotheses = HypothesisStore(engine)
    anchor = hypotheses.save(
        hypothesis_key(filters, RULE),
        manual,
        evidence=refresh_store.candidate_evidence(snapshot_id, RULE),
    )
    candidate = next(item for item in refresh_store.candidates(snapshot_id) if item["rule"] == RULE)
    assert candidate["priority_review"]["action"] == "activate"
    assert candidate["diagnostic_confidence"] == "probable"
    assert candidate["proposed_priority"] is None
    assert PriorityStore(engine).active() == []
    assert not hypotheses.history(anchor[0])[-1]["confirmation_current"]
