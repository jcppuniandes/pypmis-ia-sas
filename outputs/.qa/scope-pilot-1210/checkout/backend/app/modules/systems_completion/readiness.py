"""Pure governed readiness projections, separated from all certificate commands."""

from decimal import Decimal

from fastapi import HTTPException

from app.core.time import utc_now
from app.modules.basic_data.service import _hash, _json
from app.modules.quality.execution_models import QualityNCR
from app.modules.quality.sources import instant, iso
from app.modules.systems_completion.models import (
    CompletionCheckSheetExecution,
    CompletionItem,
    CompletionMapping,
    CompletionPackage,
    CompletionPunchItem,
    CompletionRequirement,
    CompletionSubsystem,
    CompletionSystem,
    SystemBoundary,
)
from app.modules.systems_completion.service import (
    REQUIREMENT_EVIDENCE,
    package_children_match,
    uncovered_completion_items,
)
from app.modules.systems_completion.turnover_models import (
    CompletionReadinessAssessment,
    TurnoverDossier,
    TurnoverPackage,
    VendorDocumentRequirement,
)

STAGES = {"COMPLETION", "RFC", "RFSU", "TURNOVER", "DOSSIER", "AS_BUILT"}


def check(code, ready, detail, source=None):
    return {
        "code": code,
        "state": "READY" if ready else "NOT_READY",
        "detail": detail,
        **({"source": source} if source is not None else {}),
    }


def mapped_quantities_cover(extents, required_by_scope):
    return bool(required_by_scope) and all(
        scope_id in extents and extents[scope_id]["uom"] == unit and quantity <= extents[scope_id]["quantity"]
        for (scope_id, unit), quantity in required_by_scope.items()
    )


def mapped_scope_is_complete(extents, completed_by_scope):
    """MC must cover the whole explicit physical extent, not just fit inside it."""
    return bool(extents) and all(
        completed_by_scope.get((scope_id, value["uom"])) == value["quantity"] for scope_id, value in extents.items()
    )


class CompletionReadinessMixin:
    def _effective_mappings(self, workspace, target, at):
        rows = self.db.scalars(
            self._target_rows(CompletionMapping, workspace, target)
            .where(CompletionMapping.effective_at <= at, CompletionMapping.created_at <= at)
            .order_by(CompletionMapping.version, CompletionMapping.id)
        )
        latest = {row.mapping_code: row for row in rows}
        return [row for row in latest.values() if row.action == "SET"]

    def _mapping_extents(self, workspace, mappings, at):
        extents = {}
        for row in mappings:
            pin = row.target_reference
            if (pin.get("target_kind") or pin.get("source_type")) != "SCOPE":
                continue
            self._current(workspace, row, at)
            value = self._scope_mapping_extent(workspace, pin, row.quantity, row.uom, at)
            identity = value["scope_id"]
            # Alias mappings cannot invent independent physical portions.
            if identity not in extents or value["quantity"] > extents[identity]["quantity"]:
                extents[identity] = value
        return extents

    def _mapped_iwp(self, workspace, mappings, iwp_id):
        awp = [row.target_reference for row in mappings if row.mapping_type == "AWP"]
        if not awp:
            return True
        iwps = {
            pin.get("target_id") or pin.get("source_id")
            for pin in awp
            if (pin.get("target_kind") or pin.get("source_type")) == "IWP"
        }
        if iwps:
            return iwp_id in iwps
        cwas = {
            pin.get("target_id") or pin.get("source_id")
            for pin in awp
            if (pin.get("target_kind") or pin.get("source_type")) == "CWA"
        }
        if cwas and iwp_id:
            from app.modules.awp.models import WorkPackage

            iwp = self._get(WorkPackage, workspace, iwp_id)
            return iwp.package_type == "IWP" and iwp.cwa_id in cwas
        # Native AWP has no authoritative CWP->IWP parent field. Require its
        # explicit IWP/CWA mapping rather than infer hierarchy by names or IDs.
        return False

    def _target_rows(self, model, workspace, target):
        statement = self._scoped(model, workspace).where(model.system_id == target["system_id"])
        if target.get("subsystem_id"):
            statement = statement.where(model.subsystem_id == target["subsystem_id"])
        return statement

    def _capture_check(self, code, callback):
        try:
            result = callback()
            return check(code, True, "Current exact source and scope verified", result)
        except HTTPException as error:
            if error.status_code not in {403, 404, 409, 422}:
                raise
            return {
                "code": code,
                "state": "BROKEN_REFERENCE" if error.status_code == 404 else "STALE",
                "detail": error.detail,
            }

    def _completion_evidence(self, workspace, target, at):
        checks, preparers = [], set()
        mappings = self._effective_mappings(workspace, target, at)
        scope_ids = set()
        for row in mappings:
            preparers.add(row.created_by)
            pin = row.target_reference
            kind = pin.get("target_kind") or pin.get("source_type")
            checks.append(
                self._capture_check(f"MAPPING:{row.id}", lambda row=row: self._out(self._current(workspace, row, at)))
            )
            if kind == "SCOPE":
                scope_ids.add(pin.get("target_id") or pin.get("source_id"))
        checks.append(
            check("SCOPE_MAPPING", bool(scope_ids), "Canonical Scope mapping required; no WBS/name remapping")
        )
        extent_check = self._capture_check(
            "MAPPED_SCOPE_EXTENTS", lambda: self._mapping_extents(workspace, mappings, at)
        )
        checks.append(extent_check)
        extents = extent_check.get("source", {})
        boundaries = list(
            self.db.scalars(
                self._target_rows(SystemBoundary, workspace, target)
                .where(SystemBoundary.effective_at <= at)
                .order_by(SystemBoundary.version, SystemBoundary.id)
            )
        )
        boundary_latest = {row.boundary_code: row for row in boundaries}
        checks.append(check("BOUNDARY_DEFINED", bool(boundary_latest), "Explicit effective physical/system boundary"))
        for row in boundary_latest.values():
            preparers.add(row.created_by)
            checks.append(
                self._capture_check(f"BOUNDARY:{row.id}", lambda row=row: self._out(self._current(workspace, row, at)))
            )
        statement = self._target_rows(CompletionPackage, workspace, target)
        if target.get("package_id"):
            statement = statement.where(CompletionPackage.id == target["package_id"])
        packages = list(
            self.db.scalars(statement.where(CompletionPackage.created_at <= at).order_by(CompletionPackage.id))
        )
        # An approved successor replaces only its own predecessor, never another package.
        superseded = {row.supersedes_id for row in packages if row.status == "APPROVED" and row.supersedes_id}
        packages = [row for row in packages if row.id not in superseded]
        checks.append(
            check("COMPLETION_PACKAGES", bool(packages), "At least one completion package with mandatory requirements")
        )
        production, acceptance, production_scope = {}, {}, {}
        for package in packages:
            checks.append(
                self._capture_check(
                    f"PACKAGE:{package.id}", lambda row=package: self._out(self._current_definition(workspace, row, at))
                )
            )
            preparers.add(package.created_by)
            requirements = list(
                self.db.scalars(
                    self._scoped(CompletionRequirement, workspace)
                    .where(CompletionRequirement.package_id == package.id)
                    .order_by(CompletionRequirement.sequence)
                )
            )
            items = list(
                self.db.scalars(
                    self._scoped(CompletionItem, workspace)
                    .where(CompletionItem.package_id == package.id)
                    .order_by(CompletionItem.id)
                )
            )
            checks.append(
                check(
                    f"FROZEN_REQUIREMENTS:{package.id}",
                    package_children_match(
                        package.requirements_snapshot,
                        [self._out(row) for row in requirements],
                        [self._out(row) for row in items],
                    ),
                    "Approved package snapshot must equal its exact immutable item and requirement children",
                )
            )
            checks.append(
                check(
                    f"ITEM_REQUIREMENT_COVERAGE:{package.id}",
                    bool(items) and not uncovered_completion_items(items, requirements),
                    "Every completion item requires its own explicit mandatory requirement; package/global scope does not invent coverage",
                )
            )
            item_ids = {row.id for row in items}
            for item in items:
                preparers.add(item.created_by)
                same_target = (item.system_id, item.subsystem_id) == (package.system_id, package.subsystem_id)
                checks.append(check(f"ITEM_TARGET:{item.id}", same_target, "Item belongs to this exact package target"))
                checks.append(
                    self._capture_check(
                        f"ITEM_CURRENT:{item.id}", lambda row=item: self._out(self._current(workspace, row, at))
                    )
                )
            mandatory = [row for row in requirements if row.mandatory]
            for kind in ("CONSTRUCTION", "QUALITY_ACCEPTANCE", "CHECK_SHEET"):
                checks.append(
                    check(
                        f"MANDATORY_{kind}:{package.id}",
                        any(row.requirement_type == kind for row in mandatory),
                        "Field, Quality and independently accepted check sheets are distinct mandatory controls",
                    )
                )
            for requirement in mandatory:
                preparers.add(requirement.created_by)
                code = f"REQUIREMENT:{requirement.id}"
                if requirement.item_id is not None and requirement.item_id not in item_ids:
                    checks.append(
                        check(code, False, "Requirement must reference an item of this exact completion package")
                    )
                    continue
                expected_evidence = REQUIREMENT_EVIDENCE.get(requirement.requirement_type)
                if expected_evidence and expected_evidence != requirement.evidence_kind:
                    checks.append(
                        check(
                            code,
                            False,
                            "The mandatory authority requires its actual typed evidence, not a document substitute",
                        )
                    )
                    continue
                if requirement.evidence_kind == "SOURCE":
                    observed = self._capture_check(
                        code, lambda pin=requirement.source_reference: self._source(workspace, pin, at)
                    )
                    source = observed.get("source", {})
                    kind, facts = source.get("source_type"), source.get("facts", {})
                    expected_kind = {
                        "CONSTRUCTION": "FIELD_PRODUCTION",
                        "QUALITY_ACCEPTANCE": "QUALITY_ACCEPTANCE",
                        "INSPECTION": "QUALITY_INSPECTION",
                        "TEST": "QUALITY_TEST",
                    }.get(requirement.requirement_type)
                    if observed["state"] == "READY" and expected_kind and kind != expected_kind:
                        observed = check(code, False, "Requirement cannot substitute another authority's evidence")
                    if (
                        observed["state"] == "READY"
                        and kind in {"QUALITY_INSPECTION", "QUALITY_TEST"}
                        and facts.get("result") != "PASS"
                    ):
                        observed = check(code, False, "Current closed PASS required")
                    if observed["state"] == "READY" and kind in {"FIELD_PRODUCTION", "QUALITY_ACCEPTANCE"}:
                        subject = facts.get("subject_reference", source)
                        subject_facts = subject.get("facts", facts)
                        scope_id = subject_facts.get("scope_item_id")
                        qty = Decimal(str(facts.get("quantity", "0")))
                        unit = facts.get("uom")
                        if (
                            scope_id not in scope_ids
                            or requirement.quantity is None
                            or requirement.uom != unit
                            or requirement.quantity > qty
                            or not self._mapped_iwp(workspace, mappings, subject_facts.get("iwp_id"))
                        ):
                            observed = check(
                                code, False, "Exact mapped Scope, explicit quantity and UOM coverage required"
                            )
                        else:
                            pin_key = (
                                subject.get("source_id"),
                                subject.get("source_version"),
                                subject.get("source_hash"),
                            )
                            (production if kind == "FIELD_PRODUCTION" else acceptance)[pin_key] = max(
                                (production if kind == "FIELD_PRODUCTION" else acceptance).get(pin_key, Decimal(0)),
                                requirement.quantity,
                            )
                            if kind == "FIELD_PRODUCTION":
                                production_scope[pin_key] = (scope_id, unit)
                    checks.append(observed)
                elif requirement.evidence_kind == "DOCUMENT":
                    checks.append(
                        self._capture_check(
                            code, lambda pin=requirement.document_reference: self._document(workspace, pin, as_of=at)
                        )
                    )
                elif requirement.evidence_kind == "CHECK_SHEET":
                    executions = list(
                        self.db.scalars(
                            self._scoped(CompletionCheckSheetExecution, workspace)
                            .where(
                                CompletionCheckSheetExecution.package_id == package.id,
                                CompletionCheckSheetExecution.created_at <= at,
                            )
                            .order_by(CompletionCheckSheetExecution.id.desc())
                        )
                    )
                    current = next((row for row in executions if requirement.id in row.requirement_ids), None)
                    valid = (
                        current is not None
                        and current.status == "ACCEPTED"
                        and current.result == "PASS"
                        and current.accepted_at <= at
                    )
                    checks.append(
                        check(
                            code,
                            valid,
                            "Latest applicable execution must have independent verification and acceptance",
                            self._out(current) if current else None,
                        )
                    )
                    if current:
                        preparers.update((current.created_by, current.verified_by, current.accepted_by))
                        checks.append(
                            self._capture_check(
                                f"CHECK_CURRENT:{current.id}",
                                lambda row=current: self._out(self._current(workspace, row, at)),
                            )
                        )
                else:
                    checks.append(check(code, False, "An attestation is not mandatory completion evidence"))
        checks.append(
            check(
                "FIELD_QUALITY_GRANULAR_COVERAGE",
                bool(production)
                and all(acceptance.get(key, Decimal(0)) >= quantity for key, quantity in production.items()),
                "Each exact production version/hash must be covered; surplus cannot cross subjects",
            )
        )
        required_by_scope = {}
        for pin, quantity in production.items():
            scope_id, unit = production_scope[pin]
            required_by_scope[(scope_id, unit)] = required_by_scope.get((scope_id, unit), Decimal(0)) + quantity
        checks.append(
            check(
                "MAPPED_SCOPE_QUANTITY_COVERAGE",
                mapped_quantities_cover(extents, required_by_scope),
                "Distinct production quantities must fit the explicit mapped Scope extent; duplicate aliases are not summed",
            )
        )
        checks.append(
            check(
                "MAPPED_CONSTRUCTION_COMPLETE",
                mapped_scope_is_complete(extents, required_by_scope),
                "Every explicit mapped physical extent must be constructed and covered; partial quantities are not Mechanical Completion",
            )
        )
        for ncr in self.db.scalars(self._scoped(QualityNCR, workspace).where(QualityNCR.created_at <= at)):
            terminal_at = ncr.closed_at if ncr.status == "CLOSED" else ncr.updated_at
            if ncr.status in {"CLOSED", "CANCELLED", "REJECTED"} and terminal_at is not None and terminal_at <= at:
                continue
            subject = ncr.subject_reference
            if subject.get("facts", {}).get("scope_item_id") in scope_ids:
                checks.append(check(f"QUALITY_NCR:{ncr.id}", False, "An open construction NCR blocks completion"))
        return {
            "checks": checks,
            "preparer_ids": sorted(actor for actor in preparers if actor),
            "boundaries": [self._out(row) for row in boundary_latest.values()],
        }

    def _punch_checks(self, workspace, target, as_of=None, *, stage="COMPLETION"):
        at = instant(as_of)
        checks = []
        for row in self.db.scalars(
            self._target_rows(CompletionPunchItem, workspace, target).where(CompletionPunchItem.created_at <= at)
        ):
            if row.status == "CLOSED" and row.closed_at is not None and row.closed_at <= at:
                continue
            rule = self._pinned_profile(row)["punch_categories"].get(row.category)
            checks.append(
                check(
                    f"PUNCH:{row.id}",
                    bool(rule) and not rule["blocking"] and (stage != "TURNOVER" or rule["allow_open_turnover"]),
                    "Completion punch retains its own configured policy; never a Quality NCR",
                    {
                        "id": row.id,
                        "version": row.version,
                        "source_hash": row.source_hash,
                        "category": row.category,
                        "status": row.status,
                    },
                )
            )
        return checks

    def _dossier_evidence(self, workspace, target, at):
        package = self._get(TurnoverPackage, workspace, target["package_id"])
        checks = [
            self._capture_check(
                "TURNOVER_PACKAGE", lambda: self._out(self._current_definition(workspace, package, at))
            ),
            self._capture_check("RFSU", lambda: self._source(workspace, package.rfsu_reference, at)),
        ]
        dossier = self.db.scalar(
            self._scoped(TurnoverDossier, workspace)
            .where(TurnoverDossier.package_id == package.id, TurnoverDossier.created_at <= at)
            .order_by(TurnoverDossier.id.desc())
            .limit(1)
        )
        entries = dossier.document_entries if dossier else []
        checks.append(check("DOSSIER_EXISTS", bool(dossier), "CDE projection required; binaries stay in CDE"))
        for kind in package.required_document_types:
            selected = [entry for entry in entries if entry["document_type"] == kind]
            checks.append(
                check("DOSSIER_TYPE:" + kind, bool(selected), "Mandatory document category with pinned CDE revision")
            )
        for entry in entries:
            checks.append(
                self._capture_check(
                    "DOSSIER_CDE:" + entry["document_type"],
                    lambda entry=entry: self._document(workspace, entry["document_reference"], as_of=at),
                )
            )
            if entry.get("source_reference"):
                observed = self._capture_check(
                    "DOSSIER_SOURCE:" + entry["document_type"],
                    lambda entry=entry: self._source(workspace, entry["source_reference"], at),
                )
                checks.append(observed)
            if entry["document_type"] == "AS_BUILT":
                pin = entry.get("source_reference") or {}
                checks.append(
                    check(
                        "AS_BUILT_AUTHORITY",
                        pin.get("source_type") == "ENGINEERING_REVISION"
                        and pin.get("facts", {}).get("purpose_of_issue") == "AS_BUILT",
                        "Approved Engineering AS_BUILT revision, not a second document authority",
                    )
                )
                checks.append(
                    self._capture_check(
                        "AS_BUILT_DOCUMENT_IDENTITY",
                        lambda entry=entry: self._as_built_document(workspace, entry, at),
                    )
                )
        for vendor in self.db.scalars(
            self._scoped(VendorDocumentRequirement, workspace).where(
                VendorDocumentRequirement.package_id == package.id, VendorDocumentRequirement.mandatory.is_(True)
            )
        ):
            checks.append(
                self._capture_check(
                    f"VENDOR_SOURCE:{vendor.id}",
                    lambda row=vendor: self._source(workspace, row.procurement_reference, at),
                )
            )
            checks.append(
                self._capture_check(
                    f"VENDOR_CDE:{vendor.id}",
                    lambda row=vendor: self._document(workspace, row.document_reference, as_of=at),
                )
            )
        return {
            "checks": checks,
            "dossier": dossier,
            "preparer_ids": [package.created_by, dossier.created_by if dossier else None],
        }

    def _as_built_document(self, workspace, entry, at):
        source = self._source(workspace, entry.get("source_reference"), at)
        facts = source.get("facts", {})
        native = facts.get("document_reference")
        if (
            source.get("source_type") != "ENGINEERING_REVISION"
            or facts.get("purpose_of_issue") != "AS_BUILT"
            or not native
        ):
            self._error(409, "COMPLETION_NATIVE_AS_BUILT_DOCUMENT_REQUIRED")
        expected = self._document(workspace, native, as_of=at)
        actual = self._document(workspace, entry["document_reference"], as_of=at)
        keys = ("document_id", "attachment_id", "sha256", "document_version", "attachment_version")
        if any(actual.get(key) != expected.get(key) for key in keys):
            self._error(409, "COMPLETION_AS_BUILT_DOCUMENT_IDENTITY_MISMATCH")
        return actual

    def evaluate_readiness(self, workspace, stage, target, as_of=None):
        project = self._read_project(workspace)
        target = target.model_dump() if hasattr(target, "model_dump") else dict(target)
        target = {key: target.get(key) for key in ("system_id", "subsystem_id", "package_id")}
        if stage not in STAGES:
            self._error(422, "COMPLETION_READINESS_STAGE_INVALID")
        at = instant(as_of)
        if at > utc_now():
            self._error(422, "COMPLETION_FUTURE_ASSESSMENT_FORBIDDEN")
        system = self._get(CompletionSystem, workspace, target["system_id"])
        if target["subsystem_id"]:
            subsystem = self._get(CompletionSubsystem, workspace, target["subsystem_id"])
            if subsystem.system_id != system.id:
                self._error(404, "COMPLETION_TARGET_NOT_FOUND")
        profile = self._completion_profile(project)
        if profile is None:
            self._error(409, "COMPLETION_PUBLISHED_PROFILE_REQUIRED")
        checks = [self._capture_check("SYSTEM", lambda: self._out(self._current_definition(workspace, system, at)))]
        if target["subsystem_id"]:
            checks.append(
                self._capture_check("SUBSYSTEM", lambda: self._out(self._current_definition(workspace, subsystem, at)))
            )
        if stage == "COMPLETION":
            evidence = self._completion_evidence(workspace, target, at)
        elif stage in {"RFC", "RFSU"}:
            evidence = self.commissioning_stage_evidence(workspace, stage, target, at)
        else:
            if not target["package_id"]:
                self._error(422, "COMPLETION_TYPED_PACKAGE_TARGET_REQUIRED")
            package = self._get(TurnoverPackage, workspace, target["package_id"])
            if package.system_id != target["system_id"] or package.subsystem_id != target["subsystem_id"]:
                self._error(404, "COMPLETION_TARGET_NOT_FOUND")
            evidence = self._dossier_evidence(workspace, target, at)
            if stage == "TURNOVER":
                dossier = evidence.get("dossier")
                checks.append(
                    check(
                        "DOSSIER_VERIFIED",
                        dossier is not None and dossier.status == "VERIFIED",
                        "Independent verification required before formal handover",
                    )
                )
            if stage == "AS_BUILT":
                evidence["checks"] = [
                    row
                    for row in evidence["checks"]
                    if row["code"] in {"AS_BUILT_AUTHORITY", "AS_BUILT_DOCUMENT_IDENTITY"}
                    or row["code"].endswith(":AS_BUILT")
                ]
                checks.append(
                    check(
                        "AS_BUILT_REQUIRED",
                        bool(evidence["checks"]),
                        "As-built documentation must remain Engineering/CDE owned",
                    )
                )
        checks.extend(evidence["checks"])
        if stage not in {"DOSSIER", "AS_BUILT"}:
            checks.extend(self._punch_checks(workspace, target, at, stage=stage))
        states = [row["state"] for row in checks]
        state = (
            "READY"
            if states and all(value == "READY" for value in states)
            else "BROKEN_REFERENCE"
            if "BROKEN_REFERENCE" in states
            else "STALE"
            if "STALE" in states
            else "PARTIALLY_READY"
            if "READY" in states
            else "NOT_READY"
        )
        material = _json(
            {
                "stage": stage,
                "target": target,
                "configuration": self._profile_pin(profile),
                "checks": checks,
                "sources": evidence.get("sources", []),
            }
        )
        return material | {
            "state": state,
            "basis_hash": _hash(material),
            "as_of": iso(at),
            "missing": [row["code"] for row in checks if row["state"] != "READY"],
            "preparer_ids": sorted(
                {
                    actor
                    for actor in (
                        *evidence.get("preparer_ids", []),
                        system.created_by,
                        subsystem.created_by if target["subsystem_id"] else None,
                    )
                    if actor is not None
                }
            ),
            "boundaries": evidence.get("boundaries", []),
            "authority": "READINESS_ONLY_NOT_CERTIFICATE_RELEASE_PROGRESS_OR_CMMS",
        }

    def assess_readiness(self, workspace, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "readiness.assess")
            snapshot = self.evaluate_readiness(workspace, payload.stage, payload.target)
            target = snapshot["target"]
            target_key = _hash(target)
            previous = self.db.scalar(
                self._scoped(CompletionReadinessAssessment, workspace)
                .where(
                    CompletionReadinessAssessment.stage == payload.stage,
                    CompletionReadinessAssessment.target_key == target_key,
                )
                .order_by(CompletionReadinessAssessment.version.desc())
                .limit(1)
            )
            self._version(previous.version if previous else 0, expected)
            row = self._new(
                CompletionReadinessAssessment,
                workspace,
                stage=payload.stage,
                system_id=target["system_id"],
                subsystem_id=target["subsystem_id"],
                target_key=target_key,
                target_json=target,
                as_of=instant(snapshot["as_of"]),
                readiness_state=snapshot["state"],
                snapshot_json=snapshot,
                reason=payload.reason,
                version=(previous.version + 1 if previous else 1),
                **self._profile_pin(profile),
            )
            return self._record(row, "READINESS_ASSESSED", payload.reason)

        return self._write("readiness.assess", workspace, payload, key, apply, expected=expected)
