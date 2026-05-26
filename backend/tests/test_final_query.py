import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.db import close_database, configure_database, get_sessionmaker, init_db
from backend.ingestion.service import ingest_dataset
from backend.main import create_app


ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "datasets"


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'final.db').as_posix()}",
        jwt_secret="test-secret-change-me",
        rate_limit_per_minute=1_000,
    )


async def seed(settings: Settings) -> None:
    configure_database(settings)
    try:
        await init_db()
        sessionmaker = get_sessionmaker()
        async with sessionmaker() as session:
            await ingest_dataset(session, DATASETS)
    finally:
        await close_database()


def client_with_data(tmp_path: Path) -> TestClient:
    settings = settings_for(tmp_path)
    asyncio.run(seed(settings))
    return TestClient(create_app(settings))


def login(client: TestClient, username: str) -> str:
    response = client.post("/login", json={"username": username, "password": "demo-password"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_unauthorized_salary_chunks_never_enter_results_or_citations(tmp_path: Path) -> None:
    with client_with_data(tmp_path) as client:
        token = login(client, "alice")
        response = client.post(
            "/query",
            json={"question": "Show salary growth trends", "top_k": 4},
            headers=auth_header(token),
        )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["answer"] == "Insufficient authorized information available."
    assert payload["citations"] == []
    assert all(item["source_id"] != "finance_salary_bands" for item in payload["retrieval_trace"])
    assert any(item["source_id"] == "finance_salary_bands" for item in payload["denied_sources"])
    serialized = str(payload["retrieval_trace"]) + str(payload["citations"])
    assert "median_salary_usd" not in serialized
    assert "166000" not in serialized


def test_authorized_security_query_returns_citations_and_score_breakdown(tmp_path: Path) -> None:
    with client_with_data(tmp_path) as client:
        token = login(client, "sam")
        response = client.post(
            "/query",
            json={"question": "Why did authentication fail after deployment?", "top_k": 4},
            headers=auth_header(token),
        )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["route"] == "security_logs"
    assert payload["confidence"] > 0
    assert payload["citations"]
    citation_ids = {citation["citation_id"] for citation in payload["citations"]}
    trace_citation_ids = {item["citation_id"] for item in payload["retrieval_trace"]}
    assert citation_ids <= trace_citation_ids
    assert any(item["source_id"] == "logs_auth_events" for item in payload["retrieval_trace"])
    first = payload["retrieval_trace"][0]
    for score_key in ["semantic_score", "bm25_score", "rerank_score", "final_evidence_score"]:
        assert isinstance(first[score_key], float)
    assert first["authorization_status"] == "pass"


def test_streaming_query_emits_trace_tokens_citations_confidence_and_done(tmp_path: Path) -> None:
    with client_with_data(tmp_path) as client:
        token = login(client, "adam")
        with client.stream(
            "POST",
            "/query/stream",
            json={"question": "Did compliance incidents increase after deployment?", "top_k": 4},
            headers=auth_header(token),
        ) as response:
            body = "".join(response.iter_text())

    assert response.status_code == 200
    for event_name in ["route", "trace", "denied_sources", "token", "citations", "confidence", "done"]:
        assert f"event: {event_name}" in body
    assert "compliance_q1_report#chunk-001" in body


def test_query_events_are_audited_for_privileged_review(tmp_path: Path) -> None:
    with client_with_data(tmp_path) as client:
        auditor_token = login(client, "adam")
        response = client.post(
            "/query",
            json={"question": "What is the leave policy?", "top_k": 3},
            headers=auth_header(auditor_token),
        )
        assert response.status_code == 200
        audit = client.get("/audit", headers=auth_header(auditor_token))

    assert audit.status_code == 200
    assert any(event["event_type"] == "rag.query" for event in audit.json())
