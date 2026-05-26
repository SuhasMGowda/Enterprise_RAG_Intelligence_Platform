import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.database import AuditEvent
from backend.models.schemas import AuditEventCreate

logger = logging.getLogger(__name__)


async def record_audit_event(session: AsyncSession, event: AuditEventCreate) -> AuditEvent:
    audit_event = AuditEvent(**event.model_dump())
    session.add(audit_event)
    await session.commit()
    await session.refresh(audit_event)
    logger.info(
        "audit event persisted",
        extra={
            "event_type": event.event_type,
            "actor": event.actor,
            "role": event.role,
            "outcome": event.outcome,
            "request_id": event.request_id,
        },
    )
    return audit_event


async def list_audit_events(session: AsyncSession, limit: int = 50) -> list[AuditEvent]:
    result = await session.execute(
        select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(limit)
    )
    return list(result.scalars().all())
