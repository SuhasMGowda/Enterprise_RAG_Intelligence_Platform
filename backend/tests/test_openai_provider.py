import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.db import close_database, configure_database, get_sessionmaker, init_db
from backend.ingestion.service import ingest_dataset
from backend.llm.grounded import build_citations, calculate_confidence
from backend.llm.providers import GroundedAnswer, generate_with_fallback
from backend.main import create_app


ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "datasets"


def settings_for(tmp_path: Path, api_key: str = "") -> Settings:
    return Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'openai.db').as_posix()}",
        jwt_secret="test-secret-change-me",
        rate_limit_per_minute=1_000,
        openai_api_key=api_key,
        openai_model="gpt-4o-mini",
        openai_embedding_model="text-embedding-3-large",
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


def login(client: TestClient, username: str) -> str:
    response = client.post("/login", json={"username": username, "password": "demo-password"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_provider_selection_uses_local_without_api_key() -> None:
    answer = asyncio.run(
        generate_with_fallback(
            settings=Settings(jwt_secret="test-secret-change-me", openai_api_key=""),
            question="unknown",
            route="general",
            evidence=[],
            texts={},
        )
    )

    assert answer.provider == "local"
    assert answer.answer == "Insufficient authorized information available."
    assert answer.citations == []


def test_openai_failure_falls_back_to_local(monkeypatch) -> None:
    class FailingProvider:
        def __init__(self, settings: Settings) -> None:
            pass

        async def generate(self, **kwargs):
            raise RuntimeError("simulated provider outage")

    monkeypatch.setattr("backend.llm.providers.OpenAIGroundedProvider", FailingProvider)

    answer = asyncio.run(
        generate_with_fallback(
            settings=Settings(jwt_secret="test-secret-change-me", openai_api_key="sk-test"),
            question="unknown",
            route="general",
            evidence=[],
            texts={},
        )
    )

    assert answer.provider == "local_fallback"
    assert answer.answer == "Insufficient authorized information available."


def test_streaming_api_preserves_citations_with_openai_provider(monkeypatch, tmp_path: Path) -> None:
    class FakeOpenAIProvider:
        def __init__(self, settings: Settings) -> None:
            self.settings = settings

        async def generate(self, *, question, route, evidence, texts):
            citations = build_citations(evidence, texts)
            citation = citations[0].citation_id
            return GroundedAnswer(
                answer=f"The OpenAI-backed grounded answer uses only authorized evidence [{citation}]",
                citations=citations,
                confidence=calculate_confidence(evidence, citations),
                provider="openai",
                prompt="test prompt",
            )

    monkeypatch.setattr("backend.llm.providers.OpenAIGroundedProvider", FakeOpenAIProvider)
    settings = settings_for(tmp_path, api_key="sk-test")
    asyncio.run(seed(settings))

    with TestClient(create_app(settings)) as client:
        token = login(client, "sam")
        with client.stream(
            "POST",
            "/query/stream",
            json={"question": "Why did authentication fail after deployment?", "top_k": 3},
            headers={"Authorization": f"Bearer {token}"},
        ) as response:
            body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: provider" in body
    assert '"provider": "openai"' in body
    assert "event: token" in body
    assert "event: citations" in body
    assert "security_auth_runbook#chunk-001" in body or "engineering_deploy_notes#chunk-001" in body
