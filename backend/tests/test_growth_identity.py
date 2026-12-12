import os

os.environ["APP_ENV"] = "development"
os.environ["JWT_SECRET"] = "growth-api-local-test-secret"
os.environ.setdefault("DEEPSEEK_API_KEY", "test-only-import")

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.services import auth_service

AUTHENTICATED_USER_ID = 7


class FakeUser:
    id = AUTHENTICATED_USER_ID


class FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class RecordingSession:
    def __init__(self):
        self.user = FakeUser()
        self.existing = None
        self.added = []

    async def execute(self, query):
        if "users" in str(query).lower():
            return FakeResult(self.user)
        return FakeResult(self.existing)

    def add(self, event):
        self.added.append(event)

    async def commit(self):
        pass


def _client_with_recording_db():
    sessions = []

    def override_get_db():
        session = RecordingSession()
        sessions.append(session)
        yield session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return client, sessions


def _base_payload(client_event_id: str) -> dict:
    return {
        "client_event_id": client_event_id,
        "event_name": "landing_view",
        "source": "uat_source",
        "campaign": "uat_campaign",
        "content": "uat_content",
        "referrer": "https://referrer.example.test/page",
        "landing_page": "https://app.example.test/landing",
        "session_id": "session-uat-identity",
        "anonymous_id": "anonymous-uat-identity",
        "is_test": True,
        "properties": {"locale": "zh"},
    }


def _auth_header() -> dict:
    token = auth_service.create_access_token(AUTHENTICATED_USER_ID)
    return {"Authorization": f"Bearer {token}"}


def test_authenticated_event_uses_verified_identity():
    client, sessions = _client_with_recording_db()
    response = client.post(
        "/api/growth/events",
        json=_base_payload("evt_auth_identity_0001"),
        headers=_auth_header(),
    )
    assert response.status_code == 202
    assert response.json() == {
        "status": "ok",
        "created": True,
        "client_event_id": "evt_auth_identity_0001",
    }
    event = sessions[-1].added[-1]
    assert event.user_id == AUTHENTICATED_USER_ID
    assert event.source == "uat_source"
    assert event.is_test is True


def test_authenticated_user_cannot_override_identity_with_body_user_id():
    client, sessions = _client_with_recording_db()
    payload = _base_payload("evt_auth_override_001")
    payload["user_id"] = 99
    response = client.post(
        "/api/growth/events",
        json=payload,
        headers=_auth_header(),
    )
    assert response.status_code == 202
    event = sessions[-1].added[-1]
    assert event.user_id == AUTHENTICATED_USER_ID


def test_anonymous_caller_cannot_claim_another_account():
    client, sessions = _client_with_recording_db()
    payload = _base_payload("evt_anon_spoof_0001")
    payload["user_id"] = 99
    response = client.post("/api/growth/events", json=payload)
    assert response.status_code == 202
    event = sessions[-1].added[-1]
    assert event.user_id is None


def test_anonymous_event_chain_remains_available():
    client, sessions = _client_with_recording_db()
    response = client.post(
        "/api/growth/events",
        json=_base_payload("evt_anon_normal_0001"),
    )
    assert response.status_code == 202
    event = sessions[-1].added[-1]
    assert event.user_id is None
    assert event.anonymous_id == "anonymous-uat-identity"
    assert event.session_id == "session-uat-identity"


def test_frontend_payload_shape_is_accepted_without_user_identity():
    client, sessions = _client_with_recording_db()
    # This mirrors growthTracking.ts: no user_id and no captured_at is sent.
    frontend_payload = _base_payload("evt_frontend_shape01")
    response = client.post("/api/growth/events", json=frontend_payload)
    assert response.status_code == 202
    event = sessions[-1].added[-1]
    assert event.user_id is None
    assert event.event_name == "landing_view"
    assert event.properties == {"locale": "zh"}
