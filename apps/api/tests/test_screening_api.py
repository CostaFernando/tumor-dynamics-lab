"""HTTP screening lifecycle and hidden-response boundary."""

from pathlib import Path
import runpy
from fastapi.testclient import TestClient
from tumor_api.app import create_app
from tumor_dynamics.storage import Store
from tumor_dynamics.screening_data import import_almanac
from tumor_dynamics.worker import Worker


def test_screening_http_lifecycle_hides_source_responses(tmp_path):
    source_file = runpy.run_path(
        str(Path(__file__).parents[3] / "packages/science/tests/test_screening.py")
    )["source_file"]
    store = Store(tmp_path / "data")
    snapshot = import_almanac(
        source_file(tmp_path / "fictional.csv"), store, synthetic=True
    )
    with TestClient(create_app(store.root)) as client:
        listing = client.get("/screening/snapshots")
        assert listing.status_code == 200
        assert listing.json()[0]["matrix_count"] == 40
        assert '"response":' not in listing.text and "matrices" not in listing.json()[0]
        response = client.post(
            "/screening/campaigns",
            json={"snapshot_id": snapshot.id, "mode": "step", "rounds": 2, "seeds": 1},
        )
        assert response.status_code == 201
        identity = response.json()["id"]
        assert (
            client.post(f"/screening/campaigns/{identity}/finalize").status_code == 409
        )
        with Worker(store) as worker:
            assert worker.process_next() == identity
        step = client.get(f"/screening/campaigns/{identity}").json()
        assert step["status"] == "waiting" and step["final_results"] is None
        assert (
            client.post(f"/screening/campaigns/{identity}/advance").status_code == 200
        )
        with Worker(store) as worker:
            worker.process_next()
        assert (
            client.post(f"/screening/campaigns/{identity}/finalize").json()["status"]
            == "finalized"
        )
        assert (
            client.post(f"/screening/campaigns/{identity}/advance").status_code == 409
        )
        exported = client.get(f"/screening/campaigns/{identity}/export")
        assert (
            exported.status_code == 200
            and exported.headers["content-type"] == "application/zip"
        )
        assert client.get("/screening/campaigns/not-an-id").status_code == 422
