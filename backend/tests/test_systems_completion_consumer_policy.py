"""Database-free O3C native-owner and commissioning boundary regressions."""

from copy import deepcopy
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.modules.forecast_foundation.models import ForecastVersion
from app.modules.progress_foundation.models import ProgressMeasurement
from app.modules.systems_completion import consumers
from app.modules.systems_completion.commissioning_service import measurements_pass
from app.modules.systems_completion.models import CompletionPunchItem
from app.modules.systems_completion.queries import CompletionQueriesMixin
from app.modules.systems_completion.service import CompletionService

NOW = datetime(2026, 11, 23, 12)


def error(status, code):
    raise HTTPException(status, detail={"code": code})


def milestone(subsystem=6):
    return {
        "source_type": "MC",
        "source_id": 10,
        "source_version": 1,
        "source_hash": "a" * 64,
        "facts": {"system_id": 5, "subsystem_id": subsystem},
    }


class BindingOwner:
    _error = staticmethod(error)

    def __init__(self, *, status="DRAFT", scope=7, iwp=17, extents=None, mapped=True):
        self.row = SimpleNamespace(
            id=9, status=status, scope_item_id=scope, work_package_id=iwp, numerator=Decimal("1.6")
        )
        self.extents = {7: Decimal("1")} if extents is None else extents
        self.mapped, self.calls = mapped, []

    def _get(self, model, workspace, identity):
        self.calls.append(("get", model, workspace, identity))
        assert workspace == 50 and identity == self.row.id
        return self.row

    def _effective_mappings(self, workspace, target, at):
        self.calls.append(("mappings", workspace, target, at))
        return ["current-scoped-mapping"]

    def _mapping_extents(self, workspace, mappings, at):
        assert workspace == 50 and mappings == ["current-scoped-mapping"]
        return self.extents

    def _mapped_iwp(self, workspace, mappings, identity):
        self.calls.append(("iwp", workspace, mappings, identity))
        return self.mapped


def test_progress_adoption_is_scoped_to_exact_subsystem_scope_and_iwp_without_changing_quantity():
    owner = BindingOwner()
    before = deepcopy(vars(owner.row))
    result = consumers.bind_native(owner, 50, "progress", 9, milestone())
    assert result is owner.row and vars(result) == before
    assert owner.calls[0] == ("get", ProgressMeasurement, 50, 9)
    target = next(call[2] for call in owner.calls if call[0] == "mappings")
    assert target == {"system_id": 5, "subsystem_id": 6}
    assert owner.calls[-1] == ("iwp", 50, ["current-scoped-mapping"], 17)


@pytest.mark.parametrize("case", ["current", "changed", "another_scope", "unmapped", "missing"])
def test_scope_first_native_progress_reuses_current_field_iwp_without_rewriting_the_measurement(monkeypatch, case):
    from app.modules.field_operations import consumer_sources

    owner = BindingOwner(iwp=None)
    owner.tenant_id, owner.db = 2, object()
    field = {
        "source_entity_type": "PRODUCTION",
        "source_entity_id": 18,
        "source_version": 2,
        "source_hash": "a" * 64,
        "facts": {"scope_item_id": 8 if case == "another_scope" else 7, "iwp_id": 17},
    }
    owner.row.source_snapshot = {"field_operations": [] if case == "missing" else [field]}
    owner._mapped_iwp = lambda _ws, _mappings, identity: identity == 17 and case != "unmapped"
    current = deepcopy(field)
    if case == "changed":
        current["source_hash"] = "b" * 64
    monkeypatch.setattr(consumer_sources, "read_field_source", lambda *_args: deepcopy(current))
    before = deepcopy(vars(owner.row))
    if case == "current":
        assert consumers.bind_native(owner, 50, "progress", 9, milestone()) is owner.row
    else:
        with pytest.raises(HTTPException) as observed:
            consumers.bind_native(owner, 50, "progress", 9, milestone())
        assert observed.value.status_code == (409 if case == "changed" else 422)
    assert vars(owner.row) == before and owner.row.work_package_id is None


@pytest.mark.parametrize("changes", [{"scope": 8}, {"mapped": False}, {"extents": {}}])
def test_progress_cannot_use_another_scope_or_unmapped_iwp(changes):
    owner = BindingOwner(**changes)
    with pytest.raises(HTTPException) as observed:
        consumers.bind_native(owner, 50, "progress", 9, milestone())
    assert (
        observed.value.status_code == 422
        and observed.value.detail["code"] == "COMPLETION_NATIVE_PROGRESS_SCOPE_MISMATCH"
    )


@pytest.mark.parametrize("status", ["APPROVED", "CERTIFIED", "REJECTED", "SUPERSEDED"])
def test_initial_adoption_requires_an_existing_pending_native_record(status):
    owner = BindingOwner(status=status)
    with pytest.raises(HTTPException) as observed:
        consumers.bind_native(owner, 50, "progress", 9, milestone())
    assert observed.value.status_code == 409 and len(owner.calls) == 1


def test_approved_native_progress_revalidates_existing_proof_without_recreating_measurement():
    owner = BindingOwner(status="APPROVED")
    original = deepcopy(vars(owner.row))
    assert consumers.bind_native(owner, 50, "progress", 9, milestone(), require_pending=False) is owner.row
    assert vars(owner.row) == original


def test_forecast_binding_uses_its_own_scoped_native_identity_not_a_progress_scope():
    owner = BindingOwner()
    assert consumers.bind_native(owner, 50, "forecast", 9, milestone()) is owner.row
    assert owner.calls == [("get", ForecastVersion, 50, 9)]


@pytest.mark.parametrize(
    "domain,write,permission",
    [
        ("progress", False, "progress.read"),
        ("progress", True, "progress.capture"),
        ("forecast", False, "forecast.read"),
        ("forecast", True, "forecast.assumption.edit"),
        ("contracts", False, "contracts.read"),
        ("cost", False, "cost.read"),
        ("schedule", False, "schedule_foundation.read"),
    ],
)
def test_native_owner_scope_precedes_trusted_completion_projection(monkeypatch, domain, write, permission):
    from app.modules.forecast_foundation import service as forecast_service
    from app.modules.quality import consumer_router

    calls = []
    access = object()

    def authorize(db, tenant, actor, key, *, bootstrap):
        calls.append(("permission", tenant, actor, key, bootstrap))
        return access

    class Native:
        def __init__(self, db, tenant, actor, context):
            assert context is access

        def _project(self, workspace):
            calls.append(("native-project", workspace))
            return "native-scoped-project"

        def _scope(self, project, context):
            assert context is access and project == "native-scoped-project"
            calls.append(("native-membership-scope", project))

    def facade(db, tenant, actor, context):
        assert calls[-1][0] == "native-membership-scope" and context is None
        return "scoped-completion-reader"

    monkeypatch.setattr(consumers, "require_enterprise_permission", authorize)
    monkeypatch.setattr(consumers, "SystemsCompletionService", facade)
    monkeypatch.setattr(forecast_service, "ForecastFoundationService", Native)
    monkeypatch.setattr(consumer_router, "OWNERS", {domain.upper(): (Native,)})
    assert consumers._scoped_owner(object(), 2, 3, domain, 50, write=write) == "scoped-completion-reader"
    assert calls[0] == ("permission", 2, 3, permission, False)
    assert [call[0] for call in calls] == ["permission", "native-project", "native-membership-scope"]


def test_full_projection_change_requires_reconciliation_even_if_pin_is_unchanged(monkeypatch):
    stored = milestone() | {"source_root_id": 10}
    decision = SimpleNamespace(
        source_entity_type="MC", source_root_id=10, source_entity_id=10, decision="ADOPT", source_snapshot=stored
    )
    owner = SimpleNamespace(
        tenant_id=2,
        actor_id=3,
        db=SimpleNamespace(connection=lambda: object(), scalars=lambda _s: [decision]),
        _error=error,
    )
    current = deepcopy(stored)
    current["facts"]["effective_at"] = "2026-11-23T13:00:00Z"
    monkeypatch.setattr(consumers, "inspect", lambda _connection: SimpleNamespace(has_table=lambda _table: True))
    monkeypatch.setattr(
        consumers, "SystemsCompletionService", lambda *_args: SimpleNamespace(source_lookup=lambda *_a: current)
    )
    with pytest.raises(HTTPException) as observed:
        consumers.progress_completion_gate(owner, 50, SimpleNamespace(id=9))
    assert observed.value.detail["code"] == "PROGRESS_COMPLETION_EVIDENCE_REQUIRES_RECONCILIATION"


def test_latest_rejection_does_not_silently_readopt_older_completion_proof(monkeypatch):
    rows = [
        SimpleNamespace(source_entity_type="MC", source_root_id=10, source_entity_id=10, decision=decision)
        for decision in ("ADOPT", "REJECT")
    ]
    owner = SimpleNamespace(
        tenant_id=2, actor_id=3, db=SimpleNamespace(connection=lambda: object(), scalars=lambda _s: rows), _error=error
    )
    monkeypatch.setattr(consumers, "inspect", lambda _connection: SimpleNamespace(has_table=lambda _table: True))
    monkeypatch.setattr(
        consumers,
        "SystemsCompletionService",
        lambda *_args: SimpleNamespace(
            source_lookup=lambda *_a: pytest.fail("Rejected stream must not become automatically adopted")
        ),
    )
    assert consumers.progress_completion_gate(owner, 50, SimpleNamespace(id=9)) == [rows[-1]]


def test_missing_completion_schema_preserves_legacy_progress_without_provisioning(monkeypatch):
    owner = SimpleNamespace(db=SimpleNamespace(connection=lambda: object()))
    monkeypatch.setattr(consumers, "inspect", lambda _connection: SimpleNamespace(has_table=lambda _table: False))
    assert consumers.progress_completion_gate(owner, 50, SimpleNamespace(id=9)) == []


class QueryHarness(CompletionQueriesMixin):
    _error = staticmethod(error)
    collections = {"punch": CompletionPunchItem}

    def __init__(self, rows=()):
        self.statements, self.reads = [], []

        def scalars(statement):
            self.statements.append(statement)
            return rows

        self.db = SimpleNamespace(scalars=scalars)

    def _read_project(self, workspace):
        self.reads.append(workspace)

    @staticmethod
    def _scoped(model, workspace):
        from sqlalchemy import select

        return select(model).where(model.tenant_id == 2, model.project_workspace_id == workspace)

    @staticmethod
    def _redact(_workspace, output):
        return output

    @staticmethod
    def _out(row):
        return {"id": row.id, "due_date": row.due_date}


def test_lookahead_future_observation_rejected_before_querying_facts(monkeypatch):
    from app.modules.systems_completion import queries

    monkeypatch.setattr(queries, "utc_now", lambda: NOW)
    owner = QueryHarness()
    with pytest.raises(HTTPException) as observed:
        owner.lookahead(50, as_of=NOW + timedelta(seconds=1))
    assert observed.value.detail["code"] == "COMPLETION_FUTURE_LOOKAHEAD_OBSERVATION_FORBIDDEN"
    assert owner.statements == []


@pytest.mark.parametrize("horizon", [0, -1, 91, 100000])
def test_lookahead_horizon_is_bounded_without_creating_schedule_facts(monkeypatch, horizon):
    from app.modules.systems_completion import queries

    monkeypatch.setattr(queries, "utc_now", lambda: NOW)
    owner = QueryHarness()
    with pytest.raises(HTTPException) as observed:
        owner.lookahead(50, as_of=NOW, horizon_days=horizon)
    assert observed.value.status_code == 422 and owner.statements == []


def test_lookahead_uses_scoped_recording_time_and_includes_overdue_pending_work(monkeypatch):
    from app.modules.systems_completion import queries

    monkeypatch.setattr(queries, "utc_now", lambda: NOW)
    owner = QueryHarness(
        [
            SimpleNamespace(id=1, due_date=NOW.date() - timedelta(days=1)),
            SimpleNamespace(id=2, due_date=NOW.date() + timedelta(days=20)),
        ]
    )
    result = owner.lookahead(50, as_of=NOW, horizon_days=14, system_id=5, subsystem_id=6)
    assert [row["id"] for row in result["items"]["punch"]] == [1]
    assert result["authority"] == "TARGETS_ONLY_NOT_P6_DATES"
    statement = str(owner.statements[0])
    for field in ("tenant_id", "project_workspace_id", "system_id", "subsystem_id", "created_at", "status"):
        assert field in statement
    assert owner.reads == [50]


class VerificationHarness:
    _error = staticmethod(error)
    verify = CompletionService._punch_verification

    def __init__(self, source):
        self.source, self.calls = source, []

    def _source(self, _workspace, _pin):
        return self.source

    def _effective_mappings(self, workspace, target, _at):
        self.calls.append((workspace, target))
        return []

    @staticmethod
    def _mapping_extents(_workspace, _mappings, _at):
        return {7: Decimal(1)}

    @staticmethod
    def _mapped_iwp(_workspace, _mappings, identity):
        return identity == 17


def quality_result(result="PASS", scope=7, iwp=17):
    return {
        "source_type": "QUALITY_INSPECTION",
        "facts": {
            "status": "CLOSED",
            "result": result,
            "subject_reference": {"facts": {"scope_item_id": scope, "iwp_id": iwp}},
        },
    }


def test_quality_fail_never_closes_completion_punch_or_functional_deficiency():
    owner = VerificationHarness(quality_result("FAIL"))
    row = SimpleNamespace(system_id=5, subsystem_id=6, package_id=9)
    with pytest.raises(HTTPException) as observed:
        owner.verify(50, row, {}, package_domain="COMMISSIONING")
    assert observed.value.detail["code"] == "COMPLETION_PUNCH_PASS_VERIFICATION_REQUIRED" and owner.calls == []


@pytest.mark.parametrize("scope,iwp", [(8, 17), (7, 18)])
def test_quality_pass_requires_same_mapped_scope_and_iwp(scope, iwp):
    owner = VerificationHarness(quality_result(scope=scope, iwp=iwp))
    with pytest.raises(HTTPException) as observed:
        owner.verify(50, SimpleNamespace(system_id=5, subsystem_id=6, package_id=9), {})
    assert observed.value.detail["code"] == "COMPLETION_PUNCH_VERIFICATION_TARGET_MISMATCH"


def test_quality_current_pass_can_verify_only_its_scoped_system_without_creating_ncr():
    owner = VerificationHarness(quality_result())
    row = SimpleNamespace(system_id=5, subsystem_id=6, package_id=9, quality_reference=None)
    original = deepcopy(vars(row))
    assert owner.verify(50, row, {}) == owner.source and vars(row) == original
    assert owner.calls[0][1] == {"system_id": 5, "subsystem_id": 6, "package_id": 9}


@pytest.mark.parametrize("value,passed", [("1", True), ("10", True), ("5", True), ("0.99", False), ("10.01", False)])
def test_commissioning_numeric_limits_are_inclusive_and_cannot_be_bypassed(value, passed):
    criteria = [
        {
            "code": "PRESSURE",
            "mandatory": True,
            "kind": "NUMERIC",
            "uom": "bar",
            "lower_limit": "1",
            "upper_limit": "10",
        }
    ]
    assert measurements_pass(criteria, [{"code": "PRESSURE", "value": value, "uom": "bar"}]) is passed
    assert not measurements_pass(criteria, [{"code": "PRESSURE", "text": "PASS", "uom": "bar"}])


def test_optional_observation_does_not_replace_a_missing_mandatory_functional_test():
    criteria = [{"code": "INTERLOCK", "mandatory": True, "kind": "QUALITATIVE", "expected": "CONFIRMED"}]
    assert not measurements_pass(criteria, [])
    assert not measurements_pass(criteria, [{"code": "INTERLOCK", "text": "FAILED"}])
    assert measurements_pass(criteria, [{"code": "INTERLOCK", "text": "CONFIRMED"}])


@pytest.mark.parametrize(
    "kind", ["COMPLETION_TARGET", "SYSTEM_TARGET", "PRECOMMISSIONING_TARGET", "COMMISSIONING_TARGET", "TURNOVER_TARGET"]
)
def test_planned_target_signals_are_forecast_only_never_actual_milestone_evidence(kind):
    assert kind in consumers.FORECAST_KINDS
    assert kind not in consumers.KINDS


def test_native_forecast_review_revalidates_adopted_target_dates(monkeypatch):
    stored = milestone() | {"source_type": "COMPLETION_TARGET", "source_root_id": 10}
    stored["facts"]["planned_date"] = "2026-11-24"
    decision = SimpleNamespace(
        source_entity_type="COMPLETION_TARGET",
        source_root_id=10,
        source_entity_id=10,
        decision="ADOPT",
        source_snapshot=stored,
    )
    owner = SimpleNamespace(
        tenant_id=2,
        actor_id=3,
        db=SimpleNamespace(connection=lambda: object(), scalars=lambda _s: [decision]),
        _error=error,
    )
    current = deepcopy(stored)
    current["facts"]["planned_date"] = "2026-11-25"
    monkeypatch.setattr(consumers, "inspect", lambda _connection: SimpleNamespace(has_table=lambda _table: True))
    monkeypatch.setattr(
        consumers, "SystemsCompletionService", lambda *_args: SimpleNamespace(source_lookup=lambda *_a: current)
    )
    with pytest.raises(HTTPException) as observed:
        consumers.forecast_completion_gate(owner, 50, SimpleNamespace(id=9))
    assert observed.value.detail["code"] == "FORECAST_COMPLETION_EVIDENCE_REQUIRES_RECONCILIATION"


def test_forecast_latest_reject_does_not_reapply_earlier_adopted_signal(monkeypatch):
    rows = [
        SimpleNamespace(
            source_entity_type="COMPLETION_TARGET", source_root_id=10, source_entity_id=10, decision=decision
        )
        for decision in ("ADOPT", "REJECT")
    ]
    owner = SimpleNamespace(
        tenant_id=2, actor_id=3, db=SimpleNamespace(connection=lambda: object(), scalars=lambda _s: rows), _error=error
    )
    monkeypatch.setattr(consumers, "inspect", lambda _connection: SimpleNamespace(has_table=lambda _table: True))
    monkeypatch.setattr(
        consumers,
        "SystemsCompletionService",
        lambda *_args: SimpleNamespace(
            source_lookup=lambda *_a: pytest.fail("A rejected Forecast signal must remain unadopted")
        ),
    )
    assert consumers.forecast_completion_gate(owner, 50, SimpleNamespace(id=9)) == [rows[-1]]
