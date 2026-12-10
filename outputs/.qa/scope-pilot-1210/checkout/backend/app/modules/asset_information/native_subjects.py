"""Pure identity projection over native Field facts and Quality subject pins.

The owning adapters must already have checked authorization, source version/hash,
CURRENT status and observation time. This module neither replaces those checks
nor infers Scope from a document, ITP, engineering reference or matching text.

Native contracts:
* ProductionRecord (including REWORKED rows) owns ``scope_item_id`` directly.
* FieldEvent may carry an explicit ``scope_item_id``.
* QualityAcceptance, InspectionRecord and TestRecord retain their native source
  under ``subject_reference``; its projection stores Scope under ``facts``.
* Material receipts/allocations and engineering revisions do not project a
  canonical Scope identity here. They require their own native relationship
  adapter, not a fallback to a convenient nested reference.
"""

from collections.abc import Mapping
from typing import TypedDict

FIELD_SCOPED_SUBJECT_TYPES = frozenset({"FIELD_PRODUCTION", "FIELD_REWORK", "FIELD_EVENT"})


class NativeScopeSubject(TypedDict):
    scope_item_id: int
    plan_item_id: int | None
    iwp_id: int | None


def _identity(value, field, *, optional=False):
    if value is None and optional:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"ASSET_NATIVE_SUBJECT_INVALID_{field.upper()}")
    return value


def scoped_source_subject(facts: Mapping) -> NativeScopeSubject | None:
    """Extract exact Scope/Plan/IWP IDs, or None when the native fact has no Scope.

    Only the actual ``subject_reference.facts`` edge is followed. Quality's
    control evidence, readiness snapshots and engineering inputs are not the
    inspected subject. Unknown subject kinds therefore fail closed even when an
    unrelated dictionary happens to contain a Scope ID.

    A malformed or contradictory projection raises ValueError, which the owning
    HTTP adapter should translate into its normal 422 subject-mismatch error.
    Nothing is loaded, validated for eligibility, persisted, or mutated here.
    """
    if not isinstance(facts, Mapping):
        raise ValueError("ASSET_NATIVE_SUBJECT_FACTS_REQUIRED")
    subject = facts
    if "subject_reference" in facts:
        reference = facts["subject_reference"]
        if not isinstance(reference, Mapping):
            raise ValueError("ASSET_NATIVE_SUBJECT_REFERENCE_REQUIRED")
        if reference.get("source_type") not in FIELD_SCOPED_SUBJECT_TYPES:
            return None
        _identity(reference.get("source_id"), "source_id")
        subject = reference.get("facts")
        if not isinstance(subject, Mapping):
            raise ValueError("ASSET_NATIVE_SUBJECT_REFERENCE_FACTS_REQUIRED")
        if "subject_reference" in subject:
            raise ValueError("ASSET_NATIVE_SUBJECT_UNSUPPORTED_NESTING")
    scope_id = subject.get("scope_item_id")
    if scope_id is None:
        return None
    scope_id = _identity(scope_id, "scope_item_id")
    if subject is not facts and facts.get("scope_item_id") is not None:
        if _identity(facts["scope_item_id"], "scope_item_id") != scope_id:
            raise ValueError("ASSET_NATIVE_SUBJECT_CONTRADICTORY_SCOPE")
    return {
        "scope_item_id": scope_id,
        "plan_item_id": _identity(subject.get("plan_item_id"), "plan_item_id", optional=True),
        "iwp_id": _identity(subject.get("iwp_id"), "iwp_id", optional=True),
    }


def source_scope_id(facts: Mapping) -> int | None:
    """Convenience scalar for a strict comparison with a candidate's scope_id."""
    subject = scoped_source_subject(facts)
    return subject["scope_item_id"] if subject is not None else None
