"""Pre-commissioning and commissioning observations retain their own authority."""

from decimal import Decimal

from app.core.time import utc_now
from app.modules.quality.sources import instant
from app.modules.systems_completion.commissioning_models import (
    CommissioningDeficiency,
    CommissioningEvent,
    CommissioningExecution,
    CommissioningPackage,
    CommissioningProcedure,
    EnergizationAuthorization,
    EnergizationEvent,
    FunctionalTest,
    FunctionalTestExecution,
    PreCommissioningExecution,
    PreCommissioningPackage,
    PreCommissioningProcedure,
    ReadyForCommissioningCertificate,
    ReadyForStartUpCertificate,
    SystemStartUpEvent,
)
from app.modules.systems_completion.readiness import check

COMMISSIONING_COLLECTIONS = {
    "precommissioning-packages": PreCommissioningPackage,
    "precommissioning-procedures": PreCommissioningProcedure,
    "precommissioning-executions": PreCommissioningExecution,
    "commissioning-packages": CommissioningPackage,
    "commissioning-procedures": CommissioningProcedure,
    "commissioning-executions": CommissioningExecution,
    "tests": FunctionalTest,
    "test-executions": FunctionalTestExecution,
    "events": CommissioningEvent,
    "deficiencies": CommissioningDeficiency,
    "rfc": ReadyForCommissioningCertificate,
    "rfsu": ReadyForStartUpCertificate,
    "energization-authorizations": EnergizationAuthorization,
    "energization-events": EnergizationEvent,
    "startup": SystemStartUpEvent,
}


def measurements_pass(criteria, measurements):
    values = {row["code"]: row for row in measurements}
    for criterion in criteria:
        if not criterion["mandatory"]:
            continue
        value = values.get(criterion["code"])
        if not value:
            return False
        if criterion["kind"] == "NUMERIC":
            if value.get("value") is None or value.get("text") is not None or value.get("uom") != criterion["uom"]:
                return False
            number = Decimal(str(value["value"]))
            if (
                not number.is_finite()
                or (criterion["lower_limit"] is not None and number < Decimal(str(criterion["lower_limit"])))
                or (criterion["upper_limit"] is not None and number > Decimal(str(criterion["upper_limit"])))
            ):
                return False
        elif value.get("text") != criterion["expected"] or value.get("value") is not None:
            return False
    return True


def frozen_criteria(criteria):
    """Preserve decimal precision in the persisted JSON definition snapshot."""
    return [criterion.model_dump(mode="json") for criterion in criteria]


class CommissioningMixin:
    def _commission_approved(self, workspace, row, at=None):
        if row.status != "APPROVED" or row.approved_at is None or row.approved_at > instant(at):
            self._error(409, "COMMISSIONING_APPROVED_DEFINITION_REQUIRED")
        return self._current(workspace, row, at)

    def _commission_prerequisites(self, workspace, body, at=None):
        result = dict(body)
        for name, value in result.items():
            if isinstance(value, dict):
                result[name] = self._document(workspace, value, as_of=at)
            elif isinstance(value, list):
                result[name] = self._docs(workspace, value, at)
        return result

    def create_commission_definition(self, workspace, resource, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "commissioning.prepare")
            model = COMMISSIONING_COLLECTIONS[resource]
            data = payload.model_dump(exclude={"reason"})
            if hasattr(payload, "criteria"):
                data["criteria"] = frozen_criteria(payload.criteria)
            data["document_references"] = self._docs(workspace, payload.document_references)
            prior = self._get(model, workspace, payload.supersedes_id) if payload.supersedes_id else None
            self._version(prior.version if prior else 0, expected)
            if prior:
                self._commission_approved(workspace, prior)
                if prior.code != payload.code:
                    self._error(422, "COMMISSIONING_SUCCESSOR_CODE_MISMATCH")
                data["revision"] = prior.revision + 1
            if model in {PreCommissioningPackage, CommissioningPackage}:
                self._target(workspace, payload.system_id, payload.subsystem_id)
                self._person(payload.responsible_user_id)
                kind, identity = (
                    ("MC", payload.mechanical_completion_id)
                    if model is PreCommissioningPackage
                    else ("RFC", payload.rfc_id)
                )
                parent = self.source_lookup(workspace, kind, identity)
                if (parent["facts"]["system_id"], parent["facts"].get("subsystem_id")) != (
                    payload.system_id,
                    payload.subsystem_id,
                ):
                    self._error(422, "COMMISSIONING_PARENT_TARGET_MISMATCH")
                data["source_references"] = [
                    parent,
                    *[self._source(workspace, pin) for pin in payload.source_references],
                ]
                data["prerequisites"] = self._commission_prerequisites(workspace, payload.prerequisites.model_dump())
                if model is PreCommissioningPackage:
                    for value in payload.activity_types:
                        self._catalog(profile, "precommissioning_activity_types", value)
                else:
                    for target in payload.system_targets:
                        self._target(workspace, target.system_id, target.subsystem_id)
                        source = self.source_lookup(workspace, "RFC", target.rfc_id or payload.rfc_id)
                        if (source["facts"]["system_id"], source["facts"].get("subsystem_id")) != (
                            target.system_id,
                            target.subsystem_id,
                        ):
                            self._error(422, "COMMISSIONING_MULTI_SYSTEM_RFC_TARGET_MISMATCH")
                        data["source_references"].append(source)
            else:
                package_model = PreCommissioningPackage if model is PreCommissioningProcedure else CommissioningPackage
                package = self._get(package_model, workspace, payload.package_id)
                self._commission_approved(workspace, package)
                data.update(system_id=package.system_id, subsystem_id=package.subsystem_id)
                if model is FunctionalTest:
                    procedure = self._get(CommissioningProcedure, workspace, payload.procedure_id)
                    self._commission_approved(workspace, procedure)
                    if procedure.package_id != package.id:
                        self._error(422, "COMMISSIONING_TEST_PROCEDURE_PACKAGE_MISMATCH")
                    self._catalog(profile, "test_types", payload.test_kind)
                else:
                    data["engineering_references"] = [
                        self._source(workspace, pin) for pin in payload.engineering_references
                    ]
                    if any(
                        pin["source_type"]
                        not in {
                            "IFC_RELEASE",
                            "ENGINEERING_REVISION",
                            "ENGINEERING_DESIGN_PACKAGE",
                            "ENGINEERING_REVIEW",
                        }
                        for pin in data["engineering_references"]
                    ):
                        self._error(422, "COMMISSIONING_ENGINEERING_REFERENCE_REQUIRED")
                    data["vendor_document_references"] = self._docs(workspace, payload.vendor_document_references)
                    data["safety_references"] = self._docs(workspace, payload.safety_references)
                    data["instrument_references"] = [
                        self._source(workspace, pin) for pin in payload.instrument_references
                    ]
                    if any(
                        pin["source_type"] not in {"FIELD_EQUIPMENT_REFERENCE", "MATERIAL_ITEM"}
                        for pin in data["instrument_references"]
                    ):
                        self._error(422, "COMMISSIONING_CANONICAL_INSTRUMENT_REFERENCE_REQUIRED")
                    if model is PreCommissioningProcedure:
                        self._catalog(profile, "precommissioning_activity_types", payload.activity_type)
                        if payload.activity_type not in package.activity_types:
                            self._error(422, "COMMISSIONING_ACTIVITY_OUTSIDE_PACKAGE")
                    else:
                        self._catalog(profile, "commissioning_procedure_types", payload.procedure_type)
            row = self._new(model, workspace, **data, **self._profile_pin(profile))
            return self._record(row, "COMMISSIONING_DEFINITION_CREATED", payload.reason)

        return self._write(
            "commissioning.definition.create." + resource, workspace, payload, key, apply, expected=expected
        )

    def commission_definition_action(self, workspace, resource, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "commissioning.approve" if payload.action == "approve" else "commissioning.prepare"
            )
            row = self._get(COMMISSIONING_COLLECTIONS[resource], workspace, identity, lock=True)
            self._version(row.version, expected)
            if payload.action == "submit" and row.status == "DRAFT":
                row.status = "SUBMITTED"
            elif payload.action == "approve" and row.status == "SUBMITTED":
                self._sod(profile, "commissioning_author_cannot_approve", row.created_by)
                for pin in getattr(row, "source_references", []):
                    self._source(workspace, pin)
                row.status, row.approved_by, row.approved_at = "APPROVED", self.actor_id, utc_now()
            else:
                self._error(409, "COMMISSIONING_DEFINITION_TRANSITION_INVALID")
            return self._record(row, "COMMISSIONING_DEFINITION_" + payload.action.upper(), payload.reason, changed=True)

        return self._write(
            "commissioning.definition.action." + resource, workspace, payload, key, apply, identity, expected
        )

    def create_commission_execution(self, workspace, resource, payload, key):
        def apply():
            _, profile = self._ready(workspace, "commissioning.execute")
            model = COMMISSIONING_COLLECTIONS[resource]
            pre = model is PreCommissioningExecution
            procedure = self._get(
                PreCommissioningProcedure if pre else CommissioningProcedure, workspace, payload.procedure_id
            )
            self._commission_approved(workspace, procedure)
            package = self._get(
                PreCommissioningPackage if pre else CommissioningPackage, workspace, procedure.package_id
            )
            self._commission_approved(workspace, package)
            data = payload.model_dump(exclude={"reason", "test_id"})
            data.update(
                system_id=procedure.system_id,
                subsystem_id=procedure.subsystem_id,
                package_id=procedure.package_id,
                planned_for=instant(payload.planned_for),
                procedure_reference=self.source_lookup(
                    workspace, "PRECOMMISSIONING_PROCEDURE" if pre else "COMMISSIONING_PROCEDURE", procedure.id
                ),
                procedure_snapshot=self._out(procedure),
                source_references=[self._source(workspace, pin) for pin in payload.source_references],
                document_references=self._docs(workspace, payload.document_references),
            )
            for actor in payload.participants:
                self._person(actor)
            if model is FunctionalTestExecution:
                test = self._get(FunctionalTest, workspace, payload.test_id)
                self._commission_approved(workspace, test)
                if test.procedure_id != procedure.id or test.package_id != package.id:
                    self._error(422, "COMMISSIONING_EXECUTION_TEST_PARENT_MISMATCH")
                data.update(
                    test_id=test.id,
                    test_reference=self.source_lookup(workspace, "FUNCTIONAL_TEST", test.id),
                    test_snapshot=self._out(test),
                )
            if payload.supersedes_id:
                old = self._get(model, workspace, payload.supersedes_id)
                if (
                    old.status not in {"PASSED", "FAILED", "CONDITIONAL"}
                    or old.procedure_id != procedure.id
                    or getattr(old, "test_id", None) != getattr(payload, "test_id", None)
                ):
                    self._error(409, "COMMISSIONING_EXECUTION_SUCCESSOR_INVALID")
            row = self._new(model, workspace, **data, **self._profile_pin(profile))
            return self._record(row, "COMMISSIONING_EXECUTION_PLANNED", payload.reason)

        return self._write("commissioning.execution.create." + resource, workspace, payload, key, apply)

    def commission_execution_action(self, workspace, resource, identity, payload, expected, key):
        def apply():
            review = payload.action in {"pass", "fail", "conditional"}
            _, profile = self._ready(workspace, "commissioning.verify" if review else "commissioning.execute")
            row = self._get(COMMISSIONING_COLLECTIONS[resource], workspace, identity, lock=True)
            self._version(row.version, expected)
            procedure = self._source(workspace, row.procedure_reference, payload.executed_at)
            if procedure["facts"] != row.procedure_snapshot:
                self._error(409, "COMMISSIONING_FROZEN_PROCEDURE_CHANGED")
            if isinstance(row, FunctionalTestExecution):
                self._source(workspace, row.test_reference, payload.executed_at)
            if payload.action == "ready" and row.status == "PLANNED":
                row.status = "READY"
            elif payload.action == "start" and row.status == "READY":
                row.status = "IN_PROGRESS"
            elif payload.action == "submit" and row.status == "IN_PROGRESS":
                if instant(payload.executed_at) > utc_now():
                    self._error(422, "COMMISSIONING_FUTURE_OBSERVATION_FORBIDDEN")
                known = {value["code"] for value in row.procedure_snapshot["criteria"]}
                if isinstance(row, FunctionalTestExecution):
                    known = {value["code"] for value in row.test_snapshot["criteria"]}
                if {value.code for value in payload.measurements} - known:
                    self._error(422, "COMMISSIONING_MEASUREMENT_CRITERION_UNKNOWN")
                row.executed_at, row.measurements = (
                    instant(payload.executed_at),
                    [value.model_dump(mode="json") for value in payload.measurements],
                )
                row.completed_step_codes, row.exceptions = list(payload.completed_step_codes), payload.exceptions
                row.document_references = self._docs(workspace, payload.document_references, payload.executed_at)
                row.status, row.submitted_by, row.submitted_at = "SUBMITTED", self.actor_id, utc_now()
            elif review and row.status == "SUBMITTED":
                self._sod(
                    profile, "commissioning_executor_cannot_verify", row.created_by, row.submitted_by, *row.participants
                )
                criteria = (
                    row.test_snapshot["criteria"]
                    if isinstance(row, FunctionalTestExecution)
                    else row.procedure_snapshot["criteria"]
                )
                steps = {step["code"] for step in row.procedure_snapshot["steps"] if step["mandatory"]}
                passed = measurements_pass(criteria, row.measurements) and steps <= set(row.completed_step_codes)
                if payload.action == "pass" and not passed:
                    self._error(409, "COMMISSIONING_PASSED_CRITERIA_AND_STEPS_REQUIRED")
                row.status = {"pass": "PASSED", "fail": "FAILED", "conditional": "CONDITIONAL"}[payload.action]
                row.verified_by, row.verified_at = self.actor_id, utc_now()
            else:
                self._error(409, "COMMISSIONING_EXECUTION_TRANSITION_INVALID")
            return self._record(row, "COMMISSIONING_EXECUTION_" + payload.action.upper(), payload.reason, changed=True)

        return self._write(
            "commissioning.execution.action." + resource, workspace, payload, key, apply, identity, expected
        )

    def commissioning_stage_evidence(self, workspace, stage, target, as_of):
        pre = stage == "RFC"
        package = self._get(PreCommissioningPackage if pre else CommissioningPackage, workspace, target["package_id"])
        if (package.system_id, package.subsystem_id) != (target["system_id"], target["subsystem_id"]):
            self._error(404, "COMMISSIONING_READINESS_TARGET_NOT_FOUND")
        checks = [
            self._capture_check(
                "COMMISSIONING_PACKAGE", lambda: self._out(self._commission_approved(workspace, package, as_of))
            )
        ]
        sources = []
        for pin in package.source_references:
            observed = self._capture_check(
                "COMMISSIONING_PREREQUISITE:" + pin["source_type"], lambda pin=pin: self._source(workspace, pin, as_of)
            )
            checks.append(observed)
            if observed.get("source"):
                sources.append(observed["source"])
        prerequisites = package.prerequisites
        required = (
            (
                "temporary_systems_identified",
                "isolation_reference",
                "operating_procedure_references",
                "vendor_reference",
                "safety_reference",
                "permit_reference",
            )
            if pre
            else (
                "operating_procedure_references",
                "training_references",
                "vendor_document_references",
                "configuration_reference",
                "configuration_frozen",
                "permit_reference",
                "dossier_minimum_reference",
            )
        )
        for name in required:
            value = prerequisites.get(name)
            checks.append(
                check("PREREQUISITE:" + name, bool(value), "Explicit canonical safety/vendor/operating prerequisite")
            )
            for pin in value if isinstance(value, list) else [value] if isinstance(value, dict) else []:
                checks.append(
                    self._capture_check(
                        "PREREQUISITE_CDE:" + name, lambda pin=pin: self._document(workspace, pin, as_of=as_of)
                    )
                )
        procedure_model, execution_model = (
            (PreCommissioningProcedure, PreCommissioningExecution)
            if pre
            else (CommissioningProcedure, CommissioningExecution)
        )
        procedures = list(
            self.db.scalars(
                self._scoped(procedure_model, workspace)
                .where(
                    procedure_model.package_id == package.id,
                    procedure_model.mandatory.is_(True),
                    procedure_model.created_at <= as_of,
                )
                .order_by(procedure_model.id)
            )
        )
        superseded = {row.supersedes_id for row in procedures if row.status == "APPROVED" and row.supersedes_id}
        procedures = [row for row in procedures if row.id not in superseded]
        checks.append(check("MANDATORY_PROCEDURES", bool(procedures), "Mandatory approved procedure coverage"))
        if pre:
            checks.append(
                check(
                    "PRECOMMISSIONING_ACTIVITY_COVERAGE",
                    set(package.activity_types)
                    <= {row.activity_type for row in procedures if row.status == "APPROVED"},
                    "Every configured mandatory activity has a procedure",
                )
            )
        preparers = {package.created_by}
        for procedure in procedures:
            checks.append(
                self._capture_check(
                    f"PROCEDURE:{procedure.id}",
                    lambda row=procedure: self._out(self._commission_approved(workspace, row, as_of)),
                )
            )
            latest = self.db.scalar(
                self._scoped(execution_model, workspace)
                .where(execution_model.procedure_id == procedure.id, execution_model.created_at <= as_of)
                .order_by(execution_model.id.desc())
                .limit(1)
            )
            checks.append(
                check(
                    f"PROCEDURE_EXECUTION:{procedure.id}",
                    latest is not None and latest.status == "PASSED" and latest.verified_at <= as_of,
                    "Latest execution must be independently PASSED",
                    self._out(latest) if latest else None,
                )
            )
            preparers.add(procedure.created_by)
            if latest:
                checks.append(
                    self._capture_check(
                        f"PROCEDURE_EXECUTION_CURRENT:{latest.id}",
                        lambda row=latest: self._out(self._current(workspace, row, as_of)),
                    )
                )
                preparers.update((latest.created_by, latest.submitted_by, *latest.participants))
        if not pre:
            tests = list(
                self.db.scalars(
                    self._scoped(FunctionalTest, workspace)
                    .where(
                        FunctionalTest.package_id == package.id,
                        FunctionalTest.mandatory.is_(True),
                        FunctionalTest.created_at <= as_of,
                    )
                    .order_by(FunctionalTest.id)
                )
            )
            superseded = {row.supersedes_id for row in tests if row.status == "APPROVED" and row.supersedes_id}
            tests = [row for row in tests if row.id not in superseded]
            checks.append(
                check("MANDATORY_TESTS", bool(tests), "Functional, performance and reliability types stay distinct")
            )
            for test in tests:
                latest = self.db.scalar(
                    self._scoped(FunctionalTestExecution, workspace)
                    .where(FunctionalTestExecution.test_id == test.id, FunctionalTestExecution.created_at <= as_of)
                    .order_by(FunctionalTestExecution.id.desc())
                    .limit(1)
                )
                checks.append(
                    self._capture_check(
                        f"TEST:{test.id}", lambda row=test: self._out(self._commission_approved(workspace, row, as_of))
                    )
                )
                checks.append(
                    check(
                        f"TEST_EXECUTION:{test.id}",
                        latest is not None and latest.status == "PASSED" and latest.verified_at <= as_of,
                        "Latest mandatory test must PASS",
                        self._out(latest) if latest else None,
                    )
                )
                if latest:
                    checks.append(
                        self._capture_check(
                            f"TEST_EXECUTION_CURRENT:{latest.id}",
                            lambda row=latest: self._out(self._current(workspace, row, as_of)),
                        )
                    )
                    preparers.update((latest.created_by, *latest.participants))
        for row in self.db.scalars(
            self._target_rows(CommissioningDeficiency, workspace, target).where(
                CommissioningDeficiency.blocking.is_(True), CommissioningDeficiency.created_at <= as_of
            )
        ):
            if row.status == "CLOSED" and row.verified_at and row.verified_at <= as_of:
                continue
            checks.append(
                check(
                    f"COMMISSIONING_DEFICIENCY:{row.id}",
                    False,
                    "Blocking functional deficiency remains separate from Quality NCR",
                )
            )
        return {"checks": checks, "sources": sources, "preparer_ids": sorted(actor for actor in preparers if actor)}

    def issue_commission_certificate(self, workspace, stage, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "rfc.approve" if stage == "RFC" else "rfsu.approve")
            self._certificate_type(profile, stage)
            target = {
                "system_id": payload.system_id,
                "subsystem_id": payload.subsystem_id,
                "package_id": payload.package_id,
            }
            snapshot = self.evaluate_readiness(workspace, stage, target, as_of=payload.effective_at)
            if snapshot["state"] != "READY":
                self._error(409, "COMMISSIONING_EXPLICIT_CERTIFICATE_READINESS_REQUIRED")
            self._sod(
                profile,
                "rfc_preparer_cannot_approve" if stage == "RFC" else "rfsu_executor_cannot_approve",
                *snapshot["preparer_ids"],
            )
            model = ReadyForCommissioningCertificate if stage == "RFC" else ReadyForStartUpCertificate
            previous = self._get(model, workspace, payload.supersedes_id) if payload.supersedes_id else None
            self._version(previous.version if previous else 0, expected)
            if previous and (previous.system_id, previous.subsystem_id, previous.package_id) != (
                payload.system_id,
                payload.subsystem_id,
                payload.package_id,
            ):
                self._error(422, "COMMISSIONING_CERTIFICATE_SUCCESSOR_TARGET_MISMATCH")
            row = self._new(
                model,
                workspace,
                **target,
                code=payload.code,
                effective_at=instant(payload.effective_at),
                snapshot_json=snapshot,
                source_references=snapshot.get("sources", []),
                document_references=self._docs(workspace, payload.document_references, payload.effective_at),
                approved_by=self.actor_id,
                supersedes_id=payload.supersedes_id,
                **self._profile_pin(profile),
            )
            return self._record(row, stage + "_EXPLICITLY_ISSUED", payload.reason)

        return self._write("commissioning.certificate." + stage, workspace, payload, key, apply, expected=expected)

    def create_commission_event(self, workspace, resource, payload, key):
        def apply():
            _, profile = self._ready(workspace, "commissioning.execute")
            self._target(workspace, payload.system_id, payload.subsystem_id)
            if payload.package_id:
                package = self._get(CommissioningPackage, workspace, payload.package_id)
                if (package.system_id, package.subsystem_id) != (payload.system_id, payload.subsystem_id):
                    self._error(422, "COMMISSIONING_EVENT_TARGET_MISMATCH")
            data = payload.model_dump(exclude={"reason", "document_references", "source_references"})
            if resource == "events":
                self._catalog(profile, "commissioning_event_types", payload.event_type)
                if instant(payload.observed_at) > utc_now():
                    self._error(422, "COMMISSIONING_FUTURE_EVENT_FORBIDDEN")
                data["observed_at"] = instant(payload.observed_at)
            else:
                self._catalog(profile, "deficiency_types", payload.deficiency_type)
                self._person(payload.responsible_user_id)
                if payload.event_id:
                    event = self._get(CommissioningEvent, workspace, payload.event_id)
                    if (event.system_id, event.subsystem_id, event.package_id) != (
                        payload.system_id,
                        payload.subsystem_id,
                        payload.package_id,
                    ):
                        self._error(422, "COMMISSIONING_DEFICIENCY_EVENT_TARGET_MISMATCH")
            row = self._new(
                COMMISSIONING_COLLECTIONS[resource],
                workspace,
                **data,
                source_references=[
                    self._source(workspace, pin, data.get("observed_at")) for pin in payload.source_references
                ],
                document_references=self._docs(workspace, payload.document_references, data.get("observed_at")),
                **self._profile_pin(profile),
            )
            return self._record(row, "COMMISSIONING_EVENT_OR_DEFICIENCY_RECORDED", payload.reason)

        return self._write("commissioning." + resource + ".create", workspace, payload, key, apply)

    def deficiency_action(self, workspace, identity, payload, expected, key):
        def apply():
            _, profile = self._ready(
                workspace, "commissioning.verify" if payload.action == "verify" else "commissioning.execute"
            )
            row = self._get(CommissioningDeficiency, workspace, identity, lock=True)
            self._version(row.version, expected)
            if payload.action == "start" and row.status == "OPEN":
                row.status = "IN_PROGRESS"
            elif payload.action == "complete" and row.status == "IN_PROGRESS" and payload.document_references:
                row.completion_document_references = self._docs(workspace, payload.document_references)
                row.status, row.completed_by, row.completed_at = "READY_FOR_VERIFICATION", self.actor_id, utc_now()
            elif (
                payload.action == "verify"
                and row.status == "READY_FOR_VERIFICATION"
                and payload.document_references
                and payload.verification_reference
            ):
                self._sod(
                    profile,
                    "commissioning_executor_cannot_verify",
                    row.created_by,
                    row.completed_by,
                    row.responsible_user_id,
                )
                if payload.verification_reference.source_type not in {
                    "FUNCTIONAL_TEST_EXECUTION",
                    "COMMISSIONING_EXECUTION",
                    "QUALITY_ACCEPTANCE",
                    "QUALITY_INSPECTION",
                    "QUALITY_TEST",
                }:
                    self._error(422, "COMMISSIONING_VERIFICATION_RESULT_REQUIRED")
                verification = self._punch_verification(
                    workspace, row, payload.verification_reference, package_domain="COMMISSIONING"
                )
                row.verification_document_references = self._docs(workspace, payload.document_references)
                row.source_references = [*row.source_references, verification]
                row.status, row.verified_by, row.verified_at = "CLOSED", self.actor_id, utc_now()
            else:
                self._error(409, "COMMISSIONING_DEFICIENCY_TRANSITION_INVALID")
            return self._record(row, "COMMISSIONING_DEFICIENCY_" + payload.action.upper(), payload.reason, changed=True)

        return self._write("commissioning.deficiency.action", workspace, payload, key, apply, identity, expected)

    def authorize_energization(self, workspace, payload, expected, key):
        def apply():
            _, profile = self._ready(workspace, "energization.authorize")
            rfc = self.source_lookup(workspace, "RFC", payload.rfc_id, payload.effective_at)
            at = instant(payload.effective_at)
            if at > utc_now():
                self._error(422, "COMMISSIONING_FUTURE_AUTHORIZATION_FORBIDDEN")
            previous = (
                self._get(EnergizationAuthorization, workspace, payload.supersedes_id)
                if payload.supersedes_id
                else None
            )
            self._version(previous.version if previous else 0, expected)
            if previous and previous.rfc_id != payload.rfc_id:
                self._error(422, "COMMISSIONING_AUTHORIZATION_SUCCESSOR_TARGET_MISMATCH")
            row = self._new(
                EnergizationAuthorization,
                workspace,
                system_id=rfc["facts"]["system_id"],
                subsystem_id=rfc["facts"].get("subsystem_id"),
                code=payload.code,
                rfc_id=payload.rfc_id,
                effective_at=at,
                expires_at=instant(payload.expires_at),
                operating_mode=payload.operating_mode,
                safety_reference=self._document(workspace, payload.safety_reference, as_of=at),
                permit_reference=self._document(workspace, payload.permit_reference, as_of=at),
                isolation_reference=self._document(workspace, payload.isolation_reference, as_of=at),
                snapshot_json={"authority": "AUTHORIZATION_NOT_PHYSICAL_EVENT"},
                source_references=[rfc],
                document_references=self._docs(workspace, payload.document_references, at),
                approved_by=self.actor_id,
                supersedes_id=payload.supersedes_id,
                **self._profile_pin(profile),
            )
            return self._record(row, "ENERGIZATION_EXPLICITLY_AUTHORIZED", payload.reason)

        return self._write("energization.authorize", workspace, payload, key, apply, expected=expected)

    def record_start_event(self, workspace, resource, payload, key):
        def apply():
            energization = resource == "energization-events"
            _, profile = self._ready(workspace, "energization.record" if energization else "startup.record")
            at = instant(payload.actual_at)
            if at > utc_now():
                self._error(422, "COMMISSIONING_FUTURE_PHYSICAL_EVENT_FORBIDDEN")
            source = self.source_lookup(
                workspace,
                "ENERGIZATION_AUTHORIZATION" if energization else "RFSU",
                payload.authorization_id if energization else payload.rfsu_id,
                at,
            )
            facts = source["facts"]
            self._sod(
                profile,
                "energization_authorizer_cannot_record" if energization else "startup_authorizer_cannot_record",
                facts["approved_by"],
            )
            if energization and (
                at >= instant(facts["expires_at"]) or payload.operating_mode != facts["operating_mode"]
            ):
                self._error(409, "COMMISSIONING_EFFECTIVE_AUTHORIZATION_MODE_REQUIRED")
            data = payload.model_dump(exclude={"reason", "document_references"})
            data.update(
                actual_at=at,
                system_id=facts["system_id"],
                subsystem_id=facts.get("subsystem_id"),
                document_references=self._docs(workspace, payload.document_references, at),
            )
            data["authorization_reference" if energization else "rfsu_reference"] = source
            row = self._new(
                EnergizationEvent if energization else SystemStartUpEvent,
                workspace,
                **data,
                **self._profile_pin(profile),
            )
            return self._record(
                row, "ENERGIZATION_EVENT_RECORDED" if energization else "SYSTEM_STARTUP_EVENT_RECORDED", payload.reason
            )

        return self._write("commissioning." + resource + ".record", workspace, payload, key, apply)
