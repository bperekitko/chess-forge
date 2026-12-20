from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from test_analysis_queue import setup_database
from test_diagnostic_review import (
    EXPOSURE,
    intervention,
    protocol,
    standalone,
    submission,
    user,
)
from test_hypotheses import PROPOSAL
from test_weakness_refresh import ACTIVATE, RULE, filters_for, mate_game

from backend.app import create_app
from backend.modules.games.store import GameStore
from backend.modules.weakness.diagnostic_review import InterventionReview
from backend.modules.weakness.review_measurements import Measurement


def test_dashboard_review_flow_persists_across_app_restart(tmp_path: Path) -> None:
    path = tmp_path / "live.db"
    engine, _, initial = setup_database(path)
    game = mate_game(initial.profile_id)
    GameStore(engine).create(game)
    filters = filters_for(engine, game)
    engine.dispose()
    root = "/api/analysis/weaknesses"
    with TestClient(
        create_app(path, port=18765),
        base_url="http://localhost:18765",
        headers={"Origin": "http://localhost:18765"},
    ) as client:
        assert client.get(root).json()["active"] == []
        assert client.post(f"{root}/refresh", json=filters.model_dump(mode="json")).is_success
        dashboard = client.get(root, params={"cohort": filters.cohort}).json()
        snapshot = dashboard["snapshot"]["id"]
        assert any(item["rule"] == RULE and item["findings"] for item in dashboard["candidates"])
        created = client.post(
            f"{root}/snapshots/{snapshot}/candidates/{RULE}",
            json=PROPOSAL.model_copy(update={"confidence": "probable"}).model_dump(mode="json"),
        )
        assert created.is_success, created.text
        identity, revision = created.json()
        hypothesis = f"{root}/hypotheses/{identity}"
        anchor = f"{hypothesis}/{revision}"
        evidence = client.get(hypothesis).json()["history"][0]["evidence"][0]
        assert evidence["snapshot"]["finding"]["viewer"].endswith("ply=3")
        workflow = client.get(root).json()["hypotheses"][0]["workflow"]
        assert workflow["can_start_intervention"]
        assert workflow["intervention"] is None
        baseline, follow = standalone("baseline", "c4"), standalone("follow_up", "Nf3")
        intervention_id = uuid4()
        planned = client.post(
            f"{anchor}/intervention/{intervention_id}",
            json=intervention(baseline).model_dump(mode="json"),
        )
        assert planned.is_success, planned.text
        workflow = client.get(root).json()["hypotheses"][0]["workflow"]
        assert workflow["intervention"] == {
            "id": str(intervention_id),
            "outcome": "pending",
            "mode": "experimental",
        }
        assert client.get(root).json()["active"] == []
        intervention_review = InterventionReview(
            user=user(),
            measurements=(
                Measurement(sample_id=baseline.id, value=0, evidence="Baseline attempt"),
                Measurement(sample_id=follow.id, value=1, evidence="Follow-up attempt"),
            ),
            exposure=EXPOSURE,
            follow_up=(follow,),
            delivered_dose="Two sets",
            conditions_met=True,
        )
        response = client.post(
            f"{root}/intervention/{intervention_id}",
            json=intervention_review.model_dump(mode="json"),
        )
        assert response.is_success, response.text
        assert response.json()["practice"]["finding"] == "meets"
        assert response.json()["real_game_transfer"]["finding"] == "inconclusive"
        sample = standalone("test", "d4")
        validation_id = uuid4()
        assert client.post(
            f"{anchor}/validation/{validation_id}", json=protocol(sample).model_dump(mode="json")
        ).is_success
        assert client.get(root).json()["hypotheses"][0]["workflow"]["pending_validation"] == str(
            validation_id
        )
        review = submission((sample,)).model_dump(mode="json")
        preview = client.post(f"{root}/validation/{validation_id}/preview", json=review)
        assert preview.is_success, preview.text
        assert preview.json()["outcome"] == "supported"
        assert (
            client.get(hypothesis).json()["reviews"]["1"]["diagnostic_validation"][0]["outcome"]
            == "pending"
        )
        assert client.post(f"{anchor}/confirm/{validation_id}").status_code == 422
        result = client.post(f"{root}/validation/{validation_id}", json=review)
        assert result.json() == preview.json()
        assert result.json()["outcome"] == "supported"
        workflow = client.get(root).json()["hypotheses"][0]["workflow"]
        assert workflow["pending_validation"] is None
        assert workflow["supported_validation"] == str(validation_id)
        assert not workflow["can_start_intervention"]
        assert client.post(f"{anchor}/confirm/{validation_id}").json() == [identity, 2]
        proposal_id = uuid4()
        assert client.post(
            f"{hypothesis}/2/priorities/{proposal_id}?refresh_id={snapshot}",
            json=ACTIVATE.model_dump(mode="json"),
        ).is_success
        assert client.get(root).json()["active"] == []
        assert client.post(
            f"{root}/priorities/{proposal_id}", json=user().model_dump(mode="json")
        ).is_success
        assert (
            client.post(
                f"{root}/priorities/{proposal_id}", json=user("disagree").model_dump(mode="json")
            ).status_code
            == 409
        )
    with TestClient(
        create_app(path, port=18765),
        base_url="http://localhost:18765",
        headers={"Origin": "http://localhost:18765"},
    ) as client:
        assert client.get(root).json()["active"][0]["hypothesis_id"] == identity
        detail = client.get(hypothesis).json()
        assert detail["history"][-1]["confirmation_current"]
        assert detail["reviews"]["1"]["training_intervention"][0]["outcome"] == "inconclusive"


def test_authored_revisions_roster_and_snapshot_comparison(tmp_path: Path) -> None:
    path = tmp_path / "live.db"
    engine, _, initial = setup_database(path)
    game = mate_game(initial.profile_id)
    store = GameStore(engine)
    store.create(game)
    filters = filters_for(engine, game)
    root = "/api/analysis/weaknesses"
    with TestClient(
        create_app(path, port=18765),
        base_url="http://localhost:18765",
        headers={"Origin": "http://localhost:18765"},
    ) as client:
        assert client.post(f"{root}/refresh", json=filters.model_dump(mode="json")).is_success
        query = {"cohort": filters.cohort}
        before = client.get(root, params=query).json()["snapshot"]["id"]
        assert any(row["id"] == game.id.hex for row in client.get(f"{root}/games").json())
        positions = client.get(f"{root}/games/{game.id}/positions").json()
        assert positions["positions"][2] == {"ply": 3, "san": "g4"}
        draft = {
            "category": "tactical awareness",
            "statement": "Overlooked threats in this position",
            "methodology": "Manual board review",
            "rationale": "Review a further position before attributing a cause.",
            "confidence": "suspected",
            "filters": filters.model_dump(mode="json"),
            "evidence": [
                {
                    "game_id": str(game.id),
                    "game_revision": positions["revision"],
                    "ply": 3,
                    "role": "support",
                    "note": "The played move allows mate.",
                }
            ],
        }
        created = client.post(f"{root}/hypotheses", json=draft)
        assert created.is_success, created.text
        identity, revision = created.json()
        hypothesis = f"{root}/hypotheses/{identity}"
        anchor = f"{hypothesis}/{revision}"
        counter = client.post(
            f"{root}/hypotheses",
            json={**draft, "statement": "Alternative explanation", "evidence": []},
        ).json()[0]
        sample = standalone("test", "c4").model_copy(
            update={
                "game_id": game.id,
                "game_revision": positions["revision"],
                "ply": 3,
                "fen": None,
            }
        )
        roster = client.post(
            f"{anchor}/roster",
            json={
                "samples": [sample.model_dump(mode="json")],
                "exposure": EXPOSURE.model_dump(mode="json"),
            },
        )
        assert roster.is_success, roster.text
        assert f"formation_leakage:{sample.id}" in roster.json()["issues"]
        old_evidence = client.get(hypothesis).json()["history"][0]["evidence"][0]
        revision_draft = {
            **draft,
            "evidence": [],
            "retained": {str(old_evidence["id"]): "counter"},
            "competing": [counter],
            "rationale": "The position challenges the revised explanation.",
        }
        assert client.post(anchor, json=revision_draft).json() == [identity, 2]
        assert client.post(anchor, json=revision_draft).status_code == 409
        history = client.get(hypothesis).json()["history"]
        assert history[0]["evidence"][0]["role"] == "support"
        assert history[1]["evidence"][0]["role"] == "counter"
        assert history[1]["alternatives"] == [counter]
        store.set_diagnostic_inclusion(game.id, included=False)
        assert client.post(f"{root}/hypotheses", json=draft).status_code == 409
        assert client.post(f"{root}/refresh", json=filters.model_dump(mode="json")).is_success
        after = client.get(root, params=query).json()["snapshot"]["id"]
        comparison = client.get(f"{root}/snapshots/{before}/{after}")
        assert comparison.is_success, comparison.text
        assert comparison.json()["sources"][0]["status"] == "stale"
    engine.dispose()
