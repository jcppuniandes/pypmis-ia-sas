"""Typed turnover projection, evidence and explicit acceptance commands."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, Field

from app.modules.systems_completion.schemas import (
    Code,
    DefinitionIn,
    DocumentPinIn,
    Identity,
    Input,
    ReasonIn,
    SourcePinIn,
    TargetIn,
)


class TurnoverPackageIn(DefinitionIn):
    system_id: Identity
    subsystem_id: Identity | None = None
    package_code: Code
    rfsu_id: Identity
    required_document_types: list[str] = Field(min_length=1, max_length=60)
    as_built_required: bool = True
    planned_date: date | None = None
    supersedes_id: Identity | None = None


class DossierEntryIn(Input):
    document_type: str = Field(min_length=1, max_length=80)
    document_reference: DocumentPinIn
    source_reference: SourcePinIn | None = None
    description: str = Field(min_length=3, max_length=1000)


class DossierIn(ReasonIn):
    package_id: Identity
    dossier_code: Code
    document_entries: list[DossierEntryIn] = Field(min_length=1, max_length=200)
    source_references: list[SourcePinIn] = Field(default_factory=list, max_length=100)
    supersedes_id: Identity | None = None


class TurnoverActionIn(ReasonIn):
    action: Literal["submit", "approve", "verify", "reject"]


class VendorDocumentIn(ReasonIn):
    package_id: Identity
    requirement_code: Code
    description: str = Field(min_length=8, max_length=5000)
    procurement_reference: SourcePinIn
    document_type: str = Field(min_length=1, max_length=80)
    document_reference: DocumentPinIn
    mandatory: bool = True


class TurnoverAcceptanceIn(ReasonIn):
    package_id: Identity
    dossier_id: Identity
    acceptance_code: Code
    effective_at: AwareDatetime
    from_party: str = Field(min_length=2, max_length=300)
    to_party: str = Field(min_length=2, max_length=300)
    conditions: str = Field(min_length=8, max_length=10000)
    open_punch_ids: list[Identity] = Field(default_factory=list, max_length=200)
    document_references: list[DocumentPinIn] = Field(min_length=1, max_length=80)
    supersedes_id: Identity | None = None


class ReadinessIn(ReasonIn):
    stage: Literal["COMPLETION", "RFC", "RFSU", "TURNOVER", "DOSSIER", "AS_BUILT"]
    target: TargetIn
