from datetime import datetime

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    username: str
    role: str


class UserContext(BaseModel):
    username: str
    role: str
    department: str
    display_name: str


class AuditEventCreate(BaseModel):
    event_type: str
    actor: str
    role: str
    outcome: str
    detail: str
    request_id: str


class AuditEventRead(BaseModel):
    id: int
    event_type: str
    actor: str
    role: str
    outcome: str
    detail: str
    request_id: str
    created_at: datetime


class SourceRead(BaseModel):
    source_id: str
    title: str
    department: str
    sensitivity: str
    source_type: str
    allowed_roles: list[str]
    chunk_count: int = 0


class ChunkRead(BaseModel):
    chunk_id: str
    source_id: str
    citation_id: str
    ordinal: int
    char_start: int
    char_end: int
    department: str
    sensitivity: str
    source_type: str
    allowed_roles: list[str]


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=800)
    top_k: int = Field(default=4, ge=1, le=8)


class Citation(BaseModel):
    citation_id: str
    source_id: str
    title: str
    source_type: str
    snippet: str


class EvidenceTraceItem(BaseModel):
    rank: int
    chunk_id: str
    citation_id: str
    source_id: str
    title: str
    source_type: str
    department: str
    sensitivity: str
    semantic_score: float
    bm25_score: float
    rerank_score: float
    authorization_status: str
    authorization_reason: str
    final_evidence_score: float


class DeniedSource(BaseModel):
    source_id: str
    source_type: str
    authorization_status: str
    authorization_reason: str


class QueryResponse(BaseModel):
    answer: str
    route: str
    provider: str = "local"
    confidence: float
    citations: list[Citation]
    retrieval_trace: list[EvidenceTraceItem]
    denied_sources: list[DeniedSource]
    audit_id: int | None = None


class HealthResponse(BaseModel):
    status: str
    app: str
    environment: str


class ErrorResponse(BaseModel):
    detail: str
