from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditRecord


def record_audit_event(
    session: Session,
    *,
    restaurant_id: UUID,
    actor_id: UUID | None,
    actor_email: str | None,
    entity_type: str,
    entity_id: UUID,
    action: str,
    changes: dict[str, object] | None = None,
) -> None:
    """Append an immutable audit log record inside the caller's active transaction."""
    session.add(
        AuditRecord(
            restaurant_id=restaurant_id,
            actor_id=actor_id,
            actor_email_snapshot=actor_email,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            changes=changes,
            occurred_at=datetime.now(UTC),
        )
    )


def list_entity_audit_records(
    session: Session,
    restaurant_id: UUID,
    entity_type: str,
    entity_id: UUID,
) -> list[AuditRecord]:
    return list(
        session.scalars(
            select(AuditRecord)
            .where(
                AuditRecord.restaurant_id == restaurant_id,
                AuditRecord.entity_type == entity_type,
                AuditRecord.entity_id == entity_id,
            )
            .order_by(AuditRecord.occurred_at.asc(), AuditRecord.id.asc())
        ).all()
    )
