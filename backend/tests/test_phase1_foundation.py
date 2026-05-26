from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


def make_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "phase1.db"
    settings = Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{db_path.as_posix()}",
        jwt_secret="test-secret-change-me",
        rate_limit_per_minute=1_000,
    )
    return TestClient(create_app(settings))


def login(client: TestClient, username: str = "adam") -> str:
    response = client.post(
        "/login",
        json={"username": username, "password": "demo-password"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_health_and_openapi_contract(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.json()["environment"] == "test"

        schema = client.get("/openapi.json").json()
        assert "/login" in schema["paths"]
        assert "/audit" in schema["paths"]
        assert "/metrics" in schema["paths"]


def test_login_success_me_and_audit_event(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        token = login(client, "adam")
        headers = {"Authorization": f"Bearer {token}"}

        me = client.get("/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["username"] == "adam"
        assert me.json()["role"] == "auditor"

        audit = client.get("/audit", headers=headers)
        assert audit.status_code == 200
        events = audit.json()
        assert len(events) == 1
        assert events[0]["event_type"] == "auth.login"
        assert events[0]["outcome"] == "allowed"


def test_login_failure_is_audited_without_token(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        denied = client.post(
            "/login",
            json={"username": "alice", "password": "wrong"},
        )
        assert denied.status_code == 401

        auditor_token = login(client, "adam")
        audit = client.get("/audit", headers={"Authorization": f"Bearer {auditor_token}"})
        assert audit.status_code == 200
        outcomes = {event["outcome"] for event in audit.json()}
        assert {"allowed", "denied"} <= outcomes


def test_audit_requires_privileged_role(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        employee_token = login(client, "alice")
        response = client.get("/audit", headers={"Authorization": f"Bearer {employee_token}"})
        assert response.status_code == 403
        assert response.json()["detail"] == "Audit access denied"


def test_tampered_token_is_rejected(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        token = login(client, "alice")
        tampered = token[:-2] + "xx"

        response = client.get("/me", headers={"Authorization": f"Bearer {tampered}"})
        assert response.status_code == 401


def test_metrics_endpoint_exposes_prometheus_text(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        client.get("/health")
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "rag_http_requests_total" in response.text
