import asyncio
import json
from pathlib import Path
import shutil

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from backend.config import Settings
from backend.db import close_database, configure_database, get_sessionmaker, init_db
from backend.ingestion.service import ingest_dataset, list_chunks
from backend.main import create_app
from backend.models.database import DocumentChunk


ROOT = Path(__file__).resolve().parents[2]
DATASETS = ROOT / "datasets"


def settings_for(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'phase2.db').as_posix()}",
        jwt_secret="test-secret-change-me",
        rate_limit_per_minute=1_000,
    )


async def ingest_into(settings: Settings, dataset_root: Path = DATASETS):
    configure_database(settings)
    try:
        await init_db()
        sessionmaker = get_sessionmaker()
        async with sessionmaker() as session:
            report = await ingest_dataset(session, dataset_root)
            chunks = await list_chunks(session)
        return report, chunks
    finally:
        await close_database()


def login(client: TestClient, username: str) -> str:
    response = client.post(
        "/login",
        json={"username": username, "password": "demo-password"},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_ingestion_persists_acl_metadata_and_traceable_citations(tmp_path: Path) -> None:
    report, chunks = asyncio.run(ingest_into(settings_for(tmp_path)))

    assert report.sources_indexed == 9
    assert report.chunks_indexed >= 9
    assert report.rejected_sources == []
    assert chunks

    first = chunks[0]
    metadata = json.loads(first.metadata_json)
    for key in ["source_id", "department", "sensitivity", "allowed_roles", "source_type"]:
        assert metadata[key]
    assert first.chunk_id.startswith(f"{first.source_id}:")
    assert first.citation_id.startswith(f"{first.source_id}#chunk-")
    assert first.char_start >= 0
    assert first.char_end > first.char_start


def test_employee_cannot_see_restricted_salary_source_after_indexing(tmp_path: Path) -> None:
    settings = settings_for(tmp_path)
    asyncio.run(ingest_into(settings))

    with TestClient(create_app(settings)) as client:
        employee_token = login(client, "alice")
        sources = client.get("/sources", headers={"Authorization": f"Bearer {employee_token}"})
        assert sources.status_code == 200
        source_ids = {source["source_id"] for source in sources.json()}
    asyncio.run(close_database())

    assert "finance_salary_bands" not in source_ids
    assert "hr_leave_policy" in source_ids
    assert "operations_service_metrics" in source_ids


def test_malformed_metadata_is_rejected_before_chunks_are_indexed(tmp_path: Path) -> None:
    bad_dataset = tmp_path / "bad_dataset"
    shutil.copytree(DATASETS, bad_dataset)
    metadata_path = bad_dataset / "metadata" / "sources.json"
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload["sources"][0].pop("allowed_roles")
    metadata_path.write_text(json.dumps(payload), encoding="utf-8")

    settings = settings_for(tmp_path)
    with pytest.raises(ValidationError):
        asyncio.run(ingest_into(settings, bad_dataset))

    configure_database(settings)
    asyncio.run(init_db())
    sessionmaker = get_sessionmaker()

    async def count_chunks() -> int:
        async with sessionmaker() as session:
            result = await session.execute(select(DocumentChunk))
            return len(result.scalars().all())

    assert asyncio.run(count_chunks()) == 0
    asyncio.run(close_database())


def test_unknown_role_metadata_is_rejected_as_unauthorized_for_indexing(tmp_path: Path) -> None:
    bad_dataset = tmp_path / "unknown_role_dataset"
    shutil.copytree(DATASETS, bad_dataset)
    metadata_path = bad_dataset / "metadata" / "sources.json"
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    payload["sources"][0]["allowed_roles"] = ["employee", "contractor"]
    metadata_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValidationError, match="unknown allowed_roles"):
        asyncio.run(ingest_into(settings_for(tmp_path), bad_dataset))


def test_citation_chain_keeps_raw_document_source_and_chunk_identity(tmp_path: Path) -> None:
    _, chunks = asyncio.run(ingest_into(settings_for(tmp_path)))
    salary_chunk = next(chunk for chunk in chunks if chunk.source_id == "finance_salary_bands")
    metadata = json.loads(salary_chunk.metadata_json)

    assert metadata["raw_path"] == "finance/salary_bands.csv"
    assert metadata["title"] == "Salary Bands and Growth"
    assert salary_chunk.source_type == "csv"
    assert salary_chunk.citation_id == f"{salary_chunk.source_id}#chunk-{salary_chunk.ordinal:03d}"
