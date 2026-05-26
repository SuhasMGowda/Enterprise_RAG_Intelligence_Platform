from collections import Counter, defaultdict
import json
import logging
import math
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.database import DocumentChunk, SourceDocument
from backend.models.schemas import DeniedSource, EvidenceTraceItem, UserContext

logger = logging.getLogger(__name__)
TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(value: str) -> list[str]:
    return TOKEN_RE.findall(value.lower())


def route_query(question: str) -> str:
    tokens = set(tokenize(question))
    if tokens & {"salary", "salaries", "revenue", "finance", "growth"}:
        return "finance"
    if tokens & {"authentication", "auth", "failure", "failed", "incident", "security"}:
        return "security_logs"
    if tokens & {"compliance", "deployment", "deploy", "increase", "incidents"}:
        return "multi_source"
    if tokens & {"leave", "sick", "policy", "vacation"}:
        return "policy"
    return "general"


async def retrieve_authorized_evidence(
    session: AsyncSession,
    user: UserContext,
    question: str,
    top_k: int,
) -> tuple[str, list[EvidenceTraceItem], list[DeniedSource]]:
    route = route_query(question)
    chunks = await _load_chunks(session)
    authorized: list[_ChunkView] = []
    denied_by_source: dict[str, DeniedSource] = {}

    for chunk in chunks:
        allowed_roles = json.loads(chunk.allowed_roles_json)
        if user.role in allowed_roles:
            authorized.append(_ChunkView.from_db(chunk))
        else:
            denied_by_source.setdefault(
                chunk.source_id,
                DeniedSource(
                    source_id=chunk.source_id,
                    source_type=chunk.source_type,
                    authorization_status="fail",
                    authorization_reason=f"role '{user.role}' is not authorized for this source",
                ),
            )

    if not authorized:
        logger.info("retrieval completed with no authorized corpus", extra={"actor": user.username})
        return route, [], list(denied_by_source.values())

    bm25_scores = _bm25(question, authorized)
    semantic_scores = _semantic_scores(question, authorized)
    max_bm25 = max(bm25_scores.values(), default=0.0) or 1.0

    ranked: list[EvidenceTraceItem] = []
    for chunk in authorized:
        bm25_score = bm25_scores[chunk.chunk_id] / max_bm25
        semantic_score = semantic_scores[chunk.chunk_id]
        rerank_score = _rerank_score(route, chunk)
        final_score = round((0.42 * semantic_score) + (0.43 * bm25_score) + (0.15 * rerank_score), 4)
        ranked.append(
            EvidenceTraceItem(
                rank=0,
                chunk_id=chunk.chunk_id,
                citation_id=chunk.citation_id,
                source_id=chunk.source_id,
                title=chunk.title,
                source_type=chunk.source_type,
                department=chunk.department,
                sensitivity=chunk.sensitivity,
                semantic_score=round(semantic_score, 4),
                bm25_score=round(bm25_score, 4),
                rerank_score=round(rerank_score, 4),
                authorization_status="pass",
                authorization_reason=f"role '{user.role}' is allowed",
                final_evidence_score=final_score,
            )
        )

    ranked.sort(key=lambda item: (item.final_evidence_score, item.semantic_score, item.bm25_score), reverse=True)
    selected = [item.model_copy(update={"rank": index}) for index, item in enumerate(ranked[:top_k], start=1)]
    logger.info(
        "retrieval completed",
        extra={
            "actor": user.username,
            "role": user.role,
            "route": route,
            "authorized_chunks": len(authorized),
            "selected_chunks": len(selected),
            "denied_sources": len(denied_by_source),
        },
    )
    return route, selected, list(denied_by_source.values())


async def evidence_text_by_chunk_id(session: AsyncSession, chunk_ids: list[str]) -> dict[str, str]:
    if not chunk_ids:
        return {}
    result = await session.execute(select(DocumentChunk).where(DocumentChunk.chunk_id.in_(chunk_ids)))
    return {chunk.chunk_id: chunk.text for chunk in result.scalars().all()}


async def _load_chunks(session: AsyncSession) -> list[DocumentChunk]:
    result = await session.execute(select(DocumentChunk).order_by(DocumentChunk.chunk_id))
    return list(result.scalars().all())


class _ChunkView:
    def __init__(
        self,
        *,
        chunk_id: str,
        citation_id: str,
        source_id: str,
        title: str,
        source_type: str,
        department: str,
        sensitivity: str,
        text: str,
    ) -> None:
        self.chunk_id = chunk_id
        self.citation_id = citation_id
        self.source_id = source_id
        self.title = title
        self.source_type = source_type
        self.department = department
        self.sensitivity = sensitivity
        self.text = text

    @classmethod
    def from_db(cls, chunk: DocumentChunk) -> "_ChunkView":
        metadata = json.loads(chunk.metadata_json)
        return cls(
            chunk_id=chunk.chunk_id,
            citation_id=chunk.citation_id,
            source_id=chunk.source_id,
            title=metadata["title"],
            source_type=chunk.source_type,
            department=chunk.department,
            sensitivity=chunk.sensitivity,
            text=chunk.text,
        )


def _bm25(question: str, chunks: list[_ChunkView]) -> dict[str, float]:
    query_terms = tokenize(question)
    if not query_terms:
        return {chunk.chunk_id: 0.0 for chunk in chunks}
    docs = [tokenize(chunk.text) for chunk in chunks]
    avg_len = sum(len(doc) for doc in docs) / max(len(docs), 1)
    document_frequency: dict[str, int] = defaultdict(int)
    for doc in docs:
        for term in set(doc):
            document_frequency[term] += 1

    scores: dict[str, float] = {}
    k1 = 1.4
    b = 0.75
    total_docs = len(docs)
    for chunk, doc in zip(chunks, docs):
        counts = Counter(doc)
        score = 0.0
        for term in query_terms:
            if counts[term] == 0:
                continue
            idf = math.log(1 + (total_docs - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5))
            numerator = counts[term] * (k1 + 1)
            denominator = counts[term] + k1 * (1 - b + b * (len(doc) / max(avg_len, 1)))
            score += idf * (numerator / denominator)
        scores[chunk.chunk_id] = score
    return scores


def _semantic_scores(question: str, chunks: list[_ChunkView]) -> dict[str, float]:
    query_counter = Counter(tokenize(question))
    query_norm = math.sqrt(sum(value * value for value in query_counter.values()))
    scores: dict[str, float] = {}
    for chunk in chunks:
        doc_counter = Counter(tokenize(chunk.text))
        doc_norm = math.sqrt(sum(value * value for value in doc_counter.values()))
        if not query_norm or not doc_norm:
            scores[chunk.chunk_id] = 0.0
            continue
        dot = sum(query_counter[term] * doc_counter.get(term, 0) for term in query_counter)
        scores[chunk.chunk_id] = dot / (query_norm * doc_norm)
    return scores


def _rerank_score(route: str, chunk: _ChunkView) -> float:
    if route == "policy" and chunk.source_type == "pdf" and chunk.department == "hr":
        return 1.0
    if route == "finance" and chunk.department == "finance":
        return 1.0
    if route == "security_logs" and chunk.department in {"security", "engineering"}:
        return 1.0
    if route == "multi_source" and chunk.department in {"compliance", "engineering", "security", "operations", "audit"}:
        return 1.0
    return 0.25
