from pathlib import Path
import json
import logging

from pydantic import ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ingestion.chunker import chunk_text
from backend.ingestion.models import IngestedChunk, IngestionReport, SourceMetadata
from backend.ingestion.readers import read_document_text
from backend.models.database import DocumentChunk, SourceDocument

logger = logging.getLogger(__name__)


def load_metadata(dataset_root: Path) -> list[SourceMetadata]:
    metadata_path = dataset_root / "metadata" / "sources.json"
    payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    return [SourceMetadata.model_validate(item) for item in payload["sources"]]


async def ingest_dataset(session: AsyncSession, dataset_root: Path) -> IngestionReport:
    sources = load_metadata(dataset_root)
    await session.execute(delete(DocumentChunk))
    await session.execute(delete(SourceDocument))

    rejected: list[str] = []
    indexed_sources = 0
    indexed_chunks = 0

    for source in sources:
        try:
            chunks = _load_source_chunks(dataset_root, source)
            if not chunks:
                raise ValueError("source produced zero chunks")
            await _persist_source(session, source, chunks)
        except (OSError, ValueError, ValidationError) as exc:
            rejected.append(f"{source.source_id}: {exc}")
            logger.warning("source rejected during ingestion", extra={"source_id": source.source_id})
            continue
        indexed_sources += 1
        indexed_chunks += len(chunks)

    await session.commit()
    return IngestionReport(
        sources_indexed=indexed_sources,
        chunks_indexed=indexed_chunks,
        rejected_sources=rejected,
    )


def _load_source_chunks(dataset_root: Path, source: SourceMetadata) -> list[IngestedChunk]:
    raw_path = (dataset_root / source.path).resolve()
    root = dataset_root.resolve()
    if root not in raw_path.parents and raw_path != root:
        raise ValueError("source path escapes dataset root")
    text = read_document_text(raw_path, source.source_type)
    chunks = chunk_text(source, text)
    for chunk in chunks:
        _validate_chunk_acl(chunk)
    return chunks


def _validate_chunk_acl(chunk: IngestedChunk) -> None:
    required = {
        "source_id": chunk.source_id,
        "department": chunk.department,
        "sensitivity": chunk.sensitivity,
        "allowed_roles": chunk.allowed_roles,
        "source_type": chunk.source_type,
    }
    missing = [key for key, value in required.items() if not value]
    if missing:
        raise ValueError(f"chunk missing ACL metadata: {missing}")


async def _persist_source(
    session: AsyncSession,
    source: SourceMetadata,
    chunks: list[IngestedChunk],
) -> None:
    session.add(
        SourceDocument(
            source_id=source.source_id,
            title=source.title,
            raw_path=source.path,
            department=source.department,
            sensitivity=source.sensitivity,
            source_type=source.source_type,
            allowed_roles_json=json.dumps(source.allowed_roles, sort_keys=True),
            metadata_json=source.model_dump_json(),
        )
    )
    for chunk in chunks:
        session.add(
            DocumentChunk(
                chunk_id=chunk.chunk_id,
                source_id=chunk.source_id,
                citation_id=chunk.citation_id,
                text=chunk.text,
                ordinal=chunk.ordinal,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                department=chunk.department,
                sensitivity=chunk.sensitivity,
                source_type=chunk.source_type,
                allowed_roles_json=json.dumps(chunk.allowed_roles, sort_keys=True),
                metadata_json=chunk.model_dump_json(),
            )
        )


async def list_sources(session: AsyncSession) -> list[tuple[SourceDocument, int]]:
    count_expr = func.count(DocumentChunk.id)
    result = await session.execute(
        select(SourceDocument, count_expr)
        .outerjoin(DocumentChunk, DocumentChunk.source_id == SourceDocument.source_id)
        .group_by(SourceDocument.id)
        .order_by(SourceDocument.source_id)
    )
    return [(source, int(chunk_count)) for source, chunk_count in result.all()]


async def list_chunks(session: AsyncSession) -> list[DocumentChunk]:
    result = await session.execute(select(DocumentChunk).order_by(DocumentChunk.chunk_id))
    return list(result.scalars().all())
