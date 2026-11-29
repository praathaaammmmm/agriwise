from fastapi.testclient import TestClient

from app.config import Settings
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
        },
        "version": "0.1.0",
    }


def test_real_mode_app_has_no_demo_adapter():
    app = create_app(Settings("real", "approved-id"), run_purge_loop=False)
    assert not hasattr(app.state, "demo_adapter")
    assert TestClient(app).get("/health").json()["data_mode"] == "real"
