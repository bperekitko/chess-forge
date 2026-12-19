from collections.abc import Iterator
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

import chess
import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from test_analysis_data import spec
from test_analysis_queue import setup_database
from test_hypotheses import KEY, PROPOSAL

from backend.database.migration import migrate_database
from backend.modules.analysis.models import EvidenceBatch, Lifecycle
from backend.modules.analysis.store import AnalysisStore
from backend.modules.backup.service import BackupService
from backend.modules.games.models import Game, GameSource, Move
from backend.modules.games.store import GameStore
from backend.modules.performance.corpus import PerformanceFilters
from backend.modules.weakness.diagnostic_review import (
    DiagnosticReviewStore,
    Exposure,
    Intervention,
    InterventionReview,
    QualitativeVerification,
    ValidationProtocol,
    ValidationReview,
)
from backend.modules.weakness.engine import observation_report
from backend.modules.weakness.hypotheses import (
    Confidence,
    Evidence,
    HypothesisStore,
    Review,
    observation_reference,
)
from backend.modules.weakness.review_measurements import Arm, Cohort, Criterion, Measurement, Sample

CRITERION = Criterion(
    behavior="Recognizes the immediate threat",
    opportunity="Reviewable threats of the declared kind",
    unit="fraction correct per decision",
    evidence_required="Record attempted reply and annotated solution",
    direction="higher",
    support_boundary=0.75,
    rejection_boundary=0.25,
    min_known=1,
    min_known_fraction=1,
)
COHORT = Cohort(
    population="Local rapid",
    opportunity=CRITERION.opportunity,
    unit=CRITERION.unit,
    analysis_settings="Same manual rubric v1",
    matching_rules="Same motif and comparable difficulty",
)
EXPOSURE = Exposure(rationale="Reviewed the practice and formation inventory.")


def fen(move: str) -> str:
    board = chess.Board()
    board.push_san(move)
    return board.fen()


def standalone(arm: Arm, move: str) -> Sample:
    return Sample(id=uuid4(), arm=arm, cohort=COHORT, provenance=f"Fixture {move}", fen=fen(move))


def user(decision: str = "agree") -> Review:
    return Review.model_validate(
        dict(
            id=uuid4(), reviewer="local user", decision=decision, rationale="Reviewed worked lines."
        )
    )


def protocol(*samples: Sample, comparison: bool = False) -> ValidationProtocol:
    return ValidationProtocol(
        criterion=CRITERION,
        selection="Select eligible openings before measuring",
        limitations="Small controlled sample",
        exposure=EXPOSURE,
        samples=samples,
        comparison=comparison,
    )


def submission(
    samples: tuple[Sample, ...],
    value: float | None = 1,
    *,
    decision: str = "agree",
) -> ValidationReview:
    return ValidationReview(
        user=user(decision),
        measurements=tuple(
            Measurement(sample_id=item.id, value=value, evidence="Annotated attempt")
            for item in samples
        ),
        exposure=EXPOSURE,
        counterevidence={},
        competing_explanations={},
    )


def game_evidence(engine: Engine, game: Game, ply: int = 1) -> Evidence:
    with engine.connect() as db:
        version = (
            db.exec_driver_sql(
                "SELECT revision FROM analytics_revision WHERE game_id=?", (game.id.hex,)
            ).scalar()
            or 0
        )
    return Evidence(
        game_id=game.id.hex, ply=ply, game_revision=version, snapshot={}, role="support"
    )


def store_game(engine: Engine, profile_id: UUID, opening: str, day: int) -> Game:
    board = chess.Board(fen(opening))
    move = next(iter(board.legal_moves))
    san = board.san(move)
    board.push(move)
    game = Game(
        profile_id=profile_id,
        user_color="black",
        played_on=date(2026, 12, day),
        initial_fen=fen(opening),
        primary_source=GameSource(provider="pgn", original_pgn=f'[Event "Fixture {opening}"]\n\n*'),
        moves=(Move(ply=1, san=san, uci=move.uci(), fen_after=board.fen()),),
    )
    GameStore(engine).create(game)
    return game


@pytest.fixture
def database(tmp_path: Path) -> Iterator[tuple[Engine, Game]]:
    engine, _, game = setup_database(tmp_path / "live.db")
    try:
        yield engine, game
    finally:
        engine.dispose()


@pytest.mark.parametrize("confidence", ["probable", "suspected", "insufficient_evidence"])
def test_validation_outcomes_are_independent_of_confidence(
    database: tuple[Engine, Game], confidence: Confidence
) -> None:
    engine, game = database
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    anchor = hypotheses.save(
        KEY,
        PROPOSAL.model_copy(update={"confidence": confidence}),
        evidence=(game_evidence(engine, game),),
    )
    sample = standalone("test", "d4")
    for value, decision, outcome in (
        (1, "agree", "supported"),
        (0, "disagree", "rejected"),
        (0.5, "agree", "inconclusive"),
        (0, "agree", "inconclusive"),
        (1, "uncertain", "inconclusive"),
    ):
        identifier = uuid4()
        reviews.start_validation(identifier, anchor, protocol(sample))
        assert reviews.history(anchor)["diagnostic_validation"][-1]["outcome"] == "pending"
        review = submission((sample,), value, decision=decision)
        result = reviews.review_validation(identifier, review)
        assert result["outcome"] == outcome
        assert reviews.review_validation(identifier, review) == result
        with pytest.raises(ValueError, match="immutable"):
            reviews.review_validation(identifier, submission((sample,)))
    assert hypotheses.history(anchor[0])[-1]["proposal"].confidence == confidence


@pytest.mark.parametrize("category", ["calculation", "strategy"])
def test_confirmation_requires_qualitative_review_and_exact_basis(
    database: tuple[Engine, Game], category: str
) -> None:
    engine, game = database
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    source = game_evidence(engine, game)
    key = (category, *KEY[1:])
    anchor = hypotheses.save(key, PROPOSAL, evidence=(source,))
    sample = standalone("test", "d4")
    review = submission((sample,))
    first, second = uuid4(), uuid4()
    reviews.start_validation(first, anchor, protocol(sample))
    assert (
        "qualitative_verification_required"
        in reviews.review_validation(first, review)["integrity_issues"]
    )
    reviewed = review.model_copy(
        update={
            "qualitative": QualitativeVerification(
                method="replay",
                sample_ids=(sample.id,),
                finding="supports",
                rationale="The replay identified the candidate move and the overlooked reply.",
            )
        }
    )
    reviews.start_validation(second, anchor, protocol(sample))
    proposal = PROPOSAL.model_copy(
        update={"confidence": "confirmed", "review": review.user, "validation_id": second}
    )
    with pytest.raises(ValueError, match="independent validation"):
        hypotheses.save(key, proposal, expected_revision=1, evidence=(source,))
    assert reviews.review_validation(second, reviewed)["outcome"] == "supported"
    with pytest.raises(ValueError, match="diagnostic basis"):
        hypotheses.save(
            key,
            proposal.model_copy(update={"methodology": "changed"}),
            expected_revision=1,
            evidence=(source,),
        )
    assert hypotheses.save(key, proposal, expected_revision=1, evidence=(source,)) == (anchor[0], 2)
    assert hypotheses.save(key, proposal, expected_revision=1, evidence=(source,)) == (anchor[0], 2)
    assert hypotheses.history(anchor[0])[-1]["confirmation_current"]
    analysis = AnalysisStore(GameStore(engine))
    run = analysis.create_run(spec(game))
    analysis.append(
        run.id, EvidenceBatch(lifecycle=Lifecycle(status="completed", completed_at_ms=200))
    )
    assert not hypotheses.history(anchor[0])[-1]["confirmation_current"]
    with pytest.raises(ValueError, match="historical or stale"):
        hypotheses.save(key, proposal, expected_revision=1, evidence=(source,))
    saved = reviews.history(anchor)["diagnostic_validation"][-1]
    assert saved["outcome"] == "supported"
    assert not saved["sources_current"]
    assert saved["definition"]["evidence_ids"] == [
        hypotheses.history(anchor[0])[0]["evidence"][0]["id"]
    ]


def test_results_capture_coverage_overlap_leakage_and_comparability(
    database: tuple[Engine, Game],
) -> None:
    engine, game = database
    source = game_evidence(engine, game, 0)
    anchor = HypothesisStore(engine).save(KEY, PROPOSAL, evidence=(source,))
    reviews = DiagnosticReviewStore(engine)
    sample = standalone("test", "d4")
    copy = standalone("comparison", "d4").model_copy(
        update={"fen": fen("d4").replace(" 0 1", " 12 20")}
    )
    incomparable = standalone("comparison", "c4").model_copy(
        update={"cohort": COHORT.model_copy(update={"analysis_settings": "different"})}
    )
    formed_board = standalone("test", "e4")
    game_sample = Sample(
        id=uuid4(),
        arm="test",
        cohort=COHORT,
        provenance="Same formation game at another ply",
        game_id=game.id,
        game_revision=source.game_revision,
        ply=2,
    )
    for samples, comparison, expected in (
        ((sample, copy), True, "sample_overlap"),
        ((sample, incomparable), True, "incomparable_cohorts"),
        ((formed_board,), False, "formation_leakage"),
        ((game_sample,), False, "formation_leakage"),
    ):
        identifier = uuid4()
        reviews.start_validation(identifier, anchor, protocol(*samples, comparison=comparison))
        result = reviews.review_validation(identifier, submission(samples))
        assert result["outcome"] == "inconclusive"
        assert any(issue.startswith(expected) for issue in result["integrity_issues"])
    identifier = uuid4()
    reviews.start_validation(identifier, anchor, protocol(sample, comparison=True))
    result = reviews.review_validation(identifier, submission((sample,), None))
    assert result["measurement"]["issues"] == [
        "insufficient_coverage:test",
        "insufficient_coverage:comparison",
    ]
    assert result["outcome"] == "inconclusive"

    identifier = uuid4()
    reviews.start_validation(identifier, anchor, protocol(sample))
    exposed = submission((sample,)).model_copy(
        update={
            "exposure": Exposure(rationale="Disclosed after practice", practice_fens=(fen("d4"),))
        }
    )
    assert reviews.review_validation(identifier, exposed)["integrity_issues"] == [
        f"practice_leakage:{sample.id}"
    ]


def test_comparison_counterevidence_alternatives_and_stale_sample(
    database: tuple[Engine, Game],
) -> None:
    engine, game = database
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    alternate = hypotheses.save((*KEY[:2], "rushing"), PROPOSAL)
    source = game_evidence(engine, game)
    counter = game_evidence(engine, game, 2).model_copy(update={"role": "counter"})
    anchor = hypotheses.save(KEY, PROPOSAL, evidence=(source, counter), competing=(alternate[0],))
    counter_id = hypotheses.history(anchor[0])[0]["evidence"][1]["id"]
    held_out = store_game(engine, game.profile_id, "c4", 2)
    sample = Sample(
        id=uuid4(),
        arm="test",
        cohort=COHORT,
        provenance="Held-out game",
        game_id=held_out.id,
        game_revision=game_evidence(engine, held_out).game_revision,
        ply=1,
    )
    comparator = standalone("comparison", "Nf3")
    identifier = uuid4()
    second = uuid4()
    definition = protocol(sample, comparator, comparison=True)
    reviews.start_validation(identifier, anchor, definition)
    reviews.start_validation(second, anchor, definition)
    review = submission((sample,))
    with pytest.raises(ValueError, match="counterevidence"):
        reviews.review_validation(identifier, review)
    reviewed = review.model_copy(
        update={
            "counterevidence": {counter_id: "Handled this different threat correctly."},
            "competing_explanations": {
                alternate[0]: "Recall showed ample time and a missed reply."
            },
            "measurements": (
                *review.measurements,
                Measurement(sample_id=comparator.id, value=0, evidence="Reference attempt"),
            ),
        }
    )
    assert reviews.review_validation(identifier, reviewed)["outcome"] == "supported"
    saved = reviews.history(anchor)["diagnostic_validation"][0]
    assert saved["definition"]["competing"] == [list(alternate)]
    GameStore(engine).set_diagnostic_inclusion(held_out.id, included=False)
    result = reviews.review_validation(second, reviewed)
    assert result["outcome"] == "inconclusive"
    assert "stale_evidence" in result["integrity_issues"]
    assert not reviews.history(anchor)["diagnostic_validation"][0]["sources_current"]
    with pytest.raises(ValueError, match="independent validation"):
        hypotheses.save(
            KEY,
            PROPOSAL.model_copy(
                update={
                    "confidence": "confirmed",
                    "review": review.user,
                    "validation_id": identifier,
                }
            ),
            expected_revision=1,
            evidence=(source, counter),
            competing=(alternate[0],),
        )


def game_sample(engine: Engine, arm: Arm, game: Game) -> Sample:
    return Sample(
        id=uuid4(),
        arm=arm,
        cohort=COHORT,
        provenance="Local rapid game",
        game_id=game.id,
        game_revision=game_evidence(engine, game).game_revision,
        ply=1,
    )


def intervention(*samples: Sample) -> Intervention:
    return Intervention(
        **protocol(*samples).model_dump(exclude={"comparison"}),
        objective="Improve recognition",
        method="Explain every forcing reply",
        resource="Local annotated exercises",
        dose="Two sets of six new positions",
        review_conditions="Same rubric and difficulty",
        approval=user(),
        transfer_criterion=CRITERION,
    )


@pytest.mark.parametrize(
    ("transfer_value", "decision", "expected"),
    [(1, "agree", "effective"), (0, "disagree", "ineffective"), (None, "agree", "inconclusive")],
)
def test_intervention_review_is_independent_and_requires_transfer(
    database: tuple[Engine, Game],
    transfer_value: float | None,
    decision: str,
    expected: str,
) -> None:
    engine, game = database
    source = game_evidence(engine, game)
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    anchor = hypotheses.save(KEY, PROPOSAL, evidence=(source,))
    baseline = standalone("baseline", "d4")
    first = game_sample(engine, "transfer_baseline", store_game(engine, game.profile_id, "c4", 2))
    plan = intervention(baseline, first)
    identifier = uuid4()
    with pytest.raises(ValueError, match="probable or currently confirmed"):
        reviews.start_intervention(identifier, anchor, plan)
    probable = PROPOSAL.model_copy(update={"confidence": "probable"})
    anchor = hypotheses.save(KEY, probable, expected_revision=1, evidence=(source,))
    with pytest.raises(ValueError, match="explicit user approval"):
        reviews.start_intervention(
            identifier, anchor, plan.model_copy(update={"approval": user("uncertain")})
        )
    reviews.start_intervention(identifier, anchor, plan)
    reviews.start_intervention(identifier, anchor, plan)
    pending = reviews.history(anchor)["training_intervention"][0]
    assert pending["outcome"] == "pending"
    assert pending["definition"]["mode"] == "experimental"

    follow = standalone("follow_up", "Nf3")
    transfer = game_sample(engine, "transfer", store_game(engine, game.profile_id, "b3", 5))
    review = InterventionReview(
        user=user(decision),
        measurements=tuple(
            Measurement(sample_id=item.id, value=value, evidence="Annotated reply")
            for item, value in ((baseline, 0), (first, 0), (follow, 1), (transfer, transfer_value))
        ),
        exposure=EXPOSURE,
        follow_up=(follow, transfer),
        delivered_dose="Two sets completed.",
        conditions_met=True,
    )
    result = reviews.review_intervention(identifier, review)
    assert result["outcome"] == expected
    assert result["practice"]["finding"] == "meets"
    assert result["real_game_transfer"]["cohorts"]["transfer"]["eligible"] == 1
    assert hypotheses.history(anchor[0])[-1]["proposal"] == probable


def test_migration_legacy_gate_transaction_and_restore(tmp_path: Path) -> None:
    db_path = tmp_path / "live.db"
    engine, _, game = setup_database(db_path, revision="0024_hypotheses")
    backups = BackupService(db_path)
    source = game_evidence(engine, game)
    legacy = PROPOSAL.model_copy(update={"confidence": "confirmed", "review": user()})
    with engine.begin() as db:
        db.exec_driver_sql("INSERT INTO training_hypothesis VALUES (1, ?, ?, ?)", KEY)
        db.exec_driver_sql(
            "INSERT INTO hypothesis_revision (hypothesis_id, number, content) VALUES (1, 1, ?)",
            (legacy.model_dump_json(exclude={"validation_id"}),),
        )
        db.exec_driver_sql(
            "INSERT INTO hypothesis_evidence VALUES (1, ?, 1, ?, '{}')",
            (source.game_id, source.game_revision),
        )
        db.exec_driver_sql(
            "INSERT INTO hypothesis_revision_evidence VALUES (1, 1, ?, 1, 1, 'support')",
            (source.game_id,),
        )
    old = backups.create("manual")
    migrate_database(engine, db_path, before_upgrade=lambda: backups.create("pre-update"))
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    assert hypotheses.history(1)[0]["proposal"] == legacy
    assert not hypotheses.history(1)[0]["confirmation_current"]
    with pytest.raises(ValueError, match="historical or stale"):
        hypotheses.save(KEY, legacy, expected_revision=1, evidence=(source,))
    probable = PROPOSAL.model_copy(update={"confidence": "probable"})
    anchor = hypotheses.save(KEY, probable, expected_revision=1, evidence=(source,))
    sample = standalone("test", "d4")
    identifier = uuid4()
    reviews.start_validation(identifier, anchor, protocol(sample))
    intervention_id = uuid4()
    reviews.start_intervention(intervention_id, anchor, intervention(standalone("baseline", "b3")))
    with engine.begin() as db:
        db.exec_driver_sql("""CREATE TRIGGER interrupt_review AFTER UPDATE ON diagnostic_validation
                              BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
    with pytest.raises(IntegrityError, match="interrupted"):
        reviews.review_validation(identifier, submission((sample,)))
    assert reviews.history(anchor)["diagnostic_validation"][0]["outcome"] == "pending"
    with engine.begin() as db:
        db.exec_driver_sql("DROP TRIGGER interrupt_review")
    assert reviews.review_validation(identifier, submission((sample,)))["outcome"] == "supported"
    reviews.review_intervention(
        intervention_id,
        InterventionReview(
            user=user("uncertain"),
            measurements=(),
            exposure=EXPOSURE,
            delivered_dose="One set completed.",
            conditions_met=False,
        ),
    )
    original = reviews.history(anchor)
    populated = backups.create("manual")
    exported = backups.export(engine)
    assert exported["schema_revision"] == "0025_diagnostic_review"
    preview = backups.prepare(backups.location / old.filename, lambda _: None)
    backups.restore(preview.token, engine)
    assert reviews.history((1, 1)) == {"diagnostic_validation": [], "training_intervention": []}
    assert not hypotheses.history(1)[0]["confirmation_current"]
    preview = backups.prepare(backups.location / populated.filename, lambda _: None)
    backups.restore(preview.token, engine)
    assert reviews.history(anchor) == original
    engine.dispose()


def test_overlapping_game_arms_and_superseded_protocol(database: tuple[Engine, Game]) -> None:
    engine, game = database
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    holdout = game_evidence(engine, game)
    formative_game = store_game(engine, game.profile_id, "Nc3", 1)
    source = game_evidence(engine, formative_game)
    anchor = hypotheses.save(KEY, PROPOSAL, evidence=(source,))
    test = game_sample(engine, "test", game)
    comparison = Sample(
        id=uuid4(),
        arm="comparison",
        cohort=COHORT,
        provenance="Different decision, same game",
        game_id=game.id,
        game_revision=holdout.game_revision,
        ply=2,
    )
    identifier = uuid4()
    reviews.start_validation(identifier, anchor, protocol(test, comparison, comparison=True))
    result = reviews.review_validation(identifier, submission((test, comparison)))
    assert result["outcome"] == "inconclusive"
    assert result["integrity_issues"] == [
        f"sample_overlap:{test.id}",
        f"sample_overlap:{comparison.id}",
    ]

    pending = uuid4()
    reviews.start_validation(pending, anchor, protocol(test))
    hypotheses.save(
        KEY,
        PROPOSAL.model_copy(update={"rationale": "Interpretation has changed."}),
        expected_revision=1,
        evidence=(source,),
    )
    result = reviews.review_validation(pending, submission((test,)))
    assert result["outcome"] == "inconclusive"
    assert result["integrity_issues"] == ["superseded_or_archived_hypothesis"]


def test_confirmed_intervention_and_approval_for_resolved_probable(
    database: tuple[Engine, Game],
) -> None:
    engine, game = database
    source = game_evidence(engine, game)
    hypotheses, reviews = HypothesisStore(engine), DiagnosticReviewStore(engine)
    probable = PROPOSAL.model_copy(update={"confidence": "probable"})
    anchor = hypotheses.save(KEY, probable, evidence=(source,))
    sample = standalone("test", "d4")
    identifier = uuid4()
    reviews.start_validation(identifier, anchor, protocol(sample))
    review = submission((sample,))
    assert reviews.review_validation(identifier, review)["outcome"] == "supported"
    plan = intervention(standalone("baseline", "c4"))
    with pytest.raises(ValueError, match="unresolved diagnosis"):
        reviews.start_intervention(uuid4(), anchor, plan)
    confirmed = probable.model_copy(
        update={"confidence": "confirmed", "review": review.user, "validation_id": identifier}
    )
    current = hypotheses.save(KEY, confirmed, expected_revision=1, evidence=(source,))
    reviews.start_intervention(uuid4(), current, plan)
    history = reviews.history(current)["training_intervention"]
    assert history[0]["definition"]["mode"] == "confirmed"
    assert hypotheses.history(anchor[0])[-1]["confirmation_current"]


def test_observation_cohort_cannot_be_reused_as_holdout(tmp_path: Path) -> None:
    db_path = tmp_path / "cohort.db"
    engine, _, game = setup_database(db_path)
    try:
        cohort_game = game.model_copy(
            update={
                "id": uuid4(),
                "primary_source": GameSource(
                    provider="chess_com",
                    external_id="live:456",
                    original_pgn="1. c4 e5 *",
                ),
                "moves": (Move(ply=1, san="c4", uci="c2c4"), Move(ply=2, san="e5", uci="e7e5")),
            }
        )
        GameStore(engine).create(cohort_game)
        report = observation_report(db_path, PerformanceFilters())
        source = observation_reference(report, "current", game.id.hex, 1, "support")
        anchor = HypothesisStore(engine).save(KEY, PROPOSAL, evidence=(source,))
        reviews = DiagnosticReviewStore(engine)
        sample = game_sample(engine, "test", cohort_game).model_copy(update={"ply": 2})
        identifier = uuid4()
        reviews.start_validation(identifier, anchor, protocol(sample))
        result = reviews.review_validation(identifier, submission((sample,)))
        assert result["outcome"] == "inconclusive"
        assert result["integrity_issues"] == [f"formation_leakage:{sample.id}"]
    finally:
        engine.dispose()
