"""Explicit handover decisions never create assets, maintenance or native certificates."""

from app.core.time import utc_now
from app.modules.quality.sources import instant
from app.modules.systems_completion.models import CompletionPunchItem
from app.modules.systems_completion.turnover_models import (
    CompletionReadinessAssessment,
    TurnoverAcceptance,
    TurnoverDossier,
    TurnoverPackage,
    VendorDocumentRequirement,
)

TURNOVER_COLLECTIONS = {
    "readiness-assessments": CompletionReadinessAssessment,
    "turnover-packages": TurnoverPackage,
    "dossiers": TurnoverDossier,
    "turnover-acceptances": TurnoverAcceptance,
    "vendor-document-requirements": VendorDocumentRequirement,
}


class TurnoverMixin:
    def create_turnover_package(self, workspace, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "turnover.prepare")
            self._target(workspace, payload.system_id, payload.subsystem_id)
            source = self.source_lookup(workspace, "RFSU", payload.rfsu_id)
            facts = source["facts"]
            if (facts["system_id"], facts.get("subsystem_id")) != (payload.system_id, payload.subsystem_id):
                self._error(422, "TURNOVER_RFSU_TARGET_MISMATCH")
            required = set(payload.required_document_types)
            if (
                len(required) != len(payload.required_document_types)
                or not required <= set(profile.content_json["turnover_document_types"])
                or not set(profile.content_json["required_turnover_document_types"]) <= required
            ):
                self._error(422, "TURNOVER_PROFILE_MANDATORY_DOCUMENT_TYPES_REQUIRED")
            previous = self._get(TurnoverPackage, workspace, payload.supersedes_id) if payload.supersedes_id else None
            self._version(previous.version if previous else 0, expected)
            if previous and (
                (previous.system_id, previous.subsystem_id, previous.package_code)
                != (payload.system_id, payload.subsystem_id, payload.package_code)
                or previous.status != "APPROVED"
            ):
                self._error(409, "TURNOVER_PACKAGE_SUCCESSOR_INVALID")
            data = payload.model_dump(exclude={"reason", "document_references"})
            row = self._new(
                TurnoverPackage,
                workspace,
                **data,
                revision=previous.revision + 1 if previous else 1,
                rfsu_reference=source,
                document_references=self._docs(workspace, payload.document_references),
                **self._profile_pin(profile),
            )
            return self._record(row, "TURNOVER_PACKAGE_CREATED", payload.reason)

        return self._write("turnover.package.create", workspace, payload, key, apply, expected=expected)

    def turnover_package_action(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "turnover.accept" if payload.action == "approve" else "turnover.prepare"
            )
            row = self._get(TurnoverPackage, workspace, identity, lock=True)
            self._version(row.version, expected)
            self._source(workspace, row.rfsu_reference)
            if payload.action == "submit" and row.status == "DRAFT":
                row.status, row.submitted_by, row.submitted_at = "SUBMITTED", self.actor_id, utc_now()
            elif payload.action == "approve" and row.status == "SUBMITTED":
                self._sod(profile, "turnover_preparer_cannot_accept", row.created_by, row.submitted_by)
                row.status, row.approved_by, row.approved_at = "APPROVED", self.actor_id, utc_now()
            else:
                self._error(409, "TURNOVER_PACKAGE_TRANSITION_INVALID")
            return self._record(row, "TURNOVER_PACKAGE_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("turnover.package.action", workspace, payload, key, apply, identity, expected)

    def create_dossier(self, workspace, payload, key):
        def apply():
            _, profile = self._ready(workspace, "turnover.prepare")
            package = self._get(TurnoverPackage, workspace, payload.package_id)
            self._current_definition(workspace, package)
            if payload.supersedes_id:
                previous = self._get(TurnoverDossier, workspace, payload.supersedes_id)
                if previous.package_id != package.id or previous.status not in {"VERIFIED", "REJECTED"}:
                    self._error(409, "TURNOVER_DOSSIER_SUCCESSOR_INVALID")
            entries = []
            for entry in payload.document_entries:
                self._catalog(profile, "turnover_document_types", entry.document_type)
                document = self._document(workspace, entry.document_reference)
                source = self._source(workspace, entry.source_reference) if entry.source_reference else None
                if entry.document_type == "AS_BUILT" and (
                    not source
                    or source["source_type"] != "ENGINEERING_REVISION"
                    or source["facts"].get("purpose_of_issue") != "AS_BUILT"
                ):
                    self._error(422, "TURNOVER_ENGINEERING_AS_BUILT_REVISION_REQUIRED")
                if entry.document_type == "AS_BUILT":
                    native_document = source["facts"].get("document_reference") or {}
                    if any(native_document.get(key) != document.get(key) for key in ("document_id", "attachment_id")):
                        self._error(422, "TURNOVER_AS_BUILT_DOCUMENT_MUST_MATCH_ENGINEERING_REVISION")
                entries.append(
                    {
                        "document_type": entry.document_type,
                        "document_reference": document,
                        "source_reference": source,
                        "description": entry.description,
                    }
                )
            row = self._new(
                TurnoverDossier,
                workspace,
                system_id=package.system_id,
                subsystem_id=package.subsystem_id,
                package_id=package.id,
                dossier_code=payload.dossier_code,
                package_reference={"id": package.id, "version": package.version, "source_hash": package.source_hash},
                document_entries=entries,
                source_references=[self._source(workspace, pin) for pin in payload.source_references],
                supersedes_id=payload.supersedes_id,
                **self._profile_pin(profile),
            )
            return self._record(row, "TURNOVER_DOSSIER_CREATED", payload.reason)

        return self._write("turnover.dossier.create", workspace, payload, key, apply)

    def dossier_action(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "turnover.accept" if payload.action in {"verify", "reject"} else "turnover.prepare"
            )
            row = self._get(TurnoverDossier, workspace, identity, lock=True)
            self._version(row.version, expected)
            if payload.action == "submit" and row.status == "DRAFT":
                row.status, row.submitted_by = "SUBMITTED", self.actor_id
            elif payload.action == "verify" and row.status == "SUBMITTED":
                self._sod(profile, "turnover_preparer_cannot_accept", row.created_by, row.submitted_by)
                latest = self.db.scalar(
                    self._scoped(TurnoverDossier, workspace)
                    .where(TurnoverDossier.package_id == row.package_id)
                    .order_by(TurnoverDossier.id.desc())
                    .limit(1)
                )
                if latest is None or latest.id != row.id:
                    self._error(409, "TURNOVER_ONLY_LATEST_DOSSIER_CAN_BE_VERIFIED")
                target = {"system_id": row.system_id, "subsystem_id": row.subsystem_id, "package_id": row.package_id}
                readiness = self.evaluate_readiness(workspace, "DOSSIER", target)
                if readiness["state"] != "READY":
                    self._error(409, "TURNOVER_DOSSIER_COMPLETENESS_REQUIRED")
                row.status, row.verified_by, row.verified_at = "VERIFIED", self.actor_id, utc_now()
            elif payload.action == "reject" and row.status == "SUBMITTED":
                self._sod(profile, "turnover_preparer_cannot_accept", row.created_by)
                row.status = "REJECTED"
            else:
                self._error(409, "TURNOVER_DOSSIER_TRANSITION_INVALID")
            return self._record(row, "TURNOVER_DOSSIER_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("turnover.dossier.action", workspace, payload, key, apply, identity, expected)

    def create_vendor_document(self, workspace, payload, key):
        def apply():
            _, profile = self._ready(workspace, "turnover.prepare")
            package = self._get(TurnoverPackage, workspace, payload.package_id)
            self._current_definition(workspace, package)
            if payload.procurement_reference.source_type not in {
                "PROCUREMENT_PO",
                "MATERIAL_ITEM",
                "MATERIAL_RECEIPT_LINE",
                "MATERIAL_ALLOCATION",
            }:
                self._error(422, "TURNOVER_NATIVE_PROCUREMENT_SOURCE_REQUIRED")
            self._catalog(profile, "turnover_document_types", payload.document_type)
            row = self._new(
                VendorDocumentRequirement,
                workspace,
                system_id=package.system_id,
                subsystem_id=package.subsystem_id,
                package_id=package.id,
                requirement_code=payload.requirement_code,
                description=payload.description,
                procurement_reference=self._source(workspace, payload.procurement_reference),
                document_type=payload.document_type,
                document_reference=self._document(workspace, payload.document_reference),
                mandatory=payload.mandatory,
                **self._profile_pin(profile),
            )
            return self._record(row, "VENDOR_DOCUMENT_REQUIREMENT_RECORDED", payload.reason)

        return self._write("turnover.vendor_document.create", workspace, payload, key, apply)

    def accept_turnover(self, workspace, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "turnover.accept")
            self._certificate_type(profile, "TURNOVER")
            package = self._get(TurnoverPackage, workspace, payload.package_id)
            dossier = self._get(TurnoverDossier, workspace, payload.dossier_id)
            if dossier.package_id != package.id:
                self._error(422, "TURNOVER_DOSSIER_PACKAGE_MISMATCH")
            self._sod(profile, "turnover_preparer_cannot_accept", package.created_by, dossier.created_by)
            target = {"system_id": package.system_id, "subsystem_id": package.subsystem_id, "package_id": package.id}
            snapshot = self.evaluate_readiness(workspace, "TURNOVER", target, as_of=payload.effective_at)
            if snapshot["state"] != "READY":
                self._error(409, "TURNOVER_CURRENT_READINESS_REQUIRED")
            latest = self.db.scalar(
                self._scoped(TurnoverDossier, workspace)
                .where(TurnoverDossier.package_id == package.id)
                .order_by(TurnoverDossier.id.desc())
                .limit(1)
            )
            if latest.id != dossier.id:
                self._error(409, "TURNOVER_LATEST_VERIFIED_DOSSIER_REQUIRED")
            open_punch = list(
                self.db.scalars(
                    self._target_rows(CompletionPunchItem, workspace, target).where(
                        CompletionPunchItem.status != "CLOSED"
                    )
                )
            )
            if {row.id for row in open_punch} != set(payload.open_punch_ids):
                self._error(409, "TURNOVER_OPEN_PUNCH_REQUIRES_EXPLICIT_ACCEPTANCE")
            for row in open_punch:
                rule = self._pinned_profile(row)["punch_categories"].get(row.category)
                if not rule or rule["blocking"] or not rule["allow_open_turnover"]:
                    self._error(409, "TURNOVER_BLOCKING_PUNCH_CANNOT_BE_ACCEPTED_OPEN")
            prior = self._get(TurnoverAcceptance, workspace, payload.supersedes_id) if payload.supersedes_id else None
            self._version(prior.version if prior else 0, expected)
            if prior and prior.package_id != package.id:
                self._error(422, "TURNOVER_ACCEPTANCE_SUCCESSOR_TARGET_MISMATCH")
            row = self._new(
                TurnoverAcceptance,
                workspace,
                system_id=package.system_id,
                subsystem_id=package.subsystem_id,
                package_id=package.id,
                dossier_id=dossier.id,
                acceptance_code=payload.acceptance_code,
                effective_at=instant(payload.effective_at),
                from_party=payload.from_party,
                to_party=payload.to_party,
                accepted_by=self.actor_id,
                conditions=payload.conditions,
                open_punch_accepted=[self._out(row) for row in open_punch],
                snapshot_json=snapshot,
                document_references=self._docs(workspace, payload.document_references, payload.effective_at),
                supersedes_id=payload.supersedes_id,
                **self._profile_pin(profile),
            )
            return self._record(row, "TURNOVER_EXPLICITLY_ACCEPTED", payload.reason)

        return self._write("turnover.accept", workspace, payload, key, apply, expected=expected)
