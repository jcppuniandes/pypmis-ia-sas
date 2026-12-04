"""Strict shared input types and pure assessment envelopes for O4A."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from app.modules.quality.schemas import DocumentPinIn, Input, ReasonIn, SourcePinIn

Identity = Annotated[int, Field(gt=0)]
Code = Annotated[str, Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]*$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class ReadinessCheck(Input):
    code: str
    state: Literal["READY", "PARTIALLY_READY", "NOT_READY", "STALE", "BROKEN_REFERENCE"]
    detail: str
    references: list[dict] = Field(default_factory=list)


class AssessmentResult(Input):
    stage: Literal["ASSET", "OPERATIONS", "CMMS", "DOCUMENTATION"]
    subject_id: Identity
    subject_version: Identity
    subject_hash: Digest
    observed_at: datetime
    state: Literal["READY", "PARTIALLY_READY", "NOT_READY", "STALE", "BROKEN_REFERENCE"]
    checks: list[ReadinessCheck]
    source_snapshot: dict = Field(default_factory=dict)
    evidence_hash: Digest


__all__ = [
    "AssessmentResult",
    "Code",
    "Digest",
    "DocumentPinIn",
    "Identity",
    "Input",
    "ReadinessCheck",
    "ReasonIn",
    "SourcePinIn",
]
