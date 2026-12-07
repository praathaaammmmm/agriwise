import json

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.area_snapshot import SnapshotError
from app.main import create_app


def test_health_reports_demo_mode_only():
    client = TestClient(create_app(Settings("demo", None), run_purge_loop=False))
    body = client.get("/health").json()
    assert body == {
        "status": "ok",
        "data_mode": "demo",
        "providers": {
            "satellite": "demo_adapter",
            "speech_to_text": "local_stub",
            "text_to_speech": "local_stub",
            "llm": "unavailable",
        },
        "version": "0.1.0",
    }


def test_real_mode_app_has_no_demo_adapter(tmp_path):
    p = tmp_path / "snapshot.json"
    p.write_text(json.dumps({"schema_version": 1, "provenance": "real", "fetched_on": "2026-11-29",
                             "area": {"geonames_id": 9978709, "name": "Padhāna", "lat": 29.81634,
                                      "lon": 76.95709, "square_km": 1.5}, "sections": {}}), encoding="utf-8")
    app = create_app(Settings("real", "google_earth_engine", snapshot_path=str(p)), run_purge_loop=False)
    assert not hasattr(app.state, "demo_adapter")
    assert TestClient(app).get("/health").json()["data_mode"] == "real"


def test_real_mode_without_snapshot_refuses_to_start(tmp_path):
    with pytest.raises(SnapshotError):
        create_app(Settings("real", "google_earth_engine", snapshot_path=str(tmp_path / "missing.json")),
                   run_purge_loop=False)
