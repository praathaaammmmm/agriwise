from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.domain.session import EXPIRY_SECONDS
from app.storage.session_store import SessionStore


class FakeClock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_client():
    clock = FakeClock()
    store = SessionStore(clock=clock)
    app = create_app(Settings("demo", None), store=store, run_purge_loop=False)
    return TestClient(app), store, clock


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_expiry_is_two_hours():
    assert EXPIRY_SECONDS == 7200


def test_session_purged_two_hours_after_last_farmer_action():
    client, store, clock = make_client()
    token = client.post("/sessions").json()["token"]
    clock.advance(EXPIRY_SECONDS - 1)
    assert store.purge_expired() == 0
    assert store.get(token) is not None
    clock.advance(1)
    assert store.purge_expired() == 1
    assert store.get(token) is None
    assert client.delete("/sessions/current", headers=auth(token)).json() == {"error": "SESSION_EXPIRED"}


def test_purge_covers_all_session_data():
    _, store, clock = make_client()
    token, session = store.create()
    session.areas["f"] = {"village_id": "x"}
    session.observations["o"] = {}
    session.readbacks["r"] = {}
    session.answers["a"] = {}
    session.consents["field_processing"] = {}
    clock.advance(EXPIRY_SECONDS)
    store.purge_expired()
    assert store.count() == 0


def test_farmer_action_resets_timer():
    _, store, clock = make_client()
    token, _ = store.create()
    clock.advance(EXPIRY_SECONDS - 60)
    store.record_farmer_action(token)
    clock.advance(EXPIRY_SECONDS - 60)
    store.purge_expired()
    assert store.get(token) is not None


def test_health_checks_do_not_reset_timer():
    client, store, clock = make_client()
    token = client.post("/sessions").json()["token"]
    before = store.get(token).last_farmer_action_at
    for _ in range(5):
        clock.advance(EXPIRY_SECONDS / 5)
        client.get("/health")
    store.purge_expired()
    assert store.get(token) is None
    assert before == 1_000_000.0


def test_delete_removes_session_immediately():
    client, store, _ = make_client()
    token = client.post("/sessions").json()["token"]
    assert client.delete("/sessions/current", headers=auth(token)).status_code == 204
    assert store.get(token) is None
    assert store.count() == 0


def test_tokens_are_isolated():
    client, store, _ = make_client()
    a = client.post("/sessions").json()["token"]
    b = client.post("/sessions").json()["token"]
    client.delete("/sessions/current", headers=auth(a))
    assert store.get(b) is not None
