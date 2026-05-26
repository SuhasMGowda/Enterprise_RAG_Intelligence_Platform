import logging
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth.dependencies import get_current_user
from backend.auth.jwt import create_access_token
from backend.auth.users import authenticate_user
from backend.config import Settings, get_settings
from backend.db import get_session
from backend.llm.providers import generate_with_fallback, stream_answer_tokens
from backend.models.schemas import (
    AuditEventCreate,
    AuditEventRead,
    HealthResponse,
    LoginRequest,
    QueryRequest,
    QueryResponse,
    SourceRead,
    TokenResponse,
    UserContext,
)
from backend.observability.metrics import metrics
from backend.ingestion.service import list_sources
from backend.retrieval.service import evidence_text_by_chunk_id, retrieve_authorized_evidence
from backend.services.audit import list_audit_events, record_audit_event

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    return HealthResponse(status="ok", app=settings.app_name, environment=settings.environment)


@router.get("/metrics")
async def metrics_endpoint() -> Response:
    return Response(metrics.render_prometheus(), media_type="text/plain; version=0.0.4")


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    user = authenticate_user(payload.username, payload.password)
    request_id = getattr(request.state, "request_id", "unknown")
    if not user:
        await record_audit_event(
            session,
            AuditEventCreate(
                event_type="auth.login",
                actor=payload.username,
                role="unknown",
                outcome="denied",
                detail="Invalid username or password",
                request_id=request_id,
            ),
        )
        logger.warning("login denied", extra={"actor": payload.username, "request_id": request_id})
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token, expires_in = create_access_token(
        subject=user.username,
        role=user.role,
        department=user.department,
        settings=settings,
    )
    await record_audit_event(
        session,
        AuditEventCreate(
            event_type="auth.login",
            actor=user.username,
            role=user.role,
            outcome="allowed",
            detail="User authenticated",
            request_id=request_id,
        ),
    )
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        username=user.username,
        role=user.role,
    )


@router.get("/me", response_model=UserContext)
async def me(current_user: UserContext = Depends(get_current_user)) -> UserContext:
    return current_user


@router.get("/audit", response_model=list[AuditEventRead])
async def audit_events(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[AuditEventRead]:
    if current_user.role not in {"auditor", "executive", "security_admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Audit access denied")
    events = await list_audit_events(session, limit=limit)
    return [AuditEventRead.model_validate(event, from_attributes=True) for event in events]


@router.get("/sources", response_model=list[SourceRead])
async def sources(
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[SourceRead]:
    source_rows = await list_sources(session)
    visible_sources: list[SourceRead] = []
    for source, chunk_count in source_rows:
        allowed_roles = json.loads(source.allowed_roles_json)
        if current_user.role not in allowed_roles:
            continue
        visible_sources.append(
            SourceRead(
                source_id=source.source_id,
                title=source.title,
                department=source.department,
                sensitivity=source.sensitivity,
                source_type=source.source_type,
                allowed_roles=allowed_roles,
                chunk_count=chunk_count,
            )
        )
    return visible_sources


@router.post("/query", response_model=QueryResponse)
async def query(
    payload: QueryRequest,
    request: Request,
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> QueryResponse:
    return await _run_query(payload, request, current_user, session, settings)


@router.post("/query/stream")
async def query_stream(
    payload: QueryRequest,
    request: Request,
    current_user: UserContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    response = await _run_query(payload, request, current_user, session, settings)
    return StreamingResponse(_stream_query_response(response), media_type="text/event-stream")


async def _run_query(
    payload: QueryRequest,
    request: Request,
    current_user: UserContext,
    session: AsyncSession,
    settings: Settings,
) -> QueryResponse:
    route, evidence, denied_sources = await retrieve_authorized_evidence(
        session=session,
        user=current_user,
        question=payload.question,
        top_k=payload.top_k,
    )
    texts = await evidence_text_by_chunk_id(session, [item.chunk_id for item in evidence])
    grounded = await generate_with_fallback(
        settings=settings,
        question=payload.question,
        route=route,
        evidence=evidence,
        texts=texts,
    )
    request_id = getattr(request.state, "request_id", "unknown")
    audit_event = await record_audit_event(
        session,
        AuditEventCreate(
            event_type="rag.query",
            actor=current_user.username,
            role=current_user.role,
            outcome="allowed" if grounded.citations else "insufficient",
            detail=json.dumps(
                {
                    "route": route,
                    "provider": grounded.provider,
                    "question": payload.question,
                    "selected_citations": [citation.citation_id for citation in grounded.citations],
                    "denied_sources": [source.source_id for source in denied_sources],
                    "confidence": grounded.confidence,
                },
                sort_keys=True,
            ),
            request_id=request_id,
        ),
    )
    return QueryResponse(
        answer=grounded.answer,
        route=route,
        provider=grounded.provider,
        confidence=grounded.confidence,
        citations=grounded.citations,
        retrieval_trace=evidence,
        denied_sources=denied_sources,
        audit_id=audit_event.id,
    )


async def _stream_query_response(response: QueryResponse) -> AsyncIterator[str]:
    yield _sse("route", {"route": response.route})
    yield _sse("provider", {"provider": response.provider})
    yield _sse("trace", [item.model_dump() for item in response.retrieval_trace])
    yield _sse("denied_sources", [item.model_dump() for item in response.denied_sources])
    async for token in stream_answer_tokens(response.answer):
        yield _sse("token", {"text": token})
    yield _sse("citations", [citation.model_dump() for citation in response.citations])
    yield _sse("confidence", {"confidence": response.confidence})
    yield _sse("done", {"audit_id": response.audit_id})


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"
