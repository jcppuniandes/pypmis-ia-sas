"""Append-only audit evidence shared by the distinct O4A authorities."""

from sqlalchemy import JSON, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.modules.asset_information.base_models import AssetTenantRecord


class AssetHistory(AssetTenantRecord, Base):
    __tablename__ = "asset_history"
    project_workspace_id: Mapped[int | None] = mapped_column(ForeignKey("enterprise_workspaces.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[int] = mapped_column()
    entity_version: Mapped[int] = mapped_column()
    previous_version: Mapped[int | None] = mapped_column()
    previous_state: Mapped[str | None] = mapped_column(String(40))
    new_state: Mapped[str | None] = mapped_column(String(40))
    event_type: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(Text)
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    __table_args__ = (
        Index("ix_asset_history_subject", "tenant_id", "project_workspace_id", "entity_type", "entity_id"),
    )
