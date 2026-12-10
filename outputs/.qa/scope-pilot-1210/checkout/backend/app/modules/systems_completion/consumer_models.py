"""Native-domain adoption receipts, not Progress quantities or approved forecasts."""

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.scope_foundation.models import ScopeRecord


class CompletionConsumerDecision(ScopeRecord, Base):
    __tablename__ = "completion_consumer_decisions"
    consumer: Mapped[str] = mapped_column(String(30))
    source_entity_type: Mapped[str] = mapped_column(String(60))
    source_entity_id: Mapped[int] = mapped_column()
    source_root_id: Mapped[int] = mapped_column()
    source_version: Mapped[int] = mapped_column()
    source_hash: Mapped[str] = mapped_column(String(64))
    observed_at: Mapped[datetime] = mapped_column(DateTime)
    decision: Mapped[str] = mapped_column(String(20))
    linked_entity_type: Mapped[str] = mapped_column(String(70))
    linked_entity_id: Mapped[int] = mapped_column()
    source_snapshot: Mapped[dict] = mapped_column(JSON)
    previous_decision_id: Mapped[int | None] = mapped_column(ForeignKey("completion_consumer_decisions.id"))
    reason: Mapped[str] = mapped_column(Text)
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "project_workspace_id",
            "consumer",
            "linked_entity_type",
            "linked_entity_id",
            "source_entity_type",
            "source_root_id",
            "version",
            name="uq_completion_consumer_stream",
        ),
        CheckConstraint(
            "consumer IN ('PROGRESS','FORECAST') AND decision IN ('ADOPT','REJECT','RECONCILE') AND source_version>0 AND length(source_hash)=64",
            name="ck_completion_consumer_source",
        ),
        Index(
            "ix_completion_consumer_native_link",
            "tenant_id",
            "project_workspace_id",
            "consumer",
            "linked_entity_type",
            "linked_entity_id",
        ),
    )


def immutable(*_args):
    raise ValueError("COMPLETION_CONSUMER_DECISION_IMMUTABLE")


event.listen(CompletionConsumerDecision, "before_update", immutable)
event.listen(CompletionConsumerDecision, "before_delete", immutable)
