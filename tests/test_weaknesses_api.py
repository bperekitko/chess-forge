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
        baseline, follow = standalone("baseline", "c4"), standalone("follow_up", "Nf3")
        intervention_id = uuid4()
        planned = client.post(
            f"{anchor}/intervention/{intervention_id}",
            json=intervention(baseline).model_dump(mode="json"),
        )
        assert planned.is_success, planned.text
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
        result = client.post(
            f"{root}/validation/{validation_id}", json=submission((sample,)).model_dump(mode="json")
        )
        assert result.json()["outcome"] == "supported"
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
