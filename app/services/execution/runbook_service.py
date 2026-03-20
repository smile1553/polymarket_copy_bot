from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.safety_review import OperationalRunbook
from app.schemas.execution import (
    OperationalRunbookCreateRequest,
    OperationalRunbookResponse,
    OperationalRunbookUpdateRequest,
    RunbookSummary,
)


class RunbookService:
    """Manages lightweight operational runbooks for review-only workflows."""

    def __init__(self, db: Session):
        self.db = db

    def list_runbooks(self, runbook_type: str | None = None) -> list[OperationalRunbookResponse]:
        stmt: Select[tuple[OperationalRunbook]] = select(OperationalRunbook).order_by(OperationalRunbook.updated_at.desc())
        if runbook_type is not None:
            stmt = stmt.where(OperationalRunbook.runbook_type == runbook_type)
        rows = self.db.scalars(stmt).all()
        return [OperationalRunbookResponse.model_validate(item) for item in rows]

    def get_runbook(self, runbook_id: int) -> OperationalRunbookResponse | None:
        runbook = self.db.get(OperationalRunbook, runbook_id)
        if runbook is None:
            return None
        return OperationalRunbookResponse.model_validate(runbook)

    def create_runbook(self, payload: OperationalRunbookCreateRequest) -> OperationalRunbookResponse:
        runbook = OperationalRunbook(
            name=payload.name,
            runbook_type=payload.runbook_type,
            version=payload.version,
            content_markdown=payload.content_markdown,
            is_active=payload.is_active,
        )
        self.db.add(runbook)
        self.db.commit()
        self.db.refresh(runbook)
        return OperationalRunbookResponse.model_validate(runbook)

    def update_runbook(self, runbook_id: int, payload: OperationalRunbookUpdateRequest) -> OperationalRunbookResponse | None:
        runbook = self.db.get(OperationalRunbook, runbook_id)
        if runbook is None:
            return None
        if payload.version is not None:
            runbook.version = payload.version
        if payload.content_markdown is not None:
            runbook.content_markdown = payload.content_markdown
        if payload.is_active is not None:
            runbook.is_active = payload.is_active
        self.db.add(runbook)
        self.db.commit()
        self.db.refresh(runbook)
        return OperationalRunbookResponse.model_validate(runbook)

    def summaries_for_types(self, runbook_types: set[str]) -> list[RunbookSummary]:
        if not runbook_types:
            return []
        rows = self.db.scalars(
            select(OperationalRunbook)
            .where(
                OperationalRunbook.runbook_type.in_(runbook_types),
                OperationalRunbook.is_active.is_(True),
            )
            .order_by(OperationalRunbook.updated_at.desc())
        ).all()
        return [
            RunbookSummary(
                id=item.id,
                name=item.name,
                runbook_type=item.runbook_type,
                version=item.version,
                is_active=item.is_active,
            )
            for item in rows
        ]
